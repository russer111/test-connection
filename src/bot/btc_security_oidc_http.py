"""Disabled-by-default OIDC HTTP adapter for global BTC administration.

The adapter is mounted only when an explicit immutable dependency bundle is injected.
It never derives origins, endpoints, callback URLs or post-login redirects from requests.
"""
from __future__ import annotations

from dataclasses import dataclass
import hmac
import ipaddress
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse, Response

from bot.btc_security_admin_http import (
    ADMIN_CSRF_COOKIE_NAME,
    OIDC_BROWSER_BINDING_COOKIE_NAME,
    clear_btc_admin_session_cookies,
    clear_oidc_browser_binding_cookie,
    set_btc_admin_session_cookies,
    set_oidc_browser_binding_cookie,
)
from bot.btc_security_identity import BtcSecurityIdentityResolver
from bot.btc_security_oidc_authorization import (
    BtcOidcAuthorizationResponseError,
    build_btc_oidc_authorization_request,
    parse_btc_oidc_authorization_response,
)
from bot.btc_security_oidc_http_config import BtcOidcHttpDeploymentPolicy
from bot.btc_security_oidc_login import (
    BtcOidcAssurancePolicy,
    BtcOidcCodeExchanger,
    complete_btc_oidc_authorization_code_login,
)
from bot.btc_security_oidc_provider import BtcOidcProviderConfig
from bot.btc_security_oidc_transactions import BtcOidcLoginTransactionRepository
from bot.btc_security_oidc_verifier import BtcOidcIdTokenVerifier
from bot.btc_security_sessions import BtcAdminSessionRepository


_START_PATH = "/v1/admin/auth/oidc/start"
_CALLBACK_PATH = "/v1/admin/auth/oidc/callback"
_LOGOUT_PATH = "/v1/admin/auth/oidc/logout"
_DEFAULT_AFTER_LOGIN = "/"


@dataclass(frozen=True, slots=True)
class BtcOidcHttpDependencies:
    """All security-sensitive dependencies are explicit and server-side."""

    deployment: BtcOidcHttpDeploymentPolicy
    provider: BtcOidcProviderConfig
    assurance: BtcOidcAssurancePolicy
    transactions: BtcOidcLoginTransactionRepository
    exchanger: BtcOidcCodeExchanger
    verifier: BtcOidcIdTokenVerifier
    identities: BtcSecurityIdentityResolver
    admin_sessions: BtcAdminSessionRepository
    after_login_path: str = _DEFAULT_AFTER_LOGIN

    def __post_init__(self) -> None:
        if not isinstance(self.deployment, BtcOidcHttpDeploymentPolicy):
            raise ValueError("validated OIDC deployment policy is required")
        if not isinstance(self.provider, BtcOidcProviderConfig):
            raise ValueError("one explicit OIDC provider profile is required")
        if not isinstance(self.assurance, BtcOidcAssurancePolicy):
            raise ValueError("explicit OIDC assurance policy is required")
        if self.assurance.provider_id != self.provider.provider_id:
            raise ValueError("OIDC assurance policy provider does not match")
        if getattr(self.exchanger, "provider_id", None) != self.provider.provider_id:
            raise ValueError("OIDC code exchanger provider does not match")
        if getattr(self.verifier, "provider", None) != self.provider:
            raise ValueError("OIDC ID-token verifier provider does not match")
        required_methods = (
            (self.transactions, ("create", "consume")),
            (self.exchanger, ("exchange_code",)),
            (self.verifier, ("verify",)),
            (self.identities, ("resolve",)),
            (self.admin_sessions, ("create_session", "resolve_session", "revoke_session", "verify_csrf")),
        )
        if any(not callable(getattr(target, method, None)) for target, methods in required_methods for method in methods):
            raise ValueError("OIDC HTTP dependency bundle is incomplete")
        if self.after_login_path != _DEFAULT_AFTER_LOGIN:
            raise ValueError("post-login destination is fixed to the portal root")
        if self.deployment.enabled:
            callback = self.deployment.callback_uri
            if callback is None or not self.provider.accepts_callback(callback):
                raise ValueError("deployment callback must exactly match the provider allowlist")
            if self.provider.authorization_uri is None:
                raise ValueError("OIDC authorization endpoint is not configured")


