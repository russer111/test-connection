# BTC Administration — Trusted OIDC Provider Adapter Specification

Status: design baseline for implementation and security testing. No production identity provider is selected or enabled by this document.

This specification defines the trust boundary between an external OpenID Connect (OIDC) identity provider and the BTC administration session system. It is provider-neutral. A provider may be added only through explicit, reviewed server-side configuration and deterministic integration tests.

## 1. Security objective and non-goals

The adapter must establish that an authentication response belongs to one configured issuer, is intended for this exact application/client, is fresh, is bound to the browser's one-time login transaction, and represents an identity already provisioned in the portal.

The adapter may then resolve the exact issuer/subject pair to an existing active portal principal and request creation of a short-lived administrative session. Role authorization remains a separate server-side decision.

This specification does not:
- select or endorse an identity provider;
- create users, administrators, reviewers, or reviewer signing keys;
- infer identity from email, display name, provider group, or unverified profile data;
- mount administrative routes or enable production authentication;
- authorize BTC policy approval, trading, wallet operations, or transaction execution.

The public Android APK is never an OIDC trust boundary. Provider secrets, token validation, session issuance, authorization, databases, and keys remain server-side.

## 2. Trust configuration

Each provider is a named, immutable-at-runtime configuration record provisioned by an operator. Requests must never select an issuer, discovery URL, JWKS URL, client ID, callback URI, algorithm, or provider configuration.

Required fields:
- `provider_id`: stable local identifier matching the transaction repository's provider identifier rules;
- `issuer`: exact configured issuer identifier, including path and trailing-slash semantics;
- `client_id`: exact relying-party client identifier;
- `discovery_url`: trusted HTTPS discovery URL configured by the operator, or a deterministic URL derived from the configured issuer according to OIDC discovery rules;
- `callback_uris`: finite set of exact HTTPS callback URIs;
- `allowed_signing_algorithms`: explicit non-empty allowlist of algorithms supported by the provider integration;
- `jwks_uri_policy`: trusted JWKS host/URL policy;
- `clock_skew_seconds`: small bounded value, default 60 seconds, maximum 120 seconds;
- `connect_timeout_seconds` and `read_timeout_seconds`: finite, bounded network timeouts;
- `max_response_bytes`: finite upper bound for discovery/JWKS/token responses;
- `client_authentication_method`: explicit provider-supported token-endpoint authentication method;
- `client_secret_reference`: optional reference to server-side secret manager, never the secret value in ordinary config;
- `required_scopes`: minimum scopes, normally `openid` only unless a reviewed requirement exists;
- `assurance_policy`: explicit mapping of issuer-specific `acr`/`amr` values to allowed administrative assurance levels.

Reject duplicate provider IDs, empty values, malformed URLs, insecure HTTP endpoints, unsupported algorithms, wildcard callback URIs, and ambiguous issuer configuration at startup. Configuration errors must fail startup/readiness closed; do not silently disable individual validation checks.

## 3. Discovery and JWKS trust

- Fetch discovery metadata only from the configured trusted discovery URL over HTTPS.
- Require metadata `issuer` to equal the configured issuer exactly.
- Require authorization, token, and JWKS endpoints to satisfy the configured endpoint policy.
- Never follow redirects to an untrusted host. Prefer rejecting redirects entirely for discovery, JWKS, and token endpoints unless a provider-specific reviewed exception exists.
- Do not permit arbitrary URL fetches from callback parameters, JWT headers, user profile claims, or database values.
- Protect against SSRF: allow only configured provider hosts/endpoints, reject loopback, link-local, private, and otherwise prohibited destinations unless an explicitly reviewed private enterprise IdP requires a narrowly scoped exception.
- Require JWKS responses to be valid JSON within size and key-count limits. Reject malformed key material, duplicate key IDs with conflicting material, unsupported key types/curves, and keys incompatible with the selected algorithm.
- Cache JWKS with bounded freshness. Refresh on an unknown `kid` at most once per bounded interval to handle rotation; do not create an unbounded refresh loop.
- If a signing key is unknown and a trusted refresh cannot resolve it, reject the token. If JWKS is unavailable and no still-valid cached key is usable under the cache policy, fail closed.
- Do not accept a key supplied through JWT `jku`, `x5u`, embedded `jwk`, or any other token-controlled URL/key source.
- Do not log full discovery documents, tokens, authorization codes, or key material.

