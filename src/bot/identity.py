"""Vendor-neutral customer identity records and tenant membership resolution.

OIDC token verification belongs to a separately selected provider adapter. This
repository accepts issuer/subject only from that trusted verifier boundary.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from bot.storage import Base


def _new_id() -> str:
    return str(uuid4())


def _now() -> datetime:
    return datetime.now(UTC)


class PortalUser(Base):
    __tablename__ = "portal_users"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'suspended', 'deleted')", name="ck_portal_users_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now, onupdate=_now)


class ExternalIdentity(Base):
    __tablename__ = "external_identities"
    __table_args__ = (
        UniqueConstraint("issuer", "subject", name="uq_external_identity_issuer_subject"),
        CheckConstraint("length(issuer) > 0", name="ck_external_identity_issuer_nonempty"),
        CheckConstraint("length(subject) > 0", name="ck_external_identity_subject_nonempty"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("portal_users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    issuer: Mapped[str] = mapped_column(String(512), nullable=False)
    subject: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)


class Tenant(Base):
    __tablename__ = "tenants"
    __table_args__ = (
        CheckConstraint("status IN ('active', 'suspended', 'closed')", name="ck_tenants_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)


class TenantMembership(Base):
    __tablename__ = "tenant_memberships"
    __table_args__ = (
        UniqueConstraint("tenant_id", "user_id", name="uq_tenant_membership_tenant_user"),
        CheckConstraint("role IN ('owner', 'admin', 'member', 'support_readonly')", name="ck_tenant_membership_role"),
        CheckConstraint("status IN ('active', 'suspended', 'revoked')", name="ck_tenant_membership_status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_id)
    tenant_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("tenants.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("portal_users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(24), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=_now)


@dataclass(frozen=True, slots=True)
class VerifiedPrincipal:
    """Server-derived identity and active membership; never build from request JSON."""

    user_id: str
    tenant_id: str
    role: str
    issuer: str
    subject: str


class IdentityRepository:
    """Resolve a verified OIDC identity to an active user and tenant membership."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def resolve_principal(
        self, *, verified_issuer: str, verified_subject: str, tenant_id: str
    ) -> VerifiedPrincipal | None:
        """Inputs must come from a token verifier that has validated OIDC claims."""
        issuer = verified_issuer.strip()
        subject = verified_subject.strip()
        selected_tenant = tenant_id.strip()
        if not issuer or len(issuer) > 512 or not subject or len(subject) > 255:
            return None
        if not selected_tenant or len(selected_tenant) > 36:
            return None

        async with self._sessions() as session:
            row = (
                await session.execute(
                    select(PortalUser.id, Tenant.id, TenantMembership.role, ExternalIdentity.issuer, ExternalIdentity.subject)
                    .join(ExternalIdentity, ExternalIdentity.user_id == PortalUser.id)
                    .join(TenantMembership, TenantMembership.user_id == PortalUser.id)
                    .join(Tenant, Tenant.id == TenantMembership.tenant_id)
                    .where(
                        ExternalIdentity.issuer == issuer,
                        ExternalIdentity.subject == subject,
                        Tenant.id == selected_tenant,
                        PortalUser.status == "active",
                        Tenant.status == "active",
                        TenantMembership.status == "active",
                    )
                )
            ).one_or_none()
        if row is None:
            return None
        return VerifiedPrincipal(
            user_id=row[0],
            tenant_id=row[1],
            role=row[2],
            issuer=row[3],
            subject=row[4],
        )
