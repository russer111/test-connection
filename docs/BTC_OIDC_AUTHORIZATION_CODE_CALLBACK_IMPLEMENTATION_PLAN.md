# BTC Administration OIDC Authorization-Code and Callback Implementation Plan

Status: implementation plan plus implementation audit. The isolated OIDC HTTP adapter and fake-provider route tests now exist. The default application still mounts no OIDC routes: route mounting requires an explicit injected dependency bundle and an enabled deployment policy. No production provider profile, live credentials, or changes to existing admin authentication are configured.

Audit baseline: branch `feature/btc-paper-valuation-history`, commit `03b64fa245caf0c45f0d3396e34b160b0be1a0b8` (2026-12-22). CI #2143 passed on this exact commit.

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

The exact route prefix, callback method, response mode, redirect destination and cookie names must be fixed in provider/server configuration and documented before implementation. Do not accept provider ID, issuer, authorization endpoint, token endpoint, JWKS URL, callback URI or post-login URL from request parameters. Important cookie nuance: because the planned callback is a cross-site top-level GET navigation from the identity provider, the short-lived browser-binding cookie cannot simply inherit SameSite=Strict; browsers generally withhold Strict cookies on that navigation. For a query-mode GET callback, evaluate a narrowly scoped SameSite=Lax; Secure; HttpOnly binding cookie and test real browser behavior. The final admin session cookie can use SameSite=Strict. Do not switch to form_post unless its cross-site cookie and CSRF model is separately designed.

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

