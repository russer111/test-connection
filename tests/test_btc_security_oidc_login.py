from __future__ import annotations

from datetime import UTC, datetime, timedelta
from dataclasses import replace

import pytest

from bot.btc_security_identity import VerifiedBtcSecurityPrincipal
from bot.btc_security_jwks import BtcOidcJwksPolicy
from bot.btc_security_oidc_exchange import BtcOidcAuthorizationCodeExchanger
from bot.btc_security_oidc_token_response import BtcOidcTokenResponsePolicy
from bot.btc_security_oidc_token_transport import (
    BtcOidcTokenEndpointHttpsTransport,
    BtcOidcTokenEndpointPolicy,
)
from bot.btc_security_oidc_login import (
    BtcOidcAssurancePolicy,
    BtcOidcLoginError,
    complete_btc_oidc_authorization_code_login,
)
from bot.btc_security_oidc_provider import BtcOidcProviderConfig
from bot.btc_security_oidc_transactions import BtcOidcLoginConsumed
from bot.btc_security_oidc_validation import VerifiedBtcOidcIdToken
from bot.btc_security_sessions import BtcAdminSessionCredentials


NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
CALLBACK = "https://portal.example.test/admin/oidc/callback"


def _provider():
    return BtcOidcProviderConfig(
        provider_id="test-provider",
        issuer="https://login.example.test/",
        client_id="btc-admin-client",
        callback_uris=(CALLBACK,),
        jwks_policy=BtcOidcJwksPolicy(
            jwks_uri="https://login.example.test/.well-known/jwks.json",
            allowed_hosts=("login.example.test",),
            allowed_algorithms=("RS256",),
        ),
    )


def _verified(**overrides):
    values = {
        "issuer": "https://login.example.test/",
        "subject": "existing-admin-subject",
        "audiences": ("btc-admin-client",),
        "issued_at": NOW - timedelta(seconds=30),
        "expires_at": NOW + timedelta(minutes=5),
        "auth_time": NOW - timedelta(seconds=60),
        "authorized_party": None,
        "acr": "urn:example:phishing-resistant",
        "amr": ("webauthn",),
    }
    values.update(overrides)
    return VerifiedBtcOidcIdToken(**values)


class _Transactions:
    def __init__(self, *, provider_id="test-provider", redirect_uri=CALLBACK, naive_times=False):
        self.provider_id = provider_id
        self.redirect_uri = redirect_uri
        self.naive_times = naive_times
        self.calls = 0

    async def consume(self, **kwargs):
        self.calls += 1
        if self.calls > 1:
            return None
        created_at = NOW - timedelta(minutes=1)
        expires_at = NOW + timedelta(minutes=4)
        if self.naive_times:
            created_at = created_at.replace(tzinfo=None)
            expires_at = expires_at.replace(tzinfo=None)
        return BtcOidcLoginConsumed(
            transaction_id="transaction-id",
            provider_id=self.provider_id,
            redirect_uri=self.redirect_uri,
            nonce_hash="a" * 64,
            pkce_verifier="p" * 64,
            created_at=created_at,
            expires_at=expires_at,
        )


class _Exchanger:
    provider_id = "test-provider"

    def __init__(self, events, *, result="signed-id-token", fail=False):
        self.events = events
        self.result = result
        self.fail = fail
        self.calls = []

    async def exchange_code(self, **kwargs):
        self.events.append("exchange")
        self.calls.append(kwargs)
        if self.fail:
            raise RuntimeError("private transport detail")
        return self.result


class _Verifier:
    def __init__(self, provider, events, token):
        self.provider = provider
        self.events = events
        self.token = token
        self.calls = []

    async def verify(self, token, *, expected_nonce_hash):
        self.events.append("verify")
        self.calls.append((token, expected_nonce_hash))
        return self.token


class _Identities:
    def __init__(self, events, principal):
        self.events = events
        self.principal = principal
        self.calls = []

    async def resolve(self, **kwargs):
        self.events.append("resolve")
        self.calls.append(kwargs)
        return self.principal


class _Sessions:
    def __init__(self, events):
        self.events = events
        self.calls = []

    async def create_session(self, principal, **kwargs):
        self.events.append("session")
        self.calls.append((principal, kwargs))
        return BtcAdminSessionCredentials(
            session_id="session-id",
            session_token="s" * 48,
            csrf_token="c" * 48,
            expires_at=NOW + kwargs["ttl"],
        )


def _principal():
    return VerifiedBtcSecurityPrincipal(
        principal_id="admin-user-id",
        issuer="https://login.example.test/",
        subject="existing-admin-subject",
    )


def _policy():
    return BtcOidcAssurancePolicy(
        provider_id="test-provider",
        accepted_acr_values=("urn:example:phishing-resistant",),
        required_amr_values=("webauthn",),
        max_auth_age_seconds=300,
    )


