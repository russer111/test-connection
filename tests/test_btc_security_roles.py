from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from bot.btc_security_storage import (
    BtcSecurityRoleEvent,
    BtcSecurityRoleRegistry,
)
from bot.identity import PortalUser
from bot.storage import MarketStore


NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


async def _store_with_users():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    async with store.sessions() as session:
        async with session.begin():
            session.add_all([
                PortalUser(id="author-user", status="active"),
                PortalUser(id="reviewer-user", status="active"),
                PortalUser(id="admin-user", status="active"),
            ])
    return store, BtcSecurityRoleRegistry(store.sessions)


@pytest.mark.asyncio
async def test_role_registry_grants_and_revokes_roles_as_append_only_events():
    store, registry = await _store_with_users()
    try:
        granted = await registry.append_role_event(
            principal_id="reviewer-user",
            role="btc_policy_reviewer",
            event_type="granted",
            actor_principal_id="admin-user",
            reason_ref="enrollment:reviewer-01",
            event_id="role-event-001",
            event_at=NOW,
        )
        assert granted["status"] == "active"
        assert await registry.effective_roles("reviewer-user") == frozenset({
            "btc_policy_reviewer"
        })

        revoked = await registry.append_role_event(
            principal_id="reviewer-user",
            role="btc_policy_reviewer",
            event_type="revoked",
            actor_principal_id="admin-user",
            reason_ref="security-review:revoke-01",
            event_id="role-event-002",
            event_at=NOW + timedelta(seconds=1),
        )
        assert revoked["status"] == "revoked"
        assert await registry.effective_roles("reviewer-user") == frozenset()

        regranted = await registry.append_role_event(
            principal_id="reviewer-user",
            role="btc_policy_reviewer",
            event_type="granted",
            actor_principal_id="admin-user",
            reason_ref="security-review:regrant-01",
            event_id="role-event-003",
            event_at=NOW + timedelta(seconds=2),
        )
        assert regranted["status"] == "active"
        assert await registry.effective_roles("reviewer-user") == frozenset({
            "btc_policy_reviewer"
        })

        async with store.sessions() as session:
            events = list((await session.scalars(
                select(BtcSecurityRoleEvent).order_by(BtcSecurityRoleEvent.id)
            )).all())
        assert [event.event_type for event in events] == [
            "granted", "revoked", "granted"
        ]
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_role_registry_rejects_duplicate_grant_revoke_and_self_change():
    store, registry = await _store_with_users()
    try:
        await registry.append_role_event(
            principal_id="reviewer-user", role="btc_policy_reviewer",
            event_type="granted", actor_principal_id="admin-user",
            reason_ref="enrollment:reviewer-01", event_id="role-event-101",
            event_at=NOW,
        )
        with pytest.raises(ValueError, match="already granted"):
            await registry.append_role_event(
                principal_id="reviewer-user", role="btc_policy_reviewer",
                event_type="granted", actor_principal_id="admin-user",
                reason_ref="enrollment:duplicate", event_id="role-event-102",
                event_at=NOW + timedelta(seconds=1),
            )
        with pytest.raises(ValueError, match="cannot grant or revoke its own"):
            await registry.append_role_event(
                principal_id="admin-user", role="security_admin",
                event_type="granted", actor_principal_id="admin-user",
                reason_ref="bootstrap:self", event_id="role-event-103",
                event_at=NOW + timedelta(seconds=1),
            )
        with pytest.raises(ValueError, match="not currently granted"):
            await registry.append_role_event(
                principal_id="author-user", role="policy_author",
                event_type="revoked", actor_principal_id="admin-user",
                reason_ref="revoke:absent", event_id="role-event-104",
                event_at=NOW + timedelta(seconds=1),
            )
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_role_registry_detects_hash_chain_tampering():
    store, registry = await _store_with_users()
    try:
        await registry.append_role_event(
            principal_id="reviewer-user", role="btc_policy_reviewer",
            event_type="granted", actor_principal_id="admin-user",
            reason_ref="enrollment:reviewer-01", event_id="role-event-201",
            event_at=NOW,
        )
        await registry.append_role_event(
            principal_id="reviewer-user", role="btc_policy_reviewer",
            event_type="revoked", actor_principal_id="admin-user",
            reason_ref="revoke:reviewer-01", event_id="role-event-202",
            event_at=NOW + timedelta(seconds=1),
        )
        async with store.sessions() as session:
            async with session.begin():
                row = await session.scalar(select(BtcSecurityRoleEvent).where(
                    BtcSecurityRoleEvent.event_id == "role-event-202"
                ))
                row.event_payload = {"previous_event_sha256": "f" * 64
                }
        with pytest.raises(ValueError, match="hash chain"):
            await registry.effective_roles("reviewer-user")
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_role_registry_rejects_naive_caller_timestamps():
    store, registry = await _store_with_users()
    try:
        with pytest.raises(ValueError, match="event_at must be timezone-aware"):
            await registry.append_role_event(
                principal_id="reviewer-user",
                role="btc_policy_reviewer",
                event_type="granted",
                actor_principal_id="admin-user",
                reason_ref="enrollment:naive-time",
                event_id="role-event-naive",
                event_at=datetime(2026, 12, 22, 12, 0),
            )
        assert await registry.effective_roles("reviewer-user") == frozenset()
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_role_registry_fails_closed_for_inactive_or_unknown_principals():
    store, registry = await _store_with_users()
    try:
        async with store.sessions() as session:
            async with session.begin():
                user = await session.get(PortalUser, "reviewer-user")
                user.status = "suspended"
        with pytest.raises(ValueError, match="not active"):
            await registry.effective_roles("reviewer-user")
        with pytest.raises(ValueError, match="not active"):
            await registry.effective_roles("unknown-user")
    finally:
        await store.close()
