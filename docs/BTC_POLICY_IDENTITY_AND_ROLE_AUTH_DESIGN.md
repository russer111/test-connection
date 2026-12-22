# BTC Policy Identity, Roles, and Reviewer Authorization Design

Status: design proposal accepted as the implementation direction by the project owner on 2026-12-22. This document specifies the identity and authorization boundary; it does not select an OIDC vendor, enroll real people or keys, authorize a production policy, or enable live trading.

## 1. Purpose and security boundary

The trusted BTC policy approval storage and Ed25519 verification primitives exist, but the application does not yet authenticate the human who invokes them. The current `ADMIN_API_TOKEN` is a shared bearer secret and is not an individual identity. Registry methods accept actor identifiers as arguments; those identifiers are audit metadata until an authenticated API boundary derives them from a verified session.

This design adds an individual, auditable identity and authorization boundary before any reviewer-key lifecycle or policy-approval route is exposed.

The system remains read-only and Paper Trading only. No wallet, exchange trading key, transaction signing, transaction broadcast, or live order execution is part of this design.

## 2. Decisions

1. **OIDC establishes the human identity.** Use Authorization Code flow with PKCE S256 through a fixed, configured issuer allowlist. Do not accept an issuer URL, discovery URL, tenant, or redirect URI supplied by an unauthenticated request.
2. **Passkeys/WebAuthn are the preferred login factor.** Prefer phishing-resistant authentication and require a fresh authentication/step-up for security-sensitive actions. The selected OIDC provider must support suitable MFA/passkey controls; the application must not claim that OIDC alone guarantees a passkey.
3. **Ed25519 is a separate approval-signing credential.** The reviewer signs the exact immutable policy decision payload. The login credential and policy-signing key serve different purposes and must not be conflated.
4. **The application owns authorization.** OIDC claims establish identity, not application roles. Roles come from the application's local, audited principal-role registry. Do not automatically grant privileges from arbitrary email addresses or unreviewed IdP group claims.
5. **The stable external identity key is `(issuer, subject)`.** Map this pair to an immutable internal `principal_id`. Email, username, display name, and tenant membership role are mutable attributes and must not be used as the security principal.
6. **Four-eyes is a two-human rule.** The policy author and approving reviewer must be different internal principals and different real people. Two accounts, two devices, or two keys controlled by the same person do not create independence.
7. **Security administration is separate from policy review.** A `security_admin` does not automatically become a `btc_policy_reviewer`. A key administrator cannot approve a policy merely by registering or activating a key.
8. **Deny by default.** Unknown, suspended, disabled, unlinked, or ambiguous identities; missing roles; unavailable identity provider; failed step-up; invalid key state; or uncertain audit persistence must fail closed.
9. **No production approval with one operator.** The current solo-development arrangement may continue Paper Trading and testing. Production approval remains disabled until a second independent human reviewer is enrolled and operationally available.

## 3. Principal and role model

### 3.1 Principal

A principal is an internal immutable UUID with:
- status: `pending`, `active`, `suspended`, or `disabled`;
- one or more external identity bindings, each unique by normalized `(issuer, subject)`;
- creation time and provenance;
- optional non-authoritative display attributes;
- an append-only principal lifecycle history.

The existing `ExternalIdentity` model already has a unique `(issuer, subject)` constraint and maps to an internal user. It is a useful starting point, but BTC security roles must not be inferred from `TenantMembership.role`. Tenant/customer authorization and global BTC security authorization are separate domains.

### 3.2 Roles

| Role | Allowed responsibilities | Explicit exclusions |
|---|---|---|
| `policy_author` | Create and submit an immutable candidate policy; view own submission state | Cannot approve own policy, manage reviewer keys, or grant roles |
| `btc_policy_reviewer` | Review a submitted candidate; sign approve or reject decision using own active Ed25519 key | Cannot approve own submission, enroll or activate own key, or grant roles |
| `security_admin` | Manage principal status, role assignments through the controlled process, and reviewer-key enrollment/lifecycle | Does not receive reviewer rights automatically and cannot bypass four-eyes |
| `audit_reader` | Read policy, identity, key-lifecycle, and approval audit records | No mutations or approvals |

