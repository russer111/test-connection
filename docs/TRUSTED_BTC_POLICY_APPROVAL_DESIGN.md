# Trusted BTC quorum policy approval — design contract

Status: proposed security design. This document does not implement approval, approve any policy, or enable production valuation. No numeric risk threshold is approved by this document.

## 1. Scope and safety boundary

This design adds an authenticated, independently reviewable approval step to the immutable BTC quorum risk-policy registry.

It applies only to read-only BTC paper valuation. It does not authorize strategy activation, order placement, exchange API access, wallet access, signing, withdrawals, transaction broadcast, or live execution.

Until the complete workflow is implemented, tested, and explicitly operated with registered reviewer credentials, no production-scoped policy is considered trusted. Existing `approved_by`, `approved_at`, and `approval_evidence_refs` fields remain audit declarations only; they are not proof of reviewer identity or consent.

## 2. Security objectives

The implementation MUST establish all of the following:

1. A policy creator cannot approve their own policy (four-eyes separation).
2. An approval is cryptographically bound to one exact immutable policy ID, version, digest, scope, and environment.
3. The reviewer is authenticated as a registered, active principal with an explicit reviewer role.
4. Approval is time-bounded, non-replayable, auditable, and independently verifiable at the point of use.
5. Any policy change, including thresholds, scope, creator, or evidence references, requires a new version and a new approval.
6. Revoked or rotated credentials cannot authorize new valuations.
7. No API caller, environment variable, fixture, database row, or generic administrator token can bypass verification.
8. Failure, ambiguity, unavailable identity services, or incomplete audit state fails closed.

## 3. Threat model and trust boundaries

Protect against:
- a normal authenticated user attempting self-approval;
- a caller changing a threshold after review;
- a forged or replayed approval request;
- an approval signed by an unregistered, inactive, revoked, or wrong-role reviewer;
- a stale approval for another policy version, scope, or environment;
- direct API/storage calls that skip the intended portal workflow;
- concurrent approval/revocation or policy-write races;
- accidental reliance on test fixtures or development defaults.

This workflow does not by itself protect against compromise of the application host while a trusted signing key is actively used, compromise of the reviewer's endpoint, or a privileged database administrator rewriting the entire database and all local audit records. Production deployment should export signed audit events to an independently controlled append-only destination.

## 4. Reviewer identity and signing model

### 4.1 Required model

Use a per-reviewer asymmetric signing key. The initial implementation should use Ed25519 through a maintained cryptographic library already approved by the project dependency policy. If the required library is not already present, evaluate its provenance, maintenance, licensing, transitive dependencies, and deployment support before adding it. Do not implement cryptographic primitives manually.

Each reviewer registry entry must contain:
- immutable reviewer principal ID;
- human-readable display label (not used as the security identity);
- public key and key fingerprint;
- allowed role(s), including the explicit `btc_policy_reviewer` role;
- status (`active`, `suspended`, or `revoked`);
- validity start/end timestamps;
- key version and registration/revocation event references.

Private keys MUST remain outside the application repository, database, container image, and application environment. The application stores public keys only. A reviewer signs the approval payload using a separately controlled client or hardware-backed key where practical.

### 4.2 Alternative identity provider

An organizational OIDC/SSO integration may authenticate the reviewer principal, but an ordinary bearer token alone is not sufficient evidence of approval. If OIDC is selected instead of reviewer-held signatures, the design must specify issuer, audience, subject mapping, MFA/assurance requirements, token lifetime, nonce/state validation, role source, and immutable capture of the exact authenticated principal. The selected model must not silently mix identity from one provider with approval authorization from another.

### 4.3 No generic-token substitution

The existing `ADMIN_API_TOKEN` is a shared administrative gate and does not provide an individual reviewer identity. It MUST NOT be accepted as a reviewer signature, reviewer credential, or approval proof. Creation, review, revocation, and read-only audit permissions must be separate capabilities.

## 5. Canonical approval statement

The signer must sign a deterministic canonical payload with a versioned schema. At minimum it binds:

- `approval_schema_version`;
- `decision_id` (unique unpredictable identifier);
- `policy_id`;
- `policy_version`;
- `policy_sha256` (digest of the complete canonical policy);
- `policy_scope`;
- `deployment_environment`;
- `decision` (approve or reject);
- `reviewer_principal_id`;
- `reviewer_key_fingerprint` and key version;
- `created_by` (policy creator principal);
- `issued_at` and `expires_at` in canonical UTC form;
- one-time `nonce`;
- canonical review-evidence references or evidence-manifest digest.

Canonicalization must be deterministic and documented: UTF-8, fixed schema, sorted object keys, fixed separators, canonical UTC timestamps, canonical decimal strings, no floats, and rejection of unknown fields. The signature is calculated over the exact canonical byte sequence, not a reconstructed subset.

