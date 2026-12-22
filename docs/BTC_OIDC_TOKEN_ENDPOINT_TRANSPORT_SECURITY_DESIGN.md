# BTC OIDC token-endpoint HTTPS transport security design

Status: implementation exists in an isolated transport module with local HTTPS tests. It is not wired to provider configuration, code exchange, callback routes, or production login. No live provider is selected.

## 1. Scope and trust boundary

The authorization-code token exchange is a distinct outbound operation from JWKS retrieval:
- token exchange uses POST application/x-www-form-urlencoded, not JWKS GET;
- the request contains a short-lived authorization code and PKCE verifier;
- client authentication may use public-client, HTTP Basic, or private_key_jwt mechanisms;
- the response contains bearer credentials and an ID token and must be treated as secret material.

The transport therefore has a separate policy and API. It does not accept a URL from a callback, request parameter, discovery response, or token-exchange caller. Its immutable BtcOidcTokenEndpointPolicy binds one exact HTTPS URI, an explicit DNS-host allowlist, authentication method, byte limits, and finite timeouts.

## 2. Implemented behavior

src/bot/btc_security_oidc_token_transport.py implements:
- exact equality with the operator-configured token URI;
- HTTPS only, default port 443 only, no URI credentials, query, fragment, wildcard path, IP-literal host, local hostname, or non-allowlisted host;
- DNS hostname validation and reuse of the project's pinned resolver, which validates every answer and returns only numeric public addresses to aiohttp;
- DNS cache disabled, forced connection close, one connection at a time, TLS verification enabled for the configured hostname;
- trust_env=False, no environment or explicit proxy, no cookies, no redirects, no retry;
- only POST to the fixed URI, with application/x-www-form-urlencoded request content;
- strict allowlist of OAuth token form fields and duplicate-field rejection;
- authorization-code grant type, bounded code, exact HTTPS redirect-URI syntax and RFC 7636 verifier character/length validation;
- client authentication shape checks for none, client_secret_basic, and private_key_jwt; the transport never fetches secrets or creates client assertions;
- bounded request and streamed response sizes;
- finite DNS, total, connect, socket-connect, and socket-read timeouts;
- HTTP 200 only, one JSON content type, identity encoding only, and strict Content-Length / Transfer-Encoding consistency checks;
- generic transport errors that do not include request body, authorization header, response body, authorization code, token, or secret.

## Strict token response parser

The transport returns response bytes only. A separate strict parser now exists in `src/bot/btc_security_oidc_token_response.py`. It rejects duplicate JSON members (including nested objects), malformed UTF-8/JSON, non-standard constants, unexpected fields, missing required token members, invalid Bearer token type, invalid expiry/scope values, and over-limit values. It returns only the ID-token candidate and non-secret metadata; it deliberately discards access_token and never returns or persists refresh_token.

## 3. Client authentication constraints

The transport validates request shape but is not a credential manager:
- none: requires client_id in the form and rejects Authorization / assertion fields;
- client_secret_basic: requires a precomputed Basic Authorization header and rejects body client_id and assertion fields; the future adapter must resolve the secret from a server-side secret manager and must never persist or log the header;
- private_key_jwt: requires client_id, the exact JWT bearer assertion type, and a bounded assertion value in the form; the future adapter must create a short-lived assertion with fixed issuer/subject/audience, unique jti, bounded expiry, and a server-held signing key.

No actual secret, private key, client assertion generator, or provider-specific credentials are present in this change. A selected provider may support only a subset of these methods; unsupported methods must fail closed.

## 4. Important integration requirements

Before connecting the transport to the login service:
1. Select and document one production provider profile and its exact token endpoint.
2. Ensure the token endpoint host allowlist is configured independently and narrowly; do not copy broad or request-controlled host lists.
3. Bind the transport policy's authentication method to the immutable provider profile; no per-request method selection.
4. Implement a code-exchange adapter that builds the exact grant form from the consumed transaction and fixed provider config, resolves credentials only from a server-side secret manager, calls the transport exactly once, and never retries a potentially consumed code.
5. Use the strict token response parser. It rejects duplicate-member JSON, unsupported fields, invalid token type, missing required values, malformed scopes and invalid expiry. The provider-bound exchanger is implemented for public-client and client_secret_basic profiles; private_key_jwt remains disabled until its assertion signer is separately reviewed.
6. Do not log request/response bodies, authorization headers, code, verifier, access token, refresh token, ID token, or client assertions.
7. Keep transport and adapter unavailable to public request input; the HTTP callback must pass only the already validated one-time transaction values.
8. Continue local HTTPS adversarial tests for certificate trust and hostname mismatch, DNS rebinding/private answers, redirect, non-200, wrong/duplicate content type, compressed response, duplicate/conflicting framing, oversized streamed response, truncation, slow read, and no retry. Strict response-parser unit tests now cover duplicate members, malformed JSON, unsupported fields, invalid token types, scope mismatch, expiry bounds, and byte/token limits.
9. Keep production login and routes disabled until independent review and the complete route/session/CSRF/admin-migration gates are passed.

## 5. Current non-goals

This transport does not perform OIDC discovery, authorization URL construction, token exchange orchestration, ID-token verification, user lookup, session creation, cookie handling, route mounting, admin authorization, or trading actions. It does not make the project production-ready by itself.

The existing ADMIN_API_TOKEN route protection is unchanged. The public API remains read-only and Paper Trading only.


## Provider-profile binding

The immutable provider configuration now carries the exact configured `token_uri` and `token_endpoint_allowed_hosts`. The exchange adapter requires exact equality between these fields and the token transport policy; a different endpoint or host allowlist is rejected during adapter construction. A provider profile without an explicit token endpoint remains validation-only and cannot construct the exchange adapter.