Roles are additive but independently granted. A person may be both author and security administrator only if explicitly granted both roles, but that person still cannot approve a policy they authored. A security administrator may not self-grant `btc_policy_reviewer`. A role grant or revocation is an immutable, attributable event.

### 3.3 Human independence

The first production gate requires:
- an active policy author;
- a separately authenticated active reviewer;
- a reviewer key bound to that reviewer's principal;
- an author principal different from the reviewer principal;
- project-owner confirmation that these are two different humans.

The application can enforce distinct principals. It cannot cryptographically prove that two accounts belong to two different humans. That last assertion requires an out-of-band enrollment/identity check and an operational control. If independence cannot be established, production remains blocked.

## 4. Authentication protocol

### 4.1 OIDC login

Use Authorization Code + PKCE S256. Validate at minimum:
- exact configured issuer (`iss`) against an allowlist;
- token signature using issuer metadata/JWKS with safe key rotation;
- exact audience (`aud`) and, where applicable, `azp`;
- expiry (`exp`), issued-at policy, nonce, state, and authorization response binding;
- exact pre-registered redirect URI;
- PKCE verifier;
- supported signing algorithms only; reject `none` and algorithm confusion;
- TLS and issuer metadata/JWKS retrieval constraints.

The issuer configuration is deployment configuration controlled by operators, not a request parameter. Do not support arbitrary discovery URLs or dynamic issuer registration. Do not use email as the subject identifier, even if the provider marks email verified.

### 4.2 Session

After successful OIDC verification, resolve `(iss, sub)` to an active local principal and create a server-side opaque session. Do not keep ID/access tokens in browser localStorage and do not use a raw IdP token as the API's long-lived bearer credential.

Reuse and harden the existing session pattern where appropriate:
- cryptographically random opaque session token; persist only its hash;
- HttpOnly, Secure, SameSite=Strict cookie scoped to the admin path;
- short session lifetime (initial target 8 hours maximum; shorter for privileged operations);
- server-side revocation and principal-status revalidation on every request;
- exact HTTPS Origin allowlist and CSRF validation for unsafe browser requests;
- session rotation after login and privilege elevation;
- no-store/no-cache on sensitive responses;
- logout revokes the server-side session and clears cookies.

The existing customer cookie path is `/v1/customer`; do not silently reuse that path for administrative endpoints. Introduce a separate, fixed administrative cookie path and test its flags and scope.

### 4.3 Step-up authentication

Require recent, phishing-resistant reauthentication/step-up for:
- granting or revoking security roles;
- enrolling, activating, suspending, or revoking reviewer keys;
- submitting a policy decision;
- changing OIDC issuer configuration or other identity-security settings.

The exact maximum age and assurance-claim mapping must be configured and verified against the selected IdP before implementation. Missing or unsupported assurance evidence means deny. Never accept a client-supplied boolean such as `mfa=true` as proof.

## 5. Reviewer-key enrollment and lifecycle

### 5.1 Enrollment

1. An already authenticated principal requests enrollment; the server checks that the principal is active and eligible.
2. The server issues a short-lived, single-use enrollment challenge bound to the principal ID, session, intended key purpose, and expiry.
3. The client generates an Ed25519 key pair locally. The private key never leaves the client and is never sent to the server, repository, database, container, environment variable, or log.
4. The client signs the exact challenge with the new private key. The server verifies proof of possession and calculates the public-key fingerprint.
5. The public key is registered as pending, bound to the authenticated principal and a new immutable key version.
6. A separate authorized security administrator reviews the out-of-band identity/enrollment evidence and activates the key. The applicant cannot activate their own key.
7. The activation event records the acting principal, target principal/key version, evidence reference, timestamp, and event hash.

A key registration or proof-of-possession alone does not establish that the account belongs to the intended human. Initial enrollment therefore also requires out-of-band verification.

### 5.2 Lifecycle

Keep the existing lifecycle states and append-only event approach:
- `registered` (pending);
- `activated`;
- `suspended`;
- `revoked` (terminal for that key version).

A suspended key may be reactivated only through a new explicit activation event after review. A revoked key version can never be reactivated; rotation creates a new key version. Revocation must be possible without possession of the key being revoked.

