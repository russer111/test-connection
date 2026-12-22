from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest

from bot.api import create_app
from bot.btc_security_identity import VerifiedBtcSecurityPrincipal
from bot.btc_security_jwks import BtcOidcJwksPolicy
from bot.btc_security_oidc_http import (
    BtcOidcHttpDependencies,
    create_btc_oidc_http_router,
)
from bot.btc_security_oidc_http_config import BtcOidcHttpDeploymentPolicy
from bot.btc_security_oidc_login import BtcOidcAssurancePolicy
from bot.btc_security_oidc_provider import BtcOidcProviderConfig
from bot.btc_security_oidc_transactions import BtcOidcLoginConsumed, BtcOidcLoginStart
from bot.btc_security_oidc_validation import VerifiedBtcOidcIdToken
from bot.btc_security_sessions import BtcAdminSessionCredentials


ORIGIN = "https://portal.example.test"
CALLBACK = ORIGIN + "/v1/admin/auth/oidc/callback"
ISSUER = "https://login.example.test/"


def _provider():
    return BtcOidcProviderConfig(
        provider_id="test-provider",
        issuer=ISSUER,
        client_id="btc-admin-client",
        callback_uris=(CALLBACK,),
        jwks_policy=BtcOidcJwksPolicy(
            jwks_uri="https://login.example.test/.well-known/jwks.json",
            allowed_hosts=("login.example.test",),
            allowed_algorithms=("RS256",),
        ),
        authorization_uri="https://login.example.test/authorize",
        authorization_endpoint_allowed_hosts=("login.example.test",),
    )


def _deployment(*, enabled=True):
    return BtcOidcHttpDeploymentPolicy(
        enabled=enabled,
        public_origin=ORIGIN,
        allowed_origins=(ORIGIN,),
        trusted_proxy_networks=("127.0.0.1/32",),
    )


class _Transactions:
    def __init__(self):
        self.start = BtcOidcLoginStart(
            transaction_id="tx-id",
            state="s" * 43,
            nonce="n" * 43,
            pkce_verifier="p" * 64,
            browser_binding="b" * 48,
            code_challenge="c" * 43,
            code_challenge_method="S256",
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )
        self.create_calls = []
        self.consume_calls = []
        self.consumed = False

    async def create(self, **kwargs):
        self.create_calls.append(kwargs)
        return self.start

    async def consume(self, **kwargs):
        self.consume_calls.append(kwargs)
        if (
            self.consumed
            or kwargs.get("state") != self.start.state
            or kwargs.get("browser_binding") != self.start.browser_binding
        ):
            return None
        self.consumed = True
        now = datetime.now(UTC)
        return BtcOidcLoginConsumed(
            transaction_id="tx-id",
            provider_id="test-provider",
            redirect_uri=CALLBACK,
            nonce_hash="a" * 64,
            pkce_verifier="p" * 64,
            created_at=now - timedelta(minutes=1),
            expires_at=now + timedelta(minutes=4),
        )


