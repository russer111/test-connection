from __future__ import annotations

import json

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec, rsa

from bot.btc_security_jwks import (
    BtcOidcJwksError,
    BtcOidcJwksPolicy,
    parse_btc_oidc_jwks,
    validate_btc_oidc_jwks_uri,
)


def policy(**overrides):
    values = {
        "jwks_uri": "https://login.example.test/.well-known/jwks.json",
        "allowed_hosts": ("login.example.test",),
        "allowed_algorithms": ("RS256", "ES256"),
    }
    values.update(overrides)
    return BtcOidcJwksPolicy(**values)


def rsa_jwk(kid="rsa-1"):
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return jwt.algorithms.RSAAlgorithm.to_jwk(
        private_key.public_key(), as_dict=True
    ) | {"kid": kid, "use": "sig", "alg": "RS256"}


def ec_jwk(kid="ec-1"):
    private_key = ec.generate_private_key(ec.SECP256R1())
    return jwt.algorithms.ECAlgorithm.to_jwk(
        private_key.public_key(), as_dict=True
    ) | {"kid": kid, "use": "sig", "alg": "ES256"}


def encode(document):
    return json.dumps(document, separators=(",", ":")).encode()


def test_parses_rsa_and_p256_signing_keys():
    keys = parse_btc_oidc_jwks(
        encode({"keys": [rsa_jwk(), ec_jwk()]}),
        policy=policy(),
    )
    assert set(keys) == {"rsa-1", "ec-1"}
    assert keys["rsa-1"].key_size == 2048
    assert keys["ec-1"].curve.name == "secp256r1"


def test_rejects_empty_oversized_and_malformed_documents():
    with pytest.raises(BtcOidcJwksError, match="empty"):
        parse_btc_oidc_jwks(b"", policy=policy())
    with pytest.raises(BtcOidcJwksError, match="JSON"):
        parse_btc_oidc_jwks(b"{broken", policy=policy())
    with pytest.raises(BtcOidcJwksError, match="size limit"):
        parse_btc_oidc_jwks(b" " * 100, policy=policy(max_response_bytes=32))
    with pytest.raises(BtcOidcJwksError, match="keys array"):
        parse_btc_oidc_jwks(encode({"keys": []}), policy=policy())


def test_rejects_duplicate_kid_and_private_material():
    key = rsa_jwk()
    with pytest.raises(BtcOidcJwksError, match="duplicate"):
        parse_btc_oidc_jwks(encode({"keys": [key, key]}), policy=policy())
    private = key | {"d": "private-material"}
    with pytest.raises(BtcOidcJwksError, match="private"):
        parse_btc_oidc_jwks(encode({"keys": [private]}), policy=policy())


def test_ignores_non_signing_and_disallowed_keys_but_requires_one_usable_key():
    keys = [
        rsa_jwk("enc-key") | {"use": "enc"},
        rsa_jwk("wrong-alg") | {"alg": "RS384"},
        rsa_jwk("wrong-ops") | {"key_ops": ["sign"]},
        rsa_jwk("usable"),
    ]
    parsed = parse_btc_oidc_jwks(encode({"keys": keys}), policy=policy())
    assert set(parsed) == {"usable"}

    with pytest.raises(BtcOidcJwksError, match="no usable"):
        parse_btc_oidc_jwks(
            encode({"keys": keys[:3]}),
            policy=policy(),
        )


def test_rejects_unsupported_curve_and_key_type():
    unsupported_curve = ec_jwk("bad-curve") | {"crv": "P-384"}
    unsupported_type = {"kid": "oct-1", "kty": "oct", "k": "abc", "alg": "RS256"}
    with pytest.raises(BtcOidcJwksError, match="no usable"):
        parse_btc_oidc_jwks(
            encode({"keys": [unsupported_curve, unsupported_type]}),
            policy=policy(),
        )


@pytest.mark.parametrize(
    "uri",
    [
        "http://login.example.test/jwks",
        "https://attacker.example/jwks",
        "https://user:pass@login.example.test/jwks",
        "https://login.example.test/jwks?next=1",
        "https://login.example.test/jwks#fragment",
        "https://login.example.test:8443/jwks",
        "https://127.0.0.1/jwks",
        "https://localhost/jwks",
        "https://metadata.localhost/jwks",
        "https://intranet/jwks",
    ],
)
def test_rejects_untrusted_jwks_urls(uri):
    with pytest.raises(BtcOidcJwksError):
        validate_btc_oidc_jwks_uri(
            uri,
            ("login.example.test", "127.0.0.1", "localhost",
             "metadata.localhost", "intranet"),
        )


def test_accepts_exact_configured_https_endpoint():
    uri = "https://login.example.test/tenant/keys"
    assert validate_btc_oidc_jwks_uri(uri, ("login.example.test",)) == uri



@pytest.mark.parametrize(
    "allowed_hosts",
    [
        (),
        ("login.example.test", ["unhashable"]),
        ("login.example.test", "login.example.test"),
        ("*.example.test",),
        ("example.test:443",),
        ("127.0.0.1",),
        ("login.example.test.",),
        ("localhost",),
        ("metadata.localhost",),
        ("singlelabel",),
        ("bad host.example.test",),
    ],
)
def test_policy_rejects_malformed_or_mutable_host_allowlists(allowed_hosts):
    with pytest.raises(ValueError):
        policy(allowed_hosts=allowed_hosts)


@pytest.mark.parametrize(
    "allowed_algorithms",
    [
        (),
        ["RS256"],
        ("RS256", ["unhashable"]),
        ("RS256", "RS256"),
        ("HS256",),
        (None,),
    ],
)
def test_policy_rejects_malformed_or_mutable_algorithm_allowlists(allowed_algorithms):
    with pytest.raises(ValueError):
        policy(allowed_algorithms=allowed_algorithms)


def test_uri_rejects_ip_literal_even_when_it_is_publicly_routable():
    with pytest.raises(BtcOidcJwksError, match="DNS names"):
        validate_btc_oidc_jwks_uri(
            "https://8.8.8.8/jwks",
            ("8.8.8.8",),
        )

def test_policy_bounds_key_count():
    with pytest.raises(ValueError, match="key-count"):
        policy(max_keys=129)
    with pytest.raises(BtcOidcJwksError, match="configured limit"):
        parse_btc_oidc_jwks(
            encode({"keys": [rsa_jwk("one"), rsa_jwk("two")]}),
            policy=policy(max_keys=1),
        )


@pytest.mark.parametrize("field,value", [
    ("max_keys", 1.5),
    ("max_response_bytes", 32.5),
    ("max_keys", True),
    ("max_response_bytes", False),
])
def test_policy_rejects_non_integer_resource_limits(field, value):
    with pytest.raises(ValueError):
        policy(**{field: value})


def test_rejects_duplicate_json_members_and_duplicate_kid_even_for_ignored_keys():
    duplicate_member = b'{"keys":[],"keys":[]}'
    with pytest.raises(BtcOidcJwksError, match="JSON"):
        parse_btc_oidc_jwks(duplicate_member, policy=policy())

    ignored = rsa_jwk("same-kid") | {"use": "enc"}
    signing = rsa_jwk("same-kid")
    with pytest.raises(BtcOidcJwksError, match="duplicate"):
        parse_btc_oidc_jwks(
            encode({"keys": [ignored, signing]}),
            policy=policy(),
        )
