"""Strict, provider-neutral OIDC access-token verification.

Only fixed, deployment-configured issuer/audience/JWKS values are trusted. This
module deliberately does not implement login, discovery, cookies or public routes.
"""
from __future__ import annotations

import asyncio
import json
import math
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import httpx
import jwt


class OIDCAuthenticationError(ValueError):
    """Raised when an OIDC access token cannot be safely authenticated."""


@dataclass(frozen=True, slots=True)
class OIDCVerifierConfig:
    issuer: str
    audience: str
    jwks_uri: str
    allowed_algorithms: tuple[str, ...] = ("RS256",)
    cache_seconds: float = 300.0
    leeway_seconds: float = 30.0
    timeout_seconds: float = 5.0
    max_jwks_bytes: int = 65_536
    max_token_chars: int = 16_384

    def __post_init__(self) -> None:
        for name, value in (("issuer", self.issuer), ("jwks_uri", self.jwks_uri)):
            parsed = urlsplit(value)
            if (
                parsed.scheme != "https"
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.fragment
                or parsed.query
            ):
                raise ValueError(f"{name} must be a fixed HTTPS URL without userinfo or fragment")
        if not self.audience or len(self.audience) > 512:
            raise ValueError("audience must be a non-empty bounded string")
        if not self.allowed_algorithms or any(
            algorithm not in {"RS256", "ES256"} for algorithm in self.allowed_algorithms
        ):
            raise ValueError("only explicitly supported asymmetric algorithms are allowed")
        if len(set(self.allowed_algorithms)) != len(self.allowed_algorithms):
            raise ValueError("allowed_algorithms must not contain duplicates")
        if not math.isfinite(self.cache_seconds) or not 1 <= self.cache_seconds <= 3600:
            raise ValueError("cache_seconds must be between 1 and 3600")
        if not math.isfinite(self.leeway_seconds) or not 0 <= self.leeway_seconds <= 120:
            raise ValueError("leeway_seconds must be between 0 and 120")
        if not math.isfinite(self.timeout_seconds) or not 0.1 <= self.timeout_seconds <= 15:
            raise ValueError("timeout_seconds must be between 0.1 and 15")
        if not 1024 <= self.max_jwks_bytes <= 262_144:
            raise ValueError("max_jwks_bytes is outside the permitted range")
        if not 256 <= self.max_token_chars <= 65_536:
            raise ValueError("max_token_chars is outside the permitted range")


@dataclass(frozen=True, slots=True)
class VerifiedOIDCIdentity:
    """Claims that passed signature and issuer/audience/time validation."""

    issuer: str
    subject: str
    issued_at: int
    expires_at: int


