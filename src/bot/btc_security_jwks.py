"""Strict parsing and trust-policy checks for configured OIDC JWKS documents.

No network requests are performed here. The caller must obtain bytes only from a
server-configured endpoint using a transport that rejects redirects and validates
the resolved destination IP on every connection (including DNS rebinding).
"""
from __future__ import annotations

import ipaddress
import json
import re
from dataclasses import dataclass
from typing import Any, Mapping
from urllib.parse import urlsplit

import jwt


_KID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_PRIVATE_RSA_FIELDS = frozenset({"d", "p", "q", "dp", "dq", "qi", "oth"})


def _unique_json_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON object member")
        result[key] = value
    return result


class BtcOidcJwksError(ValueError):
    """Raised when a configured JWKS endpoint or document is not trustworthy."""


@dataclass(frozen=True, slots=True)
class BtcOidcJwksPolicy:
    jwks_uri: str
    allowed_hosts: tuple[str, ...]
    allowed_algorithms: tuple[str, ...] = ("RS256",)
    max_response_bytes: int = 65_536
    max_keys: int = 32

    def __post_init__(self) -> None:
        if (
            not self.allowed_hosts
            or len(set(self.allowed_hosts)) != len(self.allowed_hosts)
            or any(not isinstance(host, str) or not host or host != host.strip() for host in self.allowed_hosts)
        ):
            raise ValueError("JWKS allowed_hosts must be a non-empty unique allowlist")
        if not self.allowed_algorithms or len(set(self.allowed_algorithms)) != len(self.allowed_algorithms):
            raise ValueError("JWKS algorithms must be a non-empty unique allowlist")
        if any(item not in {"RS256", "ES256"} for item in self.allowed_algorithms):
            raise ValueError("JWKS algorithm is not supported")
        if (
            isinstance(self.max_response_bytes, bool)
            or not isinstance(self.max_response_bytes, int)
            or not 1 <= self.max_response_bytes <= 1_048_576
        ):
            raise ValueError("JWKS response size limit is invalid")
        if (
            isinstance(self.max_keys, bool)
            or not isinstance(self.max_keys, int)
            or not 1 <= self.max_keys <= 128
        ):
            raise ValueError("JWKS key-count limit is invalid")
        validate_btc_oidc_jwks_uri(self.jwks_uri, self.allowed_hosts)


def validate_btc_oidc_jwks_uri(uri: str, allowed_hosts: tuple[str, ...]) -> str:
    """Require one exact, operator-configured HTTPS endpoint and a public host."""
    if not isinstance(uri, str) or not uri or len(uri) > 2048:
        raise BtcOidcJwksError("JWKS URI is missing or oversized")
    try:
        parsed = urlsplit(uri)
        port = parsed.port
    except ValueError as exc:
        raise BtcOidcJwksError("JWKS URI is malformed") from exc
    host = parsed.hostname
    if (
        parsed.scheme != "https"
        or not host
        or parsed.username is not None
        or parsed.password is not None
        or parsed.fragment
        or parsed.query
        or port not in (None, 443)
        or parsed.path in ("", "/")
    ):
        raise BtcOidcJwksError(
            "JWKS URI must be a fixed HTTPS endpoint without credentials, query, or fragment"
        )
    normalized_host = host.rstrip(".").lower()
    allowed = {item.rstrip(".").lower() for item in allowed_hosts}
    if normalized_host not in allowed:
        raise BtcOidcJwksError("JWKS host is not in the configured allowlist")
    # Reject local-name resolution even if an operator accidentally adds such
    # a name to the allowlist. DNS rebinding/private resolved IPs must still be
    # blocked by the eventual network transport on every connection.
    if (
        normalized_host == "localhost"
        or normalized_host.endswith(".localhost")
        or "." not in normalized_host
    ):
        raise BtcOidcJwksError("JWKS endpoint cannot use a local hostname")
    try:
        address = ipaddress.ip_address(normalized_host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise BtcOidcJwksError("JWKS endpoint cannot use a non-public IP address")
    return uri


def parse_btc_oidc_jwks(
    response_body: bytes,
    *,
    policy: BtcOidcJwksPolicy,
) -> dict[str, Any]:
    """Parse a bounded public JWKS and return trusted PyJWT key objects by kid."""
    if not isinstance(response_body, bytes) or not response_body:
        raise BtcOidcJwksError("JWKS response is empty or not bytes")
    if len(response_body) > policy.max_response_bytes:
        raise BtcOidcJwksError("JWKS response exceeds configured size limit")
    try:
        document = json.loads(response_body, object_pairs_hook=_unique_json_object)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as exc:
        raise BtcOidcJwksError("JWKS response is not valid JSON") from exc
    if not isinstance(document, Mapping) or set(document) != {"keys"}:
        raise BtcOidcJwksError("JWKS document must contain only a keys array")
    raw_keys = document["keys"]
    if not isinstance(raw_keys, list) or not raw_keys or len(raw_keys) > policy.max_keys:
        raise BtcOidcJwksError("JWKS keys array is empty or exceeds configured limit")

    result: dict[str, Any] = {}
    seen_kids: set[str] = set()
    for item in raw_keys:
        if not isinstance(item, Mapping):
            raise BtcOidcJwksError("JWKS key entry must be an object")
        kid = item.get("kid")
        if not isinstance(kid, str) or not _KID_PATTERN.fullmatch(kid):
            raise BtcOidcJwksError("JWKS key identifier is missing or invalid")
        if kid in seen_kids:
            raise BtcOidcJwksError("JWKS contains a duplicate key identifier")
        seen_kids.add(kid)
        if _PRIVATE_RSA_FIELDS.intersection(item):
            raise BtcOidcJwksError("JWKS must not contain private key material")
        if item.get("use") not in (None, "sig"):
            continue
        key_ops = item.get("key_ops")
        if key_ops is not None and (
            not isinstance(key_ops, list)
            or "verify" not in key_ops
            or any(value != "verify" for value in key_ops)
        ):
            continue
        algorithm = item.get("alg")
        if algorithm is not None and algorithm not in policy.allowed_algorithms:
            continue
        kty = item.get("kty")
        compatible = (
            (
                kty == "RSA"
                and "RS256" in policy.allowed_algorithms
                and algorithm in (None, "RS256")
            )
            or (
                kty == "EC"
                and item.get("crv") == "P-256"
                and "ES256" in policy.allowed_algorithms
                and algorithm in (None, "ES256")
            )
        )
        if not compatible:
            continue
        try:
            key = jwt.PyJWK.from_dict(dict(item), algorithm=algorithm).key
        except (jwt.PyJWTError, TypeError, ValueError) as exc:
            raise BtcOidcJwksError("JWKS contains malformed or incompatible key material") from exc
        result[kid] = key

    if not result:
        raise BtcOidcJwksError("JWKS contains no usable signing keys")
    return result
