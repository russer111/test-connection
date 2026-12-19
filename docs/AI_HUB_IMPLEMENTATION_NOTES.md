# THOR AI HUB — implementation notes (AIH-2)

## Scope and current state

AIH-1 introduced the provider-neutral orchestration core in `src/bot/ai_hub.py`.
AIH-2 adds a durable SQLAlchemy usage ledger in `src/bot/ai_hub_ledger.py`
and PostgreSQL migration `0024_ai_hub_usage_ledger`.

The durable ledger implements the existing `UsageLedger` protocol and supports
PostgreSQL and SQLite. It is not yet wired into a customer-facing route or a
production application lifecycle. No external model API, paid provider, public
customer authentication, portal UI, billing integration, or Railway runtime
was configured or deployed.

## What exists

- A typed catalogue for Crypto Tutor, Market Analyst, Client Support,
  Portfolio & Risk Explainer, and Technical Assistant, each with explicit
  assistant-specific system instructions and user-facing notices.
- Provider-neutral delivery of assistant instructions to the provider adapter.
- Explicit plan entitlements supplied by the caller; commercial prices and
  quotas are not hard-coded.
- An AI provider protocol and deterministic `MockAIProvider` that makes no
  network calls.
- A usage-ledger protocol, an in-memory implementation for tests/local
  development, and a durable SQLAlchemy implementation.
- Daily per-principal quota buckets with atomic conditional reservation,
  unique request idempotency, persistent request status and token settlement.
- Repeated identical settlement is idempotent; a conflicting token settlement
  is rejected.
- Failed or uncertain provider requests retain their quota reservation and
  idempotency key. This is intentionally conservative: an uncertain provider
  outcome must not silently refund usage.
- Capability allow-lists deny trade execution, wallet signing, withdrawals,
  and secret access.
- Migration `0024_ai_hub_usage_ledger` is registered with Alembic metadata.

## Important limitations and next gates

1. `principal_id` is an opaque caller-supplied identifier, not authentication.
   Do not expose this service through a route until customer identity,
   authorization, tenant isolation, and account lifecycle are implemented
   and reviewed.
2. The durable ledger is a foundation for quota accounting, not a complete
   billing system. Reconciliation, retention/deletion policy, operational
   monitoring, provider-cost settlement, and hard spend limits still need
   design and tests.
3. The SQLAlchemy ledger is not yet selected by a production service factory
   or wired to a customer-facing route. No frontend or payment/subscription
   integration is present.
4. No OpenAI or other provider adapter, API key, vector store, or external
   model call is configured. Tests use the mock provider.
5. The capability catalogue is a deny-by-default boundary, not a complete
   tool authorization framework. Future read tools must be separately
   reviewed and tenant-scoped. No model receives database credentials or
   direct database access.
6. Assistant instructions are a safety layer, not a substitute for provider
   controls, output validation, source grounding, human escalation, or legal
   review.
7. Portfolio explanations remain general risk education. Personalized crypto
   investment advice or portfolio management requires separate legal and
   compliance review before any such feature is designed or enabled.
8. No AI assistant can authorize or initiate a trade. Trading and wallet
   capabilities remain unavailable.

## Validation

Tests cover plan gating, per-principal daily limits, idempotency, provider
failure handling, output-token bounds, forbidden execution/wallet capabilities,
durable persistence, isolation between principals/dates, duplicate settlement,
failed-request reservation retention, and concurrent quota reservations.

CI #1178 (run ID `50500808373`, commit `da655e660ef027eea9ed234253c04673964d47bb`) completed successfully, validating the durable ledger and migration. After aligning the in-memory ledger with the durable fail-closed semantics, CI #1194 (run ID `50504504211`, commit `0c629a81d9b83965bdfc0da89ed1fa01a4d58523`) also completed successfully. The latest workflow passed SQLite/PostgreSQL tests, lint, shell and portal JavaScript checks, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke test, and full Compose build/smoke test.

The in-memory ledger now retains a failed/uncertain reservation and its idempotency key rather than removing it. Failed reservations count against the request quota, cannot be settled later, and cannot be reused with the same request ID; successful identical settlement remains idempotent. This matches the durable ledger's conservative behavior.

This is automated repository validation only. It does not prove a live provider integration, production customer isolation, billing correctness, long-running runtime reliability, or commercial readiness.