def _dependencies(*, token=None, transaction=None, exchange_fail=False, principal=None):
    provider = _provider()
    events = []
    transactions = transaction or _Transactions()
    exchanger = _Exchanger(events, fail=exchange_fail)
    verifier = _Verifier(provider, events, token or _verified())
    identities = _Identities(events, principal or _principal())
    sessions = _Sessions(events)
    return provider, events, transactions, exchanger, verifier, identities, sessions


@pytest.mark.asyncio
async def test_login_completion_consumes_then_exchanges_verifies_resolves_and_issues_session():
    provider, events, transactions, exchanger, verifier, identities, sessions = _dependencies()
    result = await complete_btc_oidc_authorization_code_login(
        state="state-" + "x" * 40,
        browser_binding="binding-" + "y" * 40,
        authorization_code="one-time-code",
        provider=provider,
        assurance_policy=_policy(),
        transactions=transactions,
        code_exchanger=exchanger,
        verifier=verifier,
        identities=identities,
        admin_sessions=sessions,
        now=NOW,
    )

    assert events == ["exchange", "verify", "resolve", "session"]
    assert transactions.calls == 1
    assert exchanger.calls == [{
        "code": "one-time-code",
        "redirect_uri": CALLBACK,
        "code_verifier": "p" * 64,
    }]
    assert verifier.calls == [("signed-id-token", "a" * 64)]
    assert identities.calls == [{
        "verified_issuer": provider.issuer,
        "verified_subject": "existing-admin-subject",
    }]
    assert result.principal == _principal()
    assert result.credentials.session_token == "s" * 48
    assert sessions.calls[0][1]["acr"] == "urn:example:phishing-resistant"
    assert sessions.calls[0][1]["amr"] == ("webauthn",)


@pytest.mark.asyncio
async def test_assurance_failure_never_creates_admin_session():
    provider, events, transactions, exchanger, verifier, identities, sessions = _dependencies(
        token=_verified(acr="urn:example:password-only")
    )
    with pytest.raises(BtcOidcLoginError, match="assurance"):
        await complete_btc_oidc_authorization_code_login(
            state="state-" + "x" * 40,
            browser_binding="binding-" + "y" * 40,
            authorization_code="one-time-code",
            provider=provider,
            assurance_policy=_policy(),
            transactions=transactions,
            code_exchanger=exchanger,
            verifier=verifier,
            identities=identities,
            admin_sessions=sessions,
            now=NOW,
        )
    assert events == ["exchange", "verify"]
    assert sessions.calls == []


@pytest.mark.asyncio
async def test_missing_or_stale_auth_time_fails_closed():
    for token in (
        _verified(auth_time=None),
        _verified(auth_time=NOW - timedelta(minutes=6)),
        _verified(auth_time=NOW + timedelta(seconds=1)),
    ):
        provider, events, transactions, exchanger, verifier, identities, sessions = _dependencies(
            token=token
        )
        with pytest.raises(BtcOidcLoginError, match="assurance"):
            await complete_btc_oidc_authorization_code_login(
                state="state-" + "x" * 40,
                browser_binding="binding-" + "y" * 40,
                authorization_code="one-time-code",
                provider=provider,
                assurance_policy=_policy(),
                transactions=transactions,
                code_exchanger=exchanger,
                verifier=verifier,
                identities=identities,
                admin_sessions=sessions,
                now=NOW,
            )
        assert sessions.calls == []


@pytest.mark.asyncio
async def test_exchange_failure_burns_transaction_and_is_never_retried():
    provider, events, transactions, exchanger, verifier, identities, sessions = _dependencies(
        exchange_fail=True
    )
    args = {
        "state": "state-" + "x" * 40,
        "browser_binding": "binding-" + "y" * 40,
        "authorization_code": "one-time-code",
        "provider": provider,
        "assurance_policy": _policy(),
        "transactions": transactions,
        "code_exchanger": exchanger,
        "verifier": verifier,
        "identities": identities,
        "admin_sessions": sessions,
        "now": NOW,
    }
    with pytest.raises(BtcOidcLoginError, match="exchange failed"):
        await complete_btc_oidc_authorization_code_login(**args)
    with pytest.raises(BtcOidcLoginError, match="invalid or expired"):
        await complete_btc_oidc_authorization_code_login(**args)
    assert transactions.calls == 2
    assert len(exchanger.calls) == 1
    assert sessions.calls == []