## 4. Login initiation

The trusted login-start service must:
1. Select a provider only from the server-side allowlisted provider registry.
2. Require an exact callback URI from that provider's configured allowlist.
3. Create a fresh single-use transaction using the existing transaction repository.
4. Generate independent cryptographically random state, nonce, browser-binding secret, and PKCE verifier.
5. Use PKCE method `S256` only.
6. Persist only hashes of state, nonce, and browser binding; encrypt the PKCE verifier with the configured versioned keyring.
7. Bind the browser to the transaction using a short-lived Secure, HttpOnly cookie. The raw browser-binding value must not be exposed to page JavaScript.
8. Redirect only to the configured authorization endpoint with response type `code`, exact client ID, exact redirect URI, scope including `openid`, state, nonce, and PKCE challenge.
9. Use a fixed, reviewed response mode and reject unsupported response modes.
10. Avoid open redirects and never accept a post-login destination URL supplied without strict same-origin/allowlist validation.

The transaction lifetime remains short (currently 1–10 minutes, default 5 minutes). A user must restart login after expiry or any failed/ambiguous transaction.

## 5. Callback parsing and one-time transaction use

Before token exchange:
- Accept only the configured callback path and expected HTTP method.
- Enforce strict request-size and parameter-count limits.
- Reject duplicate `state`, `code`, `error`, `iss`, or other security-relevant parameters rather than choosing first/last values.
- Reject callbacks containing both `code` and `error`, neither value, malformed encodings, empty values, or oversized values.
- Require state and browser-binding cookie; do not fall back to another identity or transaction.
- Atomically consume the transaction using state plus browser binding before proceeding. A failed or ambiguous callback must not restore a consumed transaction.
- Require the transaction's provider ID and exact redirect URI to match the currently loaded trusted provider configuration.
- Do not accept a callback-selected provider or redirect URI.
- If authorization response issuer identification (`iss`) is present, validate it exactly against the configured issuer. If the provider supports issuer identification, require it according to the provider profile.
- Clear the temporary browser-binding cookie on success and failure.

The current transaction repository provides atomic one-time consumption and nonce-hash verification, but it does not implement these HTTP and provider checks. The adapter must supply them.

## 6. Authorization code exchange

- Exchange the code only at the configured token endpoint over HTTPS.
- Use the exact redirect URI used at authorization initiation.
- Supply the decrypted one-time PKCE verifier; require provider-side PKCE verification.
- Authenticate the client using only the explicitly configured provider-supported method. If a client secret is required, retrieve it at runtime from a secret manager and keep it server-side.
- Apply strict timeouts, response-size limits, TLS verification, and bounded retry policy. Do not retry a potentially consumed authorization code blindly.
- Reject non-success responses, malformed JSON, unexpected content types, missing ID token, unexpected token type, and oversized token fields.
- Never log authorization codes, ID/access/refresh tokens, PKCE verifiers, client secrets, or raw callback query strings.
- Do not persist access or refresh tokens unless a separately reviewed feature proves they are required. The initial administration login should not request offline access.

## 7. ID-token validation

Use a maintained JWT/OIDC library with cryptographic verification. Decoding a JWT without signature verification is never sufficient.

Validate all of the following before trusting any claim:
- compact JWT structure and bounded token size;
- signature against a currently trusted JWKS key selected by `kid`;
- algorithm exactly in the configured allowlist; reject `none`, algorithm confusion, and key/algorithm type mismatch;
- exact `iss` match to configured issuer;
- `aud` contains the exact configured client ID;
- if `aud` contains multiple audiences, require and validate `azp` according to OIDC rules; if `azp` is present, require it to equal the configured client ID;
- required `sub` is a non-empty bounded string;
- `exp` is present and valid; token is not expired outside the bounded clock-skew allowance;
- `iat` is present, not unreasonably in the future, and within the configured maximum token-age policy;
- `nbf`, when present, is valid within the bounded clock-skew allowance;
- nonce matches the consumed transaction's stored nonce hash using constant-time comparison;
- `auth_time`, when requested/required by the provider profile, is present, valid, not in the future, and satisfies the maximum authentication-age policy;
- `at_hash`/other claims are validated when required by the selected response profile and library.

Do not trust claims until signature and all required validations succeed. Do not use email as the account key. Do not use unverified email, email domain, display name, or groups to link accounts or grant roles.

