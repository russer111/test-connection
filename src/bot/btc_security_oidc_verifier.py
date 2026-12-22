"""Trusted JWKS-to-ID-token verification adapter for one configured OIDC provider.

This adapter composes the pinned HTTPS JWKS cache with the strict ID-token
validator. It does not perform discovery, authorization-code exchange, callback
handling, identity lookup, session issuance, or HTTP routing.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

import jwt

from bot.btc_security_jwks import BtcOidcJwksError
from bot.btc_security_jwks_cache import BtcOidcJwksCache, BtcOidcJwksCachePolicy
from bot.btc_security_oidc_provider import BtcOidcProviderConfig
from bot.btc_security_oidc_validation import (
    BtcOidcIdTokenPolicy,
    BtcOidcTokenValidationError,
    VerifiedBtcOidcIdToken,
    validate_btc_oidc_id_token,
)


_KID_PATTERN = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
_ALLOWED_JOSE_HEADERS = frozenset({"alg", "kid", "typ"})


class BtcOidcIdTokenVerificationError(ValueError):
    """Raised when a configured provider's ID token cannot be verified."""


@dataclass(frozen=True, slots=True)
class BtcOidcIdTokenVerifier:
    """Verify an ID token only against one immutable, operator-configured provider."""

    provider: BtcOidcProviderConfig
    cache: BtcOidcJwksCache
    policy: BtcOidcIdTokenPolicy

    @classmethod
    def from_https(
        cls,
        *,
        provider: BtcOidcProviderConfig,
        cache_policy: BtcOidcJwksCachePolicy,
    ) -> "BtcOidcIdTokenVerifier":
        """Create a verifier whose JWKS retrieval uses the pinned HTTPS transport."""
        if not isinstance(provider, BtcOidcProviderConfig):
            raise ValueError("a validated trusted OIDC provider is required")
        if not isinstance(cache_policy, BtcOidcJwksCachePolicy):
            raise ValueError("a validated JWKS cache policy is required")
        cache = BtcOidcJwksCache.from_https(
            jwks_policy=provider.jwks_policy,
            cache_policy=cache_policy,
        )
        policy = BtcOidcIdTokenPolicy(
            issuer=provider.issuer,
            client_id=provider.client_id,
            allowed_algorithms=provider.allowed_signing_algorithms,
        )
        return cls(provider=provider, cache=cache, policy=policy)

    async def verify(
        self,
        token: str,
        *,
        expected_nonce_hash: str,
    ) -> VerifiedBtcOidcIdToken:
        """Fetch the trusted key by kid and validate signature and OIDC claims."""
        if not isinstance(token, str) or not token or len(token) > 16_384:
            raise BtcOidcIdTokenVerificationError("OIDC ID token is missing or oversized")
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise BtcOidcIdTokenVerificationError("OIDC ID token header is malformed") from exc
        algorithm = header.get("alg")
        kid = header.get("kid")
        if not isinstance(algorithm, str) or algorithm not in self.policy.allowed_algorithms:
            raise BtcOidcIdTokenVerificationError("OIDC ID token signing algorithm is not allowed")
        if not isinstance(kid, str) or not _KID_PATTERN.fullmatch(kid):
            raise BtcOidcIdTokenVerificationError("OIDC ID token key identifier is invalid")
        if set(header) - _ALLOWED_JOSE_HEADERS:
            raise BtcOidcIdTokenVerificationError("OIDC ID token contains unsupported JOSE headers")
        if "typ" in header and header["typ"] != "JWT":
            raise BtcOidcIdTokenVerificationError("OIDC ID token typ header is invalid")
        try:
            signing_key = await self.cache.get_signing_key(kid)
            return validate_btc_oidc_id_token(
                token,
                signing_key=signing_key,
                expected_kid=kid,
                expected_nonce_hash=expected_nonce_hash,
                policy=self.policy,
            )
        except (BtcOidcJwksError, BtcOidcTokenValidationError) as exc:
            raise BtcOidcIdTokenVerificationError(
                "OIDC ID token could not be verified against the trusted provider"
            ) from exc
