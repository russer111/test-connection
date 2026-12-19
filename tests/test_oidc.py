from __future__ import annotations

import json
import time

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from bot.oidc import (
    OIDCAccessTokenVerifier,
    OIDCAuthenticationError,
    OIDCVerifierConfig,
)


@pytest.fixture
def signing_material():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_jwk = json.loads(jwt.algorithms.RSAAlgorithm.to_jwk(private_key.public_key()))
    public_jwk.update({"kid": "test-key", "use": "sig", "alg": "RS256"})
    return private_key, public_jwk


def _config(**overrides):
    values = {
        "issuer": "https://issuer.example/",
        "audience": "thor-portal-api",
        "jwks_uri": "https://issuer.example/.well-known/jwks.json",
        "cache_seconds": 60,
    }
    values.update(overrides)
    return OIDCVerifierConfig(**values)


def _token(private_key, **overrides):
    now = int(time.time())
    claims = {
        "iss": "https://issuer.example/",
        "sub": "user-123",
        "aud": "thor-portal-api",
        "iat": now - 5,
        "exp": now + 300,
    }
    claims.update(overrides)
    return jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": "test-key"})


def _client(jwk, *, status_code=200, body_override=None, headers=None):
    body = body_override if body_override is not None else {"keys": [jwk]}
    def handler(request):
        assert request.url == "https://issuer.example/.well-known/jwks.json"
        return httpx.Response(status_code, json=body, headers=headers)
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


@pytest.mark.asyncio
async def test_valid_signed_token_returns_only_verified_identity(signing_material):
    private_key, jwk = signing_material
    client = _client(jwk)
    verifier = OIDCAccessTokenVerifier(_config(), client=client)
    try:
        result = await verifier.verify(_token(private_key))
    finally:
        await client.aclose()
    assert result.issuer == "https://issuer.example/"
    assert result.subject == "user-123"
    assert result.expires_at > result.issued_at


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "claims",
    [
        {"iss": "https://attacker.example/"},
        {"aud": "another-api"},
        {"exp": int(time.time()) - 60},
        {"sub": ""},
    ],
)
async def test_invalid_claims_fail_closed(signing_material, claims):
    private_key, jwk = signing_material
    client = _client(jwk)
    verifier = OIDCAccessTokenVerifier(_config(), client=client)
    try:
        with pytest.raises(OIDCAuthenticationError):
            await verifier.verify(_token(private_key, **claims))
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_unsigned_or_disallowed_algorithm_is_rejected_before_jwks_fetch(signing_material):
    private_key, jwk = signing_material
    calls = 0
    def handler(request):
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"keys": [jwk]})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    verifier = OIDCAccessTokenVerifier(_config(), client=client)
    unsigned = jwt.encode(
        {
            "iss": "https://issuer.example/", "sub": "user-123",
            "aud": "thor-portal-api", "iat": int(time.time()),
            "exp": int(time.time()) + 300,
        },
        key="",
        algorithm="none",
        headers={"kid": "test-key"},
    )
    try:
        with pytest.raises(OIDCAuthenticationError):
            await verifier.verify(unsigned)
        assert calls == 0
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_unknown_key_refreshes_once_then_rejects(signing_material):
    private_key, jwk = signing_material
    token = jwt.encode(
        {
            "iss": "https://issuer.example/", "sub": "user-123",
            "aud": "thor-portal-api", "iat": int(time.time()),
            "exp": int(time.time()) + 300,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "unknown-key"},
    )
    calls = 0
    def handler(request):
        nonlocal calls
        calls += 1
        return httpx.Response(200, json={"keys": [jwk]})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    verifier = OIDCAccessTokenVerifier(_config(), client=client)
    try:
        with pytest.raises(OIDCAuthenticationError):
            await verifier.verify(token)
        with pytest.raises(OIDCAuthenticationError):
            await verifier.verify(token)
        assert calls == 1
    finally:
        await client.aclose()


@pytest.mark.asyncio
async def test_jwks_http_failure_is_sanitized_and_redirects_are_not_followed(signing_material):
    private_key, _ = signing_material
    calls = 0
    def handler(request):
        nonlocal calls
        calls += 1
        return httpx.Response(302, headers={"Location": "https://attacker.example/keys"})
    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
    verifier = OIDCAccessTokenVerifier(_config(), client=client)
    try:
        with pytest.raises(OIDCAuthenticationError, match="endpoint"):
            await verifier.verify(_token(private_key))
    finally:
        await client.aclose()
    assert calls == 1


def test_verifier_rejects_non_https_or_unbounded_configuration():
    with pytest.raises(ValueError):
        _config(jwks_uri="http://issuer.example/keys")
    with pytest.raises(ValueError):
        _config(allowed_algorithms=("none",))
    with pytest.raises(ValueError):
        _config(cache_seconds=0)
