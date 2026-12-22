# BTC Policy Identity and Authorization — Technical Contract

Status: implementation specification derived from the accepted architecture on 2026-12-22. This document refines schema, trust boundaries, API contracts, and transaction ordering. It does not implement login, enroll real identities or keys, choose an OIDC vendor, or authorize production use.

## 1. Scope and invariants

The system remains public-market-data/read-only plus Paper Trading. This identity layer authorizes only BTC policy administration, reviewer-key lifecycle, policy decisions, and their audit records. It does not authorize exchange orders, wallet access, transaction signing, withdrawals, or transaction broadcast.

Hard invariants:
1. Every security-relevant actor is derived from a verified server-side admin session.
2. External identity is the exact pair issuer + subject; email and display name are never principal keys.
3. Application roles are independent of tenant membership roles and reviewer-key metadata.
4. A policy author cannot approve their own candidate.
5. The authenticated reviewer, the signed payload reviewer, the active key owner, and the locally authorized reviewer principal must all be the same principal.
6. A role revocation or key revocation must serialize against a policy decision. If revocation commits first, the decision must fail.
7. No API route may call reviewer-key registry mutation or approval persistence until it has authenticated and authorized the actor.
8. No production approval until two independent humans are enrolled and the production release gates in the architecture document are met.

## 2. Principal identity: reuse PortalUser, do not create a duplicate identity table

Use PortalUser.id as the immutable internal BTC security principal_id. This is a deliberate reuse of the existing identity model:
- ExternalIdentity already enforces unique issuer + subject;
- it maps the verified external identity to PortalUser.id;
- PortalUser.status already supports active/suspended/deleted states;
- one internal user may have multiple verified external identity bindings if explicitly linked.

Do not use TenantMembership.role for BTC security. Customer/tenant roles and global BTC security roles are separate authorization domains.

Resolver contract:
- Input: verified issuer and subject produced only by the OIDC verifier.
- Output: active PortalUser.id plus the exact external identity binding.
- Reject unknown or ambiguous identity; never auto-provision a privileged user at login.
- Require PortalUser.status == active.
- Do not silently link identities based on matching email addresses.
- Identity linking/unlinking is a separate audited security operation and is not part of the initial login callback.

## 3. Database model

Add a migration after the current head. Keep migration names within PostgreSQL/Alembic version identifier limits already encountered in this repository.

### 3.1 btc_security_role_events

Append-only role grant/revocation history. Proposed fields:
- id: integer primary key;
- event_id: unique immutable UUID/string;
- principal_id: FK to portal_users.id, RESTRICT on delete;
- role: constrained string: policy_author, btc_policy_reviewer, security_admin, audit_reader;
- event_type: granted or revoked;
- event_at: timezone-aware timestamp;
- actor_principal_id: FK to portal_users.id, RESTRICT;
- reason_ref: non-empty bounded evidence/change reference;
- event_payload: canonical JSON with previous event digest and bounded metadata;
- event_sha256: SHA-256 digest of canonical event fields.

Indexes:
- (principal_id, role, event_at, id) for current-state reconstruction;
- unique event_id.

Rules:
- No UPDATE or DELETE in application code.
- Current role state is derived from the latest valid event for that principal/role.
- First event for a principal/role must be granted; subsequent events must be valid state transitions (no duplicate grant, no revoke while absent).
- Every event is hash-chained to the previous event for the same principal/role.
- The actor is always supplied by the authenticated dependency, never request JSON.
- security_admin cannot grant a role to itself; security_admin cannot self-grant btc_policy_reviewer.
- Initial bootstrap and exceptional high-privilege grants require the separately documented out-of-band bootstrap ceremony and must leave an audit event. No first-user-wins path.

A role-event hash chain detects accidental/tampered history only if its root is independently anchored. It does not prevent a database owner from rewriting the entire chain. Database permissions/triggers and independent audit export remain separate release gates.

### 3.2 btc_admin_sessions

