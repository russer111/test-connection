"""FastAPI dependency for future tenant-scoped customer routes.

The dependency is deliberately not mounted by the current public API. Routes
must opt in explicitly after the customer login flow and provider are approved.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request

from bot.session_security import (
    SessionSecurityError,
    get_session_token,
    validate_browser_mutation,
)
from bot.sessions import PortalSessionRepository, SessionPrincipal


def customer_session_dependency(
    repository: PortalSessionRepository,
    *,
    allowed_origins: frozenset[str],
) -> Callable[[Request], Awaitable[SessionPrincipal]]:
    """Build a fail-closed dependency for authenticated customer API routes.

    The identity and tenant are derived exclusively from the opaque session
    cookie and database membership lookup. Mutating browser requests must pass
    exact HTTPS Origin and double-submit CSRF validation.
    """

    async def require_customer_session(request: Request) -> SessionPrincipal:
        token = get_session_token(request)
        if token is None:
            raise HTTPException(status_code=401, detail="customer authentication required")

        principal = await repository.resolve_session(token)
        if principal is None:
            raise HTTPException(status_code=401, detail="customer authentication required")

        try:
            validate_browser_mutation(
                request,
                principal,
                repository,
                allowed_origins=allowed_origins,
            )
        except SessionSecurityError as exc:
            raise HTTPException(status_code=403, detail="browser request validation failed") from exc

        return principal

    return require_customer_session
