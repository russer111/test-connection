# Concurrent idempotency replay — check-then-insert race

**Status:** SOURCE-VERIFIED; concurrent duplicate-request behavior inferred from transaction and unique-constraint semantics; PostgreSQL reproduction pending.  
**Severity:** P2 reliability/availability. The unique constraints and transaction rollback are protective; this is not evidence of duplicate accounting.  
**Scope:** risk audit append, paper fill append, and portfolio initialization.

## Finding

The project implements sequential idempotency by querying for an existing key and then inserting if absent. Database uniqueness constraints protect the final record, but the code does not catch a concurrent unique-key conflict, re-read the winning record, and compare its canonical payload.

### Risk audit event

`MarketStore.record_risk_event`:
1. Opens a transaction.
2. SELECTs `RiskAuditEvent` by `event_key`.
3. If found, compares payload hash/state and returns existing ID.
4. If absent, inserts and flushes a new row.

`RiskAuditEvent.event_key` is unique. Two concurrent calls with the same key can both observe no row; one insert wins and the other can receive an integrity/unique-constraint exception. `evaluate_and_record_risk_decision` catches persistence exceptions and downgrades the decision to BLOCKED, so the losing concurrent duplicate request can be rejected even when it carries the exact same intent and payload.

### Paper fill event

`MarketStore.record_paper_fill` uses the same SELECT-then-insert pattern for `PaperLedgerEvent.event_key`. It performs portfolio/position mutations inside the same transaction, then adds the ledger event and flushes. If a concurrent request with the same event key wins the unique constraint first, the losing transaction should roll back its own cash/position changes together with its failed ledger insert. The caller catches the exception and returns `paper_ledger_write_failed:<type>`, rather than re-reading and returning the already-committed event ID.

This distinction matters:
- **Safety:** the unique key plus atomic transaction should prevent two committed ledger rows for the same key and roll back the losing transaction's accounting mutation.
- **Reliability:** the losing identical request can still surface as a rejection/transient failure. A later sequential retry should succeed by finding the already committed event.
- **No evidence of duplicate final accounting effect** was found from this specific same-key race. Distinct event keys racing on shared cash/position remain the separate GAP-001 issue.

### Portfolio initialization

`open_paper_portfolio` similarly checks for an existing event and portfolio before inserting. The portfolio strategy ID primary key and ledger event key unique constraint prevent duplicate committed rows, but a simultaneous identical open can surface as a database integrity error rather than an idempotent return.

## Existing positive controls and test coverage

- `tests/test_paper_controller.py` verifies sequential replay of the same intent/fill keys returns the same ledger event ID and leaves one fill event.
- The same test module verifies replay after closing and reopening the SQLite database, including rejection of changed market evidence under the same intent identity.
- `tests/test_paper_ledger.py` verifies sequential same-key/same-payload behavior and rejects same-key/different-fill payload.
- `record_paper_fill` updates cash, positions and inserts the ledger event inside one `session.begin()` transaction. A failure before commit rolls back the transaction's database writes.
- These tests use SQLite (including in-memory databases); none is a deterministic two-connection PostgreSQL unique-key race test.

## Recommended repair — proposal only

For both risk events and paper ledger events:
1. Keep the unique constraint as the final correctness barrier.
2. Catch only the expected unique-constraint conflict for the named idempotency key (do not swallow arbitrary integrity failures).
3. Roll back the failed transaction/session completely.
4. In a fresh transaction, re-read the row by the same key.
5. Compare the canonical payload hash and, for risk events, state/profile identity. Return the existing ID only for an exact match; otherwise reject key reuse with changed content.
6. If no row is visible after the conflict (e.g. transient/ambiguous DB state), return a retryable persistence error and do not assume success.
7. Make retry behavior bounded and observable; do not loop indefinitely.
8. Apply equivalent handling to concurrent portfolio initialization if that API is expected to be safely retried.

Do not remove the unique constraints or rely on an application-level pre-check for correctness. Do not retry the whole paper fill without first re-reading the idempotency key and verifying exact payload equality.

## Required tests

Use two independent PostgreSQL connections and barriers:
1. Same risk event key + identical payload submitted concurrently: one row, both callers return the same ID (after conflict recovery).
2. Same risk event key + changed payload: one row, the conflicting caller is rejected.
3. Same paper fill event key + identical payload concurrently: one ledger row, exactly one accounting effect, both callers return the same ID.
4. Same paper fill event key + changed payload concurrently: one row/accounting effect; other caller rejects key reuse.
5. Concurrent identical portfolio-open request: one portfolio and one deposit event; both callers return stable result or one explicit documented conflict.
6. Inject a failure before ledger flush and verify cash, position and journal all roll back.
7. Inject a connection loss around commit; retry with same key and verify the outcome by reading the committed event, never by assuming whether commit happened.
8. Run read-only reconciliation after every test and require `RECONCILED`.

## Validation limits and decision

Source behavior is verified; concurrent race outcomes have not been reproduced against PostgreSQL. No live database, Railway, production account, code, migration or configuration was used or changed.

**Decision:** sequential idempotency and restart recovery are covered by existing tests, but concurrent identical retries are not yet robustly handled. Keep the unique constraints and transaction boundaries. Before relying on concurrent request delivery, add conflict recovery plus the PostgreSQL tests above. This is a reliability gap, not evidence that the current sequential replay path duplicates fills.
