from __future__ import annotations

import pytest
from fastapi import HTTPException, Request

from bot.customer_auth import customer_session_dependency
from bot.sessions import SessionPrincipal


SESSION_TOKEN = "s" * 43
CSRF_TOKEN = "c" * 43
ORIGINS = frozenset({"https://portal.example"})


class FakeSessionRepository:
    def __init__(self, principal=None):
        self.principal = principal
        self.resolve_calls = []

    async def resolve_session(self, token):
        self.resolve_calls.append(token)
        return self.principal if token == SESSION_TOKEN else None

    @staticmethod
    def verify_csrf(principal, token):
        return token == CSRF_TOKEN and principal.csrf_hash == "expected-hash"


def _principal():
    return SessionPrincipal(
        session_id="session-1",
        user_id="user-1",
        tenant_id="tenant-1",
        role="member",
        csrf_hash="expected-hash",
    )


def _request(method="GET", *, cookie=True, origin=None, csrf=None):
    headers = []
    if cookie:
        headers.append((b"cookie", f"thor_session={SESSION_TOKEN}; thor_csrf={CSRF_TOKEN}".encode()))
    if origin is not None:
        headers.append((b"origin", origin.encode()))
    if csrf is not None:
        headers.append((b"x-csrf-token", csrf.encode()))
    return Request({
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "https",
        "path": "/v1/customer/private",
        "raw_path": b"/v1/customer/private",
        "query_string": b"",
        "headers": headers,
        "server": ("portal.example", 443),
        "client": ("127.0.0.1", 12345),
    })


@pytest.mark.asyncio
async def test_dependency_rejects_missing_session_cookie_without_database_lookup():
    repository = FakeSessionRepository(_principal())
    dependency = customer_session_dependency(repository, allowed_origins=ORIGINS)

    with pytest.raises(HTTPException) as error:
        await dependency(_request(cookie=False))

    assert error.value.status_code == 401
    assert repository.resolve_calls == []


@pytest.mark.asyncio
async def test_dependency_rejects_unknown_or_expired_session():
    repository = FakeSessionRepository(None)
    dependency = customer_session_dependency(repository, allowed_origins=ORIGINS)

    with pytest.raises(HTTPException) as error:
        await dependency(_request())

    assert error.value.status_code == 401
    assert repository.resolve_calls == [SESSION_TOKEN]


@pytest.mark.asyncio
async def test_dependency_returns_database_derived_tenant_principal_for_get():
    principal = _principal()
    repository = FakeSessionRepository(principal)
    dependency = customer_session_dependency(repository, allowed_origins=ORIGINS)

    result = await dependency(_request("GET"))

    assert result is principal
    assert result.user_id == "user-1"
    assert result.tenant_id == "tenant-1"


@pytest.mark.asyncio
async def test_dependency_requires_origin_and_csrf_for_post_and_delete():
    repository = FakeSessionRepository(_principal())
    dependency = customer_session_dependency(repository, allowed_origins=ORIGINS)

    for method in ("POST", "DELETE"):
        with pytest.raises(HTTPException) as missing_protection:
            await dependency(_request(method))
        assert missing_protection.value.status_code == 403

        with pytest.raises(HTTPException) as bad_origin:
            await dependency(_request(method, origin="https://attacker.invalid", csrf=CSRF_TOKEN))
        assert bad_origin.value.status_code == 403

        with pytest.raises(HTTPException) as bad_csrf:
            await dependency(_request(method, origin="https://portal.example", csrf="x" * 43))
        assert bad_csrf.value.status_code == 403

        result = await dependency(
            _request(method, origin="https://portal.example", csrf=CSRF_TOKEN)
        )
        assert result.user_id == "user-1"
