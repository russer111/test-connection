from __future__ import annotations

import pytest

from bot.btc_security_jwks import BtcOidcJwksPolicy
from bot.btc_security_oidc_provider import BtcOidcProviderConfig


ISSUER = "https://login.example.test/tenant"
CALLBACK = "https://portal.example.test/admin/oidc/callback"


def _config(**overrides):
    values = {
        "provider_id": "primary",
        "issuer": ISSUER,
        "client_id": "btc-admin",
        "callback_uris": (CALLBACK,),
        "jwks_policy": BtcOidcJwksPolicy(
            jwks_uri="https://login.example.test/tenant/keys",
            allowed_hosts=("login.example.test",),
            allowed_algorithms=("RS256",),
        ),
    }
    values.update(overrides)
    return BtcOidcProviderConfig(**values)


def test_valid_provider_config_accepts_only_exact_callback():
    config = _config()
    assert config.accepts_callback(CALLBACK)
    assert not config.accepts_callback(CALLBACK + "/")
    assert not config.accepts_callback("https://attacker.example/callback")


@pytest.mark.parametrize(
    "overrides",
    [
        {"provider_id": "../admin"},
        {"issuer": "http://login.example.test/tenant"},
        {"issuer": "https://user:pass@login.example.test/tenant"},
        {"issuer": "https://login.example.test/tenant?next=attacker"},
        {"client_id": " "},
        {"callback_uris": ("https://portal.example.test/callback/*",)},
        {"callback_uris": (["https://portal.example.test/callback"],)},
        {"callback_uris": ("https://portal.example.test/callback", "https://portal.example.test/callback")},
        {"allowed_signing_algorithms": ["RS256"]},
        {"required_scopes": ("profile",)},
        {"required_scopes": ("openid", "offline_access")},
        {"client_authentication_method": "client_secret_basic"},
        {"client_authentication_method": []},
        {"client_authentication_method": "none", "client_secret_reference": "vault://oidc/client"},
        {"connect_timeout_seconds": 0},
        {"read_timeout_seconds": 16},
        {"max_token_response_bytes": 999_999},
    ],
)
def test_invalid_provider_configuration_fails_closed(overrides):
    with pytest.raises(ValueError):
        _config(**overrides)


def test_token_and_jwks_algorithm_policies_must_match():
    with pytest.raises(ValueError, match="must match"):
        _config(
            allowed_signing_algorithms=("ES256",),
        )


def test_client_secret_is_only_a_reference_not_a_value():
    config = _config(
        client_authentication_method="client_secret_basic",
        client_secret_reference="vault://production/btc-admin-oidc",
    )
    assert config.client_secret_reference == "vault://production/btc-admin-oidc"



def test_provider_profile_binds_exact_token_endpoint_and_host_allowlist():
    config = _config(
        token_uri="https://login.example.test/tenant/token",
        token_endpoint_allowed_hosts=("login.example.test",),
    )
    assert config.token_uri == "https://login.example.test/tenant/token"
    assert config.token_endpoint_allowed_hosts == ("login.example.test",)


@pytest.mark.parametrize(
    "overrides",
    [
        {"token_endpoint_allowed_hosts": ("login.example.test",)},
        {"token_uri": "https://login.example.test/token"},
        {
            "token_uri": "https://other.example.test/token",
            "token_endpoint_allowed_hosts": ("login.example.test",),
        },
        {
            "token_uri": "https://login.example.test/token",
            "token_endpoint_allowed_hosts": ("login.example.test", "LOGIN.EXAMPLE.TEST"),
        },
        {
            "token_uri": "https://login.example.test/token",
            "token_endpoint_allowed_hosts": ["login.example.test"],
        },
    ],
)
def test_invalid_token_endpoint_profile_fails_closed(overrides):
    with pytest.raises(ValueError):
        _config(**overrides)
