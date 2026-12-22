"""Dedicated HTTP cookie and request security for global BTC admin sessions.

These helpers are intentionally separate from tenant/customer session security.
They do not mount routes or replace the existing ADMIN_API_TOKEN dependency.
"""
from __future__ import annotations

import hmac
from dataclasses import dataclass
from datetime import UTC, datetime
from urllib.parse import urlsplit
from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request, Response
from sqlalchemy.exc import SQLAlchemyError

from bot.btc_security_sessions import (
    BtcAdminSessionCredentials,
    BtcAdminSessionPrincipal,
    BtcAdminSessionRepository,
)
from bot.btc_security_storage import BTC_SECURITY_ROLES, BtcSecurityRoleRegistry


ADMIN_SESSION_COOKIE_NAME = "btc_admin_session"
ADMIN_CSRF_COOKIE_NAME = "btc_admin_csrf"
OIDC_BROWSER_BINDING_COOKIE_NAME = "btc_admin_oidc_binding"
ADMIN_SESSION_COOKIE_PATH = "/v1/admin"
OIDC_CALLBACK_COOKIE_PATH = "/v1/admin/auth/oidc/callback"


class BtcAdminHttpSecurityError(ValueError):
    """Raised when an admin browser request fails origin or CSRF validation."""


@dataclass(frozen=True, slots=True)
class BtcAdminCookiePolicy:
    """Fixed attributes for the final global admin session and CSRF cookies."""

    path: str = ADMIN_SESSION_COOKIE_PATH
    same_site: str = "strict"

    def __post_init__(self) -> None:
        if self.path != ADMIN_SESSION_COOKIE_PATH:
            raise ValueError("BTC admin session cookie path is fixed")
        if self.same_site != "strict":
            raise ValueError("BTC admin session cookies require SameSite=Strict")


@dataclass(frozen=True, slots=True)
class BtcOidcBrowserBindingCookiePolicy:
    """Narrow callback-only cookie; Lax permits the top-level cross-site GET callback."""

    path: str = OIDC_CALLBACK_COOKIE_PATH
    same_site: str = "lax"

    def __post_init__(self) -> None:
        if self.path != OIDC_CALLBACK_COOKIE_PATH:
            raise ValueError("OIDC browser-binding cookie path is fixed")
        if self.same_site != "lax":
            raise ValueError("OIDC GET callback binding cookie requires SameSite=Lax")


@dataclass(frozen=True, slots=True)
class BtcAdminHttpPrincipal:
    """Verified persisted admin session plus freshly derived current BTC roles."""

    session: BtcAdminSessionPrincipal
    roles: frozenset[str]


def _utc(value: datetime, field: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    return value.astimezone(UTC)


def _max_age(expires_at: datetime, now: datetime | None, *, maximum: int) -> int:
    timestamp = _utc(now or datetime.now(UTC), "cookie current time")
    expiry = _utc(expires_at, "cookie expiry")
    seconds = int((expiry - timestamp).total_seconds())
    if not 1 <= seconds <= maximum:
        raise ValueError("cookie expiry is outside the permitted lifetime")
    return seconds


def set_btc_admin_session_cookies(
    response: Response,
    credentials: BtcAdminSessionCredentials,
    *,
    now: datetime | None = None,
    policy: BtcAdminCookiePolicy = BtcAdminCookiePolicy(),
) -> None:
    """Set the opaque HttpOnly admin session and readable double-submit CSRF cookies."""
    if not isinstance(credentials, BtcAdminSessionCredentials):
        raise ValueError("BTC admin session credentials are required")
    if (
        not isinstance(credentials.session_token, str)
        or not 32 <= len(credentials.session_token) <= 256
        or not isinstance(credentials.csrf_token, str)
        or not 32 <= len(credentials.csrf_token) <= 256
    ):
        raise ValueError("BTC admin session and CSRF tokens are invalid")
    max_age = _max_age(credentials.expires_at, now, maximum=8 * 60 * 60)
    common = {
        "max_age": max_age,
        "expires": _utc(credentials.expires_at, "session expiry"),
        "path": policy.path,
        "secure": True,
        "samesite": policy.same_site,
    }
    response.set_cookie(
        key=ADMIN_SESSION_COOKIE_NAME,
        value=credentials.session_token,
        httponly=True,
        **common,
    )
    response.set_cookie(
        key=ADMIN_CSRF_COOKIE_NAME,
        value=credentials.csrf_token,
        httponly=False,
        **common,
    )


def clear_btc_admin_session_cookies(
    response: Response,
    *,
    policy: BtcAdminCookiePolicy = BtcAdminCookiePolicy(),
) -> None:
    """Clear admin cookies using the exact same path and security attributes."""
    response.delete_cookie(
        ADMIN_SESSION_COOKIE_NAME,
        path=policy.path,
        secure=True,
        httponly=True,
        samesite=policy.same_site,
    )
    response.delete_cookie(
        ADMIN_CSRF_COOKIE_NAME,
        path=policy.path,
        secure=True,
        httponly=False,
        samesite=policy.same_site,
    )


def set_oidc_browser_binding_cookie(
    response: Response,
    browser_binding: str,
    expires_at: datetime,
    *,
    now: datetime | None = None,
    policy: BtcOidcBrowserBindingCookiePolicy = BtcOidcBrowserBindingCookiePolicy(),
) -> None:
    """Set a short-lived HttpOnly binding cookie for the cross-site top-level GET callback."""
    if not isinstance(browser_binding, str) or not 32 <= len(browser_binding) <= 256:
        raise ValueError("OIDC browser binding is invalid")
    max_age = _max_age(expires_at, now, maximum=10 * 60)
    response.set_cookie(
        key=OIDC_BROWSER_BINDING_COOKIE_NAME,
        value=browser_binding,
        max_age=max_age,
        expires=_utc(expires_at, "OIDC browser-binding expiry"),
        path=policy.path,
        secure=True,
        httponly=True,
        samesite=policy.same_site,
    )


def clear_oidc_browser_binding_cookie(
    response: Response,
    *,
    policy: BtcOidcBrowserBindingCookiePolicy = BtcOidcBrowserBindingCookiePolicy(),
) -> None:
    """Clear the callback-only binding cookie on every terminal callback path."""
    response.delete_cookie(
        OIDC_BROWSER_BINDING_COOKIE_NAME,
        path=policy.path,
        secure=True,
        httponly=True,
        samesite=policy.same_site,
    )


def get_btc_admin_session_token(request: Request) -> str | None:
    """Read only the dedicated admin cookie; never accept bearer, URL or body tokens."""
    value = request.cookies.get(ADMIN_SESSION_COOKIE_NAME)
    return value if isinstance(value, str) and 32 <= len(value) <= 256 else None


def _canonical_https_origin(value: str | None) -> str | None:
    if not isinstance(value, str) or not value or value == "null" or len(value) > 2048:
        return None
    try:
        parsed = urlsplit(value)
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or not parsed.hostname.isascii()
            or parsed.hostname.endswith(".")
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in ("", "/")
            or parsed.query
            or parsed.fragment
        ):
            return None
        port = parsed.port
        if port == 443:
            port = None
        host = parsed.hostname.lower()
    except ValueError:
        return None
    return f"https://{host}" + (f":{port}" if port is not None else "")


