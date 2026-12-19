"""Opaque, hashed customer-session storage with tenant membership revalidation."""
from __future__ import annotations

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from bot.identity import Tenant, TenantMembership, VerifiedPrincipal, PortalUser
from bot.storage import Base


def _now() -> datetime:
    return datetime.now(UTC)


def _token_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class PortalSession(Base):
    __tablename__ = "portal_sessions"
    __table_args__ = (
        UniqueConstraint("token_hash", name="uq_portal_sessions_token_hash"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    csrf_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("portal_users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


@dataclass(frozen=True, slots=True)
class SessionCredentials:
    """Raw opaque values are returned once; only their SHA-256 hashes are persisted."""

    session_id: str
    session_token: str
    csrf_token: str
    expires_at: datetime


@dataclass(frozen=True, slots=True)
class SessionPrincipal:
    session_id: str
    user_id: str
    tenant_id: str
    role: str
    csrf_hash: str


class PortalSessionRepository:
    """Issue and resolve sessions; every resolution rechecks user and membership state."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def create_session(
        self,
        principal: VerifiedPrincipal,
        *,
        ttl: timedelta = timedelta(hours=12),
        now: datetime | None = None,
    ) -> SessionCredentials:
        if ttl < timedelta(minutes=5) or ttl > timedelta(hours=24):
            raise ValueError("session lifetime must be between 5 minutes and 24 hours")
        timestamp = now or _now()
        if timestamp.tzinfo is None:
            raise ValueError("session creation time must be timezone-aware")
        session_token = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(32)
        from uuid import uuid4

        session_id = str(uuid4())
        expires_at = timestamp + ttl
        async with self._sessions() as session:
            async with session.begin():
                active_membership = await session.scalar(
                    select(TenantMembership.id)
                    .join(PortalUser, PortalUser.id == TenantMembership.user_id)
                    .join(Tenant, Tenant.id == TenantMembership.tenant_id)
                    .where(
                        TenantMembership.user_id == principal.user_id,
                        TenantMembership.tenant_id == principal.tenant_id,
                        TenantMembership.status == "active",
                        PortalUser.status == "active",
                        Tenant.status == "active",
                    )
                )
                if active_membership is None:
                    raise ValueError("active tenant membership is required to create a session")
                session.add(
                    PortalSession(
                        id=session_id,
                        token_hash=_token_hash(session_token),
                        csrf_hash=_token_hash(csrf_token),
                        user_id=principal.user_id,
                        tenant_id=principal.tenant_id,
                        created_at=timestamp,
                        expires_at=expires_at,
                        last_seen_at=timestamp,
                    )
                )
        return SessionCredentials(session_id, session_token, csrf_token, expires_at)

    async def resolve_session(
        self, session_token: str, *, now: datetime | None = None
    ) -> SessionPrincipal | None:
        if not isinstance(session_token, str) or not 32 <= len(session_token) <= 256:
            return None
        timestamp = now or _now()
        if timestamp.tzinfo is None:
            raise ValueError("session resolution time must be timezone-aware")
        async with self._sessions() as session:
            row = (
                await session.execute(
                    select(
                        PortalSession.id,
                        PortalSession.user_id,
                        PortalSession.tenant_id,
                        TenantMembership.role,
                        PortalSession.csrf_hash,
                    )
                    .join(PortalUser, PortalUser.id == PortalSession.user_id)
                    .join(Tenant, Tenant.id == PortalSession.tenant_id)
                    .join(
                        TenantMembership,
                        (TenantMembership.user_id == PortalSession.user_id)
                        & (TenantMembership.tenant_id == PortalSession.tenant_id),
                    )
                    .where(
                        PortalSession.token_hash == _token_hash(session_token),
                        PortalSession.revoked_at.is_(None),
                        PortalSession.expires_at > timestamp,
                        PortalUser.status == "active",
                        Tenant.status == "active",
                        TenantMembership.status == "active",
                    )
                )
            ).one_or_none()
        if row is None:
            return None
        return SessionPrincipal(
            session_id=row[0],
            user_id=row[1],
            tenant_id=row[2],
            role=row[3],
            csrf_hash=row[4],
        )

    async def revoke_session(self, session_token: str, *, now: datetime | None = None) -> bool:
        if not isinstance(session_token, str) or not 32 <= len(session_token) <= 256:
            return False
        timestamp = now or _now()
        if timestamp.tzinfo is None:
            raise ValueError("session revocation time must be timezone-aware")
        async with self._sessions() as session:
            result = await session.execute(
                update(PortalSession)
                .where(
                    PortalSession.token_hash == _token_hash(session_token),
                    PortalSession.revoked_at.is_(None),
                )
                .values(revoked_at=timestamp)
            )
            await session.commit()
        return bool(result.rowcount)

    @staticmethod
    def verify_csrf(principal: SessionPrincipal, csrf_token: str) -> bool:
        if not isinstance(csrf_token, str) or not 32 <= len(csrf_token) <= 256:
            return False
        return hmac.compare_digest(_token_hash(csrf_token), principal.csrf_hash)
