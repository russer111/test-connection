# BTC Administration OIDC Authorization-Code and Callback Implementation Plan

Status: repository audit and implementation plan only. No login routes, provider network calls, token exchange, cookie issuance, or changes to existing admin authentication are introduced by this document.

Audit baseline: branch `feature/btc-paper-valuation-history`, commit `7b6133c7ac085a1244ee15081d161b32778d5082` (2026-12-22).

## 1. Findings from the current application

- `src/bot/api.py` creates the FastAPI application and owns the currently mounted HTTP routes.
- The current public API is described as read-only. The mounted `/v1/admin/*` routes are currently protected by the local `require_admin_token` dependency, which reads `ADMIN_API_TOKEN` and expects a Bearer token. It is not OIDC and is not an identity-bound administrative session.
- The existing `customer_session_dependency` in `src/bot/customer_auth.py` is explicitly not mounted by the current public API. It uses tenant-scoped customer sessions and must not be reused for global BTC administration.
- There is no mounted OIDC authorization-start or callback route in `api.py`.
- `BtcOidcProviderConfig` is a validated static configuration object. It does not currently provide a complete discovery/authorization/token-endpoint transport or select a production identity provider.
- `BtcOidcLoginTransactionRepository` is a storage primitive. It creates state, nonce, browser binding and PKCE values, persists hashes, encrypts the PKCE verifier, and atomically consumes a matching transaction. It does not parse HTTP callbacks or exchange authorization codes.
- `BtcOidcIdTokenVerifier` verifies an ID token against the configured issuer/client ID and trusted JWKS cache. It does not perform discovery, code exchange, user resolution or session creation.
- `BtcSecurityIdentityResolver` maps an already verified exact issuer + subject pair to an existing active `PortalUser`; it does not provision or link users.
- `BtcAdminSessionRepository` creates and resolves separate opaque administrative sessions, storing only token and CSRF hashes. Session creation requires an existing exact identity binding and active user.
- `BtcSecurityAuthorization` handles role mutations transactionally; it is not an HTTP authentication dependency.

## 2. Non-negotiable boundary

Do not connect callback handling directly to the customer login flow, tenant membership roles, `ADMIN_API_TOKEN`, or request-supplied identity/role values. OIDC is only an authentication mechanism. A successful login must resolve an already provisioned exact `(issuer, subject)` identity and then create a short-lived global BTC admin session. It must not grant roles or auto-create users.

No OIDC login can authorize exchange orders, wallet access, transaction signing, withdrawals, or transaction broadcast. The Android APK remains an untrusted thin client; all provider secrets, token validation, session creation, authorization and data access stay server-side.

## 3. Proposed route and service boundaries

Keep HTTP orchestration out of storage and cryptographic primitives. Implement a dedicated service module (proposed name `btc_security_oidc_login.py`) with injected dependencies:
- one immutable operator-selected provider configuration/registry entry;
- the transaction repository and its versioned encryption keyring;
- a provider metadata/endpoint client whose URLs are derived only from trusted configuration and whose network behavior is independently hardened;
- the existing ID-token verifier;
- the exact identity resolver;
- the admin-session repository;
- an explicit callback Origin/Host policy and cookie policy.

Proposed routes, subject to a separate route review:
- `GET /v1/admin/auth/oidc/start`: fixed provider selected by server configuration; create one-time transaction; set a short-lived Secure + HttpOnly + SameSite=Strict browser-binding cookie; redirect only to the configured authorization endpoint.
- `GET /v1/admin/auth/oidc/callback`: strictly parse query parameters; reject duplicate or conflicting parameters; validate optional/required authorization-response issuer; require the browser-binding cookie; atomically consume state + browser binding before any code exchange; exchange the code once using the exact redirect URI and PKCE verifier; verify the ID token and transaction nonce; resolve the pre-provisioned principal; create the admin session; rotate/set the admin session cookie; clear the temporary binding cookie; redirect only to a fixed same-origin destination.
- `POST /v1/admin/auth/logout`: revoke the current server-side admin session, validate Origin and CSRF, and clear the session cookie.

