# GAP-001 — concurrent paper fills can overwrite shared cash and position state

**Status:** SOURCE-VERIFIED concurrency hazard; PostgreSQL reproduction still pending.  
**Severity:** P1 for paper-ledger/accounting integrity; P0 before any shared-capital or multi-strategy portfolio is introduced.  
**Scope:** research branch snapshot `98bf2bdf33c45aec043bd896f8d98b62a0d19432`; paper-accounting path only.

## Finding

`MarketStore.record_paper_fill` runs each fill inside a database transaction, but it does not lock the portfolio or position rows before reading and calculating the new values. The code:
1. Reads `PaperPortfolio` using `session.get(PaperPortfolio, strategy)`.
2. Reads the asset position with a normal `SELECT`.
3. Checks cash/position availability in Python.
4. Calculates new absolute cash/quantity values from those reads.
5. Writes the absolute ORM values and appends the ledger event.

There is no `.with_for_update()`, conditional balance update, version column/optimistic compare-and-swap, or serializable transaction declaration on this path. The default engine does not set a transaction isolation level; PostgreSQL therefore uses its server default (normally Read Committed).

A database transaction guarantees atomicity of each individual fill, not serial execution of two different fills. The unique constraint on `PaperLedgerEvent.event_key` only prevents reuse of the same event key; it does not serialize different event keys that mutate the same account.

## Concrete interleavings to test

### A. Two buys on different assets can lose a cash update

Starting cash = 100. Two concurrent transactions use different event keys and different assets:
- T1 reads cash 100, validates BUY cost 60, calculates new cash 40.
- T2 reads cash 100, validates BUY cost 60, calculates new cash 40.
- Both append distinct fill events and write cash_balance = 40.
- Both may commit; final stored cash can be 40 although the immutable journal records 120 of buys. Reconciliation should detect negative rebuilt cash and cash mismatch.

The row UPDATE itself will serialize at the database write lock, but that does not repair the stale absolute value calculated earlier in application memory. The second UPDATE can overwrite the first transaction's result with its own stale calculation.

### B. Two sells can oversell a shared position

Starting position = 1 unit. Two concurrent SELL transactions, with different event keys, each read quantity 1 and request 0.75:
- Both pass the Python-side available-position check.
- Both calculate remaining quantity 0.25 and append a fill for 0.75.
- Depending on update/delete interleaving, both ledger events may be committed although the journal sells 1.5 units from a 1-unit starting position. A unique constraint on (strategy_id, asset) does not enforce a non-negative quantity or cumulative sell limit.
- Reconciliation should flag the second sell as exceeding the rebuilt position and/or stored-position mismatch.

These are plausible PostgreSQL Read Committed interleavings derived from the exact code. They have **not** been reproduced against a running PostgreSQL instance; do not describe them as a completed concurrency test.

## Exact source evidence

- `src/bot/storage.py`, blob `4041df2d5db7f4ea1afd2e987ab64d9941886c3b`:
  - `MarketStore.__init__` creates the async engine without setting isolation level.
  - `PaperPortfolio` is keyed by `strategy_id`; it stores one `cash_balance`.
  - `PaperPosition` has unique `(strategy_id, asset)`, but no database CHECK enforcing positive/non-negative quantity.
  - `PaperLedgerEvent` has unique `event_key`, not a per-portfolio sequence/lock.
  - `record_paper_fill` uses normal reads for portfolio/position and Python-side checks/absolute value updates.
  - `open_paper_portfolio` similarly checks portfolio existence without a row lock; unique primary key prevents duplicate portfolio rows but a concurrent opener may fail at insert.
- `tests/test_paper_ledger.py`, blob `849d2ec81348b08c703e2231ba89e663ddddd438`: covers ordinary fill accounting, risk authorization, insufficient cash/position, and event-key idempotency. No multi-connection/barrier concurrency test was found in the reviewed test file.
- `src/bot/paper_reconciliation.py`, blob `42f58e9d540de221bda81ab94d35bff5c020e5f8`: independently rebuilds cash/positions from the immutable event journal and can flag negative rebuilt cash, sell-exceeds-rebuilt-position, and stored-vs-rebuilt mismatches. This is a useful detection control, not a prevention control.