def _validate_origin(origin: str | None, allowed_origins: frozenset[str]) -> None:
    if not allowed_origins:
        raise BtcAdminHttpSecurityError("no trusted BTC admin browser origins are configured")
    trusted = {_canonical_https_origin(item) for item in allowed_origins}
    trusted.discard(None)
    candidate = _canonical_https_origin(origin)
    if candidate is None or candidate not in trusted:
        raise BtcAdminHttpSecurityError("BTC admin request Origin is missing or not trusted")


def _validate_csrf(
    request: Request,
    session: BtcAdminSessionPrincipal,
    repository: BtcAdminSessionRepository,
) -> None:
    cookie_token = request.cookies.get(ADMIN_CSRF_COOKIE_NAME)
    header_token = request.headers.get("x-csrf-token")
    if (
        not isinstance(cookie_token, str)
        or not isinstance(header_token, str)
        or not 32 <= len(cookie_token) <= 256
        or not 32 <= len(header_token) <= 256
        or not hmac.compare_digest(cookie_token, header_token)
        or not repository.verify_csrf(session, cookie_token)
    ):
        raise BtcAdminHttpSecurityError("BTC admin CSRF validation failed")


def btc_admin_session_dependency(
    repository: BtcAdminSessionRepository,
    role_registry: BtcSecurityRoleRegistry,
    *,
    allowed_origins: frozenset[str],
    required_roles: frozenset[str],
) -> Callable[[Request], Awaitable[BtcAdminHttpPrincipal]]:
    """Build a fail-closed dependency; current roles are re-derived on every request."""
    if not isinstance(allowed_origins, frozenset) or not allowed_origins:
        raise ValueError("BTC admin allowed_origins must be a non-empty immutable set")
    canonical_origins = [_canonical_https_origin(item) for item in allowed_origins]
    if any(item is None for item in canonical_origins):
        raise ValueError("BTC admin allowed_origins must contain exact HTTPS origins")
    if len(set(canonical_origins)) != len(canonical_origins):
        raise ValueError("BTC admin allowed_origins must not contain duplicate canonical origins")
    if not isinstance(required_roles, frozenset) or not required_roles:
        raise ValueError("BTC admin routes must declare one or more required roles")
    if not required_roles.issubset(BTC_SECURITY_ROLES):
        raise ValueError("BTC admin route requires an unknown security role")

    async def require_btc_admin(request: Request) -> BtcAdminHttpPrincipal:
        token = get_btc_admin_session_token(request)
        if token is None:
            raise HTTPException(status_code=401, detail="BTC admin authentication required")
        try:
            session = await repository.resolve_session(token)
        except (SQLAlchemyError, ValueError) as exc:
            raise HTTPException(status_code=503, detail="BTC admin session service unavailable") from exc
        if session is None:
            raise HTTPException(status_code=401, detail="BTC admin authentication required")

        if request.method.upper() not in {"GET", "HEAD", "OPTIONS"}:
            try:
                _validate_origin(request.headers.get("origin"), allowed_origins)
                _validate_csrf(request, session, repository)
            except BtcAdminHttpSecurityError as exc:
                raise HTTPException(status_code=403, detail="BTC admin browser request validation failed") from exc

        try:
            current_roles = await role_registry.effective_roles(session.principal_id)
        except (SQLAlchemyError, ValueError) as exc:
            raise HTTPException(status_code=503, detail="BTC admin authorization service unavailable") from exc
        if not required_roles.issubset(current_roles):
            raise HTTPException(status_code=403, detail="BTC admin role is insufficient")
        return BtcAdminHttpPrincipal(session=session, roles=current_roles)

    return require_btc_admin