The exact route prefix, callback method, response mode, redirect destination and cookie names must be fixed in provider/server configuration and documented before implementation. Do not accept provider ID, issuer, authorization endpoint, token endpoint, JWKS URL, callback URI or post-login URL from request parameters.

## 4. Callback ordering and failure behavior

1. Enforce HTTPS deployment and trusted Host/forwarded-header handling at the ingress boundary. Do not infer the public callback URL from arbitrary forwarded headers.
2. Bound request bytes, parameter count and every parameter length. Reject duplicate `state`, `code`, `error`, and `iss`; reject both/neither code and error; never log raw query strings.
3. For an error response, consume the matching transaction where possible, clear the temporary browser-binding cookie and return a generic failure. Do not reveal provider details or restore a consumed transaction.
4. For a success response, atomically consume state + browser binding before token exchange. Require the consumed transaction's provider ID and exact redirect URI to match the currently loaded immutable provider configuration.
5. Exchange the code exactly once at the configured token endpoint using the exact redirect URI and decrypted PKCE verifier. Use bounded HTTPS transport, strict content-type/JSON/response-size checks and no blind retry of a possibly consumed code.
6. Verify the ID token with the existing strict verifier and the consumed nonce hash. Do not trust unverified claims for identity, authorization, logging or routing.
7. Resolve exact issuer + subject to an existing active principal. Unknown identity is denied; no email-based matching, auto-provisioning or linking.
8. Validate provider assurance requirements (`auth_time`, `acr`, `amr`) using an explicit provider-specific policy before issuing a session. The current verifier result must be inspected to confirm which assurance claims are validated and exposed; do not assume presence implies assurance.
9. Create a global admin session only after all prior checks succeed. Set only opaque random session and CSRF cookie values; database stores hashes. The session cookie is Secure, HttpOnly, SameSite=Strict and scoped to `/v1/admin`; CSRF handling and exact HTTPS Origin checks apply to unsafe browser requests.
10. Clear temporary cookies on all terminal paths. Use generic client errors and never log codes, tokens, PKCE verifier, browser binding, cookies or secrets.

## 5. Existing admin routes: migration is a separate release decision

The current `/v1/admin/*` routes use `ADMIN_API_TOKEN` Bearer authentication. Do not silently remove or weaken this protection as part of the first callback implementation.

Before switching those routes to OIDC sessions:
- inventory every mounted admin route and classify required roles and read/write behavior;
- add a dedicated admin-session dependency that reads only the dedicated admin cookie and resolves it through `BtcAdminSessionRepository`;
- apply exact Origin + double-submit CSRF validation to unsafe browser requests;
- re-check active user and effective BTC roles on every request, with no role cache in the first version;
- define a controlled migration/rollback window for the existing Bearer-token path, including whether it remains disabled, break-glass-only or temporarily dual-gated;
- ensure no endpoint accidentally accepts both customer and admin credentials;
- add tests proving unauthenticated, customer-session-only, revoked-session, suspended-user, unknown-role and CSRF-invalid requests are rejected.

The first OIDC callback milestone must not claim that existing admin endpoints have been migrated. The legacy Bearer-token dependency remains a separate known limitation until explicitly replaced under a reviewed rollout.

## 6. Required test matrix before enabling routes

- Start route uses only the configured provider and exact callback URI; no request-controlled endpoint or redirect.
- Browser binding cookie attributes, transaction binding, expiry, replay and cross-browser rejection.
- Duplicate/missing/oversized/malformed callback parameters and code+error ambiguity.
- State mismatch, missing/incorrect browser cookie, expired/consumed transaction and concurrent replay.
- Provider issuer mismatch, token endpoint redirect, non-200, wrong content type, malformed/oversized JSON, missing ID token and timeout.
- PKCE mismatch, nonce mismatch, bad signature, disallowed algorithm, unknown key, wrong issuer/audience/azp and expired/future token.
- Missing/weak assurance claims according to the provider profile.
- Unknown identity, suspended/deleted user and exact issuer/subject mismatch.
- Session cookie rotation, token hash persistence, CSRF, Origin, logout revocation and session expiry.
- PostgreSQL concurrency behavior for transaction consumption and session issuance.
- No secrets or authentication artifacts in logs or error responses.
- All existing public API, customer-auth and admin-token tests remain green.

