# Trusted BTC Policy Approval Storage Design

Status: partial storage implementation on `feature/btc-paper-valuation-history`. Migration `0039_btc_approval_registry`, ORM registry models, transactional signed-decision persistence, reviewer-key lifecycle checks, and policy-store enforcement are implemented. The approval workflow is not operational for users: authenticated reviewer identity, API enrollment/management routes, database-enforced append-only controls, and production key operations are not implemented. This is not a production approval or release authorization.

## Security boundary

The Ed25519 verifier in `src/bot/btc_policy_approval.py` validates a signed statement against an immutable policy and reviewer-key record. The storage registry in `src/bot/btc_policy_approval_storage.py` now loads the reviewer key from persistence, derives its current lifecycle state from the event history, re-verifies the signature, and persists the decision in the same transaction as the policy snapshot through `BtcQuorumRiskPolicyStore`.

Production policy persistence and valuation pin verification now fail closed when the signed approval, persisted reviewer key, active lifecycle state, or configured deployment environment does not match. This does not establish a real-world reviewer identity: callers of the registry methods must still authenticate and authorize the actor before supplying actor identifiers. No approval API routes currently provide that identity boundary.

The persisted decision's signature and original submission validity window are checked against its stored verification time during later verification. Current reviewer-key lifecycle is checked again, so later suspension or revocation blocks new use. The original short submission expiry is not treated as a recurring timer that automatically invalidates an already persisted policy approval.

## Implemented storage components

- Migration revision `0039_btc_approval_registry` creates:
  - `btc_policy_reviewer_keys`;
  - `btc_policy_reviewer_key_events`;
  - `btc_policy_approval_decisions`.
- ORM models mirror the migration's columns, composite foreign keys, unique constraints, check constraints, and indexes.
- Reviewer registration stores public key material and binds the immutable key record (including roles and validity interval) to the registration event digest.
- Key lifecycle events are appended through the registry; current state is derived from the ordered, hash-linked event history. The key row is locked during lifecycle changes and approval verification.
- Signed approval persistence re-loads the exact policy snapshot and reviewer key, checks active status and role through the verifier, confirms the latest activation predates the signed issue time, validates the environment, and inserts a unique decision ID/nonce record.
- Policy persistence and signed decision insertion share one transaction. Duplicate decision IDs/nonces fail through database uniqueness constraints; they are not treated as successful replays. A further unique constraint permits only one approval decision for each immutable `(policy_id, policy_version)` snapshot, preventing ambiguous lookup if a caller attempts a second signature with a fresh nonce.
- Production policy verification and valuation pin paths re-check the stored decision, signature, policy digest, environment, and current reviewer-key lifecycle.
- `BTC_POLICY_DEPLOYMENT_ENV` is required by production policy verification paths. It must be explicitly configured per deployment; no production value is selected by this design.
- The storage registry has no update/delete methods for lifecycle events or approval decisions. The append-only property is application-layer only.

## Required invariants

1. Production policy persistence and valuation pinning fail closed unless a signed approval decision is verified against a persisted reviewer key.
2. Reviewer identity and roles used for signature verification come from the persisted key registry, not from caller-supplied role claims.
3. A key is usable only when its latest lifecycle event derives to `active`, its validity interval permits use, and no later `suspended` or `revoked` event exists. The latest activation timestamp must also be at or before the signed decision's `issued_at`; signatures made before activation or before a later reactivation are rejected.
4. Lifecycle changes and approval verification lock the same reviewer-key row so PostgreSQL transactions have a defined serialization point. Concurrent PostgreSQL tests now cover duplicate nonce consumption and approval verification racing with key revocation.
5. `decision_id` and `nonce` are globally unique and single-use at the database layer; each immutable policy version has at most one decision row.
6. The immutable policy snapshot and verified signed decision are committed atomically. No policy mutation is allowed after signing.
7. Only an `approve` decision can authorize a production policy snapshot or valuation pin.
8. Audit records are append-only at the application layer. No database trigger or database permission currently prevents a privileged writer from updating/deleting them.
9. Database constraints provide uniqueness and referential integrity; they do not protect against a privileged database administrator rewriting the database and local audit history. Independent audit export remains future work.
10. No live trading execution, transaction signing, or transaction submission is introduced.

## Schema and ORM review

The current migration and ORM definitions were compared for the three registry tables. Their columns, composite foreign keys, uniqueness/check constraints, and supporting indexes are aligned in the reviewed branch version. This is a source review, not a substitute for the CI migration checks or a production database migration rehearsal.

## Key lifecycle

A reviewer key row is identified by `(principal_id, key_version)` and stores the Ed25519 public key, SHA-256 fingerprint, roles, validity interval, and registration metadata. A key version is not overwritten; rotation requires a new version.

Lifecycle events are `registered`, `activated`, `suspended`, and `revoked`. Valid transitions are enforced by the registry. A suspended key may be reactivated through an explicit event; a revoked key version is terminal and cannot be reactivated. The event chain detects alteration of individual stored events and key registration metadata, but it cannot prevent a privileged writer from rewriting the entire database and recomputing the chain.

