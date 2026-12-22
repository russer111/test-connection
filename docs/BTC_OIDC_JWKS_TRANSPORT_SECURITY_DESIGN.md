# BTC OIDC — Secure JWKS Transport Design

Status: isolated HTTPS transport is bound to the JWKS cache through a dedicated factory. Component-level and real local-TLS end-to-end tests cover transport → strict parser → cache, key rotation, DNS deadlines, DNS answer changes, concurrent unknown-`kid` refresh, and fail-closed stale-key behavior. CI run 2094 passed on exact commit `38fe36fa0b42e77946174326b9d84eb39f1f3320`. It is not connected to any OIDC login flow and is not enabled in production.

## 1. Objective and boundary

Provide the injected fetcher required by `BtcOidcJwksCache` without allowing a configured OIDC JWKS endpoint to become an SSRF primitive. The fetcher accepts no caller-supplied URL: it receives only the URI held by the immutable server-side `BtcOidcJwksPolicy`.

This component is limited to fetching one configured JWKS document. It does not perform discovery, token exchange, OIDC callback handling, authentication, session creation, or administrative authorization. No provider is selected or enabled.

## 2. Selected transport implementation

The project keeps `httpx` for existing services and adds `aiohttp>=3.12,<4` only to the API optional dependency set. The dedicated JWKS transport uses `aiohttp.TCPConnector` with a custom `AbstractResolver`; it does not replace unrelated HTTPX clients.

`BtcOidcPinnedResolver` resolves only the configured hostname, validates every returned A/AAAA address, rejects the entire answer set if any address is prohibited, and returns validated numeric addresses directly to the connector. DNS caching and connection reuse are disabled. The original URL hostname remains in the request so TLS certificate hostname validation and SNI use the configured name.

The exact aiohttp resolver/connector behavior has been exercised by deterministic tests and CI against the dependency resolved by the project. This is still an isolated component, not a production provider integration.

A transport implementation based on HTTPX is acceptable only if it can prove, with tests, that the socket connects to the exact IP address already validated while retaining TLS hostname verification. A separate DNS lookup followed by a regular HTTPX request does not meet this requirement.

## 3. Fixed destination and request policy

At construction time, validate the exact configured URI using `BtcOidcJwksPolicy`. For every fetch:
- require the URI to equal the policy's configured `jwks_uri`;
- require HTTPS, port 443/default only, exact DNS hostname allowlist, fixed path, and no userinfo, query, or fragment;
- reject request parameters, caller headers, proxy URLs, alternate hosts, and URL overrides;
- disable environment-derived proxies (`trust_env=False`) and do not support redirects;
- issue only GET, with a fixed minimal header set and `Accept-Encoding: identity`;
- require status 200 and an expected JSON media type (allow only explicitly reviewed media-type parameters);
- never forward cookies, authorization headers, client credentials, or user input;
- do not follow redirects, including same-host redirects.

The fetcher must not accept a generic URL argument from an API request, JWT header, query parameter, or user configuration endpoint.

## 4. DNS resolution and SSRF controls

The custom resolver must resolve the configured hostname for each new connection. Disable connector DNS caching. Disable connection reuse initially (`force_close=True`) so every fetch obtains a fresh resolution and validated connection; reconsider pooling only after a separate review proves that reuse cannot bypass the intended address-validation lifetime.

For each DNS answer:
- require at least one usable A/AAAA address;
- parse every returned address with `ipaddress.ip_address`;
- reject the entire DNS answer if any address is not globally routable, including loopback, private, link-local, unspecified, multicast, reserved, IPv4-mapped prohibited IPv6, and other non-global ranges;
- reject malformed, scoped, or unexpected address families;
- do not merely filter private answers while retaining public ones; mixed public/private answers fail closed;
- return the exact validated address records to the connector without another hostname lookup;
- do not resolve CNAME targets through an independent unvalidated path; the resolver's final address set is what must be validated;
- bound DNS resolution time and the number of returned addresses.

The resolver must not accept an IP literal, localhost, single-label hostname, wildcard, or hostname outside the exact allowlist. The transport must not trust a DNS answer just because the hostname itself passed URI validation.

The TLS connection must still authenticate the original configured DNS hostname (certificate hostname validation and SNI). Never disable TLS verification and never substitute the IP literal as the TLS server name.

## 5. HTTP response and resource bounds

Use finite, separately configured connect, socket-connect, read, and total timeouts. Enforce a maximum response size while streaming, not only from `Content-Length`. Reject:
- missing, malformed, negative, or over-limit content length where present;
- streamed bodies exceeding the byte limit, including chunked responses;
- compressed content encodings unless decompression and both compressed/decompressed bounds are explicitly implemented and tested;
- unexpected content types, non-200 status, malformed response framing, and incomplete reads.

