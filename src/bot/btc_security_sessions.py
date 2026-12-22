"""Opaque, hashed global BTC administration sessions.

This repository is a storage primitive only. Callers must create sessions after
full OIDC validation and resolve them only from the dedicated admin cookie.
It does not authenticate tokens, validate provider assurance, or grant roles.
"""
from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import DateTime, ForeignKey, JSON, String, UniqueConstraint, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from bot.btc_security_identity import VerifiedBtcSecurityPrincipal
from bot.identity import ExternalIdentity, PortalUser
from bot.storage import Base


def _now() -> datetime:
    return datetime.now(UTC)


def _token_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _aware(value: datetime, field: str) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    return value.astimezone(UTC)


def _stored_utc(value: datetime | None) -> datetime | None:
    """Normalize DB-returned timestamps; SQLite drops timezone metadata."""
    if value is None:
        return None
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


class BtcAdminSession(Base):
    __tablename__ = "btc_admin_sessions"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_btc_admin_sessions_token_hash"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    csrf_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    principal_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("portal_users.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    issuer: Mapped[str] = mapped_column(String(512), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    auth_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    acr: Mapped[str] = mapped_column(String(255), nullable=False)
    amr: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    step_up_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


@dataclass(frozen=True, slots=True)
class BtcAdminSessionCredentials:
    """Raw cookie and CSRF tokens are returned once; only hashes are persisted."""

    session_id: str
    session_token: str
    csrf_token: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class BtcAdminSessionPrincipal:
    session_id: str
    principal_id: str
    issuer: str
    auth_time: datetime
    acr: str
    amr: tuple[str, ...]
    csrf_hash: str
    step_up_at: datetime | None
    expires_at: datetime


class BtcAdminSessionRepository:
    """Issue, resolve and revoke sessions without tenant membership coupling."""

    MAX_TTL = timedelta(hours=8)

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def create_session(
        self,
        principal: VerifiedBtcSecurityPrincipal,
        *,
        auth_time: datetime,
        acr: str,
        amr: list[str] | tuple[str, ...],
        ttl: timedelta = MAX_TTL,
        now: datetime | None = None,
    ) -> BtcAdminSessionCredentials:
        timestamp = _aware(now or _now(), "session creation time")
        authenticated_at = _aware(auth_time, "OIDC auth_time")
        if ttl < timedelta(minutes=5) or ttl > self.MAX_TTL:
            raise ValueError("BTC admin session lifetime must be between 5 minutes and 8 hours")
        if authenticated_at > timestamp:
            raise ValueError("OIDC auth_time cannot be in the future")
        if not isinstance(principal, VerifiedBtcSecurityPrincipal):
            raise ValueError("a resolved BTC security principal is required")
        if (
            not isinstance(principal.principal_id, str)
            or not principal.principal_id
            or len(principal.principal_id) > 36
            or not isinstance(principal.issuer, str)
            or not principal.issuer
            or len(principal.issuer) > 512
            or principal.issuer != principal.issuer.strip()
            or not isinstance(principal.subject, str)
            or not principal.subject
            or len(principal.subject) > 255
            or principal.subject != principal.subject.strip()
        ):
            raise ValueError("BTC security principal identity is invalid")
        if not isinstance(acr, str) or not acr.strip() or len(acr) > 255:
            raise ValueError("validated OIDC acr is required")
        if not isinstance(amr, (list, tuple)):
            raise ValueError("validated OIDC amr list is required")
        methods = list(amr)
        if (
            not methods or len(methods) > 16
            or any(not isinstance(item, str) or not item or len(item) > 64 for item in methods)
            or len(set(methods)) != len(methods)
        ):
            raise ValueError("validated OIDC amr list is invalid")

        session_token = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(32)
        session_id = str(uuid4())
        expires_at = timestamp + ttl

        async with self._sessions() as session:
            async with session.begin():
                binding = (
                    await session.execute(
                        select(PortalUser.id)
                        .join(ExternalIdentity, ExternalIdentity.user_id == PortalUser.id)
                        .where(
                            PortalUser.id == principal.principal_id,
                            PortalUser.status == "active",
                            ExternalIdentity.issuer == principal.issuer,
                            ExternalIdentity.subject == principal.subject,
                        )
                    )
                ).scalar_one_or_none()
                if binding is None:
                    raise ValueError("active exact OIDC identity binding is required")
                session.add(BtcAdminSession(
                    id=session_id,
                    token_hash=_token_hash(session_token),
                    csrf_hash=_token_hash(csrf_token),
                    principal_id=principal.principal_id,
                    issuer=principal.issuer,
                    subject=principal.subject,
                    auth_time=authenticated_at,
                    acr=acr,
                    amr=methods,
                    created_at=timestamp,
                    last_seen_at=timestamp,
                    expires_at=expires_at,
                ))

        return BtcAdminSessionCredentials(session_id, session_token, csrf_token, expires_at)

    async def resolve_session(
        self, session_token: str, *, now: datetime | None = None
    ) -> BtcAdminSessionPrincipal | None:
        if not isinstance(session_token, str) or not 32 <= len(session_token) <= 256:
            return None
        timestamp = _aware(now or _now(), "session resolution time")
        async with self._sessions() as session:
            row = (
                await session.execute(
                    select(
                        BtcAdminSession.id,
                        BtcAdminSession.principal_id,
                        BtcAdminSession.issuer,
                        BtcAdminSession.auth_time,
                        BtcAdminSession.acr,
                        BtcAdminSession.amr,
                        BtcAdminSession.csrf_hash,
                        BtcAdminSession.step_up_at,
                        BtcAdminSession.expires_at,
                    )
                    .join(PortalUser, PortalUser.id == BtcAdminSession.principal_id)
                    .join(
                        ExternalIdentity,
                        (ExternalIdentity.user_id == BtcAdminSession.principal_id)
                        & (ExternalIdentity.issuer == BtcAdminSession.issuer)
                        & (ExternalIdentity.subject == BtcAdminSession.subject),
                    )
                    .where(
                        BtcAdminSession.token_hash == _token_hash(session_token),
                        BtcAdminSession.revoked_at.is_(None),
                        BtcAdminSession.expires_at > timestamp,
                        PortalUser.status == "active",
                    )
                )
            ).one_or_none()
        if row is None:
            return None
        return BtcAdminSessionPrincipal(
            session_id=row[0],
            principal_id=row[1],
            issuer=row[2],
            auth_time=_stored_utc(row[3]),
            acr=row[4],
            amr=tuple(row[5]),
            csrf_hash=row[6],
            step_up_at=_stored_utc(row[7]),
            expires_at=_stored_utc(row[8]),
        )

    async def record_step_up(
        self,
        session_token: str,
        *,
        auth_time: datetime,
        acr: str,
        amr: list[str] | tuple[str, ...],
        now: datetime | None = None,
    ) -> bool:
        """Record a freshly verified provider step-up; never call from request claims."""
        if not isinstance(session_token, str) or not 32 <= len(session_token) <= 256:
            return False
        timestamp = _aware(now or _now(), "step-up time")
        authenticated_at = _aware(auth_time, "step-up auth_time")
        if authenticated_at > timestamp or timestamp - authenticated_at > timedelta(minutes=5):
            raise ValueError("BTC admin step-up authentication must be no older than 5 minutes")
        if not isinstance(acr, str) or not acr.strip() or len(acr) > 255:
            raise ValueError("validated step-up OIDC acr is required")
        if not isinstance(amr, (list, tuple)):
            raise ValueError("validated step-up OIDC amr list is required")
        methods = list(amr)
        if (
            not methods or len(methods) > 16
            or any(not isinstance(item, str) or not item or len(item) > 64 for item in methods)
            or len(set(methods)) != len(methods)
        ):
            raise ValueError("validated step-up OIDC amr list is invalid")
        async with self._sessions() as session:
            result = await session.execute(
                update(BtcAdminSession)
                .where(
                    BtcAdminSession.token_hash == _token_hash(session_token),
                    BtcAdminSession.revoked_at.is_(None),
                    BtcAdminSession.expires_at > timestamp,
                )
                .values(
                    auth_time=authenticated_at,
                    acr=acr,
                    amr=methods,
                    step_up_at=timestamp,
                )
            )
            await session.commit()
        return bool(result.rowcount)

    async def revoke_session(self, session_token: str, *, now: datetime | None = None) -> bool:
        if not isinstance(session_token, str) or not 32 <= len(session_token) <= 256:
            return False
        timestamp = _aware(now or _now(), "session revocation time")
        async with self._sessions() as session:
            result = await session.execute(
                update(BtcAdminSession)
                .where(
                    BtcAdminSession.token_hash == _token_hash(session_token),
                    BtcAdminSession.revoked_at.is_(None),
                )
                .values(revoked_at=timestamp)
            )
            await session.commit()
        return bool(result.rowcount)

    @staticmethod
    def verify_csrf(principal: BtcAdminSessionPrincipal, csrf_token: str) -> bool:
        if not isinstance(csrf_token, str) or not 32 <= len(csrf_token) <= 256:
            return False
        return hmac.compare_digest(_token_hash(csrf_token), principal.csrf_hash)
