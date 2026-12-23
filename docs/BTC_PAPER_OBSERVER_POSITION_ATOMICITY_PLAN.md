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


## 7. Implementation review notes (23 Dec 2026)

A follow-up review of the current storage implementation confirms several details that the refactor must preserve:

- `record_paper_fill` serializes same-strategy fills by locking the `PaperPortfolio` row before it changes cash or positions. The observer transaction must acquire that same portfolio lock before reading ledger events or positions; a pre-transaction ledger reconciliation is not sufficient.
- The current observer path locks the `PaperTradingRun` row before the portfolio row. Preserve this order for observer cycles. The fill path locks the portfolio row but does not acquire the run row, so the intended observer order does not introduce a run/portfolio lock inversion with fills. Any additional lifecycle writer that locks both rows must be audited before implementation.
- The standalone BTC snapshot path verifies the approved policy in-session, verifies canonical source-version pins and raw spot observations in-session, then inserts the snapshot and pins the policy to that snapshot. On exact snapshot replay it verifies the existing policy pin. The shared validator must return the verified policy identity/reference so each writer can preserve these insert-versus-replay semantics without duplicating validation.
- The helper should not insert snapshots, observer rows, or policy pins itself. It should validate against the caller's already-open session and locked portfolio, returning a typed/structured validation result (including whether positions exist and the exact policy reference). The owning writer then performs its own atomic persistence and policy-pin operation in the same transaction.
- For a new position-bearing observer cycle, insert/flush the valuation snapshot, create the exact policy pin, and insert the linked observer row before commit. For an exact replay, verify the stored snapshot payload and its policy pin; never create a second pin or trust only the stored digest column.
- Lock order for the intended observer writer is: run row -> portfolio row -> ledger/position rows -> approved policy record -> canonical source pins and raw observations -> snapshot/policy pin/observer inserts. Confirm backend-specific behavior with PostgreSQL concurrency tests; SQLite continues to require the existing explicit write reservation/serialization strategy.

These notes refine the implementation contract; they do not authorize removal of the current position-bearing guard. The feature remains blocked until the shared validator, policy-pin semantics, lock-order review, and adversarial SQLite/PostgreSQL tests are implemented and pass.

## 8. Additional replay and ledger findings (23 Dec 2026)

A focused review of the complete writer tails and existing observer tests found three details that must be included in the shared-helper implementation and replay contract:

- The standalone BTC snapshot writer currently compares a replay's stored `payload_hash` with the newly computed hash and verifies the policy pin, but it does not fully revalidate the stored payload against that hash and the indexed snapshot columns before returning replay success. Harden this replay path: require the stored payload to be a dictionary, recompute its digest, compare the complete payload and immutable identity fields, and reconcile indexed accounting columns using the same precision/tolerance rules used by the history reader.
- The atomic observer replay verifies the stored observer payload and linked snapshot payload/hash, but its BTC position-bearing replay path must also verify the exact quorum-policy pin for the linked snapshot. A matching snapshot digest alone is not proof that the required policy pin exists or is valid.
- The standalone BTC snapshot writer currently matches submitted positions to persisted `PaperPosition` rows and portfolio cash, but this is not a substitute for replaying and reconciling the complete append-only `PaperLedgerEvent` history. The shared session-scoped validator used by both writers must reconcile the full ledger under the locked portfolio row and compare the resulting cash, quantities and cost basis with the persisted position rows and submitted valuation. It must not trust a potentially inconsistent position table as the ledger's source of truth.

Existing tests in `tests/test_paper_btc_observer.py` already cover cash-only rollback, duplicate-cycle replay, tampered observation/snapshot payloads, snapshot-key reuse, and in-transaction reconciliation. Extend this suite with position-bearing success and rejection cases, exact policy-pin replay verification, standalone snapshot replay tampering, full-ledger-versus-position-table mismatch, and injected failure after snapshot/policy-pin creation but before observer-row insertion. Mirror concurrency and atomic rollback coverage in `tests/test_postgres_btc_observer_concurrency.py` and the relevant PostgreSQL integration suite.

These findings are audit results only. No writer code changed in this review, and both position-bearing guards remain active.

## 9. Ledger reconciliation hardening — implementation in progress (23 Dec 2026)

The first code increment reuses the existing read-only `reconcile_paper_portfolio(..., session=session)` routine from both BTC snapshot writers:

- The standalone BTC valuation writer now rebuilds the complete append-only ledger in its own transaction before comparing cash and positions.
- The atomic BTC observer writer now performs the same in-session reconciliation while holding the portfolio lock, before its current cash-only opening-deposit checks.
- Both writers explicitly issue SQLite `BEGIN IMMEDIATE` before their first read. SQLite does not enforce `FOR UPDATE`; this write reservation is needed to serialize snapshot validation against concurrent fills. PostgreSQL continues to use the portfolio row lock.
- Added SQLite regression tests that tamper with the opening ledger payload and require both writers to reject the snapshot without persisting an observer row or valuation snapshot.

