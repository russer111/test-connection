from __future__ import annotations

import base64
from urllib.parse import unquote_plus

import pytest

from bot.btc_security_jwks import BtcOidcJwksPolicy
from bot.btc_security_oidc_exchange import (
    BtcOidcAuthorizationCodeExchangeError,
    BtcOidcAuthorizationCodeExchanger,
)
from bot.btc_security_oidc_provider import BtcOidcProviderConfig
from bot.btc_security_oidc_token_response import BtcOidcTokenResponsePolicy
from bot.btc_security_oidc_token_transport import (
    BtcOidcTokenEndpointHttpsTransport,
    BtcOidcTokenEndpointPolicy,
)


TOKEN_RESPONSE = (
    b'{"access_token":"discard-me","token_type":"Bearer",'
    b'"id_token":"header.payload.signature","expires_in":900}'
)


def _provider(*, method="none", secret_reference=None):
    jwks = BtcOidcJwksPolicy(
        jwks_uri="https://login.example.test/keys",
        allowed_hosts=("login.example.test",),
        allowed_algorithms=("RS256",),
    )
    return BtcOidcProviderConfig(
        provider_id="test-provider",
        issuer="https://login.example.test",
        client_id="portal-client",
        callback_uris=("https://portal.example.test/admin/oidc/callback",),
        jwks_policy=jwks,
        client_authentication_method=method,
        client_secret_reference=secret_reference,
        token_uri="https://login.example.test/oauth/token",
        token_endpoint_allowed_hosts=("login.example.test",),
    )


def _components(provider):
    endpoint = BtcOidcTokenEndpointPolicy(
        token_uri="https://login.example.test/oauth/token",
        allowed_hosts=("login.example.test",),
        client_authentication_method=provider.client_authentication_method,
    )
    transport = BtcOidcTokenEndpointHttpsTransport(policy=endpoint)
    parser = BtcOidcTokenResponsePolicy(expected_scopes=provider.required_scopes)
    return endpoint, transport, parser


class _SecretResolver:
    def __init__(self, value="s:ecret/with space"):
        self.value = value
        self.references = []

    async def resolve(self, reference):
        self.references.append(reference)
        return self.value


@pytest.mark.asyncio
async def test_public_client_exchange_binds_provider_uri_and_returns_only_id_token(monkeypatch):
    provider = _provider()
    endpoint, transport, parser = _components(provider)
    calls = []

    async def post(**kwargs):
        calls.append(kwargs)
        return TOKEN_RESPONSE

    monkeypatch.setattr(transport, "post_authorization_code", post)
    exchanger = BtcOidcAuthorizationCodeExchanger(
        provider=provider,
        endpoint_policy=endpoint,
        transport=transport,
        response_policy=parser,
    )
    result = await exchanger.exchange_code(
        code="authorization-code",
        redirect_uri=provider.callback_uris[0],
        code_verifier="v" * 64,
    )
    assert result == "header.payload.signature"
    assert len(calls) == 1
    assert calls[0]["token_uri"] == endpoint.token_uri
    assert calls[0]["authorization_header"] is None
    assert ("client_id", provider.client_id) in calls[0]["fields"]
    assert ("code", "authorization-code") in calls[0]["fields"]


@pytest.mark.asyncio
async def test_confidential_client_uses_secret_manager_and_rfc6749_basic_encoding(monkeypatch):
    provider = _provider(method="client_secret_basic", secret_reference="secrets/oidc/client")
    endpoint, transport, parser = _components(provider)
    resolver = _SecretResolver()
    calls = []

    async def post(**kwargs):
        calls.append(kwargs)
        return TOKEN_RESPONSE

    monkeypatch.setattr(transport, "post_authorization_code", post)
    exchanger = BtcOidcAuthorizationCodeExchanger(
        provider=provider,
        endpoint_policy=endpoint,
        transport=transport,
        response_policy=parser,
        secret_resolver=resolver,
    )
    result = await exchanger.exchange_code(
        code="authorization-code",
        redirect_uri=provider.callback_uris[0],
        code_verifier="v" * 64,
    )
    assert result == "header.payload.signature"
    assert resolver.references == ["secrets/oidc/client"]
    header = calls[0]["authorization_header"]
    assert header.startswith("Basic ")
    decoded = base64.b64decode(header[6:]).decode()
    client_id, secret = decoded.split(":", 1)
    assert unquote_plus(client_id) == provider.client_id
    assert unquote_plus(secret) == resolver.value
    assert "client_id" not in dict(calls[0]["fields"])