class _Exchanger:
    provider_id = "test-provider"

    def __init__(self, *, fail=False):
        self.calls = []
        self.fail = fail

    async def exchange_code(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail:
            raise RuntimeError("fake exchange failure")
        return "signed-id-token"


class _Verifier:
    def __init__(self, provider, *, weak_assurance=False):
        self.provider = provider
        now = datetime.now(UTC)
        self.token = VerifiedBtcOidcIdToken(
            issuer=ISSUER,
            subject="existing-admin-subject",
            audiences=("btc-admin-client",),
            issued_at=now - timedelta(seconds=30),
            expires_at=now + timedelta(minutes=5),
            auth_time=now - timedelta(seconds=60),
            authorized_party=None,
            acr="urn:example:password-only" if weak_assurance else "urn:example:phishing-resistant",
            amr=("webauthn",),
        )

    async def verify(self, token, *, expected_nonce_hash):
        return self.token


class _Identities:
    def __init__(self, *, provisioned=True):
        self.provisioned = provisioned

    async def resolve(self, **kwargs):
        if not self.provisioned:
            return None
        return VerifiedBtcSecurityPrincipal(
            principal_id="admin-user-id",
            issuer=ISSUER,
            subject="existing-admin-subject",
        )


class _AdminSessions:
    def __init__(self):
        self.created = []
        self.revoked = []
        self.resolved = []

    async def create_session(self, principal, **kwargs):
        self.created.append((principal, kwargs))
        return BtcAdminSessionCredentials(
            session_id="session-id",
            session_token="t" * 48,
            csrf_token="c" * 48,
            expires_at=datetime.now(UTC) + timedelta(minutes=30),
        )

    async def resolve_session(self, token):
        self.resolved.append(token)
        return object()

    @staticmethod
    def verify_csrf(session, token):
        return token == "c" * 48

    async def revoke_session(self, token):
        self.revoked.append(token)
        return True


def _dependencies(*, enabled=True, exchange_fail=False, provisioned=True, weak_assurance=False):
    provider = _provider()
    transactions = _Transactions()
    exchanger = _Exchanger(fail=exchange_fail)
    sessions = _AdminSessions()
    deps = BtcOidcHttpDependencies(
        deployment=_deployment(enabled=enabled),
        provider=provider,
        assurance=BtcOidcAssurancePolicy(
            provider_id="test-provider",
            accepted_acr_values=("urn:example:phishing-resistant",),
            required_amr_values=("webauthn",),
        ),
        transactions=transactions,
        exchanger=exchanger,
        verifier=_Verifier(provider, weak_assurance=weak_assurance),
        identities=_Identities(provisioned=provisioned),
        admin_sessions=sessions,
    )
    return deps, transactions, exchanger, sessions


def _client(dependencies):
    app = FastAPI()
    @app.middleware("http")
    async def set_trusted_test_peer(request, call_next):
        request.scope["client"] = ("127.0.0.1", 12345)
        return await call_next(request)
    app.include_router(create_btc_oidc_http_router(dependencies))
    return TestClient(app, base_url=ORIGIN)


def test_oidc_router_is_empty_by_default_and_when_disabled():
    assert create_btc_oidc_http_router().routes == []
    deps, *_ = _dependencies(enabled=False)
    assert create_btc_oidc_http_router(deps).routes == []


def test_enabled_oidc_start_uses_fixed_provider_url_and_sets_binding_cookie():
    deps, transactions, _, _ = _dependencies()
    with _client(deps) as client:
        response = client.get("/v1/admin/auth/oidc/start", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"].startswith("https://login.example.test/authorize?")
    assert "redirect_uri=" + "https%3A%2F%2Fportal.example.test%2Fv1%2Fadmin%2Fauth%2Foidc%2Fcallback" in response.headers["location"]
    assert transactions.create_calls == [{
        "provider_id": "test-provider",
        "redirect_uri": CALLBACK,
    }]
    cookie = response.headers["set-cookie"]
    assert "btc_admin_oidc_binding=" in cookie
    assert "Path=/v1/admin/auth/oidc/callback" in cookie
    assert "Secure" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie


def test_callback_rejects_duplicate_query_and_clears_binding_cookie():
    deps, _, exchanger, _ = _dependencies()
    with _client(deps) as client:
        client.cookies.set("btc_admin_oidc_binding", "b" * 48, domain="portal.example.test", path="/v1/admin/auth/oidc/callback")
        response = client.get(
            "/v1/admin/auth/oidc/callback",
            params=[("state", "s" * 43), ("state", "s" * 43), ("code", "one-time"), ("iss", ISSUER)],
        )
    assert response.status_code == 400
    assert exchanger.calls == []
    cookie_headers = response.headers.get_list("set-cookie")
    assert any("btc_admin_oidc_binding=" in item and "Max-Age=0" in item for item in cookie_headers)


def test_provider_error_burns_transaction_and_clears_binding_cookie():
    deps, transactions, exchanger, _ = _dependencies()
    query = urlencode({"state": "s" * 43, "error": "access_denied", "iss": ISSUER})
    with _client(deps) as client:
        client.cookies.set("btc_admin_oidc_binding", "b" * 48, domain="portal.example.test", path="/v1/admin/auth/oidc/callback", )
        response = client.get("/v1/admin/auth/oidc/callback?" + query)
    assert response.status_code == 400
    assert transactions.consume_calls == [{
        "state": "s" * 43,
        "browser_binding": "b" * 48,
    }]
    assert exchanger.calls == []
    assert any("btc_admin_oidc_binding=" in item and "Max-Age=0" in item for item in response.headers.get_list("set-cookie"))


def test_success_callback_sets_admin_cookies_and_uses_fixed_local_redirect():
    deps, _, exchanger, sessions = _dependencies()
    query = urlencode({"state": "s" * 43, "code": "one-time-code", "iss": ISSUER})
    with _client(deps) as client:
        client.cookies.set("btc_admin_oidc_binding", "b" * 48, domain="portal.example.test", path="/v1/admin/auth/oidc/callback", )
        response = client.get("/v1/admin/auth/oidc/callback?" + query, follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert len(exchanger.calls) == 1
    assert exchanger.calls[0]["code"] == "one-time-code"
    cookies = response.headers.get_list("set-cookie")
    assert any("btc_admin_session=" in item and "HttpOnly" in item and "Path=/v1/admin" in item for item in cookies)
    assert any("btc_admin_csrf=" in item and "Path=/v1/admin" in item for item in cookies)
    assert any("btc_admin_oidc_binding=" in item and "Max-Age=0" in item for item in cookies)
    assert len(sessions.created) == 1


def test_logout_requires_origin_and_csrf_then_revokes_session():
    deps, _, _, sessions = _dependencies()
    with _client(deps) as client:
        client.cookies.set("btc_admin_session", "t" * 48, domain="portal.example.test", path="/v1/admin", )
        client.cookies.set("btc_admin_csrf", "c" * 48, domain="portal.example.test", path="/v1/admin", )
        response = client.post("/v1/admin/auth/oidc/logout", headers={
            "Origin": ORIGIN,
            "X-CSRF-Token": "c" * 48,
        })
    assert response.status_code == 204
    assert sessions.resolved == ["t" * 48]
    assert sessions.revoked == ["t" * 48]
    assert any("btc_admin_session=" in item and "Max-Age=0" in item for item in response.headers.get_list("set-cookie"))


def test_logout_rejects_foreign_origin_and_does_not_revoke():
    deps, _, _, sessions = _dependencies()
    with _client(deps) as client:
        client.cookies.set("btc_admin_session", "t" * 48, domain="portal.example.test", path="/v1/admin", )
        client.cookies.set("btc_admin_csrf", "c" * 48, domain="portal.example.test", path="/v1/admin", )
        response = client.post("/v1/admin/auth/oidc/logout", headers={
            "Origin": "https://attacker.example",
            "X-CSRF-Token": "c" * 48,
        })
    assert response.status_code == 403
    assert sessions.revoked == []


def test_logout_rejects_foreign_host_even_with_valid_origin_and_csrf():
    deps, _, _, sessions = _dependencies()
    with _client(deps) as client:
        client.cookies.set("btc_admin_session", "t" * 48, domain="portal.example.test", path="/v1/admin")
        client.cookies.set("btc_admin_csrf", "c" * 48, domain="portal.example.test", path="/v1/admin")
        response = client.post(
            "/v1/admin/auth/oidc/logout",
            headers={
                "Host": "attacker.example",
                "Origin": ORIGIN,
                "X-CSRF-Token": "c" * 48,
            },
        )
    assert response.status_code == 403
    assert sessions.resolved == []
    assert sessions.revoked == []


def test_enabled_adapter_rejects_untrusted_direct_ingress():
    deps, transactions, _, _ = _dependencies()
    app = FastAPI()
    app.include_router(create_btc_oidc_http_router(deps))
    @app.middleware("http")
    async def override_peer(request, call_next):
        request.scope["client"] = ("192.0.2.10", 1234)
        return await call_next(request)

    client = TestClient(app, base_url=ORIGIN)
    # A non-loopback peer is outside the configured trusted proxy CIDR.
    response = client.get("/v1/admin/auth/oidc/start")
    assert response.status_code == 403
    assert transactions.create_calls == []


def test_api_mounts_oidc_only_after_explicit_dependency_injection():
    deps, *_ = _dependencies()
    default_app = create_app()
    default_client = TestClient(default_app, base_url=ORIGIN)
    assert default_client.get("/v1/admin/auth/oidc/start").status_code == 404

    enabled_app = create_app(oidc_http_dependencies=deps)

    @enabled_app.middleware("http")
    async def set_trusted_test_peer(request, call_next):
        request.scope["client"] = ("127.0.0.1", 12345)
        return await call_next(request)

    enabled_client = TestClient(enabled_app, base_url=ORIGIN)
    response = enabled_client.get("/v1/admin/auth/oidc/start", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["location"].startswith("https://login.example.test/authorize?")


def test_callback_rejects_missing_or_mismatched_browser_binding():
    deps, transactions, exchanger, _ = _dependencies()
    query = urlencode({"state": "s" * 43, "code": "one-time-code", "iss": ISSUER})
    with _client(deps) as client:
        missing = client.get("/v1/admin/auth/oidc/callback?" + query)
        client.cookies.set(
            "btc_admin_oidc_binding", "x" * 48,
            domain="portal.example.test", path="/v1/admin/auth/oidc/callback",
        )
        mismatched = client.get("/v1/admin/auth/oidc/callback?" + query)
    assert missing.status_code == 400
    assert mismatched.status_code == 400
    assert exchanger.calls == []
    assert len(transactions.consume_calls) == 1


def test_callback_replay_does_not_exchange_code_twice():
    deps, transactions, exchanger, _ = _dependencies()
    query = urlencode({"state": "s" * 43, "code": "one-time-code", "iss": ISSUER})
    with _client(deps) as client:
        client.cookies.set(
            "btc_admin_oidc_binding", "b" * 48,
            domain="portal.example.test", path="/v1/admin/auth/oidc/callback",
        )
        first = client.get("/v1/admin/auth/oidc/callback?" + query, follow_redirects=False)
        client.cookies.set(
            "btc_admin_oidc_binding", "b" * 48,
            domain="portal.example.test", path="/v1/admin/auth/oidc/callback",
        )
        replay = client.get("/v1/admin/auth/oidc/callback?" + query, follow_redirects=False)
    assert first.status_code == 303
    assert replay.status_code == 400
    assert len(transactions.consume_calls) == 2
    assert len(exchanger.calls) == 1


def test_callback_exchange_failure_clears_temporary_cookie_without_session():
    deps, _, exchanger, sessions = _dependencies(exchange_fail=True)
    query = urlencode({"state": "s" * 43, "code": "one-time-code", "iss": ISSUER})
    with _client(deps) as client:
        client.cookies.set(
            "btc_admin_oidc_binding", "b" * 48,
            domain="portal.example.test", path="/v1/admin/auth/oidc/callback",
        )
        response = client.get("/v1/admin/auth/oidc/callback?" + query)
    assert response.status_code == 400
    assert len(exchanger.calls) == 1
    assert sessions.created == []
    assert any("btc_admin_oidc_binding=" in item and "Max-Age=0" in item for item in response.headers.get_list("set-cookie"))


def test_callback_denies_unprovisioned_identity_and_weak_assurance():
    query = urlencode({"state": "s" * 43, "code": "one-time-code", "iss": ISSUER})
    for deps in (
        _dependencies(provisioned=False)[0],
        _dependencies(weak_assurance=True)[0],
    ):
        with _client(deps) as client:
            client.cookies.set(
                "btc_admin_oidc_binding", "b" * 48,
                domain="portal.example.test", path="/v1/admin/auth/oidc/callback",
            )
            response = client.get("/v1/admin/auth/oidc/callback?" + query)
        assert response.status_code == 400


def test_dependency_bundle_rejects_request_like_external_redirect_targets():
    deps, *_ = _dependencies()
    with pytest.raises(ValueError, match="fixed to the portal root"):
        replace(deps, after_login_path="//attacker.example")



@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/v1/admin/auth/oidc/start"),
        ("GET", "/v1/admin/auth/oidc/callback?state=" + "s" * 43 + "&error=access_denied&iss=" + ISSUER),
        ("POST", "/v1/admin/auth/oidc/logout"),
    ],
)
def test_oidc_routes_reject_host_not_matching_configured_public_origin(method, path):
    deps, transactions, exchanger, sessions = _dependencies()
    with _client(deps) as client:
        response = client.request(method, path, headers={"Host": "attacker.example"})
    assert response.status_code == 403
    assert transactions.create_calls == []
    assert exchanger.calls == []
    assert sessions.revoked == []
