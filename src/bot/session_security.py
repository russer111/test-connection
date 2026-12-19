"""Browser cookie and same-origin protections for future customer-session routes.

These helpers are intentionally not mounted on public routes until an identity
provider and complete login/logout flow have been approved and reviewed.
"""
from __future__ import annotations

import hmac
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit

from fastapi import Request, Response

from bot.sessions import PortalSessionRepository, SessionCredentials, SessionPrincipal


SESSION_COOKIE_NAME = "thor_session"
CSRF_COOKIE_NAME = "thor_csrf"
CUSTOMER_API_PATH = "/v1/customer"


class SessionSecurityError(ValueError):
    """Raised when a browser request fails origin or CSRF validation."""


@dataclass(frozen=True, slots=True)
class SessionCookiePolicy:
    """Fixed secure cookie attributes; no caller-controlled domain or flags."""

    path: str = CUSTOMER_API_PATH
    same_site: str = "strict"

    def __post_init__(self) -> None:
        if self.path != CUSTOMER_API_PATH:
            raise ValueError("customer session cookie path is fixed")
        if self.same_site != "strict":
            raise ValueError("customer session cookies require SameSite=Strict")


def set_session_cookies(
    response: Response,
    credentials: SessionCredentials,
    *,
    now: datetime | None = None,
    policy: SessionCookiePolicy = SessionCookiePolicy(),
) -> None:
    """Set HttpOnly session and readable CSRF cookies with secure fixed attributes."""
    timestamp = now or datetime.now(UTC)
    if timestamp.tzinfo is None or credentials.expires_at.tzinfo is None:
        raise ValueError("cookie timestamps must be timezone-aware")
    max_age = int((credentials.expires_at - timestamp).total_seconds())
    if not 1 <= max_age <= 24 * 60 * 60:
        raise ValueError("session cookie expiry must be within the next 24 hours")
    common = {
        "max_age": max_age,
        "expires": credentials.expires_at,
        "path": policy.path,
        "secure": True,
        "samesite": policy.same_site,
    }
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=credentials.session_token,
        httponly=True,
        **common,
    )
    response.set_cookie(
        key=CSRF_COOKIE_NAME,
        value=credentials.csrf_token,
        httponly=False,
        **common,
    )


def clear_session_cookies(
    response: Response,
    *,
    policy: SessionCookiePolicy = SessionCookiePolicy(),
) -> None:
    """Expire both browser cookies using the exact same path and security flags."""
    response.delete_cookie(
        SESSION_COOKIE_NAME,
        path=policy.path,
        secure=True,
        httponly=True,
        samesite=policy.same_site,
    )
    response.delete_cookie(
        CSRF_COOKIE_NAME,
        path=policy.path,
        secure=True,
        httponly=False,
        samesite=policy.same_site,
    )


def get_session_token(request: Request) -> str | None:
    """Read only the dedicated opaque session cookie; never accept URL/body tokens."""
    value = request.cookies.get(SESSION_COOKIE_NAME)
    return value if isinstance(value, str) and 32 <= len(value) <= 256 else None


def _canonical_origin(value: str) -> str | None:
    if not isinstance(value, str) or not value or value == "null" or len(value) > 2048:
        return None
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            return None
        host = parsed.hostname.lower()
        port = parsed.port
    except ValueError:
        return None
    if port == 443:
        port = None
    return f"https://{host}" + (f":{port}" if port is not None else "")


def require_allowed_origin(origin: str | None, allowed_origins: frozenset[str]) -> None:
    """Require an exact configured HTTPS origin for browser state-changing requests."""
    if not allowed_origins:
        raise SessionSecurityError("no trusted browser origins are configured")
    trusted = {_canonical_origin(item) for item in allowed_origins}
    trusted.discard(None)
    candidate = _canonical_origin(origin) if origin is not None else None
    if candidate is None or candidate not in trusted:
        raise SessionSecurityError("request Origin is missing or not trusted")


def verify_csrf_request(
    principal: SessionPrincipal,
    *,
    csrf_cookie: str | None,
    csrf_header: str | None,
    repository: PortalSessionRepository,
) -> None:
    """Require matching cookie/header tokens and verify the token against session hash."""
    if (
        not isinstance(csrf_cookie, str)
        or not isinstance(csrf_header, str)
        or not 32 <= len(csrf_cookie) <= 256
        or not 32 <= len(csrf_header) <= 256
        or not hmac.compare_digest(csrf_cookie, csrf_header)
        or not repository.verify_csrf(principal, csrf_cookie)
    ):
        raise SessionSecurityError("CSRF validation failed")


def validate_browser_mutation(
    request: Request,
    principal: SessionPrincipal,
    repository: PortalSessionRepository,
    *,
    allowed_origins: frozenset[str],
) -> None:
    """Validate Origin and double-submit CSRF for an unsafe browser request."""
    if request.method.upper() in {"GET", "HEAD", "OPTIONS"}:
        return
    require_allowed_origin(request.headers.get("origin"), allowed_origins)
    verify_csrf_request(
        principal,
        csrf_cookie=request.cookies.get(CSRF_COOKIE_NAME),
        csrf_header=request.headers.get("x-csrf-token"),
        repository=repository,
    )
