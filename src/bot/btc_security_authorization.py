"""Transaction-scoped authorization for BTC security role mutations.

The actor principal ID MUST be resolved by a future dedicated admin-session
middleware from a verified OIDC identity and an active persisted admin session.
This service enforces the actor's current security_admin role atomically with
the role mutation; it does not authenticate request data or accept tenant sessions.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from bot.btc_security_storage import (
    BTC_SECURITY_ROLES,
    BtcSecurityRoleEvent,
    BtcSecurityRoleRegistry,
    _event_base,
    _sha256,
    _stored_utc,
    _utc,
)
from bot.identity import PortalUser


class BtcSecurityAuthorization:
    """Authorize and append role changes in one database transaction."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def change_role(
        self,
        *,
        actor_principal_id: str,
        target_principal_id: str,
        role: str,
        event_type: str,
        reason_ref: str,
        event_id: str,
        event_at: datetime | None = None,
    ) -> dict[str, Any]:
        for field, value, limit in (
            ("actor_principal_id", actor_principal_id, 36),
            ("target_principal_id", target_principal_id, 36),
            ("event_id", event_id, 120),
            ("reason_ref", reason_ref, 512),
        ):
            if (
                not isinstance(value, str) or not value.strip()
                or value != value.strip() or len(value) > limit
            ):
                raise ValueError(f"{field} is invalid")
        if actor_principal_id == target_principal_id:
            raise ValueError("a principal cannot change its own BTC security role")
        if role not in BTC_SECURITY_ROLES:
            raise ValueError("BTC security role is invalid")
        if event_type not in {"granted", "revoked"}:
            raise ValueError("BTC security role event type is invalid")
        timestamp = _utc(event_at or datetime.now(UTC), "event_at")

        async with self._sessions() as session:
            async with session.begin():
                # All role mutations lock actor and target rows in the same order.
                # This serializes a security_admin revocation against an in-flight
                # grant/revoke by that actor on PostgreSQL.
                locked_ids = sorted({actor_principal_id, target_principal_id})
                users = list((await session.scalars(
                    select(PortalUser)
                    .where(PortalUser.id.in_(locked_ids))
                    .order_by(PortalUser.id)
                    .with_for_update()
                )).all())
                by_id = {user.id: user for user in users}
                actor = by_id.get(actor_principal_id)
                target = by_id.get(target_principal_id)
                if actor is None or actor.status != "active":
                    raise PermissionError("BTC security actor is not active")
                if target is None or target.status != "active":
                    raise ValueError("target BTC security principal is not active")

                # Re-derive effective roles only after acquiring the actor row lock.
                # Never trust a role claim supplied by the caller or a tenant role.
                actor_roles = await BtcSecurityRoleRegistry.effective_roles_in_session(
                    session, actor_principal_id
                )
                if "security_admin" not in actor_roles:
                    raise PermissionError("active security_admin role is required")

                events = await BtcSecurityRoleRegistry._events(
                    session, target_principal_id, role
                )
                active = BtcSecurityRoleRegistry._derive_state(events)
                if event_type == "granted" and active:
                    raise ValueError("BTC security role is already granted")
                if event_type == "revoked" and not active:
                    raise ValueError("BTC security role is not currently granted")
                if events and timestamp < _stored_utc(events[-1].event_at, "event_at"):
                    raise ValueError("BTC security role event time cannot move backwards")

                previous_digest = events[-1].event_sha256 if events else None
                event = BtcSecurityRoleEvent(
                    event_id=event_id,
                    principal_id=target_principal_id,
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
            "principal_id": target_principal_id,
            "role": role,
            "status": "active" if event_type == "granted" else "revoked",
            "event_sha256": event.event_sha256,
        }
