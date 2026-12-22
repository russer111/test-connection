from __future__ import annotations

import json

import pytest

from bot.btc_security_oidc_token_response import (
    BtcOidcTokenResponseError,
    BtcOidcTokenResponsePolicy,
    parse_btc_oidc_token_response,
)


def _body(**overrides) -> bytes:
    payload = {
        "access_token": "opaque-access-token",
        "token_type": "Bearer",
        "id_token": "header.payload.signature",
        "expires_in": 3600,
    }
    payload.update(overrides)
    return json.dumps(payload, separators=(",", ":")).encode()


def test_parser_returns_only_id_token_and_non_secret_metadata():
    parsed = parse_btc_oidc_token_response(_body(), policy=BtcOidcTokenResponsePolicy())
    assert parsed.id_token == "header.payload.signature"
    assert parsed.expires_in_seconds == 3600
    assert parsed.scopes == ("openid",)
    assert not hasattr(parsed, "access_token")
    assert not hasattr(parsed, "refresh_token")


def test_parser_accepts_exact_configured_scopes_and_omitted_optional_scope():
    policy = BtcOidcTokenResponsePolicy(expected_scopes=("openid", "profile"))
    omitted = parse_btc_oidc_token_response(_body(), policy=policy)
    assert omitted.scopes == ("openid", "profile")
    supplied = parse_btc_oidc_token_response(
        _body(scope="profile openid"), policy=policy
    )
    assert set(supplied.scopes) == {"openid", "profile"}


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b" ",
        b"[]",
        b"null",
        b'{"access_token":"a","token_type":"Bearer","id_token":"x","id_token":"y"}',
        b'{"access_token":"a","token_type":"Bearer","id_token":"x","nested":{"x":1,"x":2}}',
        b'{"access_token":"a","token_type":"Bearer","id_token":"x","unexpected":"y"}',
        b'{"error":"invalid_grant","error_description":"bad"}',
        b'{"access_token":"a","token_type":"Bearer"}',
        b'{"access_token":"a","token_type":"Bearer","id_token":"x","expires_in":NaN}',
        b'{"access_token":"a","token_type":"Bearer","id_token":"x"} trailing',
        b'\xef\xbb\xbf{"access_token":"a","token_type":"Bearer","id_token":"x"}',
        b'{"access_token":"a","token_type":"Bearer","id_token":"x","refresh_token":"r"}',
    ],
)
def test_parser_rejects_malformed_duplicate_or_unexpected_json(body: bytes):
    with pytest.raises(BtcOidcTokenResponseError):
        parse_btc_oidc_token_response(body, policy=BtcOidcTokenResponsePolicy())


@pytest.mark.parametrize(
    "overrides",
    [
        {"access_token": ""},
        {"access_token": 123},
        {"access_token": "bad\nvalue"},
        {"token_type": "MAC"},
        {"token_type": 1},
        {"id_token": ""},
        {"id_token": " token "},
        {"id_token": 7},
        {"expires_in": True},
        {"expires_in": 0},
        {"expires_in": -1},
        {"expires_in": 604801},
        {"scope": "openid admin"},
        {"scope": "openid openid"},
        {"scope": ""},
        {"scope": 1},
    ],
)
def test_parser_rejects_invalid_token_response_values(overrides):
    with pytest.raises(BtcOidcTokenResponseError):
        parse_btc_oidc_token_response(_body(**overrides), policy=BtcOidcTokenResponsePolicy())


def test_parser_enforces_byte_and_token_length_bounds():
    policy = BtcOidcTokenResponsePolicy(max_response_bytes=1024, max_id_token_chars=256)
    with pytest.raises(BtcOidcTokenResponseError):
        parse_btc_oidc_token_response(_body(id_token="x" * 257), policy=policy)
    with pytest.raises(BtcOidcTokenResponseError):
        parse_btc_oidc_token_response(b" " * 1025, policy=policy)


def test_policy_rejects_mutable_or_unsafe_scope_configuration():
    with pytest.raises(ValueError):
        BtcOidcTokenResponsePolicy(expected_scopes=["openid"])
    with pytest.raises(ValueError):
        BtcOidcTokenResponsePolicy(expected_scopes=("profile",))
    with pytest.raises(ValueError):
        BtcOidcTokenResponsePolicy(expected_scopes=("openid", "offline_access"))
    with pytest.raises(ValueError):
        BtcOidcTokenResponsePolicy(max_response_bytes=True)
