"""Immutable, fail-closed configuration for one trusted OIDC provider.

This module validates operator-supplied configuration only. It performs no
discovery, network access, secret retrieval, login, callback handling, or routing.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from urllib.parse import urlsplit

from bot.btc_security_jwks import BtcOidcJwksPolicy


_PROVIDER_ID = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")


def _https_url(value: str, name: str, *, allow_root: bool) -> str:
    if not isinstance(value, str) or not value or len(value) > 2048:
        raise ValueError(f"{name} must be a non-empty bounded HTTPS URL")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise ValueError(f"{name} is malformed") from exc
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.query
        or parsed.fragment
        or port not in (None, 443)
        or (not allow_root and (parsed.path in ("", "/") or "*" in parsed.path))
    ):
        raise ValueError(f"{name} must be a fixed HTTPS URL without credentials, query, or fragment")
    return value


@dataclass(frozen=True, slots=True)
class BtcOidcProviderConfig:
    """One explicitly provisioned provider profile; never selected by a request."""

    provider_id: str
    issuer: str
    client_id: str
    callback_uris: tuple[str, ...]
    jwks_policy: BtcOidcJwksPolicy
    allowed_signing_algorithms: tuple[str, ...] = ("RS256",)
    required_scopes: tuple[str, ...] = ("openid",)
    client_authentication_method: str = "none"
    client_secret_reference: str | None = None
    connect_timeout_seconds: float = 3.0
    read_timeout_seconds: float = 5.0
    max_token_response_bytes: int = 65_536
    token_uri: str | None = None
    token_endpoint_allowed_hosts: tuple[str, ...] = ()
    authorization_uri: str | None = None
    authorization_endpoint_allowed_hosts: tuple[str, ...] = ()
    require_authorization_response_iss: bool = True

    def __post_init__(self) -> None:
        if not isinstance(self.provider_id, str) or not _PROVIDER_ID.fullmatch(self.provider_id):
            raise ValueError("OIDC provider_id must be a configured identifier")
        _https_url(self.issuer, "OIDC issuer", allow_root=True)
        if (
            not isinstance(self.client_id, str)
            or not self.client_id
            or self.client_id != self.client_id.strip()
            or len(self.client_id) > 512
        ):
            raise ValueError("OIDC client_id must be a non-empty bounded exact string")
        if (
            not isinstance(self.callback_uris, tuple)
            or not self.callback_uris
            or len(self.callback_uris) > 16
        ):
            raise ValueError("OIDC callback URIs must be a non-empty immutable tuple")
        for uri in self.callback_uris:
            _https_url(uri, "OIDC callback URI", allow_root=False)
        if len(set(self.callback_uris)) != len(self.callback_uris):
            raise ValueError("OIDC callback URIs must be unique")
        if not isinstance(self.jwks_policy, BtcOidcJwksPolicy):
            raise ValueError("OIDC JWKS policy must be a validated immutable policy")
        if (
            not isinstance(self.allowed_signing_algorithms, tuple)
            or not self.allowed_signing_algorithms
            or any(not isinstance(item, str) for item in self.allowed_signing_algorithms)
            or len(set(self.allowed_signing_algorithms)) != len(self.allowed_signing_algorithms)
            or any(item not in {"RS256", "ES256"} for item in self.allowed_signing_algorithms)
        ):
            raise ValueError("OIDC signing algorithms must be a unique immutable supported allowlist")
        if self.allowed_signing_algorithms != self.jwks_policy.allowed_algorithms:
            raise ValueError("OIDC token and JWKS algorithm policies must match exactly")
        if (
            not isinstance(self.required_scopes, tuple)
            or not self.required_scopes
            or any(not isinstance(scope, str) or not re.fullmatch(r"[a-zA-Z0-9._:-]{1,64}", scope)
                   for scope in self.required_scopes)
            or len(set(self.required_scopes)) != len(self.required_scopes)
            or "openid" not in self.required_scopes
            or "offline_access" in self.required_scopes
        ):
            raise ValueError("OIDC scopes must be a unique immutable list including openid and excluding offline_access")
        if (
            not isinstance(self.client_authentication_method, str)
            or self.client_authentication_method not in {"none", "client_secret_basic", "private_key_jwt"}
        ):
            raise ValueError("OIDC client authentication method is unsupported")
        if self.client_authentication_method == "client_secret_basic":
            if (
                not isinstance(self.client_secret_reference, str)
                or not self.client_secret_reference.strip()
                or len(self.client_secret_reference) > 512
                or self.client_secret_reference != self.client_secret_reference.strip()
            ):
                raise ValueError("OIDC client secret must be referenced through a bounded secret-manager reference")
        elif self.client_secret_reference is not None:
            raise ValueError("OIDC client secret reference is not valid for this authentication method")
        for name, value in (
            ("connect_timeout_seconds", self.connect_timeout_seconds),
            ("read_timeout_seconds", self.read_timeout_seconds),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                or not 0.1 <= value <= 15
            ):
                raise ValueError(f"{name} must be between 0.1 and 15 seconds")
        if (
            isinstance(self.max_token_response_bytes, bool)
            or not isinstance(self.max_token_response_bytes, int)
            or not 1024 <= self.max_token_response_bytes <= 262_144
        ):
            raise ValueError("OIDC token response size limit is invalid")
        if self.token_uri is None:
            if self.token_endpoint_allowed_hosts:
                raise ValueError("OIDC token endpoint allowlist requires a configured token URI")
        else:
            _https_url(self.token_uri, "OIDC token endpoint URI", allow_root=False)
            if (
                not isinstance(self.token_endpoint_allowed_hosts, tuple)
                or not self.token_endpoint_allowed_hosts
                or any(
                    not isinstance(host, str)
                    or not host
                    or not host.isascii()
                    or host != host.strip()
                    or len(host) > 253
                    or host.endswith(".")
                    for host in self.token_endpoint_allowed_hosts
                )
                or len(set(host.lower() for host in self.token_endpoint_allowed_hosts))
                != len(self.token_endpoint_allowed_hosts)
            ):
                raise ValueError("OIDC token endpoint hosts must be a unique immutable allowlist")
            endpoint_host = urlsplit(self.token_uri).hostname
            allowed = {host.lower() for host in self.token_endpoint_allowed_hosts}
            if endpoint_host is None or endpoint_host.lower() not in allowed:
                raise ValueError("OIDC token endpoint host is not in its configured allowlist")

        if not isinstance(self.require_authorization_response_iss, bool):
            raise ValueError("OIDC authorization response issuer requirement must be boolean")
        if self.authorization_uri is None:
            if self.authorization_endpoint_allowed_hosts:
                raise ValueError("OIDC authorization endpoint allowlist requires a configured authorization URI")
        else:
            _https_url(self.authorization_uri, "OIDC authorization endpoint URI", allow_root=False)
            if (
                not isinstance(self.authorization_endpoint_allowed_hosts, tuple)
                or not self.authorization_endpoint_allowed_hosts
                or any(
                    not isinstance(host, str)
                    or not host
                    or not host.isascii()
                    or host != host.strip()
                    or len(host) > 253
                    or host.endswith(".")
                    for host in self.authorization_endpoint_allowed_hosts
                )
                or len(set(host.lower() for host in self.authorization_endpoint_allowed_hosts))
                != len(self.authorization_endpoint_allowed_hosts)
            ):
                raise ValueError("OIDC authorization endpoint hosts must be a unique immutable allowlist")
            endpoint_host = urlsplit(self.authorization_uri).hostname
            allowed = {host.lower() for host in self.authorization_endpoint_allowed_hosts}
            if endpoint_host is None or endpoint_host.lower() not in allowed:
                raise ValueError("OIDC authorization endpoint host is not in its configured allowlist")

    def accepts_callback(self, callback_uri: str) -> bool:
        """Return true only for a byte-for-byte configured callback URI."""
        return isinstance(callback_uri, str) and callback_uri in self.callback_uris
