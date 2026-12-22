from __future__ import annotations

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest

from bot.btc_security_jwks import BtcOidcJwksPolicy
from bot.btc_security_oidc_authorization import (
    BtcOidcAuthorizationResponseError,
    build_btc_oidc_authorization_request,
    parse_btc_oidc_authorization_response,
)
from bot.btc_security_oidc_provider import BtcOidcProviderConfig
from bot.btc_security_oidc_transactions import BtcOidcLoginStart


NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
ISSUER = "https://login.example.test/tenant"
CALLBACK = "https://portal.example.test/v1/admin/auth/oidc/callback"


def _provider(**overrides):
    values = {
        "provider_id": "primary",
        "issuer": ISSUER,
        "client_id": "btc-admin-client",
        "callback_uris": (CALLBACK,),
        "jwks_policy": BtcOidcJwksPolicy(
            jwks_uri="https://login.example.test/tenant/keys",
            allowed_hosts=("login.example.test",),
            allowed_algorithms=("RS256",),
        ),
        "authorization_uri": "https://login.example.test/tenant/authorize",
        "authorization_endpoint_allowed_hosts": ("login.example.test",),
    }
    values.update(overrides)
    return BtcOidcProviderConfig(**values)


def _transaction(**overrides):
    values = {
        "transaction_id": "tx-id",
        "state": "s" * 48,
        "nonce": "n" * 48,
        "pkce_verifier": "v" * 64,
        "browser_binding": "b" * 48,
        "code_challenge": "c" * 43,
        "code_challenge_method": "S256",
        "expires_at": NOW + timedelta(minutes=5),
    }
    values.update(overrides)
    return BtcOidcLoginStart(**values)


def test_authorization_url_uses_only_fixed_provider_and_transaction_values():
    result = build_btc_oidc_authorization_request(
        _provider(),
        _transaction(),
        redirect_uri=CALLBACK,
        now=NOW,
    )
    parsed = urlsplit(result.authorization_url)
    query = parse_qs(parsed.query, strict_parsing=True)
    assert (parsed.scheme, parsed.netloc, parsed.path) == (
        "https",
        "login.example.test",
        "/tenant/authorize",
    )
    assert query == {
        "response_type": ["code"],
        "client_id": ["btc-admin-client"],
        "redirect_uri": [CALLBACK],
        "scope": ["openid"],
        "state": ["s" * 48],
        "nonce": ["n" * 48],
        "code_challenge": ["c" * 43],
        "code_challenge_method": ["S256"],
        "response_mode": ["query"],
    }
    assert result.redirect_uri == CALLBACK


def test_authorization_url_rejects_missing_endpoint_and_unlisted_callback():
    with pytest.raises(ValueError, match="not configured"):
        build_btc_oidc_authorization_request(
            _provider(authorization_uri=None, authorization_endpoint_allowed_hosts=()),
            _transaction(),
            redirect_uri=CALLBACK,
            now=NOW,
        )
    with pytest.raises(ValueError, match="allowlist"):
        build_btc_oidc_authorization_request(
            _provider(),
            _transaction(),
            redirect_uri="https://attacker.example/callback",
            now=NOW,
        )


@pytest.mark.parametrize(
    "overrides",
    [
        {"authorization_uri": None, "authorization_endpoint_allowed_hosts": ("login.example.test",)},
        {"authorization_uri": "https://other.example.test/authorize",
         "authorization_endpoint_allowed_hosts": ("login.example.test",)},
        {"authorization_uri": "https://login.example.test/authorize?next=https://evil.test"},
        {"authorization_endpoint_allowed_hosts": ["login.example.test"],
         "authorization_uri": "https://login.example.test/authorize"},
        {"require_authorization_response_iss": "yes"},
    ],
)
def test_invalid_authorization_endpoint_profile_fails_closed(overrides):
    with pytest.raises(ValueError):
        _provider(**overrides)


def test_authorization_url_rejects_expired_or_malformed_transaction():
    with pytest.raises(ValueError, match="expired"):
        build_btc_oidc_authorization_request(
            _provider(),
            _transaction(expires_at=NOW),
            redirect_uri=CALLBACK,
            now=NOW,
        )
    with pytest.raises(ValueError, match="transaction"):
        build_btc_oidc_authorization_request(
            _provider(),
            _transaction(code_challenge_method="plain"),
            redirect_uri=CALLBACK,
            now=NOW,
        )


def test_callback_parser_accepts_valid_code_response_with_exact_issuer():
    response = parse_btc_oidc_authorization_response(
        ("state=" + "s" * 48 + "&code=auth-code-123&iss=" + ISSUER).encode(),
        expected_issuer=ISSUER,
    )
    assert response.state == "s" * 48
    assert response.code == "auth-code-123"
    assert response.error is None
    assert response.issuer == ISSUER


def test_callback_parser_accepts_generic_error_response_without_leaking_description():
    response = parse_btc_oidc_authorization_response(
        ("state=" + "s" * 48 + "&error=access_denied&error_description=not+shown&iss=" + ISSUER).encode(),
        expected_issuer=ISSUER,
    )
    assert response.error == "access_denied"
    assert response.code is None


@pytest.mark.parametrize(
    "query",
    [
        b"state=" + b"s" * 48 + b"&code=one&code=two&iss=" + ISSUER.encode(),
        b"state=" + b"s" * 48 + b"&code=one&error=access_denied&iss=" + ISSUER.encode(),
        b"state=" + b"s" * 48 + b"&iss=" + ISSUER.encode(),
        b"code=one&iss=" + ISSUER.encode(),
        b"state=short&code=one&iss=" + ISSUER.encode(),
        b"state=" + b"s" * 48 + b"&error=bad%0d%0aheader&iss=" + ISSUER.encode(),
        b"state=" + b"s" * 48 + b"&code=one&iss=https%3A%2F%2Fevil.example",
        b"state=" + b"s" * 48 + b"&code=one&iss=" + ISSUER.encode() + b"&unknown=x",
        b"state=" + b"s" * 48 + b"&code=one&iss=%ZZ",
        b"state=" + b"s" * 48 + b"&code=one&error_description=orphan&iss=" + ISSUER.encode(),
    ],
)
def test_callback_parser_rejects_duplicate_ambiguous_or_untrusted_parameters(query):
    with pytest.raises(BtcOidcAuthorizationResponseError):
        parse_btc_oidc_authorization_response(query, expected_issuer=ISSUER)


def test_callback_parser_can_enforce_issuer_optional_only_when_profile_allows():
    response = parse_btc_oidc_authorization_response(
        ("state=" + "s" * 48 + "&code=auth-code").encode(),
        expected_issuer=ISSUER,
        require_issuer=False,
    )
    assert response.issuer is None


def test_callback_parser_enforces_byte_and_parameter_limits():
    with pytest.raises(BtcOidcAuthorizationResponseError):
        parse_btc_oidc_authorization_response(b"x" * 9000, expected_issuer=ISSUER)
    with pytest.raises(BtcOidcAuthorizationResponseError):
        parse_btc_oidc_authorization_response(
            ("state=" + "s" * 48 + "&code=one&iss=" + ISSUER + "&x=1").encode(),
            expected_issuer=ISSUER,
            max_parameters=3,
        )
    with pytest.raises(ValueError, match="limits"):
        parse_btc_oidc_authorization_response(
            b"state=x", expected_issuer=ISSUER, max_query_bytes=1
        )
