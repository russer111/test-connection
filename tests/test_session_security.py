from __future__ import annotations

from datetime import UTC, datetime, timedelta
from http.cookies import SimpleCookie
from types import SimpleNamespace

import pytest
from fastapi import Response

from bot.session_security import (
    CSRF_COOKIE_NAME,
    SESSION_COOKIE_NAME,
    SessionCookiePolicy,
    SessionSecurityError,
    clear_session_cookies,
    get_session_token,
    require_allowed_origin,
    set_session_cookies,
    validate_browser_mutation,
    verify_csrf_request,
)
from bot.sessions import SessionCredentials, SessionPrincipal


class FakeRepository:
    @staticmethod
    def verify_csrf(principal, token):
        return token == "c" * 43 and principal.csrf_hash == "expected-hash"


def _credentials():
    return SessionCredentials(
        session_id="session-id",
        session_token="s" * 43,
        csrf_token="c" * 43,
        expires_at=datetime.now(UTC) + timedelta(hours=2),
    )


def _principal():
    return SessionPrincipal(
        session_id="session-id",
        user_id="user-id",
        tenant_id="tenant-id",
        role="member",
        csrf_hash="expected-hash",
    )


def test_session_and_csrf_cookies_have_secure_distinct_flags():
    response = Response()
    set_session_cookies(response, _credentials())
    headers = response.headers.getlist("set-cookie")
    assert len(headers) == 2
    parsed = {}
    for header in headers:
        cookie = SimpleCookie()
        cookie.load(header)
        parsed.update(cookie)
    session = parsed[SESSION_COOKIE_NAME]
    csrf = parsed[CSRF_COOKIE_NAME]
    assert session.value == "s" * 43
    assert session["httponly"]
    assert session["secure"]
    assert session["samesite"].lower() == "strict"
    assert session["path"] == "/v1/customer"
    assert csrf.value == "c" * 43
    assert not csrf["httponly"]
    assert csrf["secure"]
    assert csrf["samesite"].lower() == "strict"
    assert csrf["path"] == "/v1/customer"


def test_cookie_policy_cannot_be_weakened():
    with pytest.raises(ValueError):
        SessionCookiePolicy(path="/")
    with pytest.raises(ValueError):
        SessionCookiePolicy(same_site="lax")


def test_cookie_creation_rejects_expired_or_naive_expiry():
    response = Response()
    with pytest.raises(ValueError):
        set_session_cookies(
            response,
            SessionCredentials("id", "s" * 43, "c" * 43, datetime.now(UTC) - timedelta(seconds=1)),
        )
    with pytest.raises(ValueError):
        set_session_cookies(
            response,
            SessionCredentials("id", "s" * 43, "c" * 43, datetime.now()),
        )


def test_logout_clears_cookies_with_matching_path_and_flags():
    response = Response()
    clear_session_cookies(response)
    headers = response.headers.getlist("set-cookie")
    assert len(headers) == 2
    assert all("Max-Age=0" in header for header in headers)
    assert all("Path=/v1/customer" in header for header in headers)
    assert all("secure" in header.lower() for header in headers)
    assert all("samesite=strict" in header.lower() for header in headers)


@pytest.mark.parametrize(
    "origin",
    [
        "https://portal.example",
        "https://PORTAL.EXAMPLE/",
        "https://portal.example:443",
    ],
)
def test_allowed_origin_is_canonicalized(origin):
    require_allowed_origin(origin, frozenset({"https://portal.example"}))


@pytest.mark.parametrize(
    "origin",
    [
        None,
        "null",
        "http://portal.example",
        "https://portal.example.attacker.invalid",
        "https://attacker.invalid",
        "https://portal.example/path",
        "https://user@portal.example",
        "https://portal.example?x=1",
        "https://portal.example#fragment",
    ],
)
def test_untrusted_or_malformed_origin_is_rejected(origin):
    with pytest.raises(SessionSecurityError):
        require_allowed_origin(origin, frozenset({"https://portal.example"}))


def test_empty_origin_allowlist_fails_closed():
    with pytest.raises(SessionSecurityError):
        require_allowed_origin("https://portal.example", frozenset())


def test_csrf_requires_matching_cookie_header_and_session_hash():
    principal = _principal()
    verify_csrf_request(
        principal,
        csrf_cookie="c" * 43,
        csrf_header="c" * 43,
        repository=FakeRepository(),
    )
    for cookie, header in [
        (None, "c" * 43),
        ("c" * 43, None),
        ("c" * 43, "x" * 43),
        ("x" * 43, "x" * 43),
    ]:
        with pytest.raises(SessionSecurityError):
            verify_csrf_request(
                principal,
                csrf_cookie=cookie,
                csrf_header=header,
                repository=FakeRepository(),
            )


def test_browser_mutation_requires_origin_and_csrf_but_safe_methods_skip_them():
    principal = _principal()
    repository = FakeRepository()
    safe = SimpleNamespace(method="GET", headers={}, cookies={})
    validate_browser_mutation(
        safe, principal, repository, allowed_origins=frozenset({"https://portal.example"})
    )

    mutation = SimpleNamespace(
        method="POST",
        headers={"origin": "https://portal.example", "x-csrf-token": "c" * 43},
        cookies={CSRF_COOKIE_NAME: "c" * 43},
    )
    validate_browser_mutation(
        mutation, principal, repository, allowed_origins=frozenset({"https://portal.example"})
    )
    mutation.headers["origin"] = "https://attacker.invalid"
    with pytest.raises(SessionSecurityError):
        validate_browser_mutation(
            mutation, principal, repository, allowed_origins=frozenset({"https://portal.example"})
        )


def test_session_cookie_reader_does_not_accept_missing_or_short_values():
    request = SimpleNamespace(cookies={SESSION_COOKIE_NAME: "short"})
    assert get_session_token(request) is None
    request.cookies[SESSION_COOKIE_NAME] = "s" * 43
    assert get_session_token(request) == "s" * 43