The first OIDC callback milestone must not claim that existing admin endpoints have been migrated. The current audit found eight /v1/admin/* endpoints protected by the nested require_admin_token dependency in create_app: /v1/admin/hyperliquid/collection-cycles, /v1/admin/hyperliquid/accounts/{account}/reconciliation-runs, /v1/admin/notifications/outbox, /v1/admin/risk/events, /v1/admin/paper/portfolios, /v1/admin/paper/portfolios/{strategy_id}, /v1/admin/paper/portfolios/{strategy_id}/equity, and /v1/admin/paper/observer/{run_id}. All eight continue to require ADMIN_API_TOKEN Bearer auth. Do not change them as part of the login-route milestone.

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
2. Completed: inspected the verifier result, transaction repository, session repository and cookie helpers. The verifier exposes validated auth_time, acr and amr; the login-completion service enforces an explicit provider assurance policy. The existing cookie helpers in session_security.py are customer-specific (thor_session, thor_csrf, /v1/customer) and are coupled to PortalSessionRepository; they must not be reused for BTC admin sessions. Implement dedicated admin cookie/dependency helpers.
3. Implement a bounded trusted metadata/token-endpoint transport. The isolated pinned token-endpoint HTTPS POST transport now exists in `src/bot/btc_security_oidc_token_transport.py`; it is not wired to a provider or login flow. Discovery/metadata transport and strict token-response parsing remain separate work. Do not reuse the legacy `src/bot/oidc.py` HTTPX JWKS fetcher as the new production transport.
4. Completed: src/bot/btc_security_oidc_login.py implements provider-neutral authorization-code completion with one-time transaction consumption, exactly one code exchange, ID-token/nonce verification, explicit assurance checks, exact existing identity resolution and separate admin session creation. The provider-bound exchanger and strict response parser also exist and are integrated in deterministic tests.
5. Add start/callback/logout routes behind an explicit disabled-by-default feature gate and fail readiness closed if enabled configuration is incomplete.
6. Test the routes with deterministic local HTTPS provider fixtures and PostgreSQL concurrency tests.
7. Separately review and migrate existing `/v1/admin/*` route dependencies; only then consider enabling browser OIDC administration.
8. Document operational key rotation, incident response, bootstrap, rollback and monitoring before production enablement.

## 8. Current status

Implemented primitives and isolated components now include provider configuration, strict JWT validation, pinned HTTPS JWKS retrieval/cache, a separate pinned HTTPS token-endpoint POST transport, single-use login transactions, provider-neutral authorization-code login orchestration with explicit `auth_time` / `acr` / `amr` checks, exact identity resolution and opaque admin sessions.

The token-endpoint transport is documented in `docs/BTC_OIDC_TOKEN_ENDPOINT_TRANSPORT_SECURITY_DESIGN.md`. It validates one exact configured HTTPS URI, uses the pinned resolver, disables proxies/redirects/retries, bounds form and response bodies, and enforces finite timeouts. A separate strict response parser (`src/bot/btc_security_oidc_token_response.py`) rejects duplicate JSON members, malformed/non-standard JSON, unexpected fields, invalid token types, scope mismatch, invalid expiry and oversized values. It returns only the ID-token candidate and non-secret metadata; access tokens are discarded. A provider-bound exchange adapter (`src/bot/btc_security_oidc_exchange.py`) now binds the provider, endpoint policy, transport and parser; it supports public-client and client_secret_basic profiles using a server-side secret-resolver interface, calls the transport exactly once, and returns only the ID-token candidate. private_key_jwt remains fail-closed pending a separately reviewed assertion signer. These components are tested in isolation but are not yet configured with a selected live provider or mounted in an HTTP login route.

The login orchestration service consumes the transaction once, calls an injected code exchanger exactly once, verifies the ID token and nonce, enforces an explicit provider assurance policy, resolves only an existing exact issuer+subject identity, and creates a separate admin session. It adds no routes and does not change current admin authentication.

Still not implemented: provider discovery/metadata transport; selection and approval of a real provider profile; callback HTTP parameter parsing and authorization URL construction are now implemented as isolated primitives; start/callback/logout routes; browser cookies and admin-session HTTP dependency are implemented as isolated helpers but not wired into routes; role-based route authorization; and migration of current Bearer-protected admin endpoints. No production identity provider, live credentials, routes, or authentication are enabled. Existing ADMIN_API_TOKEN protection remains unchanged.


The provider-bound exchanger now requires the token endpoint URI and host allowlist to be present in the immutable provider profile and exactly match the transport policy. This closes the configuration gap between the provider identity/JWKS profile and the token POST destination. An incomplete provider profile can still be used for validation-only tests but cannot be used for code exchange.


## 9. Focused HTTP/API audit (2026-12-22)

- create_app() in src/bot/api.py is the route composition point. Its require_admin_token dependency is nested inside the factory and reads ADMIN_API_TOKEN; it is not an OIDC session dependency.
- Exactly eight existing admin endpoints were found in the current API source and all still use Depends(require_admin_token). Their paths are enumerated in section 5. No existing endpoint was changed during this audit.
- BtcAdminSessionRepository.resolve_session() already checks session hash, expiry, revocation, active PortalUser, and the exact persisted issuer+subject binding. verify_csrf() verifies the CSRF token hash. It does not derive effective BTC roles.
- BtcSecurityRoleRegistry.effective_roles() re-derives the append-only role history and validates its hash chain. A future admin dependency must call this for each request in the first release (no role cache) and enforce an explicit route-to-role matrix. Session validity alone must not imply authorization.
- BtcSecurityAuthorization.change_role() performs actor/target locking and re-checks the actor's current security_admin role transactionally. Keep this service boundary; HTTP actor IDs must come only from the verified admin session.
- The existing browser helpers in src/bot/session_security.py are specifically coupled to customer session types, cookie names thor_session / thor_csrf, and path /v1/customer. customer_session_dependency is tenant-scoped. Neither should be reused for the global BTC admin session. A separate admin dependency must read only its dedicated cookie, resolve through BtcAdminSessionRepository, and validate exact HTTPS Origin plus double-submit CSRF on unsafe requests.
- The admin session repository enforces a 5-minute to 8-hour TTL. The login-completion service currently defaults to 30 minutes, which is within bounds. The HTTP layer must set cookie Max-Age from the returned expiry and use matching secure cookie attributes on set/clear.
- The proposed OIDC temporary browser-binding cookie needs a distinct policy from the final admin session cookie: for a top-level GET callback, test and use an appropriately scoped Lax cookie rather than assuming Strict will be sent. Final admin session and CSRF cookies can remain Strict. Cookie paths must be deliberately chosen so the temporary binding is available to the callback but not unnecessarily sent to unrelated routes.
- Before adding any routes, inspect and decide the reverse-proxy HTTPS/Host trust configuration. Never construct callback URLs from arbitrary Host or X-Forwarded-* request headers. All post-login redirects must be fixed same-origin destinations, not request-controlled URLs.

### Next implementation slice

1. Add a dedicated admin HTTP security module with fixed cookie constants/policies, cookie set/clear helpers, exact Origin validation, CSRF validation and a dependency factory over BtcAdminSessionRepository + BtcSecurityRoleRegistry.
2. Add unit tests for active/revoked/expired/suspended sessions, exact identity-binding removal, role revocation taking effect on the next request, customer-cookie rejection, missing/foreign Origin, CSRF mismatch, and cookie attributes.
3. Separately implement a strict callback query parser (duplicate-key rejection, parameter count/size caps, mutually exclusive code/error, issuer checks) and a fixed authorization URL builder.
4. Only after those pieces pass CI, add start/callback/logout routes behind an explicit disabled-by-default feature gate. Do not mount them as an implicit replacement for the existing Bearer-token dependency.

## 10. Dedicated admin HTTP security and callback primitives (2026-12-22)

- Added `src/bot/btc_security_admin_http.py`: dedicated `btc_admin_session`, `btc_admin_csrf`, and callback-only `btc_admin_oidc_binding` cookie helpers; fixed Secure/HttpOnly/SameSite/path policies; strict HTTPS Origin allowlist; double-submit CSRF validation; and a FastAPI dependency factory that resolves only the dedicated admin cookie and re-derives the principal's current append-only BTC roles on every request.
- The module is not mounted. It does not replace `ADMIN_API_TOKEN`, customer authentication or any existing route. Each future route must supply a non-empty fixed role requirement.
- Added `tests/test_btc_security_admin_http.py` for cookie flags/scope/clearing, invalid lifetimes, customer-cookie/Bearer isolation, role re-evaluation/revocation, missing/foreign Origin, CSRF mismatch, and fail-closed role-history errors.
- Added `authorization_uri`, `authorization_endpoint_allowed_hosts` and `require_authorization_response_iss` to the immutable provider profile. Authorization endpoint host must match its exact operator allowlist; endpoint query/fragment/credentials and non-HTTPS forms are rejected.
- Added `src/bot/btc_security_oidc_authorization.py`: strict raw-query parser with byte/parameter bounds, malformed-percent and control-character rejection, duplicate/unknown parameter rejection, mutually exclusive code/error, bounded state/code/error fields and exact configured issuer comparison. Authorization errors are represented only by a generic error code; descriptions/URIs are never followed or surfaced.
- The same module builds a fixed authorization URL using only the immutable configured endpoint/client/callback/scopes and the transaction's state, nonce and S256 PKCE challenge. It fixes `response_type=code` and `response_mode=query`; it accepts no request-supplied endpoint or post-login URL.
- Added `tests/test_btc_security_oidc_authorization.py` and extended provider profile validation tests.
- CI must pass on the exact current branch HEAD before this slice is considered verified. These are isolated primitives only: no routes, discovery, live provider, or production login have been enabled.


## 11. Route-wiring integration audit (2026-12-22)

The CI-passing callback/parser and admin HTTP primitives have now been reviewed against the live API composition and transaction repository interfaces. This section records the safe integration boundary before any route is added.

- `create_app()` constructs or accepts a `MarketStore`; its `sessions` attribute is the existing `async_sessionmaker` used by the security repositories. The factory currently has no typed OIDC/admin-security dependency bundle. Route wiring should therefore use explicit optional dependency injection (or a dedicated immutable bundle), not instantiate secret-bearing providers implicitly from arbitrary environment strings during import.
- `BtcOidcLoginTransactionRepository.create()` requires a fixed configured `provider_id` and exact HTTPS `redirect_uri`, returns one-time state/nonce/browser-binding values plus the S256 challenge, and persists only hashes plus encrypted PKCE verifier. The temporary browser-binding cookie expiry must be derived from the returned `expires_at`; never log or serialize the returned secrets.
- Callback handling must pass the raw ASGI query bytes to the strict parser, not rely on a framework-decoded query mapping that may collapse duplicate parameters. The callback then supplies the exact state and binding cookie to the login-completion service; the transaction repository atomically consumes before the single token-exchange attempt.
- The current API has exactly eight `/v1/admin/*` endpoints. Every one still uses the nested `require_admin_token` dependency and the existing `ADMIN_API_TOKEN` Bearer contract. Keep those routes untouched. Any first OIDC browser routes must live in a separate, explicitly named authentication namespace and must not silently grant cookie access to the existing endpoints.
- `MarketStore.sessions` is available for repositories, but a route must not be enabled merely because storage exists. It also requires a complete, operator-approved provider profile, assurance policy, JWKS/token transports, secret resolver where applicable, identity registry, role registry, trusted public origin and reverse-proxy policy. Missing or partial configuration must leave the feature unavailable, not degrade to a weaker mode.
- The callback URL and redirect origin must come from fixed deployment configuration. Do not derive either from Host, X-Forwarded-Host, X-Forwarded-Proto, request parameters or arbitrary return-to values. Before redirect responses are added, the deployment's trusted-proxy/HTTPS termination contract must be specified and tested.
- The first route-wiring change must remain disabled by default and use injected fake provider/transport components in integration tests. It must test start, callback success, provider error, duplicate/malformed query, missing or mismatched binding cookie, transaction replay, exchange failure, identity not provisioned, assurance failure, cookie clearing on every terminal callback path, logout revocation, and exact fixed redirect behavior. No live provider credentials or production login are part of that change.
- The existing admin endpoints are currently read-only GET routes. Their future role requirements must be explicit per route; any future unsafe admin methods must pass the dedicated Origin and CSRF checks. Session validity alone never implies a role.

**Current decision (updated 2026-12-22):** the disabled-by-default dependency-injected route adapter and initial fake-provider route tests have been added. `create_app()` mounts no OIDC routes unless a complete dependency bundle is explicitly supplied and its immutable deployment policy is enabled. Existing Bearer admin access, customer auth, trading logic and Paper Trading remain unchanged.

Trusted ingress prerequisite: `docs/BTC_OIDC_TRUSTED_PROXY_PUBLIC_ORIGIN_CONTRACT.md` now records the current Compose exposure finding and the required canonical-origin, reverse-proxy, forwarded-header, Host, Origin, cookie and negative-test contract. The repository currently has no configured TLS ingress; this document does not imply one is deployed.


## 12. Initial disabled-by-default HTTP adapter (2026-12-22)

- Added `src/bot/btc_security_oidc_http.py` with an immutable `BtcOidcHttpDependencies` bundle and `create_btc_oidc_http_router()`. Missing dependencies or `enabled=False` returns an empty router; incomplete or mismatched provider/exchanger/verifier/assurance dependencies are rejected.
- `create_app()` now accepts only an explicit optional `oidc_http_dependencies` argument. The default application leaves all OIDC routes absent. No provider, keys, secrets, database repositories or environment-derived endpoints are silently created by the module.
- Fixed routes: `GET /v1/admin/auth/oidc/start`, `GET /v1/admin/auth/oidc/callback`, and `POST /v1/admin/auth/oidc/logout`. Start uses only the injected provider and configured callback. Callback passes raw ASGI query bytes to the strict parser and redirects only to the fixed local `/` portal destination. Provider error callbacks burn the matching browser-bound transaction where possible. Temporary callback cookies are cleared on terminal callback paths.
- The temporary cookie is Secure, HttpOnly, SameSite=Lax and callback-path scoped; final admin cookies remain Secure with the session cookie HttpOnly, SameSite=Strict and scoped to `/v1/admin`. Logout checks the configured exact Origin, double-submit CSRF, resolves the server-side session, revokes it, and clears both final cookies.
- The adapter checks the ASGI peer address against the explicitly configured trusted proxy CIDRs and does not read or trust arbitrary Host or X-Forwarded-* headers. This check is an additional fail-closed guard; deployment must still implement the documented TLS termination and trusted-proxy contract correctly.
- Added `tests/test_btc_security_oidc_http.py` covering default/disabled route absence, explicit app/router injection, fixed authorization/callback/post-login destinations, callback duplicate rejection, provider error transaction consumption, successful fake-provider completion, missing/mismatched browser binding, transaction replay, exchange failure, unprovisioned identity, weak assurance, cookie issuance/clearing, logout CSRF/Origin/revocation and untrusted ingress rejection.
- This is not a production-ready login release. The HTTP tests use deterministic fakes to verify route orchestration; they do not replace integration tests with the actual SQL repositories. Still required before any enablement: PostgreSQL concurrency/replay tests through the HTTP boundary using the real transaction/session repositories; production-like TLS/reverse-proxy integration; explicit readiness failure on incomplete enabled configuration; access-log redaction for callback query parameters at the ASGI server and reverse proxy; and final independent security review.
- No existing admin business endpoint was switched to cookie authentication. All eight existing `/v1/admin/*` endpoints remain on `Depends(require_admin_token)` and the existing `ADMIN_API_TOKEN` Bearer contract. The adapter does not confer business-route roles.
- No production provider profile, secret resolver, token transport instance, encryption keyring, or TLS ingress is configured. Do not enable the feature or represent the portal as having OIDC login until those operational dependencies and the remaining tests are complete.


### CI confirmation for the initial adapter

CI #2183 (run ID `51151298773`) completed SUCCESS on exact commit `002d582207f239efe6ec8811aed95d89f32c3201` (2026-12-22). Results: 1,474 tests passed; Ruff passed; shell syntax, portal JavaScript, encrypted backup/isolated restore, Docker Compose validation, isolated DEMO build/smoke and full Compose build/smoke all passed. This is repository CI evidence only. It does not configure or enable a production identity provider, trusted TLS ingress, secrets, or admin business-route cookie authentication.


## 13. PostgreSQL-backed HTTP integration coverage (2026-12-22)

- Added `tests/test_btc_security_oidc_http_postgres.py` using isolated per-test PostgreSQL schemas and the real `BtcOidcLoginTransactionRepository`, `BtcAdminSessionRepository`, and `BtcSecurityIdentityResolver` behind the FastAPI OIDC routes.
- Coverage includes atomic one-winner transaction consumption under concurrent requests, successful HTTP callback through the real SQL repositories, one-time code exchange, session resolution and logout revocation, callback replay rejection, and single-winner concurrent session revocation.
- CI #2187 (run ID `51152979341`, head `a2b974a423bb6a2c0065a4da3a100106692f76cf`) exposed a PostgreSQL test-fixture defect: SQLAlchemy emitted the external-identity insert before the referenced portal-user insert because the fixture added both rows without an explicit flush. The fixture now flushes the parent user before inserting its identity. The same test now targets the actual mounted logout route `/v1/admin/auth/oidc/logout`.
- The initial PostgreSQL HTTP tests use a dedicated schema and tear it down in `finally`; they do not run migrations against or mutate a shared application schema. CI provides an isolated PostgreSQL 16 service through `TEST_DATABASE_URL`.
- The fix is committed in `8eab45d132be58b7735669e0d4eb52939c18fd3f`. A new CI run on the latest branch head must complete successfully before this integration slice is considered verified.

Remaining before any OIDC enablement: real production-like TLS/reverse-proxy tests, access-log redaction verification for callback query parameters, operator-approved provider/key/secret configuration, and independent security review. Default app remains without OIDC routes; existing Bearer admin business endpoints remain unchanged.



## 14. Host-header enforcement follow-up (2026-12-22)

A post-PostgreSQL-integration security review found that the route adapter checked the ASGI peer against trusted proxy CIDRs but did not independently enforce the documented actual-Host allowlist. Callback and post-login destinations were already fixed and were not derived from Host; nevertheless, the application-level Host check was required by the ingress contract.

- Added strict actual `Host` authority validation against the configured `public_origin` hostname on OIDC start, callback and logout routes.
- Rejects absent/malformed Host, userinfo, trailing-dot hostnames, non-default ports and foreign hostnames. Does not read `Forwarded` or `X-Forwarded-Host`.
- Added parameterized route tests proving a foreign Host is rejected before transaction creation, code exchange or session revocation.
- Updated `docs/BTC_OIDC_TRUSTED_PROXY_PUBLIC_ORIGIN_CONTRACT.md`.
- Code/test commits: `b9e7f21`, `c66114d`, `f4c9f83`; contract documentation commit: `e3e540b`.

These changes require a fresh CI run on the final updated branch head. The PostgreSQL-backed integration suite previously passed CI #2190 on `bd89cef`; that result does not verify these new Host-enforcement changes. Production TLS ingress, access-log redaction and independent security review remain outstanding. OIDC remains disabled by default.


## 15. Callback access-log mitigation and CI verification (2026-12-22)

The callback query contains one-time authorization `code` and `state` values. The Dockerfile now starts Uvicorn with `--no-access-log` so its default access logger cannot persist raw request targets. Do not re-enable that logger unless a query-safe access-log implementation and regression tests are introduced. This is only an application-container mitigation: any future reverse proxy, load balancer, CDN, or platform ingress must independently redact or omit callback query strings.

- Commit `3d9c077e881daf1de785c33b6d6664d11a496ed1` applies the Uvicorn setting.
- CI #2198 (run `51157687240`) completed SUCCESS on branch HEAD `faae9f7d89522358c0dc80b3164ede6ff24f4360`, which includes the Dockerfile change.
- Test result: **1,480 passed, 2 warnings**; Ruff passed.
- All 18 job steps passed, including SQLite/PostgreSQL tests, shell and portal syntax, encrypted backup/restore, Docker Compose validation, isolated DEMO smoke test, and full Compose build/smoke test.
- The two warnings are Starlette's deprecated httpx TestClient integration and a short HMAC test key warning; neither failed CI. They remain cleanup items.
- CI #2197 for the code-only commit was cancelled when the subsequent documentation push triggered the newer run; #2198 is the successful full run on the final HEAD.
- Still outstanding before OIDC enablement: real TLS/reverse-proxy tests; verify query redaction/omission at every ingress/logging layer; production provider, secret/key management and assurance approval; independent security review. OIDC remains disabled by default.