Separate administrative sessions from tenant-scoped portal_sessions. Proposed fields:
- id: UUID primary key;
- token_hash: unique SHA-256 of a cryptographically random opaque token;
- csrf_hash: SHA-256 of a separate random CSRF token;
- principal_id: FK to portal_users.id, RESTRICT;
- created_at, last_seen_at, expires_at, revoked_at;
- auth_time: validated OIDC authentication time;
- acr: validated provider assurance class;
- amr: validated authentication-method list;
- step_up_at: most recent validated step-up time, nullable;
- issuer: exact configured issuer used for this login.

Session rules:
- Initial maximum TTL: 8 hours; privileged operations require a fresh step-up within a configured short window.
- Persist only hashes of session and CSRF tokens.
- Rotate session after login and privilege elevation.
- Recheck principal active status and effective roles on every request.
- Logout revokes server-side session and clears cookies.
- Cookie names must be distinct from customer cookies; fixed path /v1/admin, Secure, HttpOnly for session, SameSite=Strict, CSRF cookie readable by the browser.
- No localStorage tokens and no long-lived IdP access/ID token as API bearer credential.
- Exact HTTPS Origin allowlist plus double-submit CSRF for unsafe browser requests.
- Sensitive responses use Cache-Control: no-store, private and Pragma: no-cache.

### 3.3 btc_oidc_login_transactions

Short-lived, single-use OIDC transaction records:
- id, state_hash (unique), nonce_hash, issuer_id (foreign key/config key, not arbitrary URL);
- encrypted PKCE verifier or a protected server-side transaction reference;
- exact redirect URI/config version;
- created_at, expires_at, consumed_at.

Do not store raw state/nonce in logs. The PKCE verifier must be protected at rest if persisted; encryption key is deployment secret material outside the repository/database. Expired and consumed transactions cannot be reused. Callback must atomically consume the transaction before creating a session. A transaction must be bound to the browser that initiated login using a secure short-lived cookie or equivalent anti-login-CSRF binding.

If implementation uses a signed/encrypted browser transaction cookie instead of this table, it must provide equivalent one-time replay protection, state/nonce binding, PKCE confidentiality, expiry, and callback/browser binding; document and test that alternative before coding.

### 3.4 Existing reviewer-key tables

Keep btc_policy_reviewer_keys and btc_policy_reviewer_key_events as the public-key and key-lifecycle registry, with these authorization clarifications:
- principal_id must reference portal_users.id (add a foreign key in a reviewed migration if current production/test schema permits it safely).
- The key's stored roles field is legacy metadata, not an authority source. It must never independently grant btc_policy_reviewer.
- Effective reviewer permission is read from btc_security_role_events within the same transaction that verifies/persists a decision.
- For compatibility during migration, verifier construction must use the effective local role set, not trust the key row's roles value. Add tampering tests proving a key row cannot self-grant a role.
- registered_by and lifecycle actor_principal_id are audit values only when supplied by an authenticated application boundary. Storage primitives remain internal and must not be directly exposed as public route handlers.

Do not drop legacy columns in the first migration. A later cleanup can remove them after data migration, compatibility tests, and an explicit schema review.

### 3.5 Existing decision table

Keep unique constraints on decision ID, nonce, and (policy_id, policy_version). Add an FK from decision principal_id to portal_users.id if compatible with existing test fixtures and migration history. If existing rows cannot satisfy it, perform a data audit/backfill first; never silently fabricate principals.

The current persistence path is approval-only even though the schema's decision column permits reject. Add a separate signed rejection verifier/persistence workflow before advertising rejection as supported. A rejected candidate remains non-approved and cannot be used for production valuation.

## 4. Effective role resolution

Implement one service boundary, conceptually BtcSecurityAuthorization, with methods:
- resolve_external_identity(issuer, subject) -> principal;
- get_effective_roles(principal_id, session) -> set of roles;
- require_role(principal, role, session, step_up_policy);
- append_role_event(actor, target, role, event_type, reason_ref).

