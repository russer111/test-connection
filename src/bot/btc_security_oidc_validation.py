"""Strict, provider-neutral OIDC ID-token validation primitives.

This module performs no network access, discovery, JWKS retrieval, account linking,
session creation, or authorization. The caller must supply a trusted public key
selected from a separately validated provider JWKS document.
"""
from __future__ import annotations

import hashlib
import hmac
import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Mapping

import jwt


_KID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_SUPPORTED_ALGORITHMS = frozenset({"RS256", "ES256"})


class BtcOidcTokenValidationError(ValueError):
    """Raised when an ID token fails any mandatory trust check."""


@dataclass(frozen=True, slots=True)
class BtcOidcIdTokenPolicy:
    issuer: str
    client_id: str
    allowed_algorithms: tuple[str, ...] = ("RS256",)
    clock_skew_seconds: int = 60
    max_token_age_seconds: int = 600

    def __post_init__(self) -> None:
        if not isinstance(self.issuer, str) or not self.issuer or self.issuer != self.issuer.strip():
            raise ValueError("OIDC issuer must be a non-empty exact string")
        if len(self.issuer) > 512:
            raise ValueError("OIDC issuer is too long")
        if not isinstance(self.client_id, str) or not self.client_id or self.client_id != self.client_id.strip():
            raise ValueError("OIDC client_id must be a non-empty exact string")
        if len(self.client_id) > 512:
            raise ValueError("OIDC client_id is too long")
        if (
            not isinstance(self.allowed_algorithms, tuple)
            or not self.allowed_algorithms
            or any(not isinstance(item, str) for item in self.allowed_algorithms)
            or len(set(self.allowed_algorithms)) != len(self.allowed_algorithms)
        ):
            raise ValueError("OIDC algorithms must be a non-empty unique immutable allowlist")
        if any(algorithm not in _SUPPORTED_ALGORITHMS for algorithm in self.allowed_algorithms):
            raise ValueError("OIDC algorithm is not supported by this validator")
        if (
            isinstance(self.clock_skew_seconds, bool)
            or not isinstance(self.clock_skew_seconds, int)
            or not 0 <= self.clock_skew_seconds <= 120
        ):
            raise ValueError("OIDC clock skew must be an integer from 0 to 120 seconds")
        if (
            isinstance(self.max_token_age_seconds, bool)
            or not isinstance(self.max_token_age_seconds, int)
            or not 1 <= self.max_token_age_seconds <= 3600
        ):
            raise ValueError("OIDC maximum token age must be an integer from 1 to 3600 seconds")


@dataclass(frozen=True, slots=True)
class VerifiedBtcOidcIdToken:
    issuer: str
    subject: str
    audiences: tuple[str, ...]
    issued_at: datetime
    expires_at: datetime
    auth_time: datetime | None
    authorized_party: str | None
    acr: str | None
    amr: tuple[str, ...]


def _numeric_date(claims: Mapping[str, Any], name: str, *, required: bool) -> float | None:
    value = claims.get(name)
    if value is None and not required:
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise BtcOidcTokenValidationError(f"OIDC {name} claim must be a NumericDate")
    numeric = float(value)
    if not math.isfinite(numeric):
        raise BtcOidcTokenValidationError(f"OIDC {name} claim is not finite")
    return numeric


def _utc_datetime(value: float) -> datetime:
    try:
        return datetime.fromtimestamp(value, tz=UTC)
    except (OverflowError, OSError, ValueError) as exc:
        raise BtcOidcTokenValidationError("OIDC time claim is outside supported range") from exc