Every lifecycle mutation requires an authenticated actor, an explicit permission check, step-up authentication, an evidence reference, and an audit event. The API must derive the actor principal from the verified session; it must never accept `actor_principal_id` from request JSON as authority.

### 5.3 Key custody

The private Ed25519 key should be held by the reviewer in a protected local credential store or hardware-backed device where practical. The application stores only the public key and metadata. No private signing key is stored in GitHub, CI secrets, Railway, application environment variables, or the database. The signing client must display the policy identity, version, scope, deployment environment, digest, and decision before asking the reviewer to sign.

## 6. Policy approval protocol

1. An authenticated `policy_author` creates and submits a candidate. The server derives `created_by` from the session and stores an immutable candidate version/digest.
2. The server returns a review package containing the canonical policy representation, exact digest, policy ID/version/scope, deployment environment, evidence-manifest digest, and expiry.
3. The reviewer authenticates independently, completes step-up, and obtains the candidate from the server (not from author-supplied display text).
4. The server confirms that the authenticated principal has `btc_policy_reviewer`, has an active registered key, and is not the author.
5. The reviewer client displays the canonical review package and signs the exact payload with the reviewer's Ed25519 private key.
6. The API binds the signed payload to the authenticated principal. The payload's `reviewer_principal_id` and key fingerprint/version must exactly match the principal and active key resolved by the server. They are consistency checks, not identity proof.
7. The API ignores/rejects caller-supplied `created_by`, `persisted_by`, `actor_principal_id`, roles, key status, or reviewer identity fields when deriving authority.
8. The storage transaction re-loads and locks the exact immutable policy and reviewer key, rechecks active lifecycle and environment, verifies the signature, consumes decision ID and nonce, and persists the decision and policy snapshot atomically.
9. Any mismatch, duplicate nonce/decision, duplicate decision for the same policy version, revoked/suspended key, changed policy digest, or database error rejects the operation. No partial approval may remain.
10. A rejection is also signed and audited. A rejection never authorizes a policy. Implement signed-rejection persistence as a separate explicit capability; do not treat the current approval-only persistence path as if rejection support already exists.

The author/reviewer separation is enforced using the server-derived internal principal IDs, not request-body values, display names, or emails.

## 7. Proposed API surface

These are design-level routes, not implemented endpoints. Exact response schemas and versioning are to be specified before coding.

### Authentication
- `GET /v1/admin/auth/oidc/start` — initiate allowlisted OIDC authorization with state, nonce, and PKCE.
- `GET /v1/admin/auth/oidc/callback` — validate callback and establish session.
- `POST /v1/admin/auth/logout` — revoke current session; CSRF protected.
- `GET /v1/admin/auth/me` — return minimal server-derived principal and effective roles.

### Identity administration
- `GET /v1/admin/security/principals` — list principals and status (security-admin only).
- `POST /v1/admin/security/principals/{id}/suspend` — suspend principal; step-up and audit.
- `POST /v1/admin/security/principals/{id}/roles` — request/grant/revoke a role through controlled authorization; never allow self-grant.
- `GET /v1/admin/security/audit` — read security events (audit-reader or security-admin).

### Reviewer keys
- `POST /v1/admin/reviewer-keys/enrollment-challenges` — issue one-time challenge.
- `POST /v1/admin/reviewer-keys/enroll` — submit public key and proof of possession.
- `POST /v1/admin/reviewer-keys/{principal_id}/{key_version}/activate` — separately authorized activation.
- `POST /v1/admin/reviewer-keys/{principal_id}/{key_version}/suspend` — suspend key.
- `POST /v1/admin/reviewer-keys/{principal_id}/{key_version}/revoke` — terminal revocation.
- `GET /v1/admin/reviewer-keys` — list public metadata and current lifecycle state; never expose private material.

### BTC policy
- `POST /v1/admin/btc-policies` — create/submit immutable candidate as policy author.
- `GET /v1/admin/btc-policies/{policy_id}/review-package` — retrieve canonical candidate for review.
- `POST /v1/admin/btc-policies/{policy_id}/decisions` — submit signed approve/reject decision.
- `GET /v1/admin/btc-policies/{policy_id}/audit` — read decision and lifecycle evidence.