The evidence-manifest digest is SHA-256 over the UTF-8 bytes of the exact ordered policy evidence-reference list serialized as a compact JSON array (ASCII escaping enabled, no insignificant whitespace). The verifier must recompute this digest from the immutable policy snapshot and compare it with the signed payload; a caller-supplied digest alone is not evidence.

A signature proves possession/use of the registered private key for the bound statement; it does not prove that the reviewer made a wise financial decision. Review evidence and human process remain necessary.

### 5.1 Immutable candidate policy and signed decision binding

The policy digest includes approval metadata. Therefore the reviewer must sign the digest of the complete finalized candidate policy (including the intended reviewer principal, approval timestamp, and evidence references) before that candidate is persisted as an approved policy snapshot. The application may construct this candidate in memory, but it MUST NOT persist or activate it as approved until the signature has been verified.

Persist the finalized immutable policy snapshot and its verified signed approval event atomically. Do not first persist a pending policy and later mutate its approval fields under the same version; do not rewrite the policy digest after signing. The signed event remains the cryptographic proof, while the policy's approval fields are matching audit metadata.

## 6. Approval state machine

Allowed transitions:

- `draft -> pending`: creator submits a fully validated immutable policy version for review.
- `pending -> approved`: an eligible independent reviewer signs the exact approval statement and the signature verifies.
- `pending -> rejected`: an eligible reviewer signs an explicit rejection statement.
- `approved -> revoked`: an authorized revocation event is appended; prior approval is never rewritten or erased.
- Any changed policy content: create a new version in `draft` or `pending`; never mutate the prior version.

No transition may turn a rejected or revoked version back into approved. A new review requires a new decision ID, nonce, and signature for the exact new version.

The creator and reviewer principal IDs MUST differ. If the deployment has only one operator, the workflow may record an operator attestation for development or controlled testing, but it MUST NOT label it independent four-eyes approval or unblock production policy use.

## 7. Verification at the storage boundary

Approval must be verified inside the same transaction that persists the production policy approval event and, separately, whenever a position-bearing production valuation pins that policy.

The verifier must:
1. Load the exact immutable policy version and recompute its canonical payload and SHA-256 digest.
2. Load the reviewer key record and confirm principal, fingerprint, key version, active status, role, and validity interval.
3. Reconstruct the exact canonical approval bytes from the persisted approval statement.
4. Verify the Ed25519 signature using the registered public key.
5. Check policy ID/version/digest/scope/environment and creator identity match exactly.
6. Check the decision is approve, the approval is not expired, and issue/expiry times satisfy configured maximum lifetime and clock-skew rules.
7. Atomically consume the unique nonce/decision ID and reject replay.
8. Check no revocation/suspension event invalidates the reviewer key or approval.
9. Confirm the policy is still the exact approved immutable version before pinning it to a valuation.

Do not trust a caller-provided boolean such as `is_approved`, a status string, `approved_by`, an evidence URL, or a digest without signature verification. Do not accept approval verification performed only in an HTTP route; storage must enforce the invariant for direct callers too.

Revocation and valuation pinning must have a defined serialization/locking rule so concurrent operations cannot race past one another. A valuation transaction must observe a consistent approved state. Historical verification must preserve the approval evidence that applied at the original write time while clearly reporting later revocation; later revocation must not rewrite history.

## 8. API and permission contract

Exact route names are implementation choices, but the capabilities must remain separate:

- Create policy draft: creator role; never grants approval.
- Submit policy version for review: creator role; freezes the canonical version.
- Approve/reject: reviewer role plus valid signature; creator cannot approve.
- Revoke approval or reviewer key: separately authorized security/operator role; append-only reason and event.
- Read policy and audit history: read-only permission with appropriate redaction.

The API must derive the authenticated principal from the verified credential, never from a caller-supplied `approved_by` field. Request schemas must reject unknown or conflicting identity fields. No route may expose private keys or secret signing material.

## 9. Append-only audit records

Persist append-only events for:
- reviewer/key registration, suspension, revocation, and rotation;
- policy draft creation and submission;
- approval or rejection statement, canonical payload, signature, key fingerprint, verification result, and evidence manifest;
- approval revocation and supersession;
- policy use/pin in a valuation, including the exact policy and approval references.

Each event should include a unique event ID, event type, actor principal, UTC event time, canonical payload digest, and prior-event linkage or equivalent tamper-evident sequence. Export audit events to an independently controlled append-only destination in a later hardening phase. Do not claim a hash chain alone prevents a privileged database writer from rewriting the entire chain.

## 10. Negative and adversarial test matrix

Required tests before production approval is enabled:

