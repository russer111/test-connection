from __future__ import annotations

import hashlib
import time

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from bot.btc_security_jwks import BtcOidcJwksError, BtcOidcJwksPolicy
from bot.btc_security_jwks_cache import BtcOidcJwksCache, BtcOidcJwksCachePolicy
from bot.btc_security_oidc_provider import BtcOidcProviderConfig
from bot.btc_security_oidc_validation import BtcOidcIdTokenPolicy
from bot.btc_security_oidc_verifier import (
    BtcOidcIdTokenVerificationError,
    BtcOidcIdTokenVerifier,
)


class _FakeCache:
    def __init__(self, key):
        self.key = key
        self.requested_kids = []

    async def get_signing_key(self, kid):
        self.requested_kids.append(kid)
        if kid != "trusted-key":
            raise BtcOidcJwksError("unknown key")
        return self.key


@pytest.fixture
def provider_and_signing_material():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwks_policy = BtcOidcJwksPolicy(
        jwks_uri="https://login.example.test/.well-known/jwks.json",
        allowed_hosts=("login.example.test",),
        allowed_algorithms=("RS256",),
    )
    provider = BtcOidcProviderConfig(
        provider_id="test-provider",
        issuer="https://login.example.test/",
        client_id="btc-admin-client",
        callback_uris=("https://portal.example.test/admin/oidc/callback",),
        jwks_policy=jwks_policy,
    )
    return provider, private_key


def _token(private_key, *, nonce, headers=None, **overrides):
    now = int(time.time())
    claims = {
        "iss": "https://login.example.test/",
        "sub": "existing-user-subject",
        "aud": "btc-admin-client",
        "iat": now - 5,
        "exp": now + 300,
        "nonce": nonce,
    }
    claims.update(overrides)
    return jwt.encode(
        claims,
        private_key,
        algorithm="RS256",
        headers=headers or {"kid": "trusted-key", "typ": "JWT"},
    )


@pytest.mark.asyncio
async def test_verifier_composes_trusted_key_and_strict_id_token_validation(
    monkeypatch, provider_and_signing_material
):
    provider, private_key = provider_and_signing_material
    cache = _FakeCache(private_key.public_key())
    calls = []

    def fake_from_https(cls, *, jwks_policy, cache_policy):
        calls.append((jwks_policy, cache_policy))
        return cache

    monkeypatch.setattr(BtcOidcJwksCache, "from_https", classmethod(fake_from_https))
    cache_policy = BtcOidcJwksCachePolicy(ttl_seconds=90, unknown_kid_refresh_interval_seconds=10)
    verifier = BtcOidcIdTokenVerifier.from_https(
        provider=provider,
        cache_policy=cache_policy,
    )
    nonce = "n" * 48
    result = await verifier.verify(
        _token(private_key, nonce=nonce),
        expected_nonce_hash=hashlib.sha256(nonce.encode()).hexdigest(),
    )

    assert result.issuer == provider.issuer
    assert result.subject == "existing-user-subject"
    assert result.audiences == (provider.client_id,)
    assert cache.requested_kids == ["trusted-key"]
    assert calls == [(provider.jwks_policy, cache_policy)]


@pytest.mark.asyncio
async def test_verifier_rejects_nonce_mismatch(provider_and_signing_material):
    provider, private_key = provider_and_signing_material
    cache = _FakeCache(private_key.public_key())
    verifier = BtcOidcIdTokenVerifier(
        provider=provider,
        cache=cache,
        policy=BtcOidcIdTokenPolicy(
            issuer=provider.issuer,
            client_id=provider.client_id,
            allowed_algorithms=provider.allowed_signing_algorithms,
        ),
    )
    with pytest.raises(BtcOidcIdTokenVerificationError):
        await verifier.verify(
            _token(private_key, nonce="a" * 48),
            expected_nonce_hash=hashlib.sha256(("b" * 48).encode()).hexdigest(),
        )