## OpenAI Responses adapter foundation (AIH-3, 2026-12-19)

Added `src/bot/ai_hub_openai.py`, implementing the existing provider protocol against the fixed official Responses API endpoint. The adapter sends the assistant-specific instructions, user input, configured model, and entitlement-bounded `max_output_tokens`; it parses response output text and token usage and validates the response contract.

Safety and operational properties:
- The endpoint is fixed to `https://api.openai.com/v1/responses`; callers cannot redirect credentials to a custom host.
- The API key is supplied at construction time and is not included in error messages or logs. No key is committed or configured in the repository.
- A single HTTP request is made. HTTP errors, timeouts, and transport failures are not automatically retried because provider-side execution/billing may be uncertain.
- Provider error response bodies are not exposed. Missing output/usage, invalid token counts, empty text, and output exceeding the caller's token cap fail closed.
- The adapter is not wired into the AI Hub service factory, public API, portal, customer auth, or production runtime.

Tests use `httpx.MockTransport` only. They cover request shape, endpoint/auth header, response and usage parsing, sanitized HTTP failure, no retry after 429 or timeout, malformed/empty responses, token limits, and constructor validation. No real OpenAI request or paid API usage was performed.

CI #1197 (run ID `50505093844`, documentation sync commit `8e5d4a7f9b28b00aa75b0d8a7091cdea78eeb70f`) completed successfully with all workflow stages green. The adapter and its tests were subsequently validated by CI #1204 (run ID `50506099438`, commit `48ce66e76b6f46c4cac1db83073146210965e3ba`), which passed all workflow stages. A further hardening change was validated by CI #1206 (run ID `50506394483`, commit `ed45f30daeed35987c44688b3b77c99055ff204d`), also with all workflow stages successful.


## AIH-3 hardening and validation update (2026-12-19)

The OpenAI Responses adapter now enforces local input bounds before any HTTP request:
- maximum output tokens: 4,096;
- maximum user message length: 8,000 characters;
- maximum assistant instruction length: 12,000 characters;
- timeout must be a finite positive number.

Regression tests verify that oversized inputs, an output-token request above the cap, and non-finite timeouts are rejected before transport is invoked. The adapter still makes at most one provider request and does not retry ambiguous failures.

CI #1206 (run ID `50506394483`, commit `ed45f30daeed35987c44688b3b77c99055ff204d`) completed successfully. All workflow stages passed: SQLite/PostgreSQL tests, lint, shell and portal syntax checks, encrypted backup/isolated restore, Compose validation, isolated DEMO smoke test, and full Compose build/smoke test.

This confirms repository-level automated validation only. It does not establish production readiness, real-provider behavior, customer authentication, tenant isolation, billing correctness, or long-running reliability. No real OpenAI request, API key, paid usage, customer-facing route, portal integration, or Railway deployment was performed.


## Customer identity and tenant isolation — design gate (2026-12-19)

The current portal exposes only an administrative Bearer-token dependency; it has no customer registration/login, immutable customer identity, tenant membership or tenant-scoped authorization. The AI Hub `principal_id` remains caller-supplied and is not authentication. Migration `0024` is a generic per-principal quota ledger, not a complete multi-tenant billing model.

The approved next design is documented in [AI_HUB_IDENTITY_AND_TENANCY_DESIGN.md](AI_HUB_IDENTITY_AND_TENANCY_DESIGN.md). It proposes a managed OIDC identity boundary, internal UUID users, tenants and memberships, server-derived principal context, tenant/owner-scoped records, distinct per-user abuse limits and tenant billing quotas, and cross-tenant security acceptance tests. It deliberately does not select or purchase an identity vendor.

No customer route or auth code was added. Keep the existing admin token separate. Do not expose AI Hub until verified identity, membership checks, tenant-scoped storage, privacy/retention controls and cross-tenant isolation tests exist. No deployment, customer migration, provider spend or trading/execution capability is authorized by this design.

## Identity-provider research (AUTH-1, 2026-12-19)

See [AI_HUB_IDENTITY_PROVIDER_REVIEW.md](AI_HUB_IDENTITY_PROVIDER_REVIEW.md) for the WorkOS AuthKit, Supabase Auth, Auth0 and Clerk comparison. WorkOS is only a candidate for a future disposable technical evaluation; it is not selected. EU processing locations, DPA, subprocessors, international transfers, retention/deletion and support access must be verified before any production decision. No provider account, customer-data transfer, paid plan or integration was created. CI #1215 passed for the provider-review document commit; this validates repository workflow only, not vendor compliance or production readiness.


