"""Provider-neutral OIDC authorization-code completion service.

This orchestration layer deliberately adds no HTTP routes and performs no
provider discovery. Its injected code exchanger must be bound to the exact
operator-configured provider and use a separately reviewed pinned HTTPS
transport. Production enablement remains disabled until a provider profile and
its assurance policy have been explicitly selected.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol

from bot.btc_security_identity import BtcSecurityIdentityResolver, VerifiedBtcSecurityPrincipal
from bot.btc_security_oidc_provider import BtcOidcProviderConfig
from bot.btc_security_oidc_transactions import BtcOidcLoginTransactionRepository
from bot.btc_security_oidc_validation import VerifiedBtcOidcIdToken
from bot.btc_security_oidc_verifier import BtcOidcIdTokenVerifier
from bot.btc_security_sessions import BtcAdminSessionCredentials, BtcAdminSessionRepository


class BtcOidcLoginError(ValueError):
    """Generic fail-closed error for authorization-code login completion."""


class BtcOidcCodeExchanger(Protocol):
    """A provider-bound adapter; never accept endpoint URLs from a request."""

    provider_id: str

    async def exchange_code(
        self, *, code: str, redirect_uri: str, code_verifier: str
    ) -> str:
        """Exchange one code once and return the ID-token string only."""


@dataclass(frozen=True, slots=True)
class BtcOidcAssurancePolicy:
    """Explicit provider-specific assurance requirements for admin login."""

    provider_id: str
    accepted_acr_values: tuple[str, ...]
    required_amr_values: tuple[str, ...]
    max_auth_age_seconds: int = 300

    def __post_init__(self) -> None:
        if (
            not isinstance(self.provider_id, str)
            or not self.provider_id
            or len(self.provider_id) > 64
        ):
            raise ValueError("OIDC assurance policy requires a provider identifier")
        if (
            not isinstance(self.accepted_acr_values, tuple)
            or not self.accepted_acr_values
            or any(not isinstance(value, str) or not value or len(value) > 256
                   for value in self.accepted_acr_values)
            or len(set(self.accepted_acr_values)) != len(self.accepted_acr_values)
        ):
            raise ValueError("OIDC assurance policy requires exact accepted acr values")
        if (
            not isinstance(self.required_amr_values, tuple)
            or not self.required_amr_values
            or any(not isinstance(value, str) or not value or len(value) > 64
                   for value in self.required_amr_values)
            or len(set(self.required_amr_values)) != len(self.required_amr_values)
        ):
            raise ValueError("OIDC assurance policy requires exact required amr values")
        if (
            isinstance(self.max_auth_age_seconds, bool)
            or not isinstance(self.max_auth_age_seconds, int)
            or not 1 <= self.max_auth_age_seconds <= 900
        ):
            raise ValueError("OIDC maximum authentication age must be 1..900 seconds")


@dataclass(frozen=True, slots=True)
class BtcOidcLoginCompletion:
    credentials: BtcAdminSessionCredentials
    principal: VerifiedBtcSecurityPrincipal


def _utc(value: datetime, field: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    return value.astimezone(UTC)


def _stored_utc(value: datetime, field: str) -> datetime:
    """Normalize DB-returned timestamps; SQLite drops timezone metadata."""
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _validate_assurance(
    token: VerifiedBtcOidcIdToken,
    policy: BtcOidcAssurancePolicy,
    *,
    now: datetime,
) -> tuple[datetime, str, tuple[str, ...]]:
    auth_time = token.auth_time
    if auth_time is None:
        raise BtcOidcLoginError("OIDC authentication assurance requirements were not met")
    authenticated_at = _utc(auth_time, "OIDC auth_time")
    age = (now - authenticated_at).total_seconds()
    if age < 0 or age > policy.max_auth_age_seconds:
        raise BtcOidcLoginError("OIDC authentication assurance requirements were not met")
    if token.acr not in policy.accepted_acr_values:
        raise BtcOidcLoginError("OIDC authentication assurance requirements were not met")
    methods = token.amr
    if (
        not isinstance(methods, tuple)
        or not methods
        or any(not isinstance(item, str) or not item for item in methods)
        or len(set(methods)) != len(methods)
        or not set(policy.required_amr_values).issubset(methods)
    ):
        raise BtcOidcLoginError("OIDC authentication assurance requirements were not met")
    return authenticated_at, token.acr, methods


async def complete_btc_oidc_authorization_code_login(
    *,
    state: str,
    browser_binding: str,
    authorization_code: str,
    provider: BtcOidcProviderConfig,
    assurance_policy: BtcOidcAssurancePolicy,
    transactions: BtcOidcLoginTransactionRepository,
    code_exchanger: BtcOidcCodeExchanger,
    verifier: BtcOidcIdTokenVerifier,
    identities: BtcSecurityIdentityResolver,
    admin_sessions: BtcAdminSessionRepository,
    now: datetime | None = None,
    session_ttl: timedelta = timedelta(minutes=30),
) -> BtcOidcLoginCompletion:
    """Consume one login transaction, exchange once, verify, resolve and issue session.

    No retries are attempted. Once the transaction has been consumed, every
    downstream failure requires a fresh login attempt.
    """
    timestamp = _utc(now or datetime.now(UTC), "OIDC login completion time")
    if not isinstance(provider, BtcOidcProviderConfig):
        raise BtcOidcLoginError("OIDC login is not configured")
    if (
        not isinstance(assurance_policy, BtcOidcAssurancePolicy)
        or assurance_policy.provider_id != provider.provider_id
        or getattr(code_exchanger, "provider_id", None) != provider.provider_id
        or getattr(verifier, "provider", None) != provider
    ):
        raise BtcOidcLoginError("OIDC trusted provider components do not match")
    if (
        not isinstance(authorization_code, str)
        or not authorization_code
        or len(authorization_code) > 4096
        or authorization_code != authorization_code.strip()
    ):
        raise BtcOidcLoginError("OIDC authorization response is invalid")

    try:
        consumed = await transactions.consume(
            state=state,
            browser_binding=browser_binding,
            now=timestamp,
        )
    except Exception as exc:
        raise BtcOidcLoginError("OIDC login transaction could not be consumed") from exc
    if consumed is None:
        raise BtcOidcLoginError("OIDC login transaction is invalid or expired")
    created_at = _stored_utc(consumed.created_at, "OIDC transaction creation time")
    expires_at = _stored_utc(consumed.expires_at, "OIDC transaction expiry time")
    if (
        consumed.provider_id != provider.provider_id
        or not provider.accepts_callback(consumed.redirect_uri)
        or created_at > timestamp
        or expires_at <= timestamp
        or expires_at <= created_at
    ):
        raise BtcOidcLoginError("OIDC login transaction does not match trusted configuration")

    # This call is intentionally made exactly once after atomic transaction burn.
    try:
        id_token = await code_exchanger.exchange_code(
            code=authorization_code,
            redirect_uri=consumed.redirect_uri,
            code_verifier=consumed.pkce_verifier,
        )
    except Exception as exc:
        raise BtcOidcLoginError("OIDC authorization-code exchange failed") from exc
    if not isinstance(id_token, str) or not id_token or len(id_token) > 16_384:
        raise BtcOidcLoginError("OIDC provider returned an invalid token response")

    try:
        verified = await verifier.verify(
            id_token,
            expected_nonce_hash=consumed.nonce_hash,
        )
    except Exception as exc:
        raise BtcOidcLoginError("OIDC identity token verification failed") from exc
    if not isinstance(verified, VerifiedBtcOidcIdToken):
        raise BtcOidcLoginError("OIDC identity token verification failed")

    auth_time, acr, amr = _validate_assurance(
        verified,
        assurance_policy,
        now=timestamp,
    )
    try:
        principal = await identities.resolve(
            verified_issuer=verified.issuer,
            verified_subject=verified.subject,
        )
    except Exception as exc:
        raise BtcOidcLoginError("OIDC administrative identity could not be resolved") from exc
    if principal is None:
        raise BtcOidcLoginError("OIDC administrative identity is not provisioned")
    if (
        not isinstance(principal, VerifiedBtcSecurityPrincipal)
        or principal.issuer != verified.issuer
        or principal.subject != verified.subject
    ):
        raise BtcOidcLoginError("OIDC administrative identity is not provisioned")

    try:
        credentials = await admin_sessions.create_session(
            principal,
            auth_time=auth_time,
            acr=acr,
            amr=amr,
            ttl=session_ttl,
            now=timestamp,
        )
    except Exception as exc:
        raise BtcOidcLoginError("OIDC administrative session could not be created") from exc
    return BtcOidcLoginCompletion(credentials=credentials, principal=principal)