If UserInfo is later required, call only the configured UserInfo endpoint with a short-lived access token, validate the returned `sub` equals the ID-token `sub`, and treat all other profile fields as informational only.

## 8. Identity resolution and authorization

After successful ID-token validation:
1. Resolve exactly by `(issuer, subject)` using the existing identity resolver.
2. Require the mapped portal user to exist and be active.
3. Reject unknown, suspended, ambiguous, or mismatched identities.
4. Do not auto-provision users.
5. Do not link identities by email, even if email is marked verified.
6. Do not infer `security_admin`, reviewer, or other application roles from provider groups or profile claims.
7. Read effective application roles from the server-side role registry.
8. Require the relevant application role before issuing an administrative session or allowing a protected operation.

The identity resolver is a lookup primitive. The future adapter is responsible for ensuring that only a fully validated issuer/subject pair reaches it.

## 9. Authentication assurance and step-up

Provider `acr` and `amr` are issuer-specific claims, not self-authenticating proof that a passkey or phishing-resistant factor was used.

- Define an explicit reviewed mapping per provider and tenant/realm.
- Unknown or missing assurance values map to the weakest level and cannot satisfy privileged step-up.
- Never treat a generic `mfa` string as proof of phishing resistance without provider-specific documentation and tests.
- Sensitive administrative actions must require a recent step-up authentication, with a policy-defined maximum age (currently session storage accepts only authentication time within five minutes when recording step-up).
- Prefer phishing-resistant authentication such as WebAuthn/passkeys where supported and verifiable.
- Record issuer, subject, mapped assurance level, raw bounded `acr`, normalized `amr`, and authentication time for audit, but do not store the full ID token.

## 10. Browser session and request protections

Only after all OIDC validation, identity resolution, active-user checks, and required role checks may the adapter create an opaque server-side admin session.

Session cookie:
- `Secure`;
- `HttpOnly`;
- `SameSite=Lax` or stricter where the complete login flow supports it;
- host-only (no `Domain`);
- narrow `Path` (prefer dedicated admin path);
- bounded `Max-Age` consistent with the server-side expiry;
- opaque random value only; persist only its hash;
- rotate on successful authentication and privilege/assurance changes;
- clear on logout, revocation, expiry, and failed session validation.

CSRF and origin:
- Keep CSRF token separate from the session cookie; return it only through the trusted same-origin client flow.
- Require CSRF token validation for every state-changing browser request.
- Require exact `Origin` allowlist validation on state-changing requests; reject missing or malformed Origin unless a separately reviewed non-browser service authentication path applies.
- Validate Fetch Metadata headers as defense in depth, not as a replacement for CSRF.
- Do not permit wildcard CORS with credentials.
- Derive the actor exclusively from the resolved server-side session. Ignore or reject actor/principal IDs supplied in request bodies or headers.

Operational boundary:
- Apply rate limits to login start, callback, session resolution, step-up, and failed authentication at the trusted HTTP boundary.
- Trust forwarded headers only from explicitly configured reverse proxies.
- Return generic authentication errors to clients; keep detailed, redacted security diagnostics in restricted audit logs.
- Update session last-seen/idle timeout using a bounded policy before production use.
- Admin API routes remain unmounted until the entire middleware chain is reviewed.

## 11. Error handling and audit

Fail closed on configuration, network, parsing, cryptographic, identity, authorization, and session errors. Never downgrade to a weaker algorithm, alternate issuer, email match, shared token, or unauthenticated route.

Audit events should include:
- event type and outcome;
- provider ID and configured issuer identifier;
- transaction/session correlation ID;
- timestamp and bounded reason code;
- resolved principal ID only after trusted identity resolution;
- assurance mapping result;
- relevant configuration/key version labels.

Audit events must exclude:
- passwords, authorization codes, ID/access/refresh tokens;
- PKCE verifier, state, nonce, browser-binding secret;
- client secrets, encryption keys, private signing keys;
- full callback query strings or unredacted provider responses.

Do not make hash-chain audit logs appear tamper-proof against privileged database operators. Database-level permissions/triggers and independently anchored audit export remain separate release requirements.

## 12. Deterministic test strategy

Use a local deterministic fake OIDC provider and local test JWKS endpoint. Tests must not depend on a live external identity provider or real human accounts.