@pytest.mark.asyncio
async def test_unprovisioned_identity_and_callback_mismatch_do_not_issue_session():
    provider, events, transactions, exchanger, verifier, identities, sessions = _dependencies(
        principal=None
    )
    identities.principal = None
    with pytest.raises(BtcOidcLoginError, match="not provisioned"):
        await complete_btc_oidc_authorization_code_login(
            state="state-" + "x" * 40,
            browser_binding="binding-" + "y" * 40,
            authorization_code="one-time-code",
            provider=provider,
            assurance_policy=_policy(),
            transactions=transactions,
            code_exchanger=exchanger,
            verifier=verifier,
            identities=identities,
            admin_sessions=sessions,
            now=NOW,
        )
    assert sessions.calls == []

    provider, events, transactions, exchanger, verifier, identities, sessions = _dependencies(
        transaction=_Transactions(redirect_uri="https://attacker.example/callback")
    )
    with pytest.raises(BtcOidcLoginError, match="trusted configuration"):
        await complete_btc_oidc_authorization_code_login(
            state="state-" + "x" * 40,
            browser_binding="binding-" + "y" * 40,
            authorization_code="one-time-code",
            provider=provider,
            assurance_policy=_policy(),
            transactions=transactions,
            code_exchanger=exchanger,
            verifier=verifier,
            identities=identities,
            admin_sessions=sessions,
            now=NOW,
        )
    assert exchanger.calls == []


@pytest.mark.parametrize(
    "kwargs",
    [
        {"accepted_acr_values": ()},
        {"required_amr_values": ()},
        {"max_auth_age_seconds": 0},
        {"max_auth_age_seconds": 901},
    ],
)
def test_assurance_policy_rejects_incomplete_or_unbounded_requirements(kwargs):
    values = {
        "provider_id": "test-provider",
        "accepted_acr_values": ("urn:example:phishing-resistant",),
        "required_amr_values": ("webauthn",),
    }
    values.update(kwargs)
    with pytest.raises(ValueError):
        BtcOidcAssurancePolicy(**values)


@pytest.mark.asyncio
async def test_login_completion_normalizes_sqlite_naive_transaction_timestamps():
    provider, events, transactions, exchanger, verifier, identities, sessions = _dependencies(
        transaction=_Transactions(naive_times=True)
    )
    result = await complete_btc_oidc_authorization_code_login(
        state="state-" + "x" * 40,
        browser_binding="binding-" + "y" * 40,
        authorization_code="one-time-code",
        provider=provider,
        assurance_policy=_policy(),
        transactions=transactions,
        code_exchanger=exchanger,
        verifier=verifier,
        identities=identities,
        admin_sessions=sessions,
        now=NOW,
    )
    assert result.credentials.session_id == "session-id"
    assert events == ["exchange", "verify", "resolve", "session"]



@pytest.mark.asyncio
async def test_login_orchestration_integrates_provider_bound_exchange_adapter(monkeypatch):
    provider = replace(
        _provider(),
        token_uri="https://login.example.test/oauth/token",
        token_endpoint_allowed_hosts=("login.example.test",),
    )
    events = []
    transactions = _Transactions()
    verifier = _Verifier(provider, events, _verified())
    identities = _Identities(events, _principal())
    sessions = _Sessions(events)
    endpoint_policy = BtcOidcTokenEndpointPolicy(
        token_uri=provider.token_uri,
        allowed_hosts=provider.token_endpoint_allowed_hosts,
        client_authentication_method=provider.client_authentication_method,
        max_response_bytes=provider.max_token_response_bytes,
    )
    transport = BtcOidcTokenEndpointHttpsTransport(policy=endpoint_policy)
    network_calls = []

    async def fake_post(**kwargs):
        network_calls.append(kwargs)
        return (
            b'{"access_token":"discard-me","token_type":"Bearer",'
            b'"id_token":"signed-id-token","expires_in":900}'
        )

    monkeypatch.setattr(transport, "post_authorization_code", fake_post)
    exchanger = BtcOidcAuthorizationCodeExchanger(
        provider=provider,
        endpoint_policy=endpoint_policy,
        transport=transport,
        response_policy=BtcOidcTokenResponsePolicy(
            expected_scopes=provider.required_scopes,
            max_response_bytes=provider.max_token_response_bytes,
        ),
    )
    result = await complete_btc_oidc_authorization_code_login(
        state="state-" + "x" * 40,
        browser_binding="binding-" + "y" * 40,
        authorization_code="one-time-code",
        provider=provider,
        assurance_policy=_policy(),
        transactions=transactions,
        code_exchanger=exchanger,
        verifier=verifier,
        identities=identities,
        admin_sessions=sessions,
        now=NOW,
    )
    assert result.principal == _principal()
    assert events == ["verify", "resolve", "session"]
    assert len(network_calls) == 1
    assert network_calls[0]["token_uri"] == provider.token_uri
    assert verifier.calls == [("signed-id-token", "a" * 64)]
    assert sessions.calls