## Transaction protocol implemented

1. Begin a database transaction.
2. Load and lock the exact policy snapshot and reviewer key row.
3. Derive lifecycle state from the event history and require an active, currently valid reviewer key.
4. Reconstruct reviewer metadata from persisted fields; do not accept caller-supplied roles or status.
5. Re-run canonical payload validation and Ed25519 signature verification against the immutable policy candidate and configured deployment environment.
6. Insert the decision record. Unique-key violations for either decision ID or nonce reject duplicate consumption.
7. Persist the final immutable policy snapshot and verified decision in the same transaction; failures roll back the transaction.
8. Valuation pin verification re-checks the decision, signature, policy digest, environment, and current reviewer-key lifecycle.

The exact policy digest and approval metadata must be finalized before signing. The reviewer signs that final immutable candidate; there is no post-signature mutation to fill `approved_by`, `approved_at`, or evidence references.

## API and identity boundary — not implemented

No approval API route is part of the current implementation. Registry methods accept actor identifiers as arguments; those identifiers are not proof of authentication. Before routes are introduced, authentication must resolve a principal from a reviewer credential or another independently authenticated identity mechanism, and authorization must be checked before invoking registry lifecycle methods.

Request fields such as `reviewer_principal_id`, `roles`, `approved_by`, `actor_principal_id`, and `persisted_by` must never be treated as authentication. The shared `ADMIN_API_TOKEN` is not a substitute for individual reviewer identity and must not manufacture a reviewer principal.

Not yet implemented:
- authenticated reviewer enrollment, activation, suspension, and revocation routes;
- authenticated policy approval submission and audit-read routes;
- independent identity-provider or reviewer-client integration;
- database triggers/permissions enforcing append-only behavior against privileged application credentials;
- independently controlled external audit export;
- production reviewer keys, key custody/rotation procedures, and approved production risk thresholds.

## Current test coverage and remaining race gates

Existing storage tests cover:
- explicit key activation, invalid lifecycle transitions, and rejection of signatures issued before activation or before a later reactivation;
- signature persistence and re-verification against the active key;
- duplicate decision/nonce rejection and rejection of a second distinct signed decision for the same immutable policy version;
- revoked reviewer rejection;
- event hash-chain tampering;
- reviewer-role/key-record tampering;
- deployment-environment mismatch;
- signed-policy persistence and valuation-policy integration through SQLite and PostgreSQL CI paths.

Still required before the storage protocol is considered fully validated:
- broader transaction rollback assertions for all partially written approval/policy state;
- explicit rejected-decision non-persistence/non-pinning coverage;
- backup/restore assertions for reviewer keys, lifecycle events, decisions, and replay protection;
- a deployment migration rehearsal and an independent security review.

SQLite tests do not establish PostgreSQL row-lock serialization. The two PostgreSQL concurrency tests passed in CI run `#1987` on exact HEAD `013f530a01422e57e923deac5972b96aebd2cfe7`; this is evidence for the tested nonce and revocation races, not a proof against every possible database race.

## CI evidence

GitHub Actions run `#1987` (`51034569434`) on exact commit `013f530a01422e57e923deac5972b96aebd2cfe7` completed successfully: 1,171 tests passed with 1 warning; Ruff passed; all 18 workflow steps passed, including SQLite/PostgreSQL tests, encrypted backup/restore, Docker Compose validation, and DEMO/full-stack smoke tests. Run `#1988` (`51035178613`) on exact commit `fe071ce851a239548682e24733364fc3d3f7f2a5` also completed successfully with the same 1,171 passing tests and 1 warning; Ruff and all 18 workflow steps passed. The warning summary includes pytest-asyncio's unset `asyncio_default_fixture_loop_scope` configuration and a Starlette/httpx TestClient deprecation. These are non-failing warnings to clean up separately. Runs: https://github.com/russer111/test-connection/actions/runs/51034569434 and https://github.com/russer111/test-connection/actions/runs/51035178613.

Run `#1994` (`51039037655`) on exact commit `9632081651af71fe5fab10fe0138262ee18a20af` completed successfully: 1,172 tests passed with 1 warning; Ruff passed; all 18 workflow steps passed, including SQLite/PostgreSQL tests, encrypted backup/restore, Docker Compose validation, and DEMO/full-stack smoke tests. This run validates the PostgreSQL duplicate-nonce race using two distinct immutable policy snapshots, so the policy-version uniqueness constraint does not mask the nonce uniqueness race. The remaining warning is the Starlette/httpx TestClient deprecation. Run: https://github.com/russer111/test-connection/actions/runs/51039037655.

## Scope and release gate

This partial implementation does not create reviewer identities, enroll production keys, approve any production policy, select production risk thresholds, or authorize real-money trading. Existing development/test fixtures remain non-production. The release gate stays closed until API identity controls, race tests, database/audit hardening, operational key procedures, independent security review, complete CI evidence, and explicit project-owner approval are present. Live trading and transaction execution remain disabled.