## 7. Implementation sequence

1. Finish an explicit provider-profile decision: issuer, discovery URL, authorization/token endpoints, callback URI, client-auth method, assurance requirements and secret-manager reference. No production provider is currently selected.
2. Inspect the complete verifier result contract and session/cookie helper conventions; define missing assurance validation before callback coding.
3. Implement a bounded trusted metadata/token-endpoint transport. The isolated pinned token-endpoint HTTPS POST transport now exists in `src/bot/btc_security_oidc_token_transport.py`; it is not wired to a provider or login flow. Discovery/metadata transport and strict token-response parsing remain separate work. Do not reuse the legacy `src/bot/oidc.py` HTTPX JWKS fetcher as the new production transport.
4. Implement and test a provider-neutral authorization-code login service with injected dependencies. The orchestration service now exists in `src/bot/btc_security_oidc_login.py` and has deterministic tests; it still depends on a provider-bound code-exchange adapter that has not been implemented.
5. Add start/callback/logout routes behind an explicit disabled-by-default feature gate and fail readiness closed if enabled configuration is incomplete.
6. Test the routes with deterministic local HTTPS provider fixtures and PostgreSQL concurrency tests.
7. Separately review and migrate existing `/v1/admin/*` route dependencies; only then consider enabling browser OIDC administration.
8. Document operational key rotation, incident response, bootstrap, rollback and monitoring before production enablement.

## 8. Current status

Implemented primitives and isolated components now include provider configuration, strict JWT validation, pinned HTTPS JWKS retrieval/cache, a separate pinned HTTPS token-endpoint POST transport, single-use login transactions, provider-neutral authorization-code login orchestration with explicit `auth_time` / `acr` / `amr` checks, exact identity resolution and opaque admin sessions.

The token-endpoint transport is documented in `docs/BTC_OIDC_TOKEN_ENDPOINT_TRANSPORT_SECURITY_DESIGN.md`. It validates one exact configured HTTPS URI, uses the pinned resolver, disables proxies/redirects/retries, bounds form and response bodies, and enforces finite timeouts. A separate strict response parser (`src/bot/btc_security_oidc_token_response.py`) rejects duplicate JSON members, malformed/non-standard JSON, unexpected fields, invalid token types, scope mismatch, invalid expiry and oversized values. It returns only the ID-token candidate and non-secret metadata; access tokens are discarded. A provider-bound exchange adapter (`src/bot/btc_security_oidc_exchange.py`) now binds the provider, endpoint policy, transport and parser; it supports public-client and client_secret_basic profiles using a server-side secret-resolver interface, calls the transport exactly once, and returns only the ID-token candidate. private_key_jwt remains fail-closed pending a separately reviewed assertion signer. These components are tested in isolation but are not yet configured with a selected live provider or mounted in an HTTP login route.

The login orchestration service consumes the transaction once, calls an injected code exchanger exactly once, verifies the ID token and nonce, enforces an explicit provider assurance policy, resolves only an existing exact issuer+subject identity, and creates a separate admin session. It adds no routes and does not change current admin authentication.

Still not implemented: provider discovery/metadata transport, a provider-bound code-exchange adapter, strict token-response JSON parser, provider-specific credential/assertion integration, callback HTTP parameter parsing, start/callback/logout routes, browser cookies, CSRF/Origin middleware, admin-session HTTP dependency, and migration of current Bearer-protected admin endpoints. No production identity provider, live credentials, routes, or authentication are enabled. Existing `ADMIN_API_TOKEN` protection remains unchanged.


The provider-bound exchanger now requires the token endpoint URI and host allowlist to be present in the immutable provider profile and exactly match the transport policy. This closes the configuration gap between the provider identity/JWKS profile and the token POST destination. An incomplete provider profile can still be used for validation-only tests but cannot be used for code exchange.
