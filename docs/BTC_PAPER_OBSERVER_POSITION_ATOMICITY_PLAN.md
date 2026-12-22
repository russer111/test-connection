# BTC Paper Observer — Position-Bearing Atomic Snapshot Plan

**Status:** implementation gap identified; design only.  
**Mode:** read-only evidence collection and paper accounting.  
**Authorization:** this plan does not start an observer, create a portfolio, enable a strategy, or authorize live execution.

## 1. Why this is the next core task

The BTC-denominated valuation collector and observer already exist. The observer can create and persist cash-only BTC observations, but deliberately blocks a valuation containing positions in `MarketStore.record_paper_btc_run_observation_atomic`.

That restriction is correct. The observer writer must not accept a caller-supplied position list, quorum summary, or valuation merely because its totals balance. The existing standalone `record_paper_portfolio_valuation_snapshot` path contains substantial transaction-boundary validation for BTC positions, approved quorum policy, canonical source pins, and raw market observations. However, that standalone transaction does not atomically append the corresponding BTC observer-cycle row. Calling it first and writing the observer row later would create a check/commit gap and could leave an orphan snapshot or inconsistent run history.

The next milestone is therefore a shared transaction-boundary validator and one atomic writer—not relaxing the current position-bearing block.

## 2. Required transaction invariants

A position-bearing BTC observer cycle may be committed only if all of the following are true inside the same database transaction that inserts the valuation snapshot and observer row:

1. **Run identity and ordering**
   - Lock the BTC run row; require the exact strategy identity and `RUNNING` status.
   - Enforce strictly increasing observation time.
   - Preserve exact-key replay semantics: same key, timestamp and payload returns the original verified result; changed content is rejected.

2. **Portfolio and ledger**
   - Lock the active BTC portfolio row before reading cash or positions.
   - Reconcile the complete append-only paper ledger in the same transaction/snapshot, not from an earlier preflight session.
   - Recompute cash, quantities and cost basis from persisted ledger events.
   - Require the submitted valuation's assets, quantities and cost basis to match the locked ledger exactly.
   - Serialize against concurrent fills so a fill cannot land between validation and snapshot insertion.

3. **Valuation arithmetic**
   - Recompute each position's market value and unrealized P&L using Decimal arithmetic and the documented accounting precision.
   - Recompute portfolio market value, unrealized P&L and equity from the individual positions and locked cash.
   - Reject duplicate/missing assets, non-finite values, non-positive quantities/prices, inconsistent counts and mismatched totals.

4. **Quorum and source provenance**
   - Verify the exact persisted, production-approved BTC quorum policy and its deployment binding.
   - Recompute the median and maximum deviation from the selected independent source prices; do not trust caller-supplied summary fields.
   - Require the selected evidence count and source IDs to satisfy the pinned policy.
   - Verify every canonical source-version pin against the canonical root registry inside the transaction.
   - Verify every referenced raw spot observation by event key, source/version, instrument, event time, price and payload digest inside the transaction.
   - Require the position's mark to equal the independently recomputed quorum median.
   - Preserve provider and upstream-root independence; multiple labels for one upstream do not count as independent sources.

5. **Atomic persistence**
   - Insert the immutable BTC valuation snapshot and its observer-cycle row in one transaction.
   - Bind both records to the same strategy, timestamp, snapshot key, valuation payload and canonical hashes.
   - Update run counters and last-observed marker in that same transaction.
   - Pin the exact quorum policy to the snapshot in the same transaction.
   - Any failure rolls back both records and all counter changes.

## 3. Refactoring approach

1. Extract the existing BTC position, quorum, source-pin and raw-observation validation from `record_paper_portfolio_valuation_snapshot` into a private storage-layer helper that accepts the active SQLAlchemy session and locked portfolio state.
2. Keep the helper side-effect free except for explicitly requested policy-pin creation; separate validation from insertion so the caller controls the transaction boundary.
3. Reuse that helper from the standalone snapshot writer without changing its externally visible contract.
4. Invoke the same helper from `record_paper_btc_run_observation_atomic` after locking the run and portfolio rows and reconciling the ledger in-session.
5. Remove the unconditional position-bearing rejection only after all checks are in the atomic writer. Do not remove the cash-only restrictions or bypass source/policy validation.
6. Keep replay verification read-only and verify both observation and linked snapshot before returning a replay result.

Do not duplicate the large validation block in two methods. A single shared implementation reduces the risk that the standalone snapshot path and observer path drift.

## 4. Required adversarial tests

- Valid position-bearing BTC snapshot commits both records atomically.
- Invalid quorum, insufficient independent sources, excessive deviation, stale/future evidence and mismatched median are rejected.
- Changed or missing source-version pin and changed canonical-root registry are rejected at the persistence boundary.
- Missing, altered, duplicated or cross-asset raw observations are rejected.
- Ledger event tampering, position quantity/cost-basis mismatch and reconciliation failure are rejected.
- A concurrent paper fill cannot slip between reconciliation and snapshot commit.
- Concurrent duplicate observer calls produce one immutable snapshot and one observation; the loser returns only an exact verified replay.
- A changed payload under an existing observation or snapshot key is rejected.
- Failure after snapshot construction but before observer-row insertion leaves neither record committed.
- SQLite uses an explicit write reservation; PostgreSQL uses row locks and transaction isolation with tests for both backends.
- Existing cash-only observer, standalone BTC valuation, USD valuation, ledger replay and migration tests remain unchanged and pass.

## 5. Acceptance and rollout gates

- Unit tests for the extracted validator and deterministic malformed-input cases.
- SQLite and PostgreSQL integration tests, including concurrency and rollback fault injection.
- Full repository CI and Ruff pass on the exact branch HEAD.
- Independent code review of transaction lock ordering and deadlock behavior.
- No production observer startup wiring, no new data-source quorum promotion, no Railway deployment and no paid service as part of this milestone.
- After merge is separately authorized, any observer activation still requires a separately approved demo configuration and explicit run identity. The system remains Paper Trading only.

## 6. Current verified boundary

- `record_paper_btc_observation` intentionally blocks position-bearing snapshots before calling the atomic writer.
- `record_paper_btc_run_observation_atomic` independently rejects any position-bearing snapshot as a second line of defense.
- `record_paper_portfolio_valuation_snapshot` already contains extensive BTC position/quorum/source-pin/raw-observation validation, but persists a standalone snapshot rather than the paired observer cycle.
- Therefore the correct next change is to extract and reuse the transaction-boundary validation inside the atomic observer writer. Do not weaken either guard until that work and its adversarial tests are complete.