Code commits: `343499294a8498f500d954c5511190e6505f5a8b`, `5c0c75ecb42545b2ca4376af64ee0b99e174c799`, `a531b6e22b7c8e102ee9336b33ebf3981d17853c`, `b8aa4a7f1b9f655d7d616d03295089d36ffd6e87`, `b10c6712c094eb8d0e795b537461a20f1f5fd00f`.

This increment does **not** implement the shared BTC quorum/source-provenance validator, does not harden snapshot/policy-pin replay, and does not enable position-bearing observer snapshots. Both position-bearing guards remain active. CI run `51193158032` is running on exact code SHA `b10c6712c094eb8d0e795b537461a20f1f5fd00f`; acceptance remains pending until it completes successfully and the broader validator/replay/concurrency work is finished.


## 10. Current implementation and verification status — 23 Dec 2026

**This section supersedes earlier status statements in Sections 1, 6, 7, 8 and 9 that described the position-bearing guards as still active or the shared validator as not yet integrated.** Those sections retain the historical design and audit trail; they are not the current implementation status.

The shared session-scoped validator is now used by the high-level BTC observer collection path and the atomic storage writer. The high-level observer accepts optional canonical root registry and canonical registry store dependencies and passes them to the valuation collector. The previous high-level rejection of position-bearing valuations has been removed. The atomic writer validates the journaled position valuation in the same transaction, inserts and flushes the valuation snapshot, pins the exact approved quorum policy, and inserts the linked observer-cycle row before commit. Exact replay verifies the stored snapshot and its policy pin.

A new integration test, `test_btc_observer_atomically_persists_journaled_positions_and_policy_pin`, covers:
- A BTC portfolio with a journaled ETH/BTC position and independent canonical source evidence.
- Failure injected after snapshot and policy-pin insertion but before observer-row insertion; the transaction rolls back all three records.
- Successful retry, complete observer result, expected BTC equity, and exact replay without duplicate snapshot, pin or observer row.

**CI evidence:** GitHub Actions run #2353, run ID `51332784883`, tested exact branch HEAD `b33dbd8f8ec4c041ec8a1d5771ce8230f2eae041` and completed with SUCCESS. The run passed SQLite and PostgreSQL test suites, lint, operational shell syntax, portal JavaScript syntax, encrypted backup/isolated restore, Docker Compose validation, isolated DEMO Compose validation and DEMO/main stack build plus smoke tests.

**Remaining gates:** this successful run establishes the current test-suite result, including backend test execution, but does not by itself prove every possible PostgreSQL concurrency interleaving or replace an independent lock-order/deadlock review. Continue targeted adversarial coverage where gaps remain, especially position-bearing PostgreSQL concurrency and simultaneous fill/observer behavior. Keep the observer paper-only and do not activate production scheduling or live execution.

PR #34 remains Draft, open and unmerged. No deployment, live order placement, signing or transaction submission was performed. Historical statements in this document that the guards remain active are superseded by this section.


## 11. PostgreSQL position-bearing observer/fill race — CI verified (23 Dec 2026)

Added a PostgreSQL integration test in `tests/test_postgres_btc_observer_concurrency.py` that races a position-bearing BTC Observer cycle against a second Paper BUY fill using two independent `MarketStore` instances connected to the same test database. The test verifies the permitted serialized outcomes: either a complete internally consistent observer snapshot with its exact policy pin and observer row, or a rejected observer write with no orphaned snapshot/pin/observer row. It then verifies the final ledger position quantity.

The test uses isolated, unique risk-event keys and an explicit test deployment-policy environment. Its persisted-position assertion reads the canonical `valuation.valued_positions` payload rather than assuming a non-existent snapshot model field.

**CI evidence:** GitHub Actions run #2359, run ID `51341427413`, tested commit `ba3170ae2e567229f9b5c2df68e2212610f3e60e` and completed SUCCESS. All 14 workflow steps passed, including SQLite/PostgreSQL test suites, lint, shell and portal JavaScript syntax, encrypted backup/isolated restore, Compose validation, isolated DEMO validation, and DEMO/main stack build and smoke tests.

This adds targeted evidence for the tested PostgreSQL fill-versus-position-bearing-observer interleaving; it is not an exhaustive proof of all possible schedules or a substitute for independent lock-order/deadlock review. Continue to keep this path Paper Trading only. PR #34 remains Draft/open/unmerged; no deployment or live execution was performed.