The service must:
- accept a session principal created by the admin-session repository, not a request model;
- verify active PortalUser state;
- derive roles from the append-only role-event history;
- fail closed on malformed event chains, duplicate/conflicting state, missing actor, unknown role, or database errors;
- never infer BTC roles from OIDC group claims, email domains, tenant membership, or key metadata;
- avoid caching effective roles across requests in the first version. If caching is introduced later, revocation invalidation and race behavior need dedicated tests.

## 5. OIDC adapter contract

Keep OIDC vendor-specific details outside domain/storage code. Define a small provider adapter interface:
- build_authorization_request(transaction) -> redirect_url;
- exchange_code(code, pkce_verifier, redirect_uri) -> token_response;
- validate_id_token(token, expected_nonce, expected_issuer, expected_audience) -> VerifiedOidcIdentity;
- get_end_session_url(...) only if the selected provider supports a safe logout flow.

VerifiedOidcIdentity must be an immutable internal type containing at least:
- exact configured issuer;
- subject;
- validated audience / authorized party;
- auth_time;
- acr;
- normalized amr;
- validated issued_at and expires_at.

OIDC validation requirements:
- fixed allowlisted issuer and preconfigured discovery/JWKS URL;
- Authorization Code flow + PKCE S256;
- exact redirect URI;
- cryptographic signature validation with trusted JWKS and safe key rotation;
- issuer, audience, authorized party, expiry, issued-at policy, nonce, state, and browser transaction binding;
- strict algorithm allowlist; reject none, algorithm confusion, unsigned tokens, unexpected issuer, and unsupported critical headers;
- bounded HTTP timeouts/response sizes and TLS verification for discovery/JWKS;
- no arbitrary URL fetches or issuer discovery from user input.

Passkey assurance is provider-specific. The application must map only explicitly tested provider claims to an internal assurance level. A boolean request field or unvalidated amr string is never evidence. If the selected provider cannot prove the required phishing-resistant step-up, sensitive operations are denied.

## 6. Step-up policy

Use one central policy table in code/config, not scattered ad-hoc checks:
- role grant/revoke: recent strong step-up;
- key enrollment and activation: recent strong step-up;
- key suspension/revocation: recent strong step-up, with a documented emergency revocation path;
- policy approve/reject submission: recent strong step-up;
- issuer/client/assurance configuration changes: out-of-band deployment change plus independent review.

Initial target: step-up no older than 5 minutes for mutations. This is a conservative engineering default for the test design, not a vendor-independent guarantee. The exact OIDC acr/amr mapping and auth_time rules must be verified with the chosen provider before production.

## 7. API contract and authority

All routes below are design contracts; none should be mounted until dependencies, storage transactions, and tests are ready.

### Authentication
- GET /v1/admin/auth/oidc/start: create transaction; redirect only to configured issuer.
- GET /v1/admin/auth/oidc/callback: validate and consume transaction; resolve existing principal; create admin session; no privileged auto-provisioning.
- GET /v1/admin/auth/me: return principal ID, minimal display data, effective roles, session expiry, and assurance summary; never return tokens or secrets.
- POST /v1/admin/auth/logout: CSRF-protected session revocation and cookie clearing.

### Principals and roles
- GET /v1/admin/security/principals: security_admin; bounded pagination.
- GET /v1/admin/security/principals/{principal_id}: security_admin or appropriately scoped audit_reader; no secrets.
- POST /v1/admin/security/principals/{principal_id}/roles/{role}/grant: security_admin, step-up, no self-grant; body contains only reason_ref and optional bounded note.
- POST /v1/admin/security/principals/{principal_id}/roles/{role}/revoke: security_admin, step-up; body contains only reason_ref and optional bounded note.
- POST /v1/admin/security/principals/{principal_id}/suspend: security_admin, step-up; suspending a principal invalidates all admin sessions and blocks all future decisions.
- GET /v1/admin/security/audit: audit_reader or security_admin; bounded, redacted, no secrets.

The caller cannot provide actor_principal_id, issuer, subject, roles, key status, effective permissions, or session assurance in a mutation body.