def create_btc_oidc_http_router(
    dependencies: BtcOidcHttpDependencies | None = None,
) -> APIRouter:
    """Build the isolated routes; the default and disabled policy mount no routes."""
    router = APIRouter()
    if dependencies is None:
        return router
    if not isinstance(dependencies, BtcOidcHttpDependencies):
        raise ValueError("validated BTC OIDC HTTP dependencies are required")
    if not dependencies.deployment.enabled:
        return router

    deployment = dependencies.deployment
    provider = dependencies.provider
    callback_uri = deployment.callback_uri
    assert callback_uri is not None

    def trusted_host(request: Request) -> bool:
        """Require the actual Host authority to match the configured public origin."""
        host_header = request.headers.get("host")
        if not isinstance(host_header, str) or not host_header or len(host_header) > 512:
            return False
        try:
            parsed = urlsplit("//" + host_header)
            expected = urlsplit(deployment.public_origin or "")
            if (
                not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path
                or parsed.query
                or parsed.fragment
                or not parsed.hostname.isascii()
                or parsed.hostname.endswith(".")
                or parsed.port not in (None, 443)
                or expected.hostname is None
            ):
                return False
            return parsed.hostname.lower() == expected.hostname.lower()
        except ValueError:
            return False

    def trusted_ingress(request: Request) -> bool:
        client = request.client
        if client is None or not isinstance(client.host, str):
            return False
        try:
            address = ipaddress.ip_address(client.host)
            networks = tuple(
                ipaddress.ip_network(item, strict=True)
                for item in deployment.trusted_proxy_networks
            )
        except ValueError:
            return False
        return any(address.version == network.version and address in network for network in networks)

    def trusted_request(request: Request) -> bool:
        # Never use Forwarded or X-Forwarded-Host as an authorization input.
        return trusted_ingress(request) and trusted_host(request)

    @router.get(_START_PATH, include_in_schema=False)
    async def oidc_start(request: Request) -> Response:
        if not trusted_request(request):
            return JSONResponse({"detail": "OIDC login is unavailable."}, status_code=403)
        try:
            transaction = await dependencies.transactions.create(
                provider_id=provider.provider_id,
                redirect_uri=callback_uri,
            )
            authorization = build_btc_oidc_authorization_request(
                provider,
                transaction,
                redirect_uri=callback_uri,
            )
            response = RedirectResponse(authorization.authorization_url, status_code=302)
            response.headers["Cache-Control"] = "no-store"
            response.headers["Pragma"] = "no-cache"
            set_oidc_browser_binding_cookie(
                response,
                transaction.browser_binding,
                transaction.expires_at,
            )
            return response
        except Exception:
            return JSONResponse(
                {"detail": "OIDC login is temporarily unavailable."},
                status_code=503,
                headers={"Cache-Control": "no-store"},
            )

    @router.get(_CALLBACK_PATH, include_in_schema=False)
    async def oidc_callback(request: Request) -> Response:
        binding = request.cookies.get(OIDC_BROWSER_BINDING_COOKIE_NAME)
        if not trusted_request(request):
            response = JSONResponse({"detail": "OIDC login could not be completed."}, status_code=403)
            clear_oidc_browser_binding_cookie(response)
            return response
        raw_query: Any = request.scope.get("query_string")
        completion = None
        try:
            parsed = parse_btc_oidc_authorization_response(
                raw_query,
                expected_issuer=provider.issuer,
                require_issuer=provider.require_authorization_response_iss,
            )
            if not isinstance(binding, str):
                raise BtcOidcAuthorizationResponseError("OIDC authorization response is invalid")

            if parsed.error is not None:
                # A valid provider error still burns the browser-bound transaction.
                await dependencies.transactions.consume(
                    state=parsed.state,
                    browser_binding=binding,
                )
                response = JSONResponse(
                    {"detail": "OIDC login was not completed."},
                    status_code=400,
                    headers={"Cache-Control": "no-store"},
                )
            else:
                completion = await complete_btc_oidc_authorization_code_login(
                    state=parsed.state,
                    browser_binding=binding,
                    authorization_code=parsed.code or "",
                    provider=provider,
                    assurance_policy=dependencies.assurance,
                    transactions=dependencies.transactions,
                    code_exchanger=dependencies.exchanger,
                    verifier=dependencies.verifier,
                    identities=dependencies.identities,
                    admin_sessions=dependencies.admin_sessions,
                )
                response = RedirectResponse(dependencies.after_login_path, status_code=303)
                response.headers["Cache-Control"] = "no-store"
                response.headers["Pragma"] = "no-cache"
                set_btc_admin_session_cookies(response, completion.credentials)
        except Exception:
            if completion is not None:
                try:
                    await dependencies.admin_sessions.revoke_session(
                        completion.credentials.session_token
                    )
                except Exception:
                    pass
            response = JSONResponse(
                {"detail": "OIDC login could not be completed."},
                status_code=400,
                headers={"Cache-Control": "no-store"},
            )
        clear_oidc_browser_binding_cookie(response)
        return response

    @router.post(_LOGOUT_PATH, include_in_schema=False)
    async def oidc_logout(request: Request) -> Response:
        response = Response(status_code=204, headers={"Cache-Control": "no-store"})
        token = request.cookies.get("btc_admin_session")
        csrf_cookie = request.cookies.get(ADMIN_CSRF_COOKIE_NAME)
        csrf_header = request.headers.get("x-csrf-token")
        valid_csrf = (
            isinstance(csrf_cookie, str)
            and isinstance(csrf_header, str)
            and len(csrf_cookie) >= 32
            and len(csrf_cookie) <= 256
            and hmac.compare_digest(csrf_cookie, csrf_header)
        )
        if (
            not trusted_ingress(request)
            or not deployment.accepts_origin(request.headers.get("origin"))
            or not valid_csrf
        ):
            response.status_code = 403
        elif isinstance(token, str) and 32 <= len(token) <= 256:
            try:
                session = await dependencies.admin_sessions.resolve_session(token)
                if session is not None and dependencies.admin_sessions.verify_csrf(session, csrf_cookie):
                    await dependencies.admin_sessions.revoke_session(token)
                else:
                    response.status_code = 403
            except Exception:
                response.status_code = 503
        clear_btc_admin_session_cookies(response)
        clear_oidc_browser_binding_cookie(response)
        return response

    return router
