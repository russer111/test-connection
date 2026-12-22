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
_DNS_LABEL_PATTERN = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
_PRIVATE_RSA_FIELDS = frozenset({"d", "p", "q", "dp", "dq", "qi", "oth"})


def _normalize_dns_hostname(value: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or not value.isascii()
        or value != value.strip()
        or len(value) > 253
        or value.endswith(".")
    ):
        raise BtcOidcJwksError("JWKS host allowlist contains an invalid hostname")
    normalized = value.lower()
    try:
        ipaddress.ip_address(normalized)
    except ValueError:
        pass
    else:
        raise BtcOidcJwksError("JWKS host allowlist must contain DNS names, not IP literals")
    labels = normalized.split(".")
    if len(labels) < 2 or any(not _DNS_LABEL_PATTERN.fullmatch(label) for label in labels):
        raise BtcOidcJwksError("JWKS host allowlist contains an invalid DNS hostname")
    if normalized == "localhost" or normalized.endswith(".localhost"):
        raise BtcOidcJwksError("JWKS host allowlist cannot contain local hostnames")
    return normalized


def _normalize_allowed_hosts(allowed_hosts: tuple[str, ...]) -> frozenset[str]:
    if not isinstance(allowed_hosts, tuple) or not allowed_hosts:
        raise BtcOidcJwksError("JWKS allowed_hosts must be a non-empty immutable tuple")
    normalized = tuple(_normalize_dns_hostname(host) for host in allowed_hosts)
    if len(set(normalized)) != len(normalized):
        raise BtcOidcJwksError("JWKS allowed_hosts must not contain duplicates")
    return frozenset(normalized)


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
        try:
            _normalize_allowed_hosts(self.allowed_hosts)
        except BtcOidcJwksError as exc:
            raise ValueError(str(exc)) from exc
        if (
            not isinstance(self.allowed_algorithms, tuple)
            or not self.allowed_algorithms
            or any(not isinstance(item, str) for item in self.allowed_algorithms)
            or len(set(self.allowed_algorithms)) != len(self.allowed_algorithms)
        ):
            raise ValueError("JWKS algorithms must be a non-empty unique immutable tuple")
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
    normalized_host = _normalize_dns_hostname(host)
    allowed = _normalize_allowed_hosts(allowed_hosts)
    if normalized_host not in allowed:
        raise BtcOidcJwksError("JWKS host is not in the configured allowlist")
    # This layer validates the configured DNS name only. The future transport
    # must resolve and reject prohibited IP ranges on every connection and pin
    # the validated destination to prevent DNS rebinding.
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
