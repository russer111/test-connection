"""Immutable deployment policy for a future, disabled-by-default OIDC HTTP adapter.

This module deliberately mounts no routes and reads no request headers or environment
variables. Public origin and trusted ingress data must be injected by the deployment
composition root after operator configuration has been validated.
"""
from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass
from urllib.parse import urlsplit


_CALLBACK_PATH = "/v1/admin/auth/oidc/callback"
_DNS_LABEL = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")


def _canonical_https_origin(value: str) -> str:
    if not isinstance(value, str) or not value or len(value) > 512:
        raise ValueError("OIDC public origin must be a non-empty HTTPS origin")
    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as exc:
        raise ValueError("OIDC public origin is invalid") from exc
    host = parsed.hostname
    if (
        parsed.scheme != "https"
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or value != value.strip()
    ):
        raise ValueError("OIDC public origin must be a canonical HTTPS origin")
    if port not in (None, 443):
        raise ValueError("OIDC public origin may use only the default HTTPS port")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        if len(host) > 253 or not all(_DNS_LABEL.fullmatch(label) for label in host.rstrip(".").split(".")):
            raise ValueError("OIDC public origin hostname is invalid")
        if host.endswith("."):
            raise ValueError("OIDC public origin hostname must not have a trailing dot")
    authority = host.lower()
    if ":" in authority:
        authority = f"[{authority}]"
    return f"https://{authority}"


@dataclass(frozen=True, slots=True)
class BtcOidcHttpDeploymentPolicy:
    """Trusted, immutable ingress settings injected into a future OIDC route adapter."""

    enabled: bool = False
    public_origin: str | None = None
    allowed_origins: tuple[str, ...] = ()
    trusted_proxy_networks: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.enabled, bool):
            raise ValueError("OIDC HTTP enabled flag must be boolean")
        if not isinstance(self.allowed_origins, tuple) or not isinstance(self.trusted_proxy_networks, tuple):
            raise ValueError("OIDC origin and proxy allowlists must be immutable tuples")
        if any(not isinstance(item, str) or not item for item in self.allowed_origins):
            raise ValueError("OIDC allowed origins must be non-empty strings")
        if any(not isinstance(item, str) or not item for item in self.trusted_proxy_networks):
            raise ValueError("OIDC trusted proxy networks must be non-empty strings")
        if len(set(self.allowed_origins)) != len(self.allowed_origins):
            raise ValueError("OIDC allowed origins must be unique")
        if len(set(self.trusted_proxy_networks)) != len(self.trusted_proxy_networks):
            raise ValueError("OIDC trusted proxy networks must be unique")

        if self.public_origin is None:
            if self.enabled or self.allowed_origins or self.trusted_proxy_networks:
                raise ValueError("OIDC ingress policy requires an explicit public origin")
            return

        canonical = _canonical_https_origin(self.public_origin)
        if canonical != self.public_origin:
            raise ValueError("OIDC public origin must already be canonical")
        if not self.allowed_origins:
            raise ValueError("OIDC ingress policy requires an explicit Origin allowlist")
        normalized_origins = tuple(_canonical_https_origin(item) for item in self.allowed_origins)
        if normalized_origins != self.allowed_origins:
            raise ValueError("OIDC allowed origins must be canonical HTTPS origins")
        if canonical not in normalized_origins:
            raise ValueError("OIDC public origin must be included in the Origin allowlist")

        for network in self.trusted_proxy_networks:
            if not isinstance(network, str) or not network or len(network) > 128:
                raise ValueError("OIDC trusted proxy network entry is invalid")
            try:
                parsed_network = ipaddress.ip_network(network, strict=True)
            except ValueError as exc:
                raise ValueError("OIDC trusted proxy network must be a strict IP/CIDR") from exc
            if parsed_network.prefixlen == 0:
                raise ValueError("OIDC trusted proxy network must not be a default route")

        if self.enabled and not self.trusted_proxy_networks:
            raise ValueError("OIDC HTTP cannot be enabled without an explicit trusted proxy network")

    @property
    def callback_uri(self) -> str | None:
        """Return the fixed callback URI; never derive it from request headers."""
        if self.public_origin is None:
            return None
        return self.public_origin + _CALLBACK_PATH

    def accepts_origin(self, origin: str | None) -> bool:
        """Exact Origin comparison; absent, null, malformed and foreign values fail closed."""
        if not isinstance(origin, str) or not origin or origin == "null":
            return False
        try:
            canonical = _canonical_https_origin(origin)
        except ValueError:
            return False
        return canonical == origin and canonical in self.allowed_origins