Positive cases:
- complete Authorization Code + PKCE S256 flow;
- valid signature, issuer, audience, nonce, time claims, and exact redirect URI;
- known key selected by `kid`;
- legitimate JWKS key rotation with bounded refresh;
- existing active principal resolved by exact issuer/subject;
- successful session issuance with expected cookie and CSRF policy.

Negative and adversarial cases:
- wrong issuer, audience, `azp`, subject, nonce, or redirect URI;
- invalid signature, `alg=none`, disallowed algorithm, key-type mismatch, unknown `kid`;
- expired, future-issued, not-yet-valid, malformed, oversized, or structurally invalid token;
- missing required claims and malformed `auth_time`;
- duplicate callback parameters, missing state/code, code plus error, malformed/oversized values;
- state replay, nonce replay, browser-binding mismatch, expired transaction, concurrent callback race;
- PKCE mismatch and token exchange failure after transaction consumption;
- discovery/JWKS/token endpoint timeout, malformed JSON, oversized response, redirect to an untrusted host, DNS/private-address SSRF attempt;
- JWKS unknown-key refresh storm, stale cache beyond policy, key rotation and removed key;
- inactive/unknown portal user, same email with different subject, same subject under different issuer, email collision, no automatic account linking;
- missing application role, spoofed actor ID, provider group claiming admin, weak/unknown `acr`/`amr`;
- CSRF mismatch, wrong/missing Origin, cookie flag/path/domain errors, session fixation, expired/revoked session, concurrent logout/session use;
- no secrets/tokens in captured logs.

Run concurrency/replay tests against PostgreSQL as well as SQLite. SQLite success alone does not establish production row-lock or concurrent-update semantics.

## 13. Implementation sequence and release gates

Implementation should be split into reviewable slices:
1. Add this specification and configuration schema validation; no network calls or routes.
2. Implement pure ID-token validation with deterministic signed test tokens and explicit algorithm policy.
3. Implement bounded trusted discovery/JWKS client with SSRF and redirect protections.
4. Implement callback parsing and authorization-code exchange service, using existing one-time transaction storage.
5. Integrate exact identity resolution and assurance mapping.
6. Integrate secure cookie, CSRF, Origin, rate-limit, and session middleware.
7. Add PostgreSQL concurrency tests, operational runbooks, migration/backup-recovery checks, and security review.
8. Only after explicit owner approval, choose and configure a production provider and provision identities out of band.

No administrative route may be mounted before all preceding controls are implemented and independently reviewed. No production provider may be enabled by default.

## 14. Current implementation boundary

Existing repository components are useful primitives, not a complete OIDC adapter:
- `BtcOidcLoginTransactionRepository`: short-lived state/nonce/browser-binding hashes, encrypted PKCE verifier, atomic one-time consumption, nonce-hash comparison, versioned encryption keys, bounded cleanup method.
- `BtcAdminSessionRepository`: opaque hashed sessions, principal/issuer/subject binding, expiry/revocation, CSRF comparison, step-up evidence storage.
- `BtcSecurityIdentityResolver`: exact issuer/subject lookup to an existing active portal user.
- `BtcSecurityAuthorization` and the role registry: server-side application role mutation primitives.

Still absent:
- trusted provider configuration and discovery/JWKS client;
- JWT signature and claim validation adapter;
- callback/token-exchange service;
- browser login/session middleware, cookie policy, Origin/CSRF/rate-limit enforcement;
- periodic transaction cleanup worker;
- initial administrator bootstrap ceremony;
- production provider, production credentials, real admin identities, and independent security review.

Until these gaps are closed, the OIDC and BTC administration security boundary remains closed. This document does not change the project's paper-only and read-only release posture.


## 13. Implementation status — strict validation and JWKS parsing primitives

The repository now contains a provider-neutral ID-token validator in
`src/bot/btc_security_oidc_validation.py` and a bounded JWKS parser / endpoint
configuration validator in `src/bot/btc_security_jwks.py`.

The JWKS parser currently:
- accepts only a server-configured HTTPS URI on an exact host allowlist;
- rejects credentials, query strings, fragments, non-standard ports, and literal
  non-global IP addresses;
- bounds response bytes and key count;
- rejects duplicate JSON members, duplicate `kid` values, malformed key IDs, and
  private key material;
- accepts only configured RS256 / ES256-compatible RSA or P-256 EC public keys;
- filters keys not intended for signature verification and returns PyJWT public-key
  objects indexed by `kid`.