## PostgreSQL semantics supporting the risk

PostgreSQL documents that under Read Committed each ordinary SELECT sees a statement-level snapshot; two transactions can both read the same pre-update value. Row locks block conflicting writes only after the row is targeted for update; they do not retroactively recalculate an application-side value derived from an earlier unlocked read. For non-serializable application-level integrity checks, PostgreSQL recommends explicit locking or Serializable transactions with whole-transaction retry handling.

Official references:
- Explicit row locks and `FOR UPDATE`: https://www.postgresql.org/docs/17/explicit-locking.html
- Application-level consistency and explicit locking: https://www.postgresql.org/docs/17/applevel-consistency.html
- Read Committed statement snapshots: https://www.postgresql.org/docs/17/transaction-iso.html

## Recommended repair — proposal only

For the existing strategy-isolated portfolio:
1. Within the fill transaction, acquire `SELECT PaperPortfolio ... FOR UPDATE` by strategy_id **before** reading cash or position. Treat this portfolio row as the serialization point for every fill in that strategy.
2. After acquiring it, read the current position and risk/ledger state; perform all checks and mutations within the same transaction.
3. Ensure every future writer that can change cash, positions, reservations, or portfolio status follows the same lock order. Lock portfolio first, then position rows in deterministic asset order.
4. Keep unique event-key idempotency. On a duplicate-key race, roll back and re-read the existing event; compare the canonical payload hash before returning the prior result.
5. Add DB constraints where compatible with the model (e.g. positive position quantity, non-negative cash); constraints are defense-in-depth, not a substitute for transaction serialization.
6. Consider a version column/conditional UPDATE or Serializable isolation as alternatives, but specify exact conflict/retry behavior. Retry the entire DB transaction on SQLSTATE `40001` or `40P01`; never retry only the final UPDATE using stale computed values.
7. For future cross-strategy shared capital, introduce a portfolio/account identity independent of strategy and use one common lock/reservation row. A per-strategy lock cannot protect capital shared by multiple strategies.

Do not hold database locks while fetching market data, THORChain quotes, or waiting on external services. Risk and quote inputs should be prepared before the short accounting transaction, then revalidated for freshness/expiry at the transaction boundary.

## Required PostgreSQL test matrix

Use at least two independent PostgreSQL connections and deterministic barriers:
1. Two buys of 60 against cash 100, different assets/event keys: no more than one can commit; cash and journal reconcile.
2. Two sells of 0.75 against position 1: at most one succeeds; no negative/over-sold position.
3. Concurrent buys into the same existing asset: average cost and quantity equal serial execution.
4. Concurrent buys into a previously absent asset: no unhandled unique-position race; one deterministic idempotent outcome or serialized success.
5. Buy and sell of same asset concurrently: result matches one valid serial order and never violates cash/position constraints.
6. Same event key/same payload submitted concurrently: one ledger event and one accounting effect.
7. Same event key/different payload concurrently: one accepted payload; conflicting caller rejected.
8. Concurrent portfolio open for same strategy: exactly one opening deposit and portfolio.
9. Failure injected after cash/position mutation but before ledger flush: full transaction rollback.
10. Run read-only reconciliation after every race; status must be RECONCILED.

## Validation limits and decision

The source-level hazard is confirmed. The concrete outcomes above are concurrency scenarios to reproduce, not observed production incidents. The environment used for this audit has no local PostgreSQL server/client or Docker/Podman and cannot fetch packages/images due outbound DNS restrictions. No Railway or production database was used. No code, migration, configuration, wallet or live execution was changed.

**Decision:** do not enable concurrent paper fills for the same strategy or any shared-capital multi-strategy mode until a PostgreSQL concurrency suite proves the chosen lock/transaction protocol. Continue with single-writer paper testing only, with reconciliation as a detector, not as a substitute for prevention.
