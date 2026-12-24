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


## Follow-up verification — current storage implementation (2026-12-25)

The exact current research-branch source was re-fetched:

- `src/bot/storage.py`, blob `4041df2d5db7f4ea1afd2e987ab64d9941886c3b`
- `src/bot/paper.py`, blob `67c6fb894dd3f8c893135e33aba05f8405df4a24`
- `src/bot/paper_controller.py`, blob `30296f0fc84523a387e5c9ed79cd1627ecd71b9d`
- `src/bot/paper_ledger.py`, blob `3b3c6de77197afcefbdcb89f209d51cc66a969fb`

### Clarification of the actual concurrency boundary

The current schema is explicitly **strategy-isolated**, not a shared multi-strategy portfolio:

- `PaperPortfolio.strategy_id` is the primary key and each row stores one cash balance and one base currency.
- `PaperPosition` has unique `(strategy_id, asset)`.
- `PaperLedgerEvent.event_key` is globally unique; it prevents exact event-key reuse, not concurrent different-key fills.
- `record_paper_fill` opens a transaction, checks for an existing event, validates the risk event, then uses `session.get(PaperPortfolio, strategy)` and an ordinary `SELECT PaperPosition`. It performs Python-side cash/position checks and changes ORM values; there is no `with_for_update()`, conditional balance update or explicit Serializable transaction.
- Both BUY and SELL write paths, and even the absent-position BUY insert, are therefore inside the same unsynchronized read/modify/write region. A per-strategy parent-row lock acquired before the position read would serialize all those operations for the existing strategy account and prevent the absent-position insert race between compliant writers.
- `open_paper_portfolio` also does an existence check then inserts portfolio + initial deposit. Concurrent opens for the same strategy are protected by the primary key only; one caller may receive an integrity failure. This is a separate create/idempotency behavior, not an opening-deposit double-credit that has been reproduced.

### What the current call path does and does not guarantee

`PaperExecutionController` first calls `reconcile_paper_portfolio`, then later calls `simulate_and_record_paper_fill`; that preflight reconciliation is outside the ledger transaction and cannot serialize competing fills. `paper_ledger.py` obtains the portfolio for status/currency checks before calling `record_paper_fill`; that read is also not a lock. The authoritative mutation boundary is still `record_paper_fill`.

The database transaction makes one fill's portfolio/position/event changes atomic. It does **not** make two different event keys serial with each other. A concurrent unique-key collision can also occur on `PaperPosition(strategy_id, asset)` when two buys create the same previously absent position, unless all writers serialize on the portfolio row or handle that constraint conflict deliberately.

### Refined immediate repair candidate

For the existing schema, use the existing `PaperPortfolio` row as the serialization point:

1. Inside `record_paper_fill`'s transaction, select the portfolio row with `SELECT ... FOR UPDATE` by `strategy_id` before reading its cash balance or any position. Verify it is ACTIVE and quote currency matches after acquiring the lock.
2. After lock acquisition, re-read the position and perform all availability, average-cost, cash-delta and event-payload calculations from the now-current rows.
3. All operations that mutate this account must follow the same lock order: portfolio first, then positions ordered by asset. This includes future deposits/withdrawals, reservations, administrative status changes and corrections. A writer bypassing the protocol invalidates the guarantee.
4. Insert/update/delete the position, update cash, and append the immutable event before the same transaction commits. Keep Decimal/Numeric values and unique event keys.
5. For a duplicate event key: roll back the failed transaction, open a fresh transaction, fetch the existing event, compare its canonical payload hash and return its ID only for an exact match; otherwise reject. Do not continue in an aborted transaction.
6. Treat SQLSTATE `40001` and `40P01` as bounded whole-transaction retries only when the operation is idempotent and contains no external side effect. A unique violation `23505` is not blindly retried: distinguish expected event/position races from a persistent conflicting payload.
7. For future multi-strategy capital, do not reuse strategy_id as the lock identity. Add a portfolio/account row independent of strategy, and serialize all strategy reservations against that same account row. The current schema has no such shared-account primitive.

### PostgreSQL-only concurrency acceptance criteria

Run against disposable PostgreSQL with at least two independent sessions and deterministic barriers. The test should assert both final stored rows and journal-rebuilt state, not just return codes:

- Concurrent BUYs of 60 and 60 against cash 100, different assets and event keys: only one may commit; final cash and event journal reconcile.
- Concurrent SELLs of 0.75 and 0.75 against position 1: only one may commit; no oversell or negative rebuilt quantity.
- Concurrent BUYs into the same existing asset: quantity and average cost equal a valid serial execution.
- Concurrent BUYs into the same absent asset: no unhandled duplicate-position race; both may succeed only if serial capacity permits and resulting average cost is correct.
- BUY and SELL of the same asset concurrently: final state equals one serial order and passes reconciliation.
- Same event key/same payload: one event and one accounting effect; both callers resolve to the same event ID after recovery.
- Same event key/different payload: one payload wins; the other is rejected without any accounting effect.
- Injected failure after cash/position mutation but before event flush: transaction rolls back every mutation.
- Concurrent open of the same strategy portfolio: one portfolio and one initial-deposit event; loser resolves deterministically or returns a documented conflict without a second deposit.
- Reconciliation after every scenario returns `RECONCILED`.

**Evidence boundary:** this follow-up is source-level analysis only. It does not prove that the interleavings have occurred. SQLite tests do not establish PostgreSQL row-lock behavior. No PostgreSQL server/client or container runtime was available in the prior environment; no database was provisioned for this update.