All mutation endpoints require authentication, explicit per-route permission checks, step-up where specified, CSRF/origin protection for cookie-authenticated browser requests, rate limits, bounded request sizes, and no-store responses. Do not mount these routes until the complete verifier/session/authorization stack is implemented and tested.

## 8. Bootstrap and recovery

Do not use first-user-wins registration. Anonymous sign-up must never create a `security_admin`, `policy_author`, or `btc_policy_reviewer`.

Initial bootstrap must be an explicit, one-time, out-of-band operator ceremony:
- deploy with a fixed OIDC issuer/client configuration and no privileged public signup;
- provision an allowlisted `(issuer, subject)` identity using a one-time bootstrap procedure performed through a controlled operator channel;
- consume the bootstrap capability atomically and record the bootstrap event;
- require step-up and a second independent confirmation before enabling reviewer key lifecycle operations;
- enroll a separate reviewer human and verify that person's identity out of band before production review is enabled.

The bootstrap mechanism, operator channel, and recovery custody are deployment-specific decisions and must be documented before implementation. A bootstrap secret must not be reusable, logged, committed, or left enabled after the initial ceremony. Recovery must not silently recreate a revoked key or grant a role based solely on email possession.

## 9. Threats and controls

| Threat | Required control |
|---|---|
| Account takeover | Passkey/WebAuthn-capable IdP, step-up, short sessions, revocation |
| OIDC issuer or token mix-up | Fixed issuer allowlist; validate `iss`, `aud`, `azp`, nonce, state, PKCE and signature |
| Email reassignment or mutable profile | Stable `(iss, sub)`; email is display/contact metadata only |
| Forged role or actor in request | Roles and actor principal derived server-side from local registry/session |
| First-user privilege capture | No public first-user-wins bootstrap; controlled one-time ceremony |
| Self-approval | Server-enforced author principal != reviewer principal |
| Same human using two accounts | Out-of-band human-independence check; production fail-closed without it |
| Reviewer key theft | Separate key from login; local/hardware-backed custody; immediate suspension/revocation |
| Malicious enrollment | Challenge proof-of-possession plus separate administrator activation and identity evidence |
| Replay or race | Existing unique decision/nonce constraints, row locking, transaction tests |
| Session theft/CSRF | Opaque server-side sessions, secure cookies, Origin + CSRF, revocation, short TTL |
| Privileged database rewrite | Application hash chain is insufficient; separate DB permissions/triggers and independent audit export remain release gates |
| IdP outage or unverifiable claims | Fail closed; do not fall back to shared admin token for approval |
| Lost signing key | Revoke old key; enroll a new version with out-of-band identity verification; never recover private key from server |

## 10. Fit with the existing code

Existing foundations:
- `src/bot/identity.py` already defines `ExternalIdentity` with unique `(issuer, subject)` and maps it to an internal user. It also has tenant membership; BTC security roles must be added separately rather than reusing tenant roles.
- `src/bot/sessions.py` provides opaque hashed sessions and revalidates user, tenant, and membership status on session resolution.
- `src/bot/session_security.py` provides Secure/HttpOnly/SameSite=Strict cookies and exact HTTPS Origin + double-submit CSRF validation. Its current path is specifically `/v1/customer`; admin sessions need a separate fixed path.
- `src/bot/customer_auth.py` is intentionally not mounted on current public routes and can inform dependency design, but it is tenant-scoped customer auth, not an admin identity boundary.
- `src/bot/btc_policy_approval.py` verifies canonical Ed25519 decision payloads and binds signatures to policy, reviewer, key, environment, and evidence.
- `src/bot/btc_policy_approval_storage.py` persists reviewer keys, lifecycle events, and approval decisions, and performs transactional verification.
- `src/bot/btc_quorum_policy_storage.py` requires signed persisted approval for production-scoped policy verification and valuation pinning.

Gaps that remain:
- no OIDC adapter, login/callback/logout flow, or admin session;
- no global BTC security principal/role registry or audited role-grant workflow;
- no authenticated API boundary for registry methods;
- no key enrollment proof-of-possession or separate activation route;
- no signed rejection persistence/workflow;
- no database-enforced append-only controls against privileged writers;
- no independent audit export;
- no operational second reviewer, production keys, or approved production thresholds.

