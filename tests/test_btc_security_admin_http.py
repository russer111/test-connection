from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from fastapi import HTTPException
from starlette.requests import Request
from starlette.responses import Response

from bot.btc_security_admin_http import (
    ADMIN_CSRF_COOKIE_NAME,
    ADMIN_SESSION_COOKIE_NAME,
    OIDC_BROWSER_BINDING_COOKIE_NAME,
    btc_admin_session_dependency,
    clear_btc_admin_session_cookies,
    clear_oidc_browser_binding_cookie,
    get_btc_admin_session_token,
    set_btc_admin_session_cookies,
    set_oidc_browser_binding_cookie,
)
from bot.btc_security_sessions import (
    BtcAdminSessionCredentials,
    BtcAdminSessionPrincipal,
)


NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
ORIGINS = frozenset({"https://portal.example.test"})


def _session():
    return BtcAdminSessionPrincipal(
        session_id="session-id",
        principal_id="principal-id",
        issuer="https://idp.example.test",
        auth_time=NOW - timedelta(minutes=1),
        acr="urn:example:phishing-resistant",
        amr=("webauthn",),
        csrf_hash="stored-csrf-hash",
        step_up_at=None,
        expires_at=NOW + timedelta(minutes=30),
    )


def _request(method="GET", *, cookies=None, headers=None):
    supplied_headers = dict(headers or {})
    if cookies:
        supplied_headers["cookie"] = "; ".join(f"{key}={value}" for key, value in cookies.items())
    raw_headers = [(key.lower().encode(), value.encode()) for key, value in supplied_headers.items()]
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "https",
        "path": "/v1/admin/paper/portfolios",
        "raw_path": b"/v1/admin/paper/portfolios",
        "query_string": b"",
        "root_path": "",
        "headers": raw_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("portal.example.test", 443),
    }
    return Request(scope)


class _SessionRepository:
    def __init__(self, principal=None, *, csrf_valid=True):
        self.principal = principal or _session()
        self.csrf_valid = csrf_valid
        self.resolved_tokens = []

    async def resolve_session(self, token):
        self.resolved_tokens.append(token)
        return self.principal

    @staticmethod
    def verify_csrf(principal, token):
        return token == "c" * 48


class _RoleRegistry:
    def __init__(self, roles):
        self.roles = roles
        self.calls = []

    async def effective_roles(self, principal_id):
        self.calls.append(principal_id)
        return self.roles


def test_admin_session_cookies_are_isolated_secure_and_path_scoped():
    response = Response()
    credentials = BtcAdminSessionCredentials(
        session_id="session-id",
        session_token="s" * 48,
        csrf_token="c" * 48,
        expires_at=NOW + timedelta(minutes=30),
    )
    set_btc_admin_session_cookies(response, credentials, now=NOW)
    cookies = response.headers.getlist("set-cookie")
    assert len(cookies) == 2
    session_cookie = next(item for item in cookies if item.startswith(ADMIN_SESSION_COOKIE_NAME + "="))
    csrf_cookie = next(item for item in cookies if item.startswith(ADMIN_CSRF_COOKIE_NAME + "="))
    assert "Path=/v1/admin" in session_cookie
    assert "Secure" in session_cookie
    assert "HttpOnly" in session_cookie
    assert "SameSite=strict" in session_cookie
    assert "Path=/v1/admin" in csrf_cookie
    assert "Secure" in csrf_cookie
    assert "HttpOnly" not in csrf_cookie
    assert "SameSite=strict" in csrf_cookie


def test_admin_session_cookie_clear_uses_same_scope_and_flags():
    response = Response()
    clear_btc_admin_session_cookies(response)
    cookies = response.headers.getlist("set-cookie")
    assert len(cookies) == 2
    assert all("Path=/v1/admin" in item for item in cookies)
    assert all("Secure" in item and "SameSite=strict" in item for item in cookies)


def test_oidc_binding_cookie_is_lax_http_only_and_callback_scoped():
    response = Response()
    set_oidc_browser_binding_cookie(
        response,
        "b" * 48,
        NOW + timedelta(minutes=5),
        now=NOW,
    )
    cookie = response.headers.getlist("set-cookie")[0]
    assert cookie.startswith(OIDC_BROWSER_BINDING_COOKIE_NAME + "=")
    assert "Path=/v1/admin/auth/oidc/callback" in cookie
    assert "Secure" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie


def test_oidc_binding_cookie_clear_uses_callback_path():
    response = Response()
    clear_oidc_browser_binding_cookie(response)
    cookie = response.headers.getlist("set-cookie")[0]
    assert cookie.startswith(OIDC_BROWSER_BINDING_COOKIE_NAME + "=")
    assert "Path=/v1/admin/auth/oidc/callback" in cookie
    assert "SameSite=lax" in cookie


def test_cookie_helpers_reject_invalid_or_overlong_lifetimes():
    response = Response()
    with pytest.raises(ValueError, match="lifetime"):
        set_oidc_browser_binding_cookie(
            response, "b" * 48, NOW + timedelta(minutes=11), now=NOW
        )
    with pytest.raises(ValueError, match="lifetime"):
        set_btc_admin_session_cookies(
            response,
            BtcAdminSessionCredentials(
                session_id="session-id",
                session_token="s" * 48,
                csrf_token="c" * 48,
                expires_at=NOW + timedelta(hours=9),
            ),
            now=NOW,
        )


