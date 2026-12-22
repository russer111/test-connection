# BTC OIDC Provider Configuration — Implementation Baseline

Status: configuration validation only. No provider is selected, no credentials are provisioned, and no login or administrative route is enabled.

## Implemented boundary

`src/bot/btc_security_oidc_provider.py` defines an immutable `BtcOidcProviderConfig` for one operator-provisioned provider profile. It validates:

- stable local provider identifier;
- exact HTTPS issuer and callback URI syntax;
- finite, exact callback URI allowlist (no wildcard matching);
- a prevalidated JWKS policy and exact agreement between token/JWKS algorithm allowlists;
- immutable scope allowlist requiring `openid` and excluding `offline_access`;
- explicit supported client-authentication method;
- optional client secret reference only (never a secret value);
- bounded connect/read timeouts and token-response size.

The profile does not perform discovery, network requests, secret-manager access, token exchange, ID-token validation, identity lookup, session issuance, or routing. It is not yet wired into application startup or a login endpoint.

## Security decisions

1. Provider selection is by trusted server configuration only. No request parameter can select a provider, issuer, endpoint, client ID, algorithm, or callback.
2. Issuer and callback values are exact strings; callback acceptance is byte-for-byte membership in the configured tuple.
3. JWKS URI and DNS/IP trust remain governed by `BtcOidcJwksPolicy` and the dedicated pinned HTTPS transport.
4. Token and JWKS algorithm allowlists must match exactly to avoid policy drift.
5. The initial scope policy excludes offline access; refresh-token persistence is not part of this phase.
6. A client secret is represented only by a secret-manager reference. Secret retrieval and supported token-endpoint authentication remain future work.

## Not enabled / remaining work

- No production provider, client ID, callback hostname, secret reference, or assurance mapping has been selected.
- No discovery or token endpoint configuration/transport exists in this module.
- No HTTP routes, callback handler, session middleware, CSRF/Origin controls, or admin APIs are mounted by this change.
- No startup loader or secret manager adapter consumes this profile yet.
- Configuration validation does not replace provider-specific OIDC conformance review or independent security review.

The project remains read-only and Paper Trading only. This change does not add transaction signing, wallet access, or real trade execution.


## Token endpoint binding

The provider profile now optionally carries `token_uri` and an immutable `token_endpoint_allowed_hosts` tuple. The provider-bound code-exchange adapter requires both values and requires exact equality with the HTTPS transport policy; it refuses to construct if the endpoint URI or host allowlist differs. Provider profiles without these fields remain valid as static validation-only profiles, but cannot be used to construct the production exchange adapter. The token endpoint is still operator-supplied; discovery and live provider selection are not implemented.
