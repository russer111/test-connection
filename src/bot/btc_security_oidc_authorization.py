"""Strict OIDC authorization response parsing and fixed authorization URL building.

No HTTP routes, network access, redirects, or provider discovery are performed here.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from dataclasses import dataclass, field
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from bot.btc_security_oidc_provider import BtcOidcProviderConfig
from bot.btc_security_oidc_transactions import BtcOidcLoginStart


_STATE = re.compile(r"^[A-Za-z0-9_-]{32,256}$")
_CODE = re.compile(r"^[\x21-\x7e]{1,2048}$")
_ISSUER = re.compile(r"^https://[^\s]{1,1024}$")
_ERROR = re.compile(r"^[a-zA-Z0-9._-]{1,128}$")
_ALLOWED_RESPONSE_FIELDS = frozenset({
    "state", "code", "error", "error_description", "error_uri", "iss"
})


class BtcOidcAuthorizationResponseError(ValueError):
    """Raised when an OIDC authorization response is malformed or ambiguous."""


@dataclass(frozen=True, slots=True)
class BtcOidcAuthorizationResponse:
    state: str = field(repr=False)
    code: str | None = field(default=None, repr=False)
    error: str | None = None
    issuer: str | None = None


@dataclass(frozen=True, slots=True)
class BtcOidcAuthorizationRequest:
    authorization_url: str = field(repr=False)
    redirect_uri: str
    response_mode: str = "query"


def parse_btc_oidc_authorization_response(
    raw_query: bytes,
    *,
    expected_issuer: str,
    require_issuer: bool = True,
    max_query_bytes: int = 8192,
    max_parameters: int = 12,
) -> BtcOidcAuthorizationResponse:
    """Parse raw query bytes without accepting duplicate, unknown or ambiguous fields."""
    if not isinstance(expected_issuer, str) or not expected_issuer or len(expected_issuer) > 2048:
        raise ValueError("OIDC expected issuer is invalid")
    if (
        isinstance(max_query_bytes, bool)
        or not isinstance(max_query_bytes, int)
        or not 256 <= max_query_bytes <= 16384
        or isinstance(max_parameters, bool)
        or not isinstance(max_parameters, int)
        or not 3 <= max_parameters <= 16
        or not isinstance(require_issuer, bool)
    ):
        raise ValueError("OIDC callback parser limits are invalid")
    if not isinstance(raw_query, bytes) or not raw_query or len(raw_query) > max_query_bytes:
        raise BtcOidcAuthorizationResponseError("OIDC authorization response is invalid")
    try:
        text = raw_query.decode("ascii", errors="strict")
        if re.search(r"%(?![0-9A-Fa-f]{2})", text):
            raise ValueError("malformed percent encoding")
        if any(ord(ch) < 0x20 or ord(ch) > 0x7e for ch in text):
            raise ValueError("non-printable query")
        pairs = parse_qsl(
            text,
            keep_blank_values=True,
            strict_parsing=True,
            encoding="utf-8",
            errors="strict",
            max_num_fields=max_parameters,
            separator="&",
        )
    except (UnicodeDecodeError, ValueError) as exc:
        raise BtcOidcAuthorizationResponseError("OIDC authorization response is invalid") from exc
    if not pairs or len(pairs) > max_parameters:
        raise BtcOidcAuthorizationResponseError("OIDC authorization response is invalid")
    values: dict[str, str] = {}
    for key, value in pairs:
        if any(ord(ch) < 0x20 or ord(ch) == 0x7f for ch in value):
            raise BtcOidcAuthorizationResponseError("OIDC authorization response is invalid")
        if key not in _ALLOWED_RESPONSE_FIELDS or key in values:
            raise BtcOidcAuthorizationResponseError("OIDC authorization response is invalid")
        if not value or len(value) > (2048 if key in {"code", "error_description", "error_uri"} else 1024):
            raise BtcOidcAuthorizationResponseError("OIDC authorization response is invalid")
        values[key] = value

    state = values.get("state")
    code = values.get("code")
    error = values.get("error")
    issuer = values.get("iss")
    if not isinstance(state, str) or not _STATE.fullmatch(state):
        raise BtcOidcAuthorizationResponseError("OIDC authorization response is invalid")
    if (code is None) == (error is None):
        raise BtcOidcAuthorizationResponseError("OIDC authorization response is invalid")
    if code is not None and not _CODE.fullmatch(code):
        raise BtcOidcAuthorizationResponseError("OIDC authorization response is invalid")
    if error is not None and not _ERROR.fullmatch(error):
        raise BtcOidcAuthorizationResponseError("OIDC authorization response is invalid")
    if "error_description" in values and error is None:
        raise BtcOidcAuthorizationResponseError("OIDC authorization response is invalid")
    if "error_uri" in values and error is None:
        raise BtcOidcAuthorizationResponseError("OIDC authorization response is invalid")
    if require_issuer and issuer is None:
        raise BtcOidcAuthorizationResponseError("OIDC authorization response is invalid")
    if issuer is not None:
        if issuer != expected_issuer:
            raise BtcOidcAuthorizationResponseError("OIDC authorization response is invalid")
    return BtcOidcAuthorizationResponse(
        state=state,
        code=code,
        error=error,
        issuer=issuer,
    )


def build_btc_oidc_authorization_request(
    provider: BtcOidcProviderConfig,
    transaction: BtcOidcLoginStart,
    *,
    redirect_uri: str,
    now: datetime | None = None,
) -> BtcOidcAuthorizationRequest:
    """Build an authorization URL only from the immutable configured provider profile."""
    if not isinstance(provider, BtcOidcProviderConfig):
        raise ValueError("a validated OIDC provider profile is required")
    if provider.authorization_uri is None:
        raise ValueError("OIDC authorization endpoint is not configured")
    if not isinstance(transaction, BtcOidcLoginStart):
        raise ValueError("a persisted OIDC login transaction is required")
    if not provider.accepts_callback(redirect_uri):
        raise ValueError("OIDC callback URI is not in the provider allowlist")
    if (
        not isinstance(transaction.state, str)
        or not _STATE.fullmatch(transaction.state)
        or not isinstance(transaction.nonce, str)
        or not _STATE.fullmatch(transaction.nonce)
        or not isinstance(transaction.code_challenge, str)
        or not re.fullmatch(r"[A-Za-z0-9_-]{43}", transaction.code_challenge)
        or transaction.code_challenge_method != "S256"
    ):
        raise ValueError("OIDC login transaction is invalid")
    if (
        not isinstance(transaction.expires_at, datetime)
        or transaction.expires_at.tzinfo is None
        or transaction.expires_at.utcoffset() is None
    ):
        raise ValueError("OIDC login transaction expiry is invalid")
    timestamp = now or datetime.now(UTC)
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("OIDC authorization request time must be timezone-aware")
    lifetime = transaction.expires_at.astimezone(UTC) - timestamp.astimezone(UTC)
    if lifetime <= timedelta(0) or lifetime > timedelta(minutes=10):
        raise ValueError("OIDC login transaction is expired or has an invalid lifetime")

    query = urlencode([
        ("response_type", "code"),
        ("client_id", provider.client_id),
        ("redirect_uri", redirect_uri),
        ("scope", " ".join(provider.required_scopes)),
        ("state", transaction.state),
        ("nonce", transaction.nonce),
        ("code_challenge", transaction.code_challenge),
        ("code_challenge_method", "S256"),
        ("response_mode", "query"),
    ])
    parsed = urlsplit(provider.authorization_uri)
    if parsed.query or parsed.fragment or parsed.username is not None or parsed.password is not None:
        raise ValueError("configured OIDC authorization endpoint is not canonical")
    url = urlunsplit((parsed.scheme, parsed.netloc, parsed.path, query, ""))
    return BtcOidcAuthorizationRequest(authorization_url=url, redirect_uri=redirect_uri)