def test_admin_session_token_reader_ignores_customer_cookie_and_bearer_header():
    request = _request(
        cookies={"thor_session": "t" * 48},
        headers={"authorization": "Bearer " + "a" * 48},
    )
    assert get_btc_admin_session_token(request) is None


@pytest.mark.asyncio
async def test_admin_dependency_resolves_dedicated_cookie_and_current_role():
    repository = _SessionRepository()
    roles = _RoleRegistry(frozenset({"security_admin", "audit_reader"}))
    dependency = btc_admin_session_dependency(
        repository,
        roles,
        allowed_origins=ORIGINS,
        required_roles=frozenset({"security_admin"}),
    )
    request = _request(cookies={ADMIN_SESSION_COOKIE_NAME: "s" * 48})
    result = await dependency(request)
    assert result.session.principal_id == "principal-id"
    assert result.roles == frozenset({"security_admin", "audit_reader"})
    assert repository.resolved_tokens == ["s" * 48]
    assert roles.calls == ["principal-id"]


@pytest.mark.asyncio
async def test_admin_dependency_rechecks_roles_each_request_and_denies_revocation():
    repository = _SessionRepository()
    roles = _RoleRegistry(frozenset({"security_admin"}))
    dependency = btc_admin_session_dependency(
        repository,
        roles,
        allowed_origins=ORIGINS,
        required_roles=frozenset({"security_admin"}),
    )
    cookies = {ADMIN_SESSION_COOKIE_NAME: "s" * 48}
    await dependency(_request(cookies=cookies))
    roles.roles = frozenset({"audit_reader"})
    with pytest.raises(HTTPException) as error:
        await dependency(_request(cookies=cookies))
    assert error.value.status_code == 403
    assert roles.calls == ["principal-id", "principal-id"]


@pytest.mark.asyncio
async def test_admin_dependency_rejects_customer_cookie_without_admin_cookie():
    dependency = btc_admin_session_dependency(
        _SessionRepository(),
        _RoleRegistry(frozenset({"security_admin"})),
        allowed_origins=ORIGINS,
        required_roles=frozenset({"security_admin"}),
    )
    with pytest.raises(HTTPException) as error:
        await dependency(_request(cookies={"thor_session": "t" * 48}))
    assert error.value.status_code == 401


@pytest.mark.asyncio
async def test_admin_dependency_requires_origin_and_double_submit_csrf_for_mutations():
    dependency = btc_admin_session_dependency(
        _SessionRepository(),
        _RoleRegistry(frozenset({"security_admin"})),
        allowed_origins=ORIGINS,
        required_roles=frozenset({"security_admin"}),
    )
    cookies = {
        ADMIN_SESSION_COOKIE_NAME: "s" * 48,
        ADMIN_CSRF_COOKIE_NAME: "c" * 48,
    }
    good_headers = {
        "origin": "https://portal.example.test",
        "x-csrf-token": "c" * 48,
    }
    result = await dependency(_request("POST", cookies=cookies, headers=good_headers))
    assert result.session.principal_id == "principal-id"

    with pytest.raises(HTTPException) as missing_origin:
        await dependency(_request("POST", cookies=cookies, headers={"x-csrf-token": "c" * 48}))
    assert missing_origin.value.status_code == 403

    with pytest.raises(HTTPException) as foreign_origin:
        await dependency(_request(
            "POST",
            cookies=cookies,
            headers={"origin": "https://attacker.example", "x-csrf-token": "c" * 48},
        ))
    assert foreign_origin.value.status_code == 403

    with pytest.raises(HTTPException) as bad_csrf:
        await dependency(_request(
            "POST",
            cookies=cookies,
            headers={"origin": "https://portal.example.test", "x-csrf-token": "x" * 48},
        ))
    assert bad_csrf.value.status_code == 403


@pytest.mark.asyncio
async def test_admin_dependency_fails_closed_when_role_service_is_unavailable():
    class BrokenRoles:
        async def effective_roles(self, principal_id):
            raise ValueError("role history hash chain invalid")

    dependency = btc_admin_session_dependency(
        _SessionRepository(),
        BrokenRoles(),
        allowed_origins=ORIGINS,
        required_roles=frozenset({"security_admin"}),
    )
    with pytest.raises(HTTPException) as error:
        await dependency(_request(cookies={ADMIN_SESSION_COOKIE_NAME: "s" * 48}))
    assert error.value.status_code == 503


def test_admin_dependency_rejects_mutable_or_non_https_configuration():
    with pytest.raises(ValueError, match="immutable set"):
        btc_admin_session_dependency(
            _SessionRepository(),
            _RoleRegistry(frozenset({"security_admin"})),
            allowed_origins={"https://portal.example.test"},
            required_roles=frozenset({"security_admin"}),
        )
    with pytest.raises(ValueError, match="HTTPS"):
        btc_admin_session_dependency(
            _SessionRepository(),
            _RoleRegistry(frozenset({"security_admin"})),
            allowed_origins=frozenset({"http://portal.example.test"}),
            required_roles=frozenset({"security_admin"}),
        )
    with pytest.raises(ValueError, match="unknown security role"):
        btc_admin_session_dependency(
            _SessionRepository(),
            _RoleRegistry(frozenset({"security_admin"})),
            allowed_origins=ORIGINS,
            required_roles=frozenset({"tenant_owner"}),
        )