@pytest.mark.asyncio
async def test_exchange_rejects_bad_callback_or_pkce_before_network(monkeypatch):
    provider = _provider()
    endpoint, transport, parser = _components(provider)
    calls = 0

    async def post(**kwargs):
        nonlocal calls
        calls += 1
        return TOKEN_RESPONSE

    monkeypatch.setattr(transport, "post_authorization_code", post)
    exchanger = BtcOidcAuthorizationCodeExchanger(
        provider=provider,
        endpoint_policy=endpoint,
        transport=transport,
        response_policy=parser,
    )
    for callback, verifier in (
        ("https://attacker.example/callback", "v" * 64),
        (provider.callback_uris[0], "short"),
    ):
        with pytest.raises(BtcOidcAuthorizationCodeExchangeError):
            await exchanger.exchange_code(
                code="authorization-code",
                redirect_uri=callback,
                code_verifier=verifier,
            )
    assert calls == 0


@pytest.mark.asyncio
async def test_exchange_does_not_retry_transport_or_return_access_token(monkeypatch):
    provider = _provider()
    endpoint, transport, parser = _components(provider)
    calls = 0

    async def post(**kwargs):
        nonlocal calls
        calls += 1
        raise OSError("network down")

    monkeypatch.setattr(transport, "post_authorization_code", post)
    exchanger = BtcOidcAuthorizationCodeExchanger(
        provider=provider,
        endpoint_policy=endpoint,
        transport=transport,
        response_policy=parser,
    )
    with pytest.raises(BtcOidcAuthorizationCodeExchangeError):
        await exchanger.exchange_code(
            code="authorization-code",
            redirect_uri=provider.callback_uris[0],
            code_verifier="v" * 64,
        )
    assert calls == 1


def test_exchange_component_policies_must_match_provider_exactly():
    provider = _provider()
    endpoint, transport, parser = _components(provider)
    with pytest.raises(ValueError):
        BtcOidcAuthorizationCodeExchanger(
            provider=provider,
            endpoint_policy=endpoint,
            transport=transport,
            response_policy=BtcOidcTokenResponsePolicy(expected_scopes=("openid", "profile")),
        )

    confidential = _provider(method="client_secret_basic", secret_reference="secret/ref")
    confidential_endpoint, confidential_transport, confidential_parser = _components(confidential)
    with pytest.raises(ValueError):
        BtcOidcAuthorizationCodeExchanger(
            provider=confidential,
            endpoint_policy=confidential_endpoint,
            transport=confidential_transport,
            response_policy=confidential_parser,
        )

    wrong_endpoint = BtcOidcTokenEndpointPolicy(
        token_uri="https://other.example.test/oauth/token",
        allowed_hosts=("other.example.test",),
        client_authentication_method="none",
    )
    with pytest.raises(ValueError, match="exactly match"):
        BtcOidcAuthorizationCodeExchanger(
            provider=provider,
            endpoint_policy=wrong_endpoint,
            transport=BtcOidcTokenEndpointHttpsTransport(policy=wrong_endpoint),
            response_policy=parser,
        )

    private_jwt = _provider(method="private_key_jwt")
    private_endpoint, private_transport, private_parser = _components(private_jwt)
    with pytest.raises(ValueError, match="assertion signer"):
        BtcOidcAuthorizationCodeExchanger(
            provider=private_jwt,
            endpoint_policy=private_endpoint,
            transport=private_transport,
            response_policy=private_parser,
        )
