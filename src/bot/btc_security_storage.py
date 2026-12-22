"""Append-only BTC security role grants and revocations.

This module stores global BTC security roles separately from tenant membership.
It deliberately does not expose FastAPI routes or authenticate actors; callers
must supply actor IDs derived from a verified admin session and enforce the
security-admin permission before invoking the registry.
"""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    select,
)
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.orm import Mapped, mapped_column

from bot.identity import PortalUser
from bot.storage import Base


BTC_SECURITY_ROLES = frozenset({
    "policy_author",
    "btc_policy_reviewer",
    "security_admin",
    "audit_reader",
})


def _utc(value: datetime, field: str) -> datetime:
    """Validate an externally supplied timestamp; naive values are never accepted."""
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    return value.astimezone(UTC)


def _stored_utc(value: datetime, field: str) -> datetime:
    """Normalize timestamps read from the DB.

    SQLite drops timezone metadata for DateTime(timezone=True). Values written by
    this registry are normalized to UTC before persistence, so a naive SQLite
    round-trip is interpreted as UTC. Caller-supplied timestamps still go through
    strict _utc validation before insertion.
    """
    if not isinstance(value, datetime):
        raise ValueError(f"{field} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


class BtcSecurityRoleEvent(Base):
    """Immutable event recording one principal's grant or revocation of a BTC role."""

    __tablename__ = "btc_security_role_events"
    __table_args__ = (
        CheckConstraint(
            "role IN ('policy_author', 'btc_policy_reviewer', 'security_admin', 'audit_reader')",
            name="ck_btc_security_role_name",
        ),
        CheckConstraint(
            "event_type IN ('granted', 'revoked')",
            name="ck_btc_security_role_event_type",
        ),
        CheckConstraint("length(event_id) BETWEEN 1 AND 120", name="ck_btc_security_role_event_id"),
        CheckConstraint("length(reason_ref) BETWEEN 1 AND 512", name="ck_btc_security_role_reason"),
        CheckConstraint("length(event_sha256) = 64", name="ck_btc_security_role_digest"),
        Index(
            "ix_btc_security_role_principal_role_time",
            "principal_id", "role", "event_at", "id",
        ),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str] = mapped_column(String(120), nullable=False, unique=True)
    principal_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("portal_users.id", ondelete="RESTRICT"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(40), nullable=False)
    event_type: Mapped[str] = mapped_column(String(12), nullable=False)
    event_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actor_principal_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("portal_users.id", ondelete="RESTRICT"), nullable=False
    )
    reason_ref: Mapped[str] = mapped_column(String(512), nullable=False)
    event_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    event_sha256: Mapped[str] = mapped_column(String(64), nullable=False)


def _event_base(event: BtcSecurityRoleEvent) -> dict[str, Any]:
    timestamp = _stored_utc(event.event_at, "event_at")
    return {
        "event_id": event.event_id,
        "principal_id": event.principal_id,
        "role": event.role,
        "event_type": event.event_type,
        "event_at": timestamp.isoformat(),
        "actor_principal_id": event.actor_principal_id,
        "reason_ref": event.reason_ref,
        "event_payload": event.event_payload,
    }


