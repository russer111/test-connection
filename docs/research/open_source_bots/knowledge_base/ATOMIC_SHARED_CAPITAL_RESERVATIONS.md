# Atomic shared-capital reservation design

**Status:** research/design only; no migration or runtime change.  
**Priority:** P0 / GAP-001.  
**Scope:** PostgreSQL transaction protocol for the future shared paper portfolio. This is not a production schema approval.

## Problem statement

The reviewed canonical implementation uses strategy-scoped paper portfolios. That isolates strategies rather than making them compete for one authoritative pool. A transaction around one fill does not serialize two different intents that both read the same available capital. Before multiple strategies share capital, the system needs a portfolio/account identity independent of strategy and a durable reservation primitive.

## PostgreSQL facts verified against official documentation

- PostgreSQL row-level `FOR UPDATE` locks prevent other transactions from updating, deleting or taking conflicting row locks on the same row until transaction end. They do not lock unrelated rows automatically. [Explicit locking](https://www.postgresql.org/docs/17/explicit-locking.html)
- `SELECT ... FOR UPDATE` waits for a concurrent locker and, under Read Committed, returns the updated row version after the first transaction commits. [SELECT locking clause](https://www.postgresql.org/docs/current/sql-select.html)
- Serializable transactions detect read/write dependency patterns that cannot be serialized, but applications must retry the entire transaction on SQLSTATE `40001`; Repeatable Read can also raise serialization failures. [Transaction isolation](https://www.postgresql.org/docs/current/transaction-iso.html) [Serialization failure handling](https://www.postgresql.org/docs/17/mvcc-serialization-failure-handling.html)
- Unique constraints enforce uniqueness across one or more columns; PostgreSQL implements them with unique indexes. [Constraints](https://www.postgresql.org/docs/current/ddl-constraints.html)
- `INSERT ... ON CONFLICT DO UPDATE` guarantees an atomic insert-or-update outcome under high concurrency, but it does not replace business-level reservation validation. [INSERT / ON CONFLICT](https://www.postgresql.org/docs/current/sql-insert.html)

## Recommended conservative protocol

Prefer one explicit serialization point per shared portfolio initially. A single portfolio/account row lock is simpler to reason about than trying to lock only the rows that happen to exist for a particular asset.

1. Begin a short database transaction. Do not call market-data APIs or wait on external services while holding locks.
2. Lock the shared portfolio row by stable `portfolio_id` using `SELECT ... FOR UPDATE`. Every risk-increasing reservation, consume, release and balance-changing fill must use this same lock protocol.
3. Re-read authoritative cash, position, exposure and active-reservation totals after acquiring the lock. Never use a pre-transaction caller snapshot as the balance authority.
4. Lock or conditionally update relevant currency subledger and asset-position rows in deterministic sorted order. Use exact NUMERIC/Decimal amounts; no binary float.
5. Recompute and verify the persisted risk-intent fingerprint from GAP-002 inside this transaction. Confirm the risk event belongs to this portfolio/strategy and is still valid for this exact intent.
6. Calculate free capacity after subtracting existing active reservations. Apply portfolio-wide, per-strategy, per-asset, gross/net and currency limits.
7. Insert a durable reservation row with unique `(portfolio_id, intent_id)`. Use a database unique constraint as the final idempotency guard. On conflict, compare the existing reservation fingerprint and state; same intent may return the same reservation, but a conflicting payload must fail closed.
8. Reserve the exact currency amount and position/exposure budget in the same transaction. Prefer conditional updates such as `UPDATE ... WHERE available_amount >= requested_amount RETURNING ...`; zero returned rows means insufficient capacity, not a retry with stale values.
9. Commit reservation and audit/outbox intent atomically. For paper fills, consume reservation and write fill/ledger events in one transaction. A rollback must leave neither a fill nor a consumed reservation.
10. Release only once, using a state transition guarded by current state. Reconcile active reservations on startup before allowing new risk.

### Reservation lifecycle

Suggested states:
- `RESERVED`: capacity is held and not available to other strategies.
- `CONSUMED`: corresponding fill/ledger event atomically consumed the reservation.
- `RELEASED`: authoritative no-fill/cancel/reject outcome released the hold.
- `UNKNOWN`: an external side effect may have happened but final state is not known; keep the hold and block replacement/new risk that would reuse it.

For current paper-only flows, reservation and simulated fill can be committed together. In any future user-approved external execution flow, do not automatically expire a reservation after a request may have been sent. A timeout is not proof of no side effect; retain UNKNOWN until venue/chain reconciliation. No external send is authorized by this design.

## Why not rely on one technique alone?

- A transaction without a shared lock/update protocol can still let distinct intents read the same stale capacity.
- A lock on a strategy row is insufficient when strategies share a portfolio.
- A unique intent key prevents duplicate reservation records but does not stop two different intents from overspending.
- Serializable isolation can detect more anomalies, but requires whole-transaction retry handling and still needs unique constraints and explicit idempotency semantics.
- Redis/in-process locks are not the durable source of truth and do not replace database constraints.
- `SKIP LOCKED` is intended for queue-like work distribution; skipping a locked portfolio/account row must not be interpreted as available capital.

## Concurrency test plan — must use real PostgreSQL

Do not claim correctness from SQLite or a Python mock. Use a disposable local PostgreSQL instance and two or more independent connections/transactions synchronized with barriers.

1. Two strategies each reserve 70 from a shared 100 balance at the same time: at most one reservation succeeds; available + reserved remains 100.
2. Different intents compete for a shared per-asset exposure cap: no combined overrun.
3. Same `(portfolio_id, intent_id)` submitted concurrently with same fingerprint: exactly one reservation row; both callers resolve to the same idempotent outcome.
4. Same intent key with different fingerprint: second request is rejected and no extra capacity is held.
5. Simultaneous reserve/release/consume: reservation transitions once; no double release or double consume.
6. Transaction fails after cash reservation but before ledger insert: complete rollback restores the original balance and no partial reservation survives.
7. Two assets/currencies locked in opposite input order: implementation sorts lock acquisition and deadlock test verifies bounded retry behavior.
8. Process restart with RESERVED and UNKNOWN rows: startup reconciliation keeps unresolved capital unavailable.
9. Concurrent buys and sells in the same asset: verify position, cash, gross/net exposure and short/spot-only constraints.
10. Retry serialization failure `40001` or deadlock `40P01` only by rerunning the whole idempotent transaction; never repeat an external side effect.

## Decision and open questions

**Recommended first implementation candidate:** shared portfolio row lock + conditional balance updates + unique reservation intent key, all in one short transaction at Read Committed. Compare with Serializable in the PostgreSQL benchmark. Do not mix the two approaches casually; document the selected isolation level and retry contract.

Before schema design is finalized, resolve:
- whether a portfolio can contain multiple quote currencies (the platform direction says yes; GAP-003 still needs a multi-currency ledger design);
- whether cash and exposure reservations are tracked per currency and asset as separate subledger rows;
- how strategy caps nest within portfolio caps;
- how DEX quote expiry and streaming swap settlement affect reservation duration;
- whether a future external-send outbox is in scope (not authorized now).

## Boundaries

This is a design document only. No DB instance, schema, migration, production code, Railway service, secret, wallet or live execution was touched. No PostgreSQL concurrency test has been run yet. The next valid evidence step is a disposable local PostgreSQL test harness, not a production database experiment.


## Canonical implementation comparison (verified 25 Dec 2026)

The current PaperPortfolio is keyed by strategy_id, and the reviewed record_paper_fill method uses a transaction but loads the portfolio with session.get(PaperPortfolio, strategy) and the position with a normal SELECT. Neither read applies FOR UPDATE. It then calculates new balances in Python and writes absolute ORM field values. The event_key unique constraint prevents replay of the same key but not two distinct keys racing on the same portfolio.

This makes the lost-update/overspend scenario credible under concurrent PostgreSQL Read Committed transactions, but it has not been reproduced. Current portfolios are strategy-isolated; the immediate risk is concurrent fills within one strategy portfolio. Future shared capital introduces a broader cross-strategy race unless all writers serialize on the same shared portfolio/account row.

The local environment used for this audit has no psql, postgres server, Docker, Podman, psycopg or psycopg2. Outbound DNS is unavailable, so a PostgreSQL package/image could not be fetched. Therefore no real PostgreSQL concurrency result is claimed. The 10-case concurrency matrix remains pending. Do not treat SQLite unit tests as proof of PostgreSQL locking behavior.


## Follow-up: mapping the protocol to the current schema (2026-12-25)

The existing paper schema has `PaperPortfolio.strategy_id` as its primary key, `PaperPosition(strategy_id, asset)` as a unique pair, and a globally unique `PaperLedgerEvent.event_key`. Therefore the immediate safe step is not yet a new shared-account migration: first serialize the existing strategy account correctly.

### Existing-account transaction order

For each paper fill, use one SQLAlchemy transaction with this strict order:

1. Check for an already-committed `event_key`; if found, compare the canonical payload hash and return only an exact replay.
2. Lock the owning `PaperPortfolio` row by `strategy_id` using `select(PaperPortfolio).where(...).with_for_update()`. This row is the per-strategy mutex in PostgreSQL.
3. Re-check portfolio ACTIVE state and quote currency while holding the lock.
4. Read the current position row for the asset; compute cash, quantity, average cost and realized P&L only from this locked transaction's current reads.
5. Apply position insert/update/delete, cash update and immutable ledger event insert in this same transaction.
6. Commit. No network request, market-data call, quote wait, or slow calculation belongs inside the lock window.

Every account mutator must lock the same portfolio row first. For operations touching several assets, lock position rows in sorted asset order after the parent account lock. A transaction that skips the parent lock is outside the serialization protocol.

### Retry and idempotency contract

- `40001` (serialization failure) and `40P01` (deadlock) may trigger a bounded retry of the **entire transaction**, with all database reads and calculations repeated.
- `23505` (unique violation) requires constraint-aware handling. For `event_key`, rollback then re-read in a new transaction and compare payload hash. For `(strategy_id, asset)`, determine whether an uncoordinated writer violated the lock protocol; do not silently treat it as success.
- A retry must not repeat external side effects. This paper path has no external send, but keep this rule for future outbox/DEX work.
- The unique event key remains necessary even with a row lock; the lock and unique key protect different invariants.

### Future shared account is a separate schema decision

When multiple strategies are allowed to spend the same pool, introduce an account/portfolio identity independent of `strategy_id`, plus strategy-to-account membership and explicit cash/exposure reservation rows. Lock that common account row before calculating remaining capacity. A strategy-specific lock cannot prevent two different strategies from spending the same shared cash.

Do not finalize the schema until multi-currency ledger design (GAP-003), strategy/portfolio limit nesting, DEX quote expiry and reservation lifecycle are resolved. No production migration is authorized by this research note.
