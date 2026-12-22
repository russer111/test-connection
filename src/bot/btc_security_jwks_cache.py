"""Bounded in-memory JWKS cache with single-flight and unknown-kid refresh limits.

The fetcher is an injected trust boundary. It MUST fetch only the supplied,
operator-configured URI, reject redirects, pin the validated DNS destination
for the connection, verify TLS for the original hostname, enforce connect/read
timeouts, and enforce response byte limits while streaming. This module does
not implement or claim to provide those network protections.
"""
from __future__ import annotations

import asyncio
import math
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from bot.btc_security_jwks import (
    BtcOidcJwksError,
    BtcOidcJwksPolicy,
    parse_btc_oidc_jwks,
)


JwksFetcher = Callable[[str], Awaitable[bytes]]


@dataclass(frozen=True, slots=True)
class BtcOidcJwksCachePolicy:
    ttl_seconds: int = 300
    unknown_kid_refresh_interval_seconds: int = 30

    def __post_init__(self) -> None:
        if (
            isinstance(self.ttl_seconds, bool)
            or not isinstance(self.ttl_seconds, int)
            or not 1 <= self.ttl_seconds <= 3600
        ):
            raise ValueError("JWKS cache TTL must be an integer from 1 to 3600 seconds")
        if (
            isinstance(self.unknown_kid_refresh_interval_seconds, bool)
            or not isinstance(self.unknown_kid_refresh_interval_seconds, int)
            or not 1 <= self.unknown_kid_refresh_interval_seconds <= 3600
        ):
            raise ValueError("JWKS unknown-kid refresh interval must be an integer from 1 to 3600 seconds")


class BtcOidcJwksCache:
    """Resolve signing keys from a bounded cache; never serve expired stale keys."""

    def __init__(
        self,
        *,
        jwks_policy: BtcOidcJwksPolicy,
        cache_policy: BtcOidcJwksCachePolicy,
        fetcher: JwksFetcher,
        monotonic_clock: Callable[[], float] = time.monotonic,
    ) -> None:
        if not callable(fetcher):
            raise ValueError("JWKS fetcher must be callable")
        if not callable(monotonic_clock):
            raise ValueError("JWKS monotonic clock must be callable")
        self._jwks_policy = jwks_policy
        self._cache_policy = cache_policy
        self._fetcher = fetcher
        self._clock = monotonic_clock
        self._keys: dict[str, Any] = {}
        self._expires_at = 0.0
        self._last_refresh_at = -math.inf
        self._lock = asyncio.Lock()

    @classmethod
    def from_https(
        cls,
        *,
        jwks_policy: BtcOidcJwksPolicy,
        cache_policy: BtcOidcJwksCachePolicy,
        monotonic_clock: Callable[[], float] = time.monotonic,
    ) -> "BtcOidcJwksCache":
        """Build the production cache with the pinned HTTPS transport.

        Unlike the test-oriented constructor, this factory does not accept an
        arbitrary fetcher. Production callers should use this entry point so
        network retrieval always passes through the policy-bound transport.
        """
        from bot.btc_security_jwks_transport import BtcOidcJwksHttpsTransport

        transport = BtcOidcJwksHttpsTransport(policy=jwks_policy)
        return cls(
            jwks_policy=jwks_policy,
            cache_policy=cache_policy,
            fetcher=transport,
            monotonic_clock=monotonic_clock,
        )

    async def get_signing_key(self, kid: str) -> Any:
        if not isinstance(kid, str) or not kid or len(kid) > 128:
            raise BtcOidcJwksError("Requested JWKS key identifier is invalid")

        now = self._clock()
        if not math.isfinite(now):
            raise BtcOidcJwksError("JWKS monotonic clock returned an invalid value")

        if now < self._expires_at:
            key = self._keys.get(kid)
            if key is not None:
                return key
            if now - self._last_refresh_at < self._cache_policy.unknown_kid_refresh_interval_seconds:
                raise BtcOidcJwksError("Unknown JWKS key identifier; refresh is rate limited")
            await self._refresh(expired=False)
        else:
            await self._refresh(expired=True)

        key = self._keys.get(kid)
        if key is None:
            raise BtcOidcJwksError("Unknown JWKS key identifier after trusted refresh")
        return key

    async def _refresh(self, *, expired: bool) -> None:
        async with self._lock:
            now = self._clock()
            if not math.isfinite(now):
                raise BtcOidcJwksError("JWKS monotonic clock returned an invalid value")
            # Another coroutine may have refreshed while this caller waited.
            if now < self._expires_at and not expired:
                if now - self._last_refresh_at < self._cache_policy.unknown_kid_refresh_interval_seconds:
                    return
            elif now < self._expires_at and expired:
                return

            try:
                response_body = await self._fetcher(self._jwks_policy.jwks_uri)
                keys = parse_btc_oidc_jwks(response_body, policy=self._jwks_policy)
            except Exception as exc:
                # Never extend freshness or serve expired keys after a failed refresh.
                raise BtcOidcJwksError("Trusted JWKS refresh failed") from exc

            refreshed_at = self._clock()
            if not math.isfinite(refreshed_at):
                raise BtcOidcJwksError("JWKS monotonic clock returned an invalid value")
            self._keys = keys
            self._last_refresh_at = refreshed_at
            self._expires_at = refreshed_at + self._cache_policy.ttl_seconds
