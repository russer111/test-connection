from __future__ import annotations

import json

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from bot.btc_security_jwks import BtcOidcJwksError, BtcOidcJwksPolicy
from bot.btc_security_jwks_cache import BtcOidcJwksCache, BtcOidcJwksCachePolicy


def _policy() -> BtcOidcJwksPolicy:
    return BtcOidcJwksPolicy(
        jwks_uri="https://login.example.test/.well-known/jwks.json",
        allowed_hosts=("login.example.test",),
        allowed_algorithms=("RS256",),
    )


def _valid_jwks(kid: str = "trusted-key") -> bytes:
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


@pytest.mark.parametrize(
    "invalid_body",
    [
        b"{malformed",
        b'{"keys":[],"keys":[]}',
        b'{"keys":[]}',
    ],
    ids=["malformed-json", "duplicate-json-member", "empty-key-set"],
)
@pytest.mark.asyncio
async def test_invalid_refresh_never_replaces_keys_or_extends_cache_ttl(
    invalid_body: bytes,
):
    trusted_body = _valid_jwks()
    clock = _Clock()
    calls = 0

    async def fetcher(uri: str) -> bytes:
        nonlocal calls
        calls += 1
        if calls == 1:
            return trusted_body
        return invalid_body

    cache = BtcOidcJwksCache(
        jwks_policy=_policy(),
        cache_policy=BtcOidcJwksCachePolicy(
            ttl_seconds=5,
            unknown_kid_refresh_interval_seconds=1,
        ),
        fetcher=fetcher,
        monotonic_clock=clock,
    )

    trusted_key = await cache.get_signing_key("trusted-key")
    clock.advance(2)

    # A refresh prompted by an unknown kid must reject the untrusted document.
    with pytest.raises(BtcOidcJwksError, match="refresh failed"):
        await cache.get_signing_key("attacker-key")

    # The previously trusted key remains usable only for its original TTL.
    assert await cache.get_signing_key("trusted-key") is trusted_key
    assert calls == 2

    # A rejected document must not refresh freshness or permit stale-key use.
    clock.advance(4)
    with pytest.raises(BtcOidcJwksError, match="refresh failed"):
        await cache.get_signing_key("trusted-key")
    assert calls == 3