@pytest.mark.asyncio
async def test_verifier_rejects_unknown_kid(provider_and_signing_material):
    provider, private_key = provider_and_signing_material
    cache = _FakeCache(private_key.public_key())
    verifier = BtcOidcIdTokenVerifier(
        provider=provider,
        cache=cache,
        policy=BtcOidcIdTokenPolicy(
            issuer=provider.issuer,
            client_id=provider.client_id,
            allowed_algorithms=provider.allowed_signing_algorithms,
        ),
    )
    token = jwt.encode(
        {
            "iss": provider.issuer,
            "sub": "existing-user-subject",
            "aud": provider.client_id,
            "iat": int(time.time()),
            "exp": int(time.time()) + 300,
            "nonce": "n" * 48,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "attacker-key"},
    )
    with pytest.raises(BtcOidcIdTokenVerificationError):
        await verifier.verify(
            token,
            expected_nonce_hash=hashlib.sha256(("n" * 48).encode()).hexdigest(),
        )
    assert cache.requested_kids == ["attacker-key"]


@pytest.mark.asyncio
async def test_verifier_rejects_wrong_audience(provider_and_signing_material):
    provider, private_key = provider_and_signing_material
    cache = _FakeCache(private_key.public_key())
    verifier = BtcOidcIdTokenVerifier(
        provider=provider,
        cache=cache,
        policy=BtcOidcIdTokenPolicy(
            issuer=provider.issuer,
            client_id=provider.client_id,
            allowed_algorithms=provider.allowed_signing_algorithms,
        ),
    )
    nonce = "n" * 48
    with pytest.raises(BtcOidcIdTokenVerificationError):
        await verifier.verify(
            _token(private_key, nonce=nonce, aud="another-client"),
            expected_nonce_hash=hashlib.sha256(nonce.encode()).hexdigest(),
        )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "headers",
    [
        {"kid": "trusted-key", "typ": "JWT", "jku": "https://attacker.example/jwks"},
        {"kid": "trusted-key", "typ": "at+jwt"},
        {"kid": "bad/key", "typ": "JWT"},
    ],
)
async def test_verifier_rejects_untrusted_jose_header_before_cache_lookup(
    provider_and_signing_material, headers
):
    provider, private_key = provider_and_signing_material
    cache = _FakeCache(private_key.public_key())
    verifier = BtcOidcIdTokenVerifier(
        provider=provider,
        cache=cache,
        policy=BtcOidcIdTokenPolicy(
            issuer=provider.issuer,
            client_id=provider.client_id,
            allowed_algorithms=provider.allowed_signing_algorithms,
        ),
    )
    token = _token(private_key, nonce="n" * 48, headers=headers)
    with pytest.raises(BtcOidcIdTokenVerificationError):
        await verifier.verify(
            token,
            expected_nonce_hash=hashlib.sha256(("n" * 48).encode()).hexdigest(),
        )
    assert cache.requested_kids == []


@pytest.mark.asyncio
async def test_verifier_rejects_disallowed_algorithm_before_cache_lookup(
    provider_and_signing_material,
):
    provider, _ = provider_and_signing_material
    cache = _FakeCache(object())
    verifier = BtcOidcIdTokenVerifier(
        provider=provider,
        cache=cache,
        policy=BtcOidcIdTokenPolicy(
            issuer=provider.issuer,
            client_id=provider.client_id,
            allowed_algorithms=provider.allowed_signing_algorithms,
        ),
    )
    token = jwt.encode(
        {"iss": provider.issuer, "sub": "s", "aud": provider.client_id},
        "untrusted-test-secret",
        algorithm="HS256",
        headers={"kid": "trusted-key"},
    )
    with pytest.raises(BtcOidcIdTokenVerificationError):
        await verifier.verify(
            token,
            expected_nonce_hash=hashlib.sha256(("n" * 48).encode()).hexdigest(),
        )
    assert cache.requested_kids == []