Important boundary: this is a parsing and configuration-validation primitive, not
a JWKS network client or cache. It performs no DNS lookup, HTTP request, redirect
handling, timeout enforcement, cache refresh, stale-key decision, or unknown-`kid`
refresh throttling. Any future transport must be separately reviewed and must
validate the resolved destination IP on every connection, reject redirects, enforce
strict connect/read timeouts and byte limits while streaming, and defend against DNS
rebinding. No provider has been selected or configured. No OIDC routes, admin
middleware, or production login are enabled by these primitives.

CI must pass on the exact commit containing these files before further integration.


## 15. Implementation status — bounded JWKS cache primitive

The repository now also contains `src/bot/btc_security_jwks_cache.py`, an
in-memory cache primitive that:
- uses a bounded configurable freshness TTL (1–3600 seconds);
- performs single-flight refreshes so concurrent lookups do not create a request
  stampede;
- rate-limits refresh attempts triggered by unknown `kid` values;
- refreshes expired entries before use and fails closed if refresh fails;
- never serves an expired stale key after a refresh error;
- parses every fetched response through the strict bounded JWKS parser.

This cache is not a network transport and is not production-ready by itself.
Its injected fetcher is a security-critical boundary. A future implementation
must fetch only the exact configured URI, reject redirects, resolve the configured
DNS hostname and connect to a vetted resolved IP without a second unpinned DNS
lookup, preserve TLS hostname verification/SNI, enforce bounded connect/read
timeouts, and enforce response-size limits while streaming. Tests for that
transport must cover DNS rebinding, mixed public/private DNS answers, redirects,
timeouts, TLS hostname mismatch, oversized/chunked responses, and connection
reuse/pooling behavior. Until that transport exists and is independently reviewed,
the cache must not be wired to a general-purpose HTTP client or exposed through
OIDC login routes.

No live provider, network fetcher, OIDC route, or admin middleware is enabled.


## 16. Secure JWKS transport design baseline

A separate transport security design is recorded in
`docs/BTC_OIDC_JWKS_TRANSPORT_SECURITY_DESIGN.md`. It defines the requirements
for a future fetcher injected into `BtcOidcJwksCache`, including exact configured
URI use, custom DNS resolution with validation of every returned address,
rejection of mixed public/private DNS answers, pinned connection destinations,
TLS hostname verification, redirects disabled, finite timeouts, and streamed
response-size enforcement.

The preferred implementation candidate is an isolated `aiohttp` transport using
its custom resolver integration, but this is not yet a dependency or implementation
decision. The exact resolver contract and connector behavior must be verified
against the version selected for the project before coding. A DNS preflight followed
by an ordinary HTTPX request is explicitly not acceptable because it does not prove
that the connection uses the validated address.

An isolated HTTPS transport now exists in
`src/bot/btc_security_jwks_transport.py` and has passed the repository CI suite
(1300 tests on commit `fa3ac57d436065d2a5a43a1886cc7b28891ba0ea`). It is not
connected to the JWKS cache or any OIDC login flow. The cache's injected fetcher
therefore remains an untrusted boundary until the application wiring is restricted
to this reviewed transport and the complete local-provider integration suite is
implemented. No provider, OIDC route, or admin middleware is enabled.


## 17. Implementation status — isolated JWKS HTTPS transport

The dedicated transport implementation and its current limits are recorded in
`docs/BTC_OIDC_JWKS_TRANSPORT_SECURITY_DESIGN.md`. It uses a custom aiohttp
resolver to validate DNS answers and pass vetted numeric destinations to the
connector, retains TLS hostname verification/SNI, disables redirects, proxies,
DNS cache and connection reuse, and enforces bounded timeouts and streamed
response size.

CI run 2076 passed on the exact feature-branch commit
`fa3ac57d436065d2a5a43a1886cc7b28891ba0ea`: 1300 tests passed and Ruff passed.
Local TLS tests cover successful hostname verification/SNI, hostname mismatch,
and redirect rejection.

This is not yet a complete OIDC adapter. The transport is not wired into
`BtcOidcJwksCache`; there is no configured production provider, discovery/token
client, callback handler, session middleware, or mounted admin route. Additional
adversarial tests and independent review remain release gates. The public APK
remains a thin client, and all authentication trust remains server-side.