class BtcSecurityRoleRegistry:
    """Role history repository; authentication and permission checks belong above it."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self.sessions = sessions

    @staticmethod
    async def _events(
        session: AsyncSession, principal_id: str, role: str
    ) -> list[BtcSecurityRoleEvent]:
        result = await session.scalars(
            select(BtcSecurityRoleEvent)
            .where(
                BtcSecurityRoleEvent.principal_id == principal_id,
                BtcSecurityRoleEvent.role == role,
            )
            .order_by(BtcSecurityRoleEvent.event_at, BtcSecurityRoleEvent.id)
        )
        return list(result.all())

    @staticmethod
    def _derive_state(events: list[BtcSecurityRoleEvent]) -> bool:
        if not events:
            return False
        active = False
        previous_at: datetime | None = None
        previous_digest: str | None = None
        for index, event in enumerate(events):
            timestamp = _stored_utc(event.event_at, "event_at")
            if previous_at is not None and timestamp < previous_at:
                raise ValueError("BTC security role events are out of order")
            if not isinstance(event.event_payload, dict) or set(event.event_payload) != {
                "previous_event_sha256"
            }:
                raise ValueError("BTC security role event payload is malformed")
            if event.event_payload["previous_event_sha256"] != previous_digest:
                raise ValueError("BTC security role event hash chain is invalid")
            if index == 0 and event.event_type != "granted":
                raise ValueError("BTC security role history must begin with a grant")
            if event.event_type == "granted":
                if active:
                    raise ValueError("BTC security role contains a duplicate grant")
                active = True
            elif event.event_type == "revoked":
                if not active:
                    raise ValueError("BTC security role contains a revoke without a grant")
                active = False
            else:
                raise ValueError("BTC security role event type is invalid")
            if _sha256(_event_base(event)) != event.event_sha256:
                raise ValueError("BTC security role event digest mismatch")
            previous_digest = event.event_sha256
            previous_at = timestamp
        return active

    @classmethod
    async def effective_roles_in_session(
        cls, session: AsyncSession, principal_id: str
    ) -> frozenset[str]:
        user = await session.scalar(
            select(PortalUser).where(PortalUser.id == principal_id)
        )
        if user is None or user.status != "active":
            raise ValueError("BTC security principal is not active")
        roles: set[str] = set()
        for role in sorted(BTC_SECURITY_ROLES):
            events = await cls._events(session, principal_id, role)
            if cls._derive_state(events):
                roles.add(role)
        return frozenset(roles)

    async def effective_roles(self, principal_id: str) -> frozenset[str]:
        async with self.sessions() as session:
            return await self.effective_roles_in_session(session, principal_id)

    async def append_role_event(
        self,
        *,
        principal_id: str,
        role: str,
        event_type: str,
        actor_principal_id: str,
        reason_ref: str,
        event_id: str,
        event_at: datetime | None = None,
    ) -> dict[str, Any]:
        """Append a role event.

        The caller must authenticate actor_principal_id and authorize security_admin
        before calling this method. The method independently validates both
        principals, event transition, ordering, and the append-only hash chain.
        """
        for field, value, limit in (
            ("principal_id", principal_id, 36),
            ("actor_principal_id", actor_principal_id, 36),
            ("event_id", event_id, 120),
            ("reason_ref", reason_ref, 512),
        ):
            if not isinstance(value, str) or not value.strip() or value != value.strip() or len(value) > limit:
                raise ValueError(f"{field} is invalid")
        if role not in BTC_SECURITY_ROLES:
            raise ValueError("BTC security role is invalid")
        if event_type not in {"granted", "revoked"}:
            raise ValueError("BTC security role event type is invalid")
        if actor_principal_id == principal_id:
            raise ValueError("a principal cannot grant or revoke its own BTC security role")
        timestamp = _utc(event_at or datetime.now(UTC), "event_at")

        async with self.sessions() as session:
            async with session.begin():
                locked_ids = sorted({principal_id, actor_principal_id})
                users = list((await session.scalars(
                    select(PortalUser)
                    .where(PortalUser.id.in_(locked_ids))
                    .order_by(PortalUser.id)
                    .with_for_update()
                )).all())
                by_id = {user.id: user for user in users}
                target = by_id.get(principal_id)
                actor = by_id.get(actor_principal_id)
                if target is None or target.status != "active":
                    raise ValueError("target BTC security principal is not active")
                if actor is None or actor.status != "active":
                    raise ValueError("BTC security actor is not active")

                events = await self._events(session, principal_id, role)
                active = self._derive_state(events)
                if event_type == "granted" and active:
                    raise ValueError("BTC security role is already granted")
                if event_type == "revoked" and not active:
                    raise ValueError("BTC security role is not currently granted")
                if events and timestamp < _stored_utc(events[-1].event_at, "event_at"):
                    raise ValueError("BTC security role event time cannot move backwards")

                previous_digest = events[-1].event_sha256 if events else None
                event = BtcSecurityRoleEvent(
                    event_id=event_id,
                    principal_id=principal_id,
                    role=role,
                    event_type=event_type,
                    event_at=timestamp,
                    actor_principal_id=actor_principal_id,
                    reason_ref=reason_ref,
                    event_payload={"previous_event_sha256": previous_digest},
                    event_sha256="0" * 64,
                )
                event.event_sha256 = _sha256(_event_base(event))
                session.add(event)
                await session.flush()

        return {
            "event_id": event_id,
            "principal_id": principal_id,
            "role": role,
            "status": "active" if event_type == "granted" else "revoked",
            "event_sha256": event.event_sha256,
        }