Request identity encoding and reject any non-identity `Content-Encoding` in the initial implementation. Read in bounded chunks and abort/close immediately when the cap is crossed. Do not call an unbounded convenience method such as `response.read()` before checking the body size.

No automatic retries in the transport. Retry/refresh behavior belongs to the bounded JWKS cache, which already serializes refreshes and rate-limits unknown-`kid` refreshes. Do not retry redirects, TLS failures, certificate errors, oversized responses, or parse failures.

## 6. Cache integration

The transport returns raw bounded response bytes only. The existing `BtcOidcJwksCache` remains responsible for:
- parsing through `parse_btc_oidc_jwks`;
- single-flight refresh;
- TTL and unknown-`kid` refresh throttling;
- refusing to serve expired stale keys after refresh failure.

The cache must receive only this reviewed transport implementation in any future OIDC integration. Do not expose a generic fetcher injection point to runtime API requests. Keep the provider policy immutable and server-configured.

## 7. Required deterministic and adversarial tests

Use injected DNS answers and a local deterministic HTTPS server; tests must not contact a public identity provider.

DNS and connection:
- all-public IPv4 and IPv6 answers connect only to one of the returned validated addresses;
- loopback, private, link-local, multicast, reserved, unspecified, scoped, malformed, and IPv4-mapped prohibited answers are rejected;
- mixed public/private answer sets are rejected in full;
- DNS answer changes between fetches are re-resolved and revalidated;
- a simulated DNS-rebinding answer cannot cause a second unpinned lookup;
- resolver timeout, excessive answer count, empty answer, and unexpected family fail closed;
- TLS hostname mismatch and untrusted certificate fail closed;
- SNI and certificate validation use the configured hostname, not the pinned IP;
- connection reuse is disabled and verified; if later enabled, tests prove each reused connection's trust lifetime.

HTTP:
- exact URI only; attempted alternate URL, proxy, environment proxy, credentials, query, fragment, or caller override is rejected;
- 301/302/303/307/308 redirects are rejected without following;
- non-200 status and unexpected content type are rejected;
- connect, socket-connect, read, and total timeouts are enforced;
- Content-Length above limit is rejected before body consumption;
- chunked/streamed body crossing the cap is aborted at the cap;
- compressed response is rejected;
- malformed framing and truncated response fail closed;
- no cookies, credentials, tokens, or sensitive response bodies appear in logs.

Integration:
- valid bounded JWKS bytes are passed to the existing parser and cache;
- cache refresh failure does not expose expired keys;
- unknown-`kid` refresh remains bounded under concurrent requests;
- a malformed or malicious response never replaces the last cache entry as fresh;
- tests cover SQLite and PostgreSQL only where persistence is involved; this transport/cache layer itself should remain persistence-free.

## 8. Operational constraints

- No live provider configuration or production secret is added.
- No network fetcher is wired into OIDC login, admin routes, or middleware.
- No production authentication is enabled.
- Log only bounded reason codes, provider ID, and correlation ID; never log raw tokens, key material, response bodies, or full secret-bearing URLs.
- Network egress should additionally be restricted at the deployment layer to the explicitly configured provider host where practical; application checks are not a substitute for infrastructure egress controls.
- Any change to resolver, connector, TLS, proxy, redirect, decompression, or pooling behavior requires security review and the full adversarial test matrix.

## 9. References

- aiohttp advanced client documentation: custom connectors, DNS cache controls, and TLS configuration.
- aiohttp client reference: `TCPConnector` custom resolver, DNS cache, TLS, and connection lifecycle options.

The library documentation informs the candidate design only; the exact dependency version and behavior must be verified against the version pinned by the project before implementation.


## 10. Implementation and CI status — isolated HTTPS transport

The repository now contains:
- `src/bot/btc_security_jwks_transport.py`;
- `tests/test_btc_security_jwks_transport.py`;
- `tests/test_btc_security_jwks_transport_https.py`.

The transport currently enforces:
- exact equality with the server-configured JWKS URI and revalidation of the immutable JWKS policy at the network boundary;
- exact configured DNS hostname and port 443 only;
- per-connection custom DNS resolution, bounded answer count, rejection of malformed/scoped/special-purpose/non-global addresses, and fail-closed handling of mixed public/private answers;
- direct return of validated numeric DNS results to aiohttp, with DNS cache disabled and connection reuse disabled;
- TLS verification retained for the configured hostname; no insecure SSL mode;
- no environment proxy, no explicit proxy, no redirects, no cookies, and identity content encoding only;
- finite DNS-resolution, total, connect, socket-connect, and socket-read timeouts; DNS resolution has its own asyncio.wait_for deadline rather than relying only on the HTTP client's connection timeout;
- status, media type, content-encoding, content-length and transfer-encoding checks;
- bounded streaming response reads and rejection of empty/oversized bodies.