def _nonce_digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def validate_btc_oidc_id_token(
    token: str,
    *,
    signing_key: Any,
    expected_kid: str,
    expected_nonce_hash: str,
    policy: BtcOidcIdTokenPolicy,
    now: datetime | None = None,
) -> VerifiedBtcOidcIdToken:
    """Verify signature and mandatory OIDC claims using a pre-trusted public key.

    The expected nonce is supplied as the SHA-256 digest persisted by the
    single-use transaction repository. The raw nonce is never returned.
    """
    if not isinstance(token, str) or not token or len(token) > 16_384:
        raise BtcOidcTokenValidationError("OIDC ID token is missing or oversized")
    if not isinstance(expected_kid, str) or not _KID_PATTERN.fullmatch(expected_kid):
        raise BtcOidcTokenValidationError("OIDC signing key identifier is invalid")
    if (
        not isinstance(expected_nonce_hash, str)
        or not re.fullmatch(r"[0-9a-f]{64}", expected_nonce_hash)
    ):
        raise BtcOidcTokenValidationError("OIDC expected nonce digest is invalid")

    timestamp = now or datetime.now(UTC)
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        raise ValueError("OIDC validation time must be timezone-aware")
    current = timestamp.timestamp()

    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise BtcOidcTokenValidationError("OIDC JWT header is malformed") from exc

    algorithm = header.get("alg")
    kid = header.get("kid")
    if algorithm not in policy.allowed_algorithms:
        raise BtcOidcTokenValidationError("OIDC signing algorithm is not allowed")
    if kid != expected_kid:
        raise BtcOidcTokenValidationError("OIDC token key identifier does not match trusted key")
    if any(name in header for name in ("jku", "x5u", "jwk")):
        raise BtcOidcTokenValidationError("OIDC token-controlled key references are forbidden")
    if "crit" in header or "b64" in header:
        raise BtcOidcTokenValidationError("OIDC critical or unencoded-payload headers are unsupported")
    if set(header) - {"alg", "kid", "typ"}:
        raise BtcOidcTokenValidationError("OIDC JWT contains unsupported JOSE header parameters")
    if "typ" in header and header["typ"] != "JWT":
        raise BtcOidcTokenValidationError("OIDC JWT typ header is invalid")

    try:
        claims = jwt.decode(
            token,
            key=signing_key,
            algorithms=list(policy.allowed_algorithms),
            audience=policy.client_id,
            issuer=policy.issuer,
            leeway=policy.clock_skew_seconds,
            options={
                "require": ["iss", "sub", "aud", "exp", "iat", "nonce"],
                "verify_exp": False,
                "verify_iat": False,
                "verify_nbf": False,
                "verify_aud": True,
                "verify_iss": True,
            },
        )
    except jwt.PyJWTError as exc:
        raise BtcOidcTokenValidationError("OIDC ID token signature or standard claims are invalid") from exc

    issuer = claims.get("iss")
    subject = claims.get("sub")
    if issuer != policy.issuer:
        raise BtcOidcTokenValidationError("OIDC issuer mismatch")
    if not isinstance(subject, str) or not subject or subject != subject.strip() or len(subject) > 255:
        raise BtcOidcTokenValidationError("OIDC subject is invalid")

    audience_claim = claims.get("aud")
    if isinstance(audience_claim, str):
        audiences = (audience_claim,)
    elif (
        isinstance(audience_claim, list)
        and audience_claim
        and all(isinstance(item, str) and item for item in audience_claim)
        and len(audience_claim) == len(set(audience_claim))
    ):
        audiences = tuple(audience_claim)
    else:
        raise BtcOidcTokenValidationError("OIDC audience claim is malformed")
    if policy.client_id not in audiences:
        raise BtcOidcTokenValidationError("OIDC audience does not include this client")
    azp = claims.get("azp")
    if len(audiences) > 1 and azp != policy.client_id:
        raise BtcOidcTokenValidationError("OIDC azp is required and must match this client")
    if azp is not None and azp != policy.client_id:
        raise BtcOidcTokenValidationError("OIDC azp does not match this client")

    issued_at = _numeric_date(claims, "iat", required=True)
    expires_at = _numeric_date(claims, "exp", required=True)
    not_before = _numeric_date(claims, "nbf", required=False)
    assert issued_at is not None and expires_at is not None
    skew = policy.clock_skew_seconds
    if issued_at > current + skew:
        raise BtcOidcTokenValidationError("OIDC token was issued in the future")
    if current - issued_at > policy.max_token_age_seconds + skew:
        raise BtcOidcTokenValidationError("OIDC ID token exceeds maximum permitted age")
    if expires_at <= current - skew:
        raise BtcOidcTokenValidationError("OIDC ID token has expired")
    if expires_at <= issued_at:
        raise BtcOidcTokenValidationError("OIDC token expiry must follow issuance")
    if not_before is not None and not_before > current + skew:
        raise BtcOidcTokenValidationError("OIDC ID token is not yet valid")

    nonce = claims.get("nonce")
    if not isinstance(nonce, str) or not 32 <= len(nonce) <= 256:
        raise BtcOidcTokenValidationError("OIDC nonce is missing or malformed")
    if not hmac.compare_digest(_nonce_digest(nonce), expected_nonce_hash):
        raise BtcOidcTokenValidationError("OIDC nonce does not match the login transaction")

    auth_time_value = _numeric_date(claims, "auth_time", required=False)
    auth_time = _utc_datetime(auth_time_value) if auth_time_value is not None else None
    if auth_time_value is not None and auth_time_value > current + skew:
        raise BtcOidcTokenValidationError("OIDC auth_time is in the future")

    acr = claims.get("acr")
    if acr is not None and (not isinstance(acr, str) or len(acr) > 256):
        raise BtcOidcTokenValidationError("OIDC acr claim is malformed")
    amr_claim = claims.get("amr", [])
    if (
        not isinstance(amr_claim, list)
        or len(amr_claim) > 16
        or any(not isinstance(item, str) or not item or len(item) > 64 for item in amr_claim)
    ):
        raise BtcOidcTokenValidationError("OIDC amr claim is malformed")

    return VerifiedBtcOidcIdToken(
        issuer=issuer,
        subject=subject,
        audiences=audiences,
        issued_at=_utc_datetime(issued_at),
        expires_at=_utc_datetime(expires_at),
        auth_time=auth_time,
        authorized_party=azp,
        acr=acr,
        amr=tuple(amr_claim),
    )
