# BTC OIDC Trusted Proxy and Public-Origin Contract

Status: deployment contract for a future, disabled-by-default OIDC HTTP adapter. This document does not enable OIDC, configure a live identity provider, or authorize production login.

## 1. Current deployment finding

At historical audit commit `0c3d73b30c97889ef4c64e75a9da9b538bd87000`, Compose published the API as `8000:8000`, which could expose it on every host interface.

Current repository default:

- The API container still listens on `0.0.0.0:8000) inside its container network.
- `docker-compose.yml` now publishes that port only as `127.0.0.1:8000:8000`; the host port is not bound to external IPv4 interfaces.
- The Compose stack still contains no TLS-terminating reverse-proxy service or documented trusted-proxy network.
- This loopback binding is a safer local-development/default boundary, not a complete production ingress. A host-level reverse proxy can connect to loopback; a proxy running in another container must instead be added to a deliberately isolated Docker network, with no public API host-port publication.
- Therefore, the repository still does not establish a production HTTPS ingress boundary or a trustworthy source for forwarded headers.

Do not infer that a proxy exists outside this repository. Deployment-specific proxy addresses and hostnames remain operator decisions and must be recorded before enabling browser authentication.

## 2. Canonical public origin

A future OIDC adapter must receive an explicit immutable public-origin setting from trusted deployment configuration, for example `https://portal.example.invalid` (placeholder only).

Validation requirements:

- HTTPS scheme only.
- ASCII DNS hostname or explicitly approved IP literal; no username/password.
- No path other than empty or `/`, no query, and no fragment.
- Canonicalize default port 443 away; reject ambiguous or duplicate canonical origins.
- The callback URI is constructed only from this configured origin and a fixed path: `/v1/admin/auth/oidc/callback`.
- Post-login and logout destinations are fixed same-origin paths selected by server code.
- Never build callback, redirect, issuer, authorization, token, or JWKS URLs from `Host`, `Forwarded`, `X-Forwarded-Host`, `X-Forwarded-Proto`, query parameters, or a `return_to` value.

The configured callback URI must exactly match the immutable provider profile and the identity provider's registered redirect URI.

## 3. Reverse-proxy requirements before production

The production ingress must:

1. Terminate TLS and redirect or reject plaintext HTTP before requests reach browser-authentication routes.
2. Validate the incoming Host against the operator-configured hostname allowlist; reject unknown hosts.
3. Strip client-supplied `Forwarded` and all `X-Forwarded-*` headers, then set its own canonical forwarding headers.
4. Be the only network peer permitted to connect to the API listener.
5. Preserve the request path and query without rewriting the OIDC callback path or normalizing duplicate query parameters before the application receives the raw ASGI query bytes.
6. Apply request-size and header-size limits; do not log callback query strings or authentication artifacts.
7. Provide a documented, stable proxy source IP/CIDR or isolated network identity.

The API must not be directly internet-reachable. The Compose host binding is restricted to loopback (`127.0.0.1:8000:8000`) and must remain so for a host-level proxy deployment. If the chosen proxy runs in a container, move the API behind a dedicated private Docker network shared only with that proxy and remove host-port publication entirely. Do not invent a proxy IP or CIDR in repository defaults.

If Uvicorn proxy-header support is enabled, its trusted forwarded-allowlist must contain only the exact proxy peer addresses/CIDRs. Never use `*` or trust all networks. If the deployment cannot guarantee that boundary, leave proxy-header support disabled. OIDC URL construction and origin authorization must remain independent of forwarded headers even when Uvicorn trusts them for other framework behavior.

## 4. Application-level checks

- OIDC is disabled by default. Missing or invalid public-origin, callback, provider, key, session, or trusted-ingress configuration must leave the feature unavailable and fail closed.
- The route adapter receives a validated immutable deployment policy through explicit dependency injection; it must not read arbitrary request headers to discover its public origin.
- Validate the actual Host against the configured authority allowlist at ingress and application boundaries. Do not treat `X-Forwarded-Host` as an authorization input.
- For unsafe browser requests, require an exact HTTPS `Origin` match against a non-empty immutable allowlist and validate the dedicated admin CSRF token. Missing, `null`, malformed, or foreign Origin is rejected.
- The temporary OIDC browser-binding cookie is callback-path-scoped, Secure, HttpOnly, SameSite=Lax for the top-level GET callback, and short-lived. The final admin session and CSRF cookies remain Secure, SameSite=Strict, and scoped to `/v1/admin`.
- Do not use wildcard CORS for the admin authentication namespace. Prefer no CORS exposure unless a separately reviewed client requirement exists.
- Keep existing `ADMIN_API_TOKEN` routes unchanged in this milestone. OIDC login must not silently authenticate those routes.

## 5. Required negative tests

Before any route is enabled, add integration tests proving:

- Direct requests without the configured ingress boundary cannot reach the API in the deployment test.
- Unknown Host, Host with userinfo/port ambiguity, and untrusted forwarded headers do not alter callback or redirect destinations.
- Spoofed `X-Forwarded-Host` / `X-Forwarded-Proto` cannot change the configured public origin.
- Plain HTTP is rejected at ingress for authentication routes.
- Duplicate callback query parameters survive the ingress unchanged and are rejected by the raw-query parser.
- Missing, `null`, malformed, and foreign Origin values are rejected for unsafe admin requests.
- Only the exact configured HTTPS origin is accepted.
- Incomplete configuration leaves OIDC disabled and does not change existing Bearer authentication.
- Redirects are fixed same-origin destinations; no open redirect is possible.

## 6. Enablement gate

Do not mount or enable OIDC routes until an operator has selected and documented:

- the real public DNS name and canonical HTTPS origin;
- the TLS ingress/reverse-proxy product and configuration;
- the exact trusted proxy peer IP/CIDR or isolated network identity;
- firewall/network rules proving the API is reachable only through that ingress;
- the exact allowed browser Origin set;
- the provider issuer, registered callback URI, client-auth method, assurance policy, and server-side secret/key references.

The first implementation remains disabled by default and uses injected fake provider/transport dependencies in tests. No production provider credentials, authentication routes, session issuance, or changes to trading/Paper Trading are part of this contract.



## 7. Application Host enforcement added (2026-12-22)

The OIDC HTTP adapter now independently validates the actual incoming `Host` authority against the hostname in the configured immutable `public_origin`. It rejects missing/malformed Host values, userinfo, trailing-dot names, non-default ports, and foreign hostnames. The check is applied to start, callback and logout routes and does not consult `Forwarded` or `X-Forwarded-Host`.

Route tests now exercise all three OIDC endpoints with a foreign Host and assert rejection before transaction creation, code exchange or session revocation. This application check supplements, and does not replace, the reverse proxy's own Host allowlist and network isolation requirements.



## 8. Access-log handling (2026-12-22)

OIDC authorization callbacks carry one-time `code` and `state` values in the query string. The container's Uvicorn command therefore disables the default access logger (`--no-access-log`), which would otherwise record raw request targets. Do not re-enable raw access logging for this service. If request observability is added, it must log only an allowlisted route path and non-sensitive metadata; it must never log query strings, cookies, authorization headers, request bodies, authorization codes, state, nonce, PKCE material, or tokens. This container-level setting does not configure or sanitize logs at a future reverse proxy, load balancer, CDN, or hosting platform; those ingress layers must be separately configured and tested before OIDC enablement.
