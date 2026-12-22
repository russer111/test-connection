from __future__ import annotations

import asyncio
import json

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from bot.btc_security_jwks import BtcOidcJwksError, BtcOidcJwksPolicy
from bot.btc_security_jwks_cache import (
    BtcOidcJwksCache,
    BtcOidcJwksCachePolicy,
)


def jwks_policy():
    return BtcOidcJwksPolicy(
        jwks_uri="https://login.example.test/.well-known/jwks.json",
        allowed_hosts=("login.example.test",),
        allowed_algorithms=("RS256",),
    )


def jwks_body(kid="key-1"):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = jwt.algorithms.RSAAlgorithm.to_jwk(
        private_key.public_key(), as_dict=True
    )
    public_jwk.update({"kid": kid, "use": "sig", "alg": "RS256"})
    return json.dumps({"keys": [public_jwk]}).encode()


class FakeClock:
    def __init__(self):
        self.value = 100.0

    def __call__(self):
        return self.value

    def advance(self, seconds):
        self.value += seconds


@pytest.mark.asyncio
async def test_cache_fetches_once_and_serves_key_until_ttl_expires():
    body = jwks_body()
    calls = []

    async def fetcher(uri):
        calls.append(uri)
        return body

    clock = FakeClock()
    cache = BtcOidcJwksCache(
        jwks_policy=jwks_policy(),
        cache_policy=BtcOidcJwksCachePolicy(ttl_seconds=60),
        fetcher=fetcher,
        monotonic_clock=clock,
    )

    first = await cache.get_signing_key("key-1")
    second = await cache.get_signing_key("key-1")

    assert first is second
    assert calls == ["https://login.example.test/.well-known/jwks.json"]


@pytest.mark.asyncio
async def test_concurrent_initial_lookups_share_one_refresh():
    body = jwks_body()
    calls = 0
    started = asyncio.Event()
    release = asyncio.Event()

    async def fetcher(uri):
        nonlocal calls
        calls += 1
        started.set()
        await release.wait()
        return body

    cache = BtcOidcJwksCache(
        jwks_policy=jwks_policy(),
        cache_policy=BtcOidcJwksCachePolicy(),
        fetcher=fetcher,
    )
    tasks = [
        asyncio.create_task(cache.get_signing_key("key-1"))
        for _ in range(8)
    ]
    await started.wait()
    release.set()
    results = await asyncio.gather(*tasks)

    assert calls == 1
    assert all(result is results[0] for result in results)


@pytest.mark.asyncio
async def test_unknown_kid_refresh_is_rate_limited():
    body = jwks_body()
    calls = 0

    async def fetcher(uri):
        nonlocal calls
        calls += 1
        return body

    clock = FakeClock()
    cache = BtcOidcJwksCache(
        jwks_policy=jwks_policy(),
        cache_policy=BtcOidcJwksCachePolicy(
            ttl_seconds=300,
            unknown_kid_refresh_interval_seconds=30,
        ),
        fetcher=fetcher,
        monotonic_clock=clock,
    )

    await cache.get_signing_key("key-1")
    with pytest.raises(BtcOidcJwksError, match="rate limited"):
        await cache.get_signing_key("attacker-kid")
    assert calls == 1

    clock.advance(31)
    with pytest.raises(BtcOidcJwksError, match="after trusted refresh"):
        await cache.get_signing_key("attacker-kid")
    assert calls == 2


@pytest.mark.asyncio
async def test_concurrent_unknown_kid_requests_share_one_bounded_refresh():
    body = jwks_body()
    calls = 0
    started = asyncio.Event()
    release = asyncio.Event()
    clock = FakeClock()

    async def fetcher(uri):
        nonlocal calls
        calls += 1
        if calls == 1:
            return body
        started.set()
        await release.wait()
        return body

    cache = BtcOidcJwksCache(
        jwks_policy=jwks_policy(),
        cache_policy=BtcOidcJwksCachePolicy(
            ttl_seconds=300,
            unknown_kid_refresh_interval_seconds=1,
        ),
        fetcher=fetcher,
        monotonic_clock=clock,
    )
    await cache.get_signing_key("key-1")
    clock.advance(2)

    tasks = [
        asyncio.create_task(cache.get_signing_key("attacker-kid"))
        for _ in range(8)
    ]
    await started.wait()
    release.set()
    results = await asyncio.gather(*tasks, return_exceptions=True)

    assert calls == 2
    assert all(isinstance(result, BtcOidcJwksError) for result in results)
    assert all("Unknown JWKS key identifier" in str(result) for result in results)


@pytest.mark.asyncio
async def test_expired_cache_fails_closed_when_refresh_fails():
    body = jwks_body()
    calls = 0

    async def fetcher(uri):
        nonlocal calls
        calls += 1
        if calls == 1:
            return body
        raise TimeoutError("simulated timeout")

    clock = FakeClock()
    cache = BtcOidcJwksCache(
        jwks_policy=jwks_policy(),
        cache_policy=BtcOidcJwksCachePolicy(ttl_seconds=5),
        fetcher=fetcher,
        monotonic_clock=clock,
    )

    await cache.get_signing_key("key-1")
    clock.advance(6)
    with pytest.raises(BtcOidcJwksError, match="refresh failed"):
        await cache.get_signing_key("key-1")


@pytest.mark.parametrize(
    "kwargs",
    [
        {"ttl_seconds": 0},
        {"ttl_seconds": True},
        {"ttl_seconds": 3601},
        {"unknown_kid_refresh_interval_seconds": 0},
        {"unknown_kid_refresh_interval_seconds": 1.5},
    ],
)
def test_cache_policy_rejects_unbounded_or_non_integer_limits(kwargs):
    with pytest.raises(ValueError):
        BtcOidcJwksCachePolicy(**kwargs)
