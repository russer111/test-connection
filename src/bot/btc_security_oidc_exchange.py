"""Provider-bound authorization-code exchange adapter.

This adapter binds one immutable provider profile to one fixed token-endpoint
policy and the pinned HTTPS transport. It never accepts endpoint URLs from a
browser request and never retries a consumed authorization code.
"""
from __future__ import annotations

import base64
import re
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import quote_plus

from bot.btc_security_oidc_provider import BtcOidcProviderConfig
from bot.btc_security_oidc_token_response import (
    BtcOidcTokenResponsePolicy,
    parse_btc_oidc_token_response,
)
from bot.btc_security_oidc_token_transport import (
    BtcOidcTokenEndpointHttpsTransport,
    BtcOidcTokenEndpointPolicy,
    BtcOidcTokenTransportError,
)


_CODE_VERIFIER = re.compile(r"^[A-Za-z0-9._~-]{43,128}$")


class BtcOidcTokenSecretResolver(Protocol):
    """Server-side secret manager adapter; never browser- or DB-backed."""

    async def resolve(self, reference: str) -> str:
        """Resolve one configured secret reference."""


class BtcOidcAuthorizationCodeExchangeError(RuntimeError):
    """Generic fail-closed error for authorization-code exchange."""


@dataclass(frozen=True, slots=True)
class BtcOidcAuthorizationCodeExchanger:
    """Exchange one authorization code using one fixed provider and endpoint."""

    provider: BtcOidcProviderConfig
    endpoint_policy: BtcOidcTokenEndpointPolicy
    transport: BtcOidcTokenEndpointHttpsTransport
    response_policy: BtcOidcTokenResponsePolicy
    secret_resolver: BtcOidcTokenSecretResolver | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.provider, BtcOidcProviderConfig):
            raise ValueError("a validated OIDC provider profile is required")
        if not isinstance(self.endpoint_policy, BtcOidcTokenEndpointPolicy):
            raise ValueError("a validated OIDC token endpoint policy is required")
        if not isinstance(self.transport, BtcOidcTokenEndpointHttpsTransport):
            raise ValueError("the pinned OIDC token HTTPS transport is required")
        if self.transport.policy != self.endpoint_policy:
            raise ValueError("OIDC token transport and endpoint policy must match")
        if self.endpoint_policy.client_authentication_method != self.provider.client_authentication_method:
            raise ValueError("OIDC provider and token endpoint authentication policies must match")
        if (
            self.provider.token_uri is None
            or self.endpoint_policy.token_uri != self.provider.token_uri
            or self.endpoint_policy.allowed_hosts != self.provider.token_endpoint_allowed_hosts
        ):
            raise ValueError("OIDC token endpoint policy must exactly match the trusted provider profile")
        if self.provider.client_authentication_method == "private_key_jwt":
            raise ValueError("private_key_jwt requires a separately reviewed assertion signer")
        if self.provider.client_authentication_method == "client_secret_basic":
            if self.secret_resolver is None:
                raise ValueError("OIDC client secret manager adapter is required")
        elif self.secret_resolver is not None:
            raise ValueError("OIDC secret manager adapter is not valid for this client method")
        if not isinstance(self.response_policy, BtcOidcTokenResponsePolicy):
            raise ValueError("a strict OIDC token response policy is required")
        if self.response_policy.expected_scopes != self.provider.required_scopes:
            raise ValueError("OIDC token response scopes must match provider configuration")
        if self.response_policy.max_response_bytes > self.endpoint_policy.max_response_bytes:
            raise ValueError("OIDC response parser limit cannot exceed transport response limit")
        if self.endpoint_policy.max_response_bytes > self.provider.max_token_response_bytes:
            raise ValueError("OIDC token transport limit exceeds provider response policy")

    @property
    def provider_id(self) -> str:
        return self.provider.provider_id

    async def _authorization_header(self) -> str | None:
        if self.provider.client_authentication_method == "none":
            return None
        reference = self.provider.client_secret_reference
        if not reference or self.secret_resolver is None:
            raise BtcOidcAuthorizationCodeExchangeError(
                "OIDC client authentication is not available"
            )
        try:
            secret = await self.secret_resolver.resolve(reference)
        except Exception as exc:
            raise BtcOidcAuthorizationCodeExchangeError(
                "OIDC client authentication is not available"
            ) from exc
        if (
            not isinstance(secret, str)
            or not secret
            or len(secret) > 4096
            or any(ord(char) < 0x20 or ord(char) == 0x7F for char in secret)
        ):
            raise BtcOidcAuthorizationCodeExchangeError(
                "OIDC client authentication is not available"
            )
        # RFC 6749 §2.3.1: form-encode each credential before HTTP Basic encoding.
        credentials = (
            quote_plus(self.provider.client_id, safe="")
            + ":"
            + quote_plus(secret, safe="")
        ).encode("ascii")
        return "Basic " + base64.b64encode(credentials).decode("ascii")

    async def exchange_code(
        self,
        *,
        code: str,
        redirect_uri: str,
        code_verifier: str,
    ) -> str:
        """Exchange exactly once and return only the ID-token candidate."""
        if (
            not isinstance(code, str)
            or not code
            or len(code) > 4096
            or code != code.strip()
            or any(ord(char) < 0x21 or ord(char) == 0x7F for char in code)
            or not self.provider.accepts_callback(redirect_uri)
            or not isinstance(code_verifier, str)
            or not _CODE_VERIFIER.fullmatch(code_verifier)
        ):
            raise BtcOidcAuthorizationCodeExchangeError(
                "OIDC authorization-code exchange input is invalid"
            )
        fields: list[tuple[str, str]] = [
            ("grant_type", "authorization_code"),
            ("code", code),
            ("redirect_uri", redirect_uri),
            ("code_verifier", code_verifier),
        ]
        if self.provider.client_authentication_method == "none":
            fields.append(("client_id", self.provider.client_id))
        try:
            authorization_header = await self._authorization_header()
            response_body = await self.transport.post_authorization_code(
                token_uri=self.endpoint_policy.token_uri,
                fields=tuple(fields),
                authorization_header=authorization_header,
            )
            parsed = parse_btc_oidc_token_response(
                response_body,
                policy=self.response_policy,
            )
        except BtcOidcAuthorizationCodeExchangeError:
            raise
        except (BtcOidcTokenTransportError, ValueError, TypeError) as exc:
            raise BtcOidcAuthorizationCodeExchangeError(
                "OIDC authorization-code exchange failed"
            ) from exc
        except Exception as exc:
            raise BtcOidcAuthorizationCodeExchangeError(
                "OIDC authorization-code exchange failed"
            ) from exc
        return parsed.id_token
