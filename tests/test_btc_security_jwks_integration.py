from __future__ import annotations

import json

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from bot.btc_security_jwks import BtcOidcJwksError, BtcOidcJwksPolicy
from bot.btc_security_jwks_cache import (
    BtcOidcJwksCache,
    BtcOidcJwksCachePolicy,
)


def _policy() -> BtcOidcJwksPolicy:
    return BtcOidcJwksPolicy(
        jwks_uri="https://login.example.test/.well-known/jwks.json",
        allowed_hosts=("login.example.test",),
        allowed_algorithms=("RS256",),
    )


def _jwks_body(kid: str) -> bytes:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = jwt.algorithms.RSAAlgorithm.to_jwk(
        private_key.public_key(), as_dict=True
    )
    public_jwk.update({"kid": kid, "use": "sig", "alg": "RS256"})
    return json.dumps({"keys": [public_jwk]}).encode()


class _Clock:
    def __init__(self) -> None:
        self.value = 100.0

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


@pytest.mark.asyncio
async def test_https_factory_connects_transport_parser_and_cache(monkeypatch):
    first_body = _jwks_body("rotation-1")
    second_body = _jwks_body("rotation-2")
    clock = _Clock()
    calls: list[str] = []
    responses = [first_body, second_body]

    class FakePinnedTransport:
        def __init__(self, *, policy):
            assert policy == _policy()

        async def __call__(self, uri: str) -> bytes:
            calls.append(uri)
            return responses.pop(0)

    # Patch the transport class at its defining module; the factory imports it
    # lazily so production construction always selects this boundary.
    monkeypatch.setattr(
        "bot.btc_security_jwks_transport.BtcOidcJwksHttpsTransport",
        FakePinnedTransport,
    )

    cache = BtcOidcJwksCache.from_https(
        jwks_policy=_policy(),
        cache_policy=BtcOidcJwksCachePolicy(
            ttl_seconds=60,
            unknown_kid_refresh_interval_seconds=1,
        ),
        monotonic_clock=clock,
    )

    first_key = await cache.get_signing_key("rotation-1")
    assert first_key is not None
    clock.advance(1)
    second_key = await cache.get_signing_key("rotation-2")
    assert second_key is not None
    assert len(calls) == 2
    assert calls == [_policy().jwks_uri, _policy().jwks_uri]

    # Immediately after a successful refresh, unknown-kid lookups are
    # deliberately rate-limited instead of triggering another network fetch.
    with pytest.raises(BtcOidcJwksError, match="refresh is rate limited"):
        await cache.get_signing_key("rotation-1")
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_https_factory_does_not_serve_expired_key_after_transport_failure(
    monkeypatch,
):
    body = _jwks_body("active-key")
    clock = _Clock()
    calls = 0

    class FailingAfterFirstFetch:
        def __init__(self, *, policy):
            assert policy == _policy()

        async def __call__(self, uri: str) -> bytes:
            nonlocal calls
            calls += 1
            if calls == 1:
                return body
            raise TimeoutError("simulated HTTPS timeout")

    monkeypatch.setattr(
        "bot.btc_security_jwks_transport.BtcOidcJwksHttpsTransport",
        FailingAfterFirstFetch,
    )

    cache = BtcOidcJwksCache.from_https(
        jwks_policy=_policy(),
        cache_policy=BtcOidcJwksCachePolicy(ttl_seconds=5),
        monotonic_clock=clock,
    )
    assert await cache.get_signing_key("active-key") is not None
    clock.advance(6)

    with pytest.raises(BtcOidcJwksError, match="refresh failed"):
        await cache.get_signing_key("active-key")
