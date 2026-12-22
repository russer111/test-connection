from __future__ import annotations

import hashlib
from datetime import UTC, datetime

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from bot.btc_security_oidc_validation import (
    BtcOidcIdTokenPolicy,
    BtcOidcTokenValidationError,
    validate_btc_oidc_id_token,
)


NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
ISSUER = "https://identity.example.test"
CLIENT_ID = "btc-admin-test-client"
SUBJECT = "existing-user-123"
NONCE = "n" * 48
KID = "local-test-key-1"


@pytest.fixture
def keypair():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


@pytest.fixture
def policy():
    return BtcOidcIdTokenPolicy(
        issuer=ISSUER,
        client_id=CLIENT_ID,
        allowed_algorithms=("RS256",),
        clock_skew_seconds=30,
        max_token_age_seconds=300,
    )


def make_token(private_key, **overrides):
    claims = {
        "iss": ISSUER,
        "sub": SUBJECT,
        "aud": CLIENT_ID,
        "iat": int(NOW.timestamp()) - 10,
        "exp": int(NOW.timestamp()) + 120,
        "nonce": NONCE,
    }
    claims.update(overrides)
    return jwt.encode(claims, private_key, algorithm="RS256", headers={"kid": KID})


def validate(token, public_key, policy):
    return validate_btc_oidc_id_token(
        token,
        signing_key=public_key,
        expected_kid=KID,
        expected_nonce_hash=hashlib.sha256(NONCE.encode()).hexdigest(),
        policy=policy,
        now=NOW,
    )


def test_valid_token_returns_minimal_verified_identity(keypair, policy):
    private_key, public_key = keypair
    token = make_token(private_key, acr="urn:test:loa:2", amr=["pwd", "otp"])
    verified = validate(token, public_key, policy)

    assert verified.issuer == ISSUER
    assert verified.subject == SUBJECT
    assert verified.audiences == (CLIENT_ID,)
    assert verified.acr == "urn:test:loa:2"
    assert verified.amr == ("pwd", "otp")
    assert verified.auth_time is None


@pytest.mark.parametrize(
    ("claims", "message"),
    [
        ({"iss": "https://attacker.example"}, "signature or standard claims"),
        ({"aud": "another-client"}, "signature or standard claims"),
        ({"sub": ""}, "subject"),
        ({"exp": int(NOW.timestamp()) - 120}, "expired"),
        ({"iat": int(NOW.timestamp()) + 120}, "future"),
        ({"iat": int(NOW.timestamp()) - 900}, "maximum permitted age"),
        ({"nbf": int(NOW.timestamp()) + 120}, "not yet valid"),
        ({"nonce": "x" * 48}, "nonce"),
    ],
)
def test_invalid_claims_fail_closed(keypair, policy, claims, message):
    private_key, public_key = keypair
    with pytest.raises(BtcOidcTokenValidationError, match=message):
        validate(make_token(private_key, **claims), public_key, policy)


def test_multi_audience_requires_matching_azp(keypair, policy):
    private_key, public_key = keypair
    token = make_token(private_key, aud=[CLIENT_ID, "another-client"])
    with pytest.raises(BtcOidcTokenValidationError, match="azp"):
        validate(token, public_key, policy)

    token = make_token(
        private_key,
        aud=[CLIENT_ID, "another-client"],
        azp=CLIENT_ID,
    )
    assert validate(token, public_key, policy).authorized_party == CLIENT_ID


def test_wrong_key_and_wrong_kid_are_rejected(keypair, policy):
    private_key, _ = keypair
    other_private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_public = other_private.public_key()
    token = make_token(private_key)

    with pytest.raises(BtcOidcTokenValidationError, match="signature"):
        validate(token, other_public, policy)

    with pytest.raises(BtcOidcTokenValidationError, match="key identifier"):
        validate_btc_oidc_id_token(
            token,
            signing_key=other_public,
            expected_kid="different-key",
            expected_nonce_hash=hashlib.sha256(NONCE.encode()).hexdigest(),
            policy=policy,
            now=NOW,
        )


def test_disallowed_algorithm_and_token_controlled_key_url_are_rejected(keypair, policy):
    private_key, public_key = keypair
    token = jwt.encode(
        {
            "iss": ISSUER,
            "sub": SUBJECT,
            "aud": CLIENT_ID,
            "iat": int(NOW.timestamp()) - 10,
            "exp": int(NOW.timestamp()) + 120,
            "nonce": NONCE,
        },
        private_key,
        algorithm="RS384",
        headers={"kid": KID},
    )
    with pytest.raises(BtcOidcTokenValidationError, match="algorithm"):
        validate(token, public_key, policy)

    token = jwt.encode(
        {
            "iss": ISSUER,
            "sub": SUBJECT,
            "aud": CLIENT_ID,
            "iat": int(NOW.timestamp()) - 10,
            "exp": int(NOW.timestamp()) + 120,
            "nonce": NONCE,
        },
        private_key,
        algorithm="RS256",
        headers={"kid": KID, "jku": "https://attacker.example/jwks"},
    )
    with pytest.raises(BtcOidcTokenValidationError, match="key references"):
        validate(token, public_key, policy)


def test_policy_rejects_mutable_or_malformed_algorithm_and_time_limits():
    for algorithms in (["RS256"], ("RS256", ["bad"])):
        with pytest.raises(ValueError, match="allowlist"):
            BtcOidcIdTokenPolicy(
                issuer=ISSUER,
                client_id=CLIENT_ID,
                allowed_algorithms=algorithms,
            )
    for field, value in (
        ("clock_skew_seconds", "30"),
        ("clock_skew_seconds", True),
        ("max_token_age_seconds", 2.5),
        ("max_token_age_seconds", False),
    ):
        with pytest.raises(ValueError):
            BtcOidcIdTokenPolicy(
                issuer=ISSUER,
                client_id=CLIENT_ID,
                **{field: value},
            )


def test_rejects_unsupported_critical_and_jose_header_parameters(keypair, policy):
    private_key, public_key = keypair
    for headers in (
        {"kid": KID, "crit": ["exp"]},
        {"kid": KID, "b64": False},
        {"kid": KID, "x5c": ["untrusted-certificate"]},
        {"kid": KID, "typ": "application/at+jwt"},
    ):
        token = jwt.encode(
            {
                "iss": ISSUER,
                "sub": SUBJECT,
                "aud": CLIENT_ID,
                "iat": int(NOW.timestamp()) - 10,
                "exp": int(NOW.timestamp()) + 120,
                "nonce": NONCE,
            },
            private_key,
            algorithm="RS256",
            headers=headers,
        )
        with pytest.raises(BtcOidcTokenValidationError):
            validate(token, public_key, policy)


def test_policy_rejects_unsafe_configuration():
    with pytest.raises(ValueError, match="not supported"):
        BtcOidcIdTokenPolicy(
            issuer=ISSUER,
            client_id=CLIENT_ID,
            allowed_algorithms=("HS256",),
        )
    with pytest.raises(ValueError, match="clock skew"):
        BtcOidcIdTokenPolicy(
            issuer=ISSUER,
            client_id=CLIENT_ID,
            clock_skew_seconds=121,
        )


def test_naive_validation_time_is_rejected(keypair, policy):
    private_key, public_key = keypair
    token = make_token(private_key)
    with pytest.raises(ValueError, match="timezone-aware"):
        validate_btc_oidc_id_token(
            token,
            signing_key=public_key,
            expected_kid=KID,
            expected_nonce_hash=hashlib.sha256(NONCE.encode()).hexdigest(),
            policy=policy,
            now=datetime(2026, 12, 22, 12, 0),
        )