class OIDCAccessTokenVerifier:
    """Verify signed access tokens using a pinned HTTPS JWKS URL and bounded cache."""

    def __init__(
        self,
        config: OIDCVerifierConfig,
        *,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        if client is not None and client.follow_redirects:
            raise ValueError("OIDC verifier HTTP client must not follow redirects")
        self.config = config
        self._client = client or httpx.AsyncClient(
            timeout=httpx.Timeout(config.timeout_seconds),
            follow_redirects=False,
        )
        self._owns_client = client is None
        self._jwks: dict[str, dict[str, Any]] = {}
        self._jwks_expires_at = 0.0
        self._lock = asyncio.Lock()

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def _refresh_jwks(self) -> None:
        body = bytearray()
        try:
            async with self._client.stream(
                "GET",
                self.config.jwks_uri,
                headers={"Accept": "application/json"},
            ) as response:
                if response.history or str(response.url) != self.config.jwks_uri:
                    raise OIDCAuthenticationError("trusted signing-key endpoint redirected")
                if response.status_code != 200:
                    raise OIDCAuthenticationError("trusted signing-key endpoint is unavailable")
                content_length = response.headers.get("content-length")
                if content_length:
                    try:
                        if int(content_length) > self.config.max_jwks_bytes:
                            raise OIDCAuthenticationError("signing-key document exceeds size limit")
                    except ValueError as exc:
                        raise OIDCAuthenticationError("invalid signing-key document length") from exc
                async for chunk in response.aiter_bytes():
                    body.extend(chunk)
                    if len(body) > self.config.max_jwks_bytes:
                        raise OIDCAuthenticationError("signing-key document exceeds size limit")
        except OIDCAuthenticationError:
            raise
        except (httpx.HTTPError, TimeoutError) as exc:
            raise OIDCAuthenticationError("trusted signing-key endpoint request failed") from exc

        try:
            document = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise OIDCAuthenticationError("trusted signing-key document is invalid") from exc
        keys = document.get("keys") if isinstance(document, dict) else None
        if not isinstance(keys, list) or not 1 <= len(keys) <= 32:
            raise OIDCAuthenticationError("trusted signing-key set is invalid")

        selected: dict[str, dict[str, Any]] = {}
        for item in keys:
            if not isinstance(item, dict):
                raise OIDCAuthenticationError("trusted signing-key entry is invalid")
            kid = item.get("kid")
            if not isinstance(kid, str) or not kid or len(kid) > 128:
                raise OIDCAuthenticationError("trusted signing-key identifier is invalid")
            if kid in selected:
                raise OIDCAuthenticationError("trusted signing-key identifiers are duplicated")
            if item.get("use", "sig") != "sig":
                continue
            if any(name in item for name in ("d", "p", "q", "dp", "dq", "qi", "oth")):
                raise OIDCAuthenticationError("private material must not appear in a signing-key set")
            key_ops = item.get("key_ops")
            if key_ops is not None and (not isinstance(key_ops, list) or "verify" not in key_ops):
                continue
            selected[kid] = item
        if not selected:
            raise OIDCAuthenticationError("no usable signing keys were published")
        self._jwks = selected
        self._jwks_expires_at = time.monotonic() + self.config.cache_seconds

    async def _signing_key(self, kid: str, algorithm: str) -> Any:
        async with self._lock:
            key_data = self._jwks.get(kid)
            if time.monotonic() >= self._jwks_expires_at:
                await self._refresh_jwks()
                key_data = self._jwks.get(kid)
            if key_data is None:
                raise OIDCAuthenticationError("token signing key is not trusted")
            published_algorithm = key_data.get("alg")
            if published_algorithm is not None and published_algorithm != algorithm:
                raise OIDCAuthenticationError("token algorithm does not match signing key")
            try:
                return jwt.PyJWK.from_dict(key_data, algorithm=algorithm).key
            except (jwt.PyJWTError, ValueError, TypeError) as exc:
                raise OIDCAuthenticationError("trusted signing key is malformed") from exc

    async def verify(self, token: str) -> VerifiedOIDCIdentity:
        if not isinstance(token, str) or not token or len(token) > self.config.max_token_chars:
            raise OIDCAuthenticationError("access token is missing or exceeds size limit")
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise OIDCAuthenticationError("access token header is invalid") from exc
        algorithm = header.get("alg")
        kid = header.get("kid")
        if "crit" in header or header.get("b64") is False:
            raise OIDCAuthenticationError("critical or unencoded token headers are not supported")
        if algorithm not in self.config.allowed_algorithms:
            raise OIDCAuthenticationError("access token algorithm is not allowed")
        if not isinstance(kid, str) or not kid or len(kid) > 128:
            raise OIDCAuthenticationError("access token key identifier is invalid")

        key = await self._signing_key(kid, algorithm)
        try:
            claims = jwt.decode(
                token,
                key,
                algorithms=list(self.config.allowed_algorithms),
                audience=self.config.audience,
                issuer=self.config.issuer,
                leeway=self.config.leeway_seconds,
                options={
                    "require": ["exp", "iat", "iss", "sub", "aud"],
                    "verify_signature": True,
                    "verify_exp": True,
                    "verify_iat": True,
                    "verify_nbf": True,
                    "verify_iss": True,
                    "verify_aud": True,
                },
            )
        except jwt.PyJWTError as exc:
            raise OIDCAuthenticationError("access token claims or signature are invalid") from exc

        subject = claims.get("sub")
        issuer = claims.get("iss")
        issued_at = claims.get("iat")
        expires_at = claims.get("exp")
        audience = claims.get("aud")
        if (
            not isinstance(subject, str)
            or not subject
            or len(subject) > 255
            or issuer != self.config.issuer
            or isinstance(issued_at, bool)
            or not isinstance(issued_at, int)
            or isinstance(expires_at, bool)
            or not isinstance(expires_at, int)
        ):
            raise OIDCAuthenticationError("required access token claims are malformed")
        if isinstance(audience, list) and len(audience) > 1:
            if claims.get("azp") != self.config.audience:
                raise OIDCAuthenticationError("access token authorized party is invalid")
        return VerifiedOIDCIdentity(
            issuer=issuer,
            subject=subject,
            issued_at=issued_at,
            expires_at=expires_at,
        )
