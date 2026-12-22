from datetime import UTC, datetime

import pytest

from bot.btc_security_authorization import BtcSecurityAuthorization
from bot.btc_security_storage import BtcSecurityRoleRegistry
from bot.identity import PortalUser
from bot.storage import MarketStore


NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


async def _store():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    async with store.sessions() as session:
        async with session.begin():
            session.add_all([
                PortalUser(id="author-user", status="active"),
                PortalUser(id="reviewer-user", status="active"),
                PortalUser(id="admin-user", status="active"),
            ])
    registry = BtcSecurityRoleRegistry(store.sessions)
    # Test-only bootstrap fixture: production bootstrap remains out-of-band.
    await registry.append_role_event(
        principal_id="admin-user",
        role="security_admin",
        event_type="granted",
        actor_principal_id="author-user",
        reason_ref="test-fixture:bootstrap",
        event_id="fixture-admin-role",
        event_at=NOW,
    )
    return store, BtcSecurityAuthorization(store.sessions), registry


@pytest.mark.asyncio
async def test_authorized_role_change_requires_current_security_admin():
    store, authorization, registry = await _store()
    try:
        result = await authorization.change_role(
            actor_principal_id="admin-user",
            target_principal_id="reviewer-user",
            role="btc_policy_reviewer",
            event_type="granted",
            reason_ref="test:reviewer-enrollment",
            event_id="authorized-reviewer-grant",
            event_at=NOW,
        )
        assert result["status"] == "active"
        assert await registry.effective_roles("reviewer-user") == frozenset({
            "btc_policy_reviewer"
        })
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_role_change_denied_without_security_admin_even_for_active_user():
    store, authorization, registry = await _store()
    try:
        with pytest.raises(PermissionError, match="security_admin"):
            await authorization.change_role(
                actor_principal_id="reviewer-user",
                target_principal_id="author-user",
                role="policy_author",
                event_type="granted",
                reason_ref="test:unauthorized",
                event_id="unauthorized-role-grant",
                event_at=NOW,
            )
        assert await registry.effective_roles("author-user") == frozenset()
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_security_admin_cannot_change_own_role():
    store, authorization, _ = await _store()
    try:
        with pytest.raises(ValueError, match="own BTC security role"):
            await authorization.change_role(
                actor_principal_id="admin-user",
                target_principal_id="admin-user",
                role="security_admin",
                event_type="revoked",
                reason_ref="test:self-revoke",
                event_id="self-revoke",
                event_at=NOW,
            )
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_revoked_security_admin_cannot_mutate_roles():
    store, authorization, registry = await _store()
    try:
        await registry.append_role_event(
            principal_id="admin-user",
            role="security_admin",
            event_type="revoked",
            actor_principal_id="author-user",
            reason_ref="test:admin-revocation",
            event_id="fixture-admin-revoke",
            event_at=NOW,
        )
        with pytest.raises(PermissionError, match="security_admin"):
            await authorization.change_role(
                actor_principal_id="admin-user",
                target_principal_id="reviewer-user",
                role="btc_policy_reviewer",
                event_type="granted",
                reason_ref="test:revoked-admin",
                event_id="revoked-admin-attempt",
                event_at=NOW,
            )
    finally:
        await store.close()