### Identity and role
- missing, malformed, unknown, suspended, or revoked reviewer;
- wrong role or wrong key fingerprint/version;
- expired/not-yet-valid reviewer key;
- creator attempts self-approval;
- caller-supplied reviewer identity differs from authenticated principal;
- generic `ADMIN_API_TOKEN` presented as reviewer proof.

### Cryptographic binding
- missing/invalid signature;
- signature over altered payload;
- wrong policy ID, version, digest, scope, or deployment environment;
- altered threshold/evidence/creator after signing;
- non-canonical JSON, unknown fields, float decimal, or timestamp normalization mismatch;
- unsupported approval schema version.

### Time and replay
- expired approval, future-issued approval beyond allowed skew, malformed/naive timestamp;
- reused nonce or decision ID;
- duplicate approval event under concurrent requests;
- replay against another environment or policy version.

### Lifecycle and revocation
- pending, rejected, revoked, or superseded policy cannot authorize a new valuation;
- reviewer key revoked between request construction and transaction commit;
- approval revoked concurrently with valuation pinning;
- key rotation accepts only the intended active key version;
- old signatures remain auditable but cannot authorize new use after revocation.

### Storage and bypass resistance
- direct storage call with forged `approved` status but no signature;
- direct storage call with mismatched approval/policy digest;
- mutation between API validation and storage transaction;
- missing audit event, missing reviewer registry row, or broken event linkage;
- rollback leaves neither partial approval nor consumed nonce;
- SQLite and PostgreSQL transaction/race behavior;
- backup/restore preserves public keys, approval evidence, revocation state, and audit ordering.

Tests must use clearly test-scoped keys and policies. Test fixtures must never be accepted as production credentials or policies.

## 11. Operational controls

- Reviewer key enrollment must be out-of-band and independently verified.
- Key rotation must overlap only under an explicit, time-bounded transition policy.
- Revocation must be available without the compromised key.
- Clock synchronization and maximum allowed skew must be documented and tested.
- Audit export failures must be visible and must not silently report a complete external audit trail.
- Logs must not contain private keys, bearer tokens, or secret material.
- Security events must be observable without exposing a route that bypasses the verifier.

## 12. Implementation sequence

1. Confirm the cryptographic library and identity model after dependency/provenance review.
2. Add reviewer registry and append-only key lifecycle events with additive migrations.
3. Implement canonical approval payload, signature creation/verification interfaces, and deterministic unit tests.
4. Implement state transitions and atomic nonce/replay protection.
5. Enforce verification at storage boundaries and valuation pinning.
6. Add API permission separation and audit read endpoints.
7. Add all negative, tamper, replay, revocation, race, SQLite/PostgreSQL, and backup/restore tests.
8. Run CI on the final commit and record exact run ID, commit SHA, and tested jobs.
9. Keep PR #34 Draft and unmerged pending independent review and explicit user authorization.

## 13. Explicit non-goals and release gate

This proposal does not select or approve any risk thresholds, does not create reviewer credentials, does not approve any existing policy, and does not enable production position-bearing valuation.

The release gate remains closed until implementation, independent security review, complete CI evidence, operational key enrollment/revocation procedures, and explicit project-owner approval are all present. Live trading and transaction execution remain disabled.


## 14. Implementation status — partial primitives only

Implemented on `feature/btc-paper-valuation-history`:
- explicit `cryptography` dependency in the API extra (the CI and Docker installation paths both install this extra);
- deterministic approval-payload schema and canonical UTF-8 JSON serialization;
- Ed25519 public-key record validation and SHA-256 public-key fingerprint;
- signature verification bound to the exact finalized policy digest, policy identity/version/scope, deployment environment, creator, reviewer principal/key version, approval timestamp, and evidence presence;
- fail-closed checks for reviewer role/status, canonical reviewer identity/key metadata, creator self-approval, key validity, positive maximum lifetime, non-negative clock skew, future issue time, expiry, altered payload, and invalid signature;
- recomputation and comparison of the signed evidence-manifest digest against the exact policy evidence-reference list;
- focused unit tests for valid signatures and negative cases, including evidence-manifest mismatch, malformed reviewer records, and invalid time-policy arguments.

Not implemented yet:
- persistent reviewer/key registry and key lifecycle events;
- atomic decision-ID/nonce consumption and replay prevention in storage;
- database transaction integration for policy approval and valuation pinning;
- authenticated reviewer enrollment and API permission separation;
- revocation race handling, external append-only audit export, backup/restore coverage;
- end-to-end integration tests and CI verification on the final branch HEAD.

The cryptographic module is a verification primitive, not a complete approval workflow. It is not yet called by production storage or API paths. No production policy is newly authorized by this partial implementation. The release gate remains closed.