### Reviewer keys
- POST /v1/admin/reviewer-keys/enrollment-challenges: authenticated eligible principal; step-up; create single-use challenge bound to principal/session/purpose.
- POST /v1/admin/reviewer-keys/enroll: submit public key and proof-of-possession signature; authenticated principal is taken from session; key starts pending.
- POST /v1/admin/reviewer-keys/{principal_id}/{key_version}/activate: security_admin, step-up, distinct from target principal; require out-of-band identity evidence.
- POST /v1/admin/reviewer-keys/{principal_id}/{key_version}/suspend: security_admin, step-up.
- POST /v1/admin/reviewer-keys/{principal_id}/{key_version}/revoke: security_admin, step-up or documented emergency procedure.
- GET /v1/admin/reviewer-keys: authorized security/audit roles; public metadata only.

### BTC policies
- POST /v1/admin/btc-policies: policy_author; server derives created_by.
- GET /v1/admin/btc-policies/{policy_id}/review-package: authenticated author/reviewer/audit role according to policy state; canonical payload and digest.
- POST /v1/admin/btc-policies/{policy_id}/decisions: btc_policy_reviewer, strong step-up, active key bound to session principal; signed approve/reject only.
- GET /v1/admin/btc-policies/{policy_id}/audit: audit_reader, security_admin, or involved parties under a documented visibility rule.

Legacy ADMIN_API_TOKEN must not authorize any route in these groups. It may temporarily guard existing read-only operational endpoints only. Do not silently convert the shared token into a principal or use it to create approval evidence.

## 8. Signed decision binding

For every decision submission, compare all four identities/records:
1. session.principal_id — identity from the server-side authenticated admin session;
2. effective_roles(session.principal_id) — active local btc_policy_reviewer role;
3. approval.payload.reviewer_principal_id — must exactly equal session principal;
4. reviewer_key.principal_id — must exactly equal session principal and key version/fingerprint must match the registered public key.

Also require:
- policy's server-stored created_by differs from the session principal;
- request does not override candidate creator, environment, policy digest, role, key lifecycle state, or persisted actor;
- signed payload is built from the canonical server review package;
- active key lifecycle and reviewer role are rechecked inside the storage transaction, not only in the FastAPI dependency;
- decision ID, nonce, policy snapshot, and key state are validated atomically.

The Ed25519 signature proves possession of the registered private key and binds the exact decision payload. It does not by itself prove the human's OIDC identity or application role.

## 9. Transaction and lock ordering

A revocation racing with a policy decision is a critical authorization race. PostgreSQL is the authoritative concurrency test backend.

Adopt one global row-lock order for all security mutations:
1. PortalUser row for the acting principal (and target principal where distinct, ordered deterministically by ID);
2. role-event state for the principal;
3. reviewer-key row;
4. immutable policy snapshot row;
5. decision insert / audit event insert.

For approval submission:
- begin one DB transaction;
- lock the authenticated reviewer PortalUser row;
- re-check principal active status and effective reviewer role;
- lock the exact reviewer-key row and derive current key lifecycle;
- lock the exact policy snapshot;
- validate creator != reviewer and all exact policy/environment/digest bindings;
- verify Ed25519 signature;
- insert decision, consuming unique decision ID, nonce, and policy-version uniqueness;
- commit.

For role revocation:
- lock the same PortalUser row before reading/writing role state;
- append revocation event in the same transaction;
- invalidate/revoke active admin sessions as policy requires;
- commit.

For key suspension/revocation:
- lock the same principal row, then the reviewer-key row;
- append lifecycle event and commit.

This produces a defined serialization order: if revocation commits first, the approval sees the revoked state and fails; if approval holds the lock first, it commits before the revocation, and the audit history makes that ordering explicit. Avoid any code path that locks policy/key before principal if another path locks principal before policy/key. Rework the existing persist_approval_in_session lock order before adding this feature; it currently locks the policy snapshot before the reviewer key and has no principal-role lock.

SQLite FOR UPDATE does not provide PostgreSQL-equivalent row-lock guarantees. SQLite tests are useful for basic persistence/validation, but do not claim they prove this concurrency property. Add PostgreSQL race tests for role revoke vs approval and key revoke vs approval.