The existing `ADMIN_API_TOKEN` may remain temporarily for narrowly scoped legacy read-only operator endpoints during migration, but it must not authorize identity administration, key lifecycle changes, policy decisions, or manufacture a reviewer principal. It should eventually be retired or reduced to a tightly controlled break-glass read-only mechanism with explicit audit and expiry.

## 11. Test and release gates

### Unit tests
- OIDC claim validation: issuer, audience, authorized party, expiry, nonce, state, PKCE, algorithm rejection, key rotation, malformed claims.
- Stable identity: same `(iss, sub)` resolves to one principal; same email with different subjects does not; same subject from different issuers does not collide.
- Role checks: missing, revoked, suspended, cross-tenant, and forged role claims deny.
- Session: rotation, expiry, logout revocation, principal suspension, CSRF, exact Origin, cookie scope, step-up age and assurance.
- Bootstrap: anonymous first signup cannot obtain any privileged role; bootstrap is single-use and auditable.
- Enrollment: challenge expiry/replay, wrong principal, wrong key proof, key substitution, self-activation, revoked-key reactivation all deny.
- Approval: body actor/reviewer/creator/role spoofing, self-approval, same principal with multiple keys, inactive key, altered digest, replay, rejection, and wrong environment all deny.
- Audit: every role/key/security event has a stable actor, target, reason/evidence reference, timestamp, and integrity linkage.

### Integration and race tests
- Run SQLite and PostgreSQL integration suites.
- Race role revocation against a policy decision and key revocation against approval submission; define transaction serialization and assert no approval succeeds after a revocation that wins the serialization order.
- Test OIDC provider outage and invalid JWKS/key-rotation states.
- Test complete login -> session -> step-up -> enrollment -> independent activation -> signed decision -> audit retrieval.
- Test backup/restore for principals, external identity bindings, roles, sessions (sessions should be invalidated or deliberately restored by documented policy), reviewer keys, lifecycle events, decisions, and replay constraints.
- Test migration from the current schema without changing existing customer identity/session semantics.

### Production release gate
Production policy approval remains disabled until all of the following are true:
1. OIDC provider and issuer configuration are selected after cost, security, and operational review.
2. Two independent humans are enrolled and verified out of band.
3. Separate reviewer key is enrolled, activated, and tested for each reviewer.
4. Authenticated API boundary and all negative/race tests pass on PostgreSQL.
5. Signed rejection and audit behavior are complete.
6. Database permissions/triggers and independent audit export are reviewed and tested.
7. Backup/restore and migration rehearsal pass.
8. Independent security review is complete.
9. Project owner explicitly approves the production release gate.

No risk threshold is selected or approved by this document. No production policy is approved. No live trading or transaction execution is authorized.

## 12. Implementation sequence

1. Add a dedicated BTC security principal/role model and immutable role-grant/revocation audit events, reusing the existing external identity mapping where safe.
2. Implement a vendor-neutral OIDC verifier/client adapter with fixed issuer allowlist, Authorization Code + PKCE, claim validation, and deterministic test provider.
3. Implement separate admin opaque sessions, logout, CSRF/origin protections, session rotation, and step-up assurance mapping.
4. Implement permission dependencies and authenticated principal derivation; keep the approval registry inaccessible from public routes until this layer is complete.
5. Implement reviewer-key enrollment challenge/proof-of-possession and separate activation workflow.
6. Bind the authenticated reviewer principal to the existing signed approval payload and storage transaction; implement signed rejection persistence.
7. Add PostgreSQL concurrency, migration, backup/restore, and security tests; update docs with exact CI evidence.
8. Perform provider selection and operational enrollment only after the implementation has passed review.

## 13. Open decisions deliberately deferred

- OIDC vendor: compare managed and self-hosted options only after requirements and total operating cost are known. Do not hard-code a vendor into domain/storage code.
- Exact IdP assurance claim and step-up max age: set only after provider selection and integration tests.
- Bootstrap operator channel and recovery custody: define for the actual deployment environment before production.
- Whether selected high-impact policy changes require two reviewers rather than one: begin with one independent reviewer plus one author; raise the threshold only through a documented risk decision.
- External audit destination and database role/trigger design: decide based on the actual PostgreSQL deployment and backup model.

These deferred decisions do not block vendor-neutral domain modeling or deterministic test design, but they do block production activation.
