# Trusted BTC Policy Approval Storage Design

Status: design specification with additive database schema committed in migration `0039_trusted_btc_approval_registry`; ORM models, transactional storage enforcement, and API integration are not yet implemented. This is not an active approval workflow.

## Security boundary

The existing Ed25519 verifier in `src/bot/btc_policy_approval.py` verifies a signed approval against a supplied immutable policy and reviewer-key record. It does not establish that the key is currently registered, active, unrevoked, or that the decision nonce has never been consumed.

The current policy store verifies the policy payload digest and its declarative `approval_status` metadata. It does not invoke the Ed25519 verifier. Therefore, a policy with populated approval metadata is not yet a cryptographically authenticated production approval. This design must be implemented before production policy approval is trusted.

## Required invariants

1. Production policy persistence and valuation pinning fail closed unless a signed approval decision is verified against a persisted reviewer key.
2. Reviewer identity and roles come only from the persisted key registry, never from request-supplied identity or role claims.
3. A key is usable only when its latest append-only lifecycle event says `activated`, its activation time has passed, and no later `suspended` or `revoked` event exists.
4. Revocation and approval consumption serialize in the same database transaction. A key revoked before the approval transaction's effective serialization point cannot authorize a new decision.
5. `decision_id` and `nonce` are globally unique and single-use. A consumed or expired decision cannot be replayed.
6. The immutable policy candidate, signed decision, verified decision record, and nonce consumption are committed atomically. No policy mutation is allowed after signing.
7. Rejection decisions are auditable but never authorize a policy snapshot or valuation pin.
8. Audit records are append-only at the application layer. No update/delete methods are exposed for key lifecycle events or approval decisions.
9. Database constraints provide uniqueness and referential integrity; they do not by themselves protect against a privileged database administrator rewriting the database. Backups and independent audit export remain necessary.
10. No live trading execution, transaction signing, or transaction submission is introduced.

## Additive persistence model\n\nMigration `0039_trusted_btc_approval_registry` creates the reviewer-key, key-lifecycle-event, and approval-decision tables with composite foreign keys, uniqueness constraints for decision IDs/nonces, and supporting indexes. The migration alone does not enforce append-only behavior or make the approval flow operational; those guarantees require the application-layer transaction protocol below.

### Reviewer key versions

A reviewer key row is identified by `(principal_id, key_version)` and stores:
- canonical 32-byte Ed25519 public key (base64);
- SHA-256 public-key fingerprint;
- immutable role tuple;
- `valid_from` and optional `valid_until`;
- creation metadata.

The public key and role assignment are immutable for a key version. Rotation creates a new key version; it never overwrites an existing row.

### Key lifecycle events

Append-only events reference a reviewer key version and record:
- `event_id`, event type (`registered`, `activated`, `suspended`, `revoked`);
- event timestamp and authenticated actor;
- bounded evidence reference and canonical event payload digest.

The effective state is derived from the ordered event history. Only a valid transition is accepted. Revocation is terminal for that key version; reinstatement requires a new key version. Event insertion and authorization checks lock the same key row to serialize races.

### Approval decision records

An append-only decision row stores:
- globally unique `decision_id` and `nonce`;
- policy identity, version, digest and scope;
- reviewer principal, key version and fingerprint;
- exact canonical signed payload and signature;
- decision, deployment environment, issue/expiry timestamps;
- evidence manifest digest;
- verification timestamp and immutable verifier result.

Unique constraints on both `decision_id` and `nonce` prevent replay. A foreign key binds the decision to the exact persisted policy candidate and reviewer key version. The signature is verified again at the storage boundary; a stored `verified=true` flag is never accepted as proof by itself.

## Transaction protocol

1. Begin a database transaction.
2. Load and lock the exact policy candidate and reviewer key version.
3. Derive the latest lifecycle state from its append-only events under the same lock; require active state and a valid time interval.
4. Reconstruct the reviewer key record from persisted fields; do not accept caller-supplied roles or status.
5. Re-run canonical payload validation and Ed25519 signature verification against the immutable policy candidate and configured deployment environment.
6. Insert the decision record. Unique-key violations for either decision ID or nonce are replay rejection, not success.
7. Persist the final immutable policy snapshot and verified decision reference in the same transaction. If any step fails, roll back all writes.
8. Valuation pinning re-verifies the decision record, signature, policy digest, key lifecycle state and expiry inside its transaction. A historical pin may retain the historical decision evidence, but a newly created pin must not rely on a currently revoked key.

The exact policy digest and approval metadata must be finalized before signing. The reviewer signs that final immutable candidate; there is no post-signature mutation to fill `approved_by`, `approved_at`, or evidence references.

## API boundary

No approval API route is part of this phase. When routes are introduced, authentication must resolve a principal from a reviewer credential or another independently authenticated identity mechanism. Request fields such as `reviewer_principal_id`, `roles`, `approved_by`, and `persisted_by` are not authentication.

The existing shared admin bearer token is not a substitute for an individual reviewer identity and must not be used to manufacture a reviewer principal.

## Required tests before integration is considered complete

- unknown reviewer key, wrong role, malformed key and signature;
- inactive, suspended, revoked, not-yet-valid and expired key;
- duplicate decision ID and duplicate nonce;
- concurrent attempts to consume the same nonce;
- concurrent approval and key revocation, with deterministic serialized outcome;
- altered policy digest, altered evidence manifest, wrong environment and self-approval;
- rejected decision cannot persist or pin a production policy;
- transaction rollback leaves no partial decision, policy, or nonce consumption;
- direct calls to policy storage cannot bypass signed verification;
- policy snapshot and decision are atomic;
- SQLite and PostgreSQL migration, constraints and transaction tests;
- backup/restore preserves append-only history and replay protection.

## Scope boundary

This document is a design specification only. It does not create reviewer keys, approve any policy, add an API, activate production thresholds, or authorize real-money trading. The existing `0037_btc_quorum_risk_policy` snapshots and current tests must be treated as development fixtures until the storage integration is complete and independently reviewed.