## 10. Legacy compatibility and migration

- Do not change customer login/session behavior or mount customer_session_dependency on new admin routes.
- Keep admin sessions separate from tenant sessions and use a separate cookie path.
- Keep existing ADMIN_API_TOKEN tests for current read-only endpoints until those endpoints are deliberately migrated.
- Do not create any policy-approval route in the same change as the schema foundation.
- Preserve existing reviewer-key and decision rows; inspect existing data before adding principal foreign keys or changing key role semantics.
- Do not infer a real reviewer from old string principal IDs. Existing test/demo identities remain non-production.
- Migrations must be rehearsed on SQLite and PostgreSQL from the current revision; verify downgrade only if data-loss implications are understood. Production migration should be forward-only if role/audit history has been written.

## 11. Implementation slices and acceptance tests

### Slice A — principal/role registry
- Add role event ORM and migration.
- Add resolver using existing ExternalIdentity and PortalUser.
- Add event hash-chain validation and role repository.
- Tests: issuer/subject mapping, same email different subject, same subject different issuer, suspended user, unknown user, invalid event chain, duplicate grant/revoke, self-grant rejection, no tenant-role leakage.

### Slice B — admin sessions and OIDC transaction boundary
- Add admin session repository, cookie policy, Origin/CSRF dependency, transaction repository.
- Keep provider interface fakeable; no production provider selection yet.
- Tests: opaque token hashing, cookie flags/path, rotation, logout, expiry, principal suspension, CSRF, exact Origin, state/nonce replay, PKCE mismatch, issuer/audience/expiry/nonce/algorithm failures.

### Slice C — authorization dependency and protected test routes
- Add current_admin_principal, require_btc_role, and step-up dependency.
- Mount only test-safe identity introspection and role-protected read routes initially.
- Tests: missing session 401, missing role 403, inactive principal 401/403, forged body actor ignored/rejected, no fallback to ADMIN_API_TOKEN.

### Slice D — reviewer enrollment
- Add one-time challenge table and proof-of-possession verification.
- Add pending registration and separate activation with out-of-band evidence.
- Tests: replay/expiry, wrong principal/session, key substitution, invalid proof, self-activation, revoked key terminal state, private key never persisted/logged.

### Slice E — approval binding and decision workflow
- Bind authenticated principal to key and signed payload.
- Add signed rejection workflow without making rejection approval-equivalent.
- Apply lock ordering and PostgreSQL race tests.
- Tests: self-approval, reviewer spoofing, key/role revocation races, duplicate nonce, duplicate decision, altered digest, environment mismatch, atomic rollback.

### Slice F — operational hardening
- DB-level append-only permissions/triggers, independent audit export, backup/restore, migration rehearsal, provider selection, real human enrollment, independent security review.
- No production approval until all release gates are signed off.

## 12. Non-goals and explicit prohibitions

- No live trading, wallet signing, transaction broadcast, withdrawal, or exchange order API.
- No private Ed25519 key in database, repository, CI, application environment, or Railway.
- No shared admin token as identity or reviewer authority.
- No email-based role assignment or identity linking.
- No public self-registration for privileged roles.
- No automatic role mapping from unreviewed IdP groups.
- No arbitrary OIDC issuer/discovery URL supplied by request.
- No production policy approval while the project has only one verified human operator.
- No merge of PR #34 without explicit owner approval.


## 13. Implementation status — 2026-12-22

This section supersedes any implication in the design sections above that the role registry, identity resolver, and administrative-session storage are still wholly unimplemented. It records the implemented storage/service primitives and their limits. It does not relax the prohibition on mounting administrative API routes or enabling production approval.

### 13.1 Implemented and CI-verified

The following components are present on `feature/btc-paper-valuation-history`:

- `src/bot/btc_security_storage.py` and migration `0040_btc_security_roles`: role-event ORM, grant/revoke registry, effective-role reconstruction, principal activity checks, and hash-chain validation.
- `src/bot/btc_security_authorization.py`: role mutation service. It locks acting and target PortalUser rows in deterministic order, re-derives the actor's current `security_admin` role after acquiring the actor lock, validates the requested transition, and appends the role event in the same transaction.
- `src/bot/btc_security_identity.py`: exact `(issuer, subject)` resolver to an existing active PortalUser. It does not auto-provision users, link by email, or require tenant membership.
- `src/bot/btc_security_sessions.py` and migration `0041_btc_admin_sessions`: separate administrative session storage, opaque random session and CSRF tokens, SHA-256 token hashes at rest, principal/issuer/subject binding, expiry and revocation, active-user and exact-identity rechecks, CSRF comparison, and step-up evidence recording.
- Session TTL is bounded to 5 minutes through 8 hours. Step-up evidence is accepted only when the verified authentication time is no more than 5 minutes old. The repository records assurance claims; it does not independently prove that provider `acr`/`amr` values represent phishing-resistant authentication.
- `open_paper_portfolio` uses a PostgreSQL transaction-scoped advisory lock keyed by strategy to serialize concurrent initializations. Preserve this lock; it was added to resolve a PostgreSQL race found by CI.

Relevant focused test modules:
- `tests/test_btc_security_roles.py`
- `tests/test_btc_security_authorization.py`
- `tests/test_btc_security_identity.py`
- `tests/test_btc_security_sessions.py`

Latest full CI evidence at this update:
- GitHub Actions run `51060215172`, exact branch head `f92393e721cd492fe989fbd397aa27f3afaf3c97`: SUCCESS.
- 1,189 tests passed; one non-fatal Starlette/httpx TestClient deprecation warning.
- Ruff passed.
- Shell and portal JavaScript syntax checks passed.
- Encrypted backup/isolated restore passed.
- Docker Compose and isolated DEMO Compose validation passed.
- DEMO and full-stack build/smoke tests passed.
- This is CI evidence only; it is not a production deployment or an external-provider integration test.

### 13.2 Still not implemented — security boundary remains closed

The following are outstanding and must be completed before any administrative API route is mounted:

1. OIDC provider adapter and login transaction lifecycle: one-time state and nonce, browser binding, Authorization Code + PKCE S256, protected/retrievable PKCE verifier, callback validation, trusted JWKS/signature/issuer/audience/expiry/nonce checks, and atomic one-time transaction consumption.
2. Trusted middleware that creates and resolves the admin session only after complete OIDC validation, applies secure cookie policy, Origin allowlisting, CSRF checks, and derives the actor exclusively from the resolved server-side session.
3. A documented and tested out-of-band initial `security_admin` bootstrap ceremony. No first-user-wins bootstrap exists.
4. PostgreSQL concurrency tests for administrator-role revocation racing with role mutation, and reviewer-role/key revocation racing with policy approval. SQLite tests do not establish PostgreSQL row-lock semantics.
5. Reviewer-key proof-of-possession enrollment, principal binding, separate activation, and lifecycle authorization.
6. Signed rejection verification/persistence. Current approval verifier and persistence path support approval only; a schema value of `reject` is not a supported workflow.
7. Rework and verify a single global lock order across principal, role, reviewer key, policy snapshot, and decision. Existing approval persistence lock ordering must be reconciled before the decision endpoint is built.
8. Database-level append-only permissions/triggers and independently anchored audit export. Application hash chains alone cannot prevent a privileged database owner from rewriting history.
9. Migration rehearsal, backup/restore assertions for reviewer-key lifecycle and decisions, independent security review, and enrollment of two genuinely independent human reviewers.

The low-level role registry remains a storage primitive and does not authenticate or authorize its `actor_principal_id` argument. The authorization service likewise depends on a future trusted session boundary to supply the actor. Neither primitive may be exposed directly as a public route.

### 13.3 Current release posture

- Public functionality remains read-only market data and Paper Trading.
- No live trading, wallet signing, transaction broadcast, withdrawal, or exchange order API.
- No production BTC policy approval.
- No administrative API routes for role changes, reviewer enrollment, or policy decisions.
- No production OIDC provider selected.
- PR #34 remains Draft and must not be merged without explicit owner approval.