CI run 2076 passed on exact commit `fa3ac57d436065d2a5a43a1886cc7b28891ba0ea`: 1300 tests passed, Ruff passed, and all workflow steps passed, including SQLite/PostgreSQL test execution, encrypted backup/restore, Compose validation, and DEMO/full-stack smoke tests. The local TLS integration tests specifically exercise successful hostname verification with SNI, certificate hostname mismatch rejection, and redirect rejection.

### Remaining validation and integration work

This result does not establish production readiness. Still required:
- review and test DNS resolver timeout behavior, address-family handling, DNS changes across separate fetches, and proof that each fresh connection uses only the validated address result;
- add real-server tests for chunked oversized responses, truncated/malformed framing, and timeout behavior (the current streamed-size test is deterministic but uses a fake response stream);
- test failure behavior for untrusted certificates in addition to hostname mismatch;
- wire this transport only as the fixed fetcher for `BtcOidcJwksCache`, with no caller-controlled fetcher or URI injection at runtime;
- add deterministic end-to-end local-provider tests for transport + parser + cache rotation/unknown-`kid` refresh and stale-key failure;
- complete provider configuration, discovery/token endpoint policy, callback, token exchange, session middleware, and independent security review before any OIDC route is mounted.

No production identity provider, live credentials, OIDC routes, admin middleware, or production authentication are enabled. The project remains read-only and Paper Trading only.


## 11. Cache factory integration — current status

The cache now exposes `BtcOidcJwksCache.from_https(...)`. This production-oriented factory constructs `BtcOidcJwksHttpsTransport` from the immutable server-side `BtcOidcJwksPolicy` and supplies it as the cache fetcher. The factory intentionally does not accept a caller-provided fetcher or URI override.

The lower-level cache constructor still accepts an injected fetcher for isolated unit tests. Runtime OIDC/provider code must use `from_https`; it must not expose the generic constructor or fetcher injection to request data or user-controlled configuration.

Added `tests/test_btc_security_jwks_integration.py` coverage verifies:
- factory construction binds the configured transport boundary to the cache;
- raw JWKS bytes are parsed and cached through the existing strict parser;
- a newly rotated `kid` triggers the bounded unknown-key refresh and replaces the prior key set;
- an expired cached key is not served if the secure transport refresh fails.

The transport is also covered by `tests/test_btc_security_jwks_end_to_end.py`, which starts a local TLS server and exercises the real `BtcOidcJwksCache.from_https(...)` factory, real HTTPS transport, strict parser, and cache together. The test verifies initial key retrieval, unknown-`kid` refresh to a rotated key, and fail-closed behavior after the refreshed endpoint returns an error once the cache entry has expired. The test uses a test-only loopback connector override and test CA; production resolver and policy code are not weakened. No public identity provider is contacted.

CI run 2089 (`https://github.com/russer111/test-connection/actions/runs/51110608085`) passed on exact commit `ef27562711b726638fe6ff0f58a6ea92896ae6eb`. The subsequent DNS-deadline and concurrency-hardening changes were validated by CI run 2094 (`https://github.com/russer111/test-connection/actions/runs/51114089101`) on exact commit `38fe36fa0b42e77946174326b9d84eb39f1f3320`. The complete workflow passed, including SQLite/PostgreSQL tests, Ruff, shell/portal syntax, encrypted backup/restore, Compose validation, and DEMO/full-stack smoke tests.

### 12. DNS deadline and concurrent refresh hardening

The pinned resolver now wraps each injected/system getaddrinfo operation in an independent finite deadline (dns_timeout_seconds, default 3 seconds, maximum 30 seconds). A DNS timeout is converted to a fail-closed resolver error; it does not fall back to an unpinned lookup. The HTTPS transport exposes this as timeout_dns_seconds and passes it only to the policy-bound resolver.

New deterministic tests cover:
- a stalled DNS callback exceeding its dedicated deadline;
- changed DNS answers on consecutive resolver calls, with each answer set independently validated;
- concurrent unknown-kid lookups sharing one serialized refresh rather than producing a burst of outbound requests.

The cache concurrency test is an in-memory deterministic test; the local-TLS end-to-end test continues to cover the real transport/cache path. CI run 2094 passed on exact commit `38fe36fa0b42e77946174326b9d84eb39f1f3320`; all workflow stages completed successfully.

Production restrictions remain unchanged: no provider configuration, discovery, token exchange, OIDC callback, login/session middleware, admin routes, or live authentication are enabled.