## AUTH-2 identity schema foundation (2026-12-19)

Added `src/bot/identity.py` and migration `0025_portal_identity_tenants` for internal users, unique external OIDC issuer/subject identities, tenants and role/status-controlled memberships. `IdentityRepository` resolves a trusted verifier's issuer/subject to an active user and active membership in an explicitly selected active tenant; unresolved and suspended identities fail closed. Existing admin token authentication is unchanged. Tests cover valid resolution, unknown identity, unrelated tenant, suspended user/tenant/membership and external identity uniqueness.

CI #1227 (run ID `50508583815`, commit `ec5afe0da5011cd114be80d794dcf530187d7c56`) passed every workflow stage: SQLite/PostgreSQL tests, lint, shell and portal syntax, encrypted backup/restore, Compose validation, isolated DEMO smoke and full Compose smoke.

This does not implement OIDC token verification or customer login. Resolver inputs are trusted only if a future provider adapter validates signature, algorithm, issuer, audience, expiry and not-before. `VerifiedPrincipal` is a typed context object, not authentication proof. No public route, customer resource API, AI route, provider account, customer-data transfer, production migration or Railway deployment exists. Do not expose customer endpoints until AUTH-3 closes these gates.



## AUTH-3 — OIDC verification and opaque session foundation (2026-12-19)

Added a vendor-neutral, configuration-pinned JWT access-token verifier in `src/bot/oidc.py` and opaque tenant-bound session persistence in `src/bot/sessions.py`. The verifier requires signature, issuer, audience, subject, issued-at and expiry checks; permits only configured asymmetric algorithms; uses a fixed HTTPS JWKS URL; bounds token/JWKS size, timeout and cache; disables redirects; and avoids repeated unknown-`kid` refreshes during a live cache window. The session repository stores only SHA-256 hashes of high-entropy session/CSRF tokens, bounds lifetime to 24 hours, supports revocation, and rechecks active user/tenant/membership on each resolve. Migration `0026_portal_sessions` adds the session table. API dependencies now include `PyJWT[crypto]`.

Automated tests were added for token claims/signature failure paths and session creation, hashing, CSRF, expiry, revocation and membership suspension. CI for this change is pending at the time of this documentation update; do not treat code as validated until the latest branch workflow finishes successfully.

Scope remains deliberately limited: no identity provider selected, no OIDC discovery or authorization-code/PKCE login flow, no login/logout endpoint, no browser cookie/CSRF middleware, no public customer route, no tenant-scoped customer resource migration and no AI Hub route. The verifier is only an access-token validation primitive; the session repository must be called only by trusted backend code after verification and membership resolution. No production migration, provider account, customer-data transfer, paid API call or Railway change was made.


## AUTH-3.2 — customer session dependency and pause point (2026-12-19)

Added `src/bot/session_security.py` and `src/bot/customer_auth.py` as reusable browser-session security helpers and a FastAPI dependency factory. The dependency reads the opaque session token only from the session cookie, resolves it through the session repository, derives the principal from database-backed session state, and applies Origin/CSRF checks to mutating browser requests. It returns sanitized 401/403 failures. Tests in `tests/test_customer_auth.py` cover missing and unknown sessions, principal derivation, and valid/invalid Origin and CSRF cases.

CI #1256 (run ID `50512528936`) and CI #1257 (run ID `50513258937`) completed successfully. CI #1257 validated the new tests and the full repository workflow, including SQLite/PostgreSQL tests, lint, encrypted backup/restore, Compose validation and isolated DEMO smoke tests.

**AIH is now paused by user direction.** Preserve the existing provider-neutral core, durable usage ledger, OpenAI Responses adapter, identity/tenant schema, OIDC verifier, opaque sessions and tested session-security dependency. Do not continue AIH feature work, select or onboard an identity vendor, add customer login/logout routes, wire public customer endpoints, call a real/paid AI provider, deploy, or change Railway without a new explicit instruction. The current work is a set of foundations, not a complete customer authentication system or production-ready AI Hub. The customer dependency is not mounted on public routes. No external provider calls, paid API usage, customer data transfer, production migration or Railway change was made.
