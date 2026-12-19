from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.identity import ExternalIdentity, IdentityRepository, PortalUser, Tenant, TenantMembership
from bot.sessions import PortalSession, PortalSessionRepository
from bot.storage import Base


@pytest.fixture
async def session_db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    yield sessions
    await engine.dispose()


async def _principal(sessions):
    user_id, tenant_id = str(uuid4()), str(uuid4())
    now = datetime.now(UTC)
    async with sessions() as session:
        async with session.begin():
            session.add(PortalUser(id=user_id, status="active", created_at=now, updated_at=now))
            session.add(Tenant(id=tenant_id, display_name="Private workspace", status="active", created_at=now))
            session.add(ExternalIdentity(
                id=str(uuid4()), user_id=user_id, issuer="https://issuer.example/",
                subject="session-user", created_at=now,
            ))
            session.add(TenantMembership(
                id=str(uuid4()), tenant_id=tenant_id, user_id=user_id,
                role="owner", status="active", created_at=now,
            ))
    return await IdentityRepository(sessions).resolve_principal(
        verified_issuer="https://issuer.example/",
        verified_subject="session-user",
        tenant_id=tenant_id,
    )


@pytest.mark.asyncio
async def test_session_token_is_opaque_hashed_and_resolves_tenant_principal(session_db):
    principal = await _principal(session_db)
    repository = PortalSessionRepository(session_db)
    credentials = await repository.create_session(principal)
    async with session_db() as session:
        stored = await session.get(PortalSession, credentials.session_id)
    assert stored.token_hash != credentials.session_token
    assert stored.csrf_hash != credentials.csrf_token
    assert len(stored.token_hash) == 64
    resolved = await repository.resolve_session(credentials.session_token)
    assert resolved is not None
    assert (resolved.user_id, resolved.tenant_id, resolved.role) == (
        principal.user_id, principal.tenant_id, "owner"
    )
    assert repository.verify_csrf(resolved, credentials.csrf_token)
    assert not repository.verify_csrf(resolved, "x" * 40)


@pytest.mark.asyncio
async def test_session_revocation_and_expiry_fail_closed(session_db):
    principal = await _principal(session_db)
    repository = PortalSessionRepository(session_db)
    credentials = await repository.create_session(principal)
    assert await repository.revoke_session(credentials.session_token)
    assert await repository.resolve_session(credentials.session_token) is None
    assert not await repository.revoke_session(credentials.session_token)

    expired = await repository.create_session(
        principal,
        now=datetime.now(UTC) - timedelta(hours=2),
        ttl=timedelta(minutes=30),
    )
    assert await repository.resolve_session(expired.session_token) is None


@pytest.mark.asyncio
async def test_membership_suspension_invalidates_existing_session(session_db):
    principal = await _principal(session_db)
    repository = PortalSessionRepository(session_db)
    credentials = await repository.create_session(principal)
    async with session_db() as session:
        async with session.begin():
            membership = await session.scalar(
                select(TenantMembership).where(
                    TenantMembership.user_id == principal.user_id,
                    TenantMembership.tenant_id == principal.tenant_id,
                )
            )
            membership.status = "suspended"
    assert await repository.resolve_session(credentials.session_token) is None


@pytest.mark.asyncio
async def test_session_cannot_be_created_for_inactive_membership(session_db):
    principal = await _principal(session_db)
    async with session_db() as session:
        async with session.begin():
            membership = await session.scalar(
                __import__("sqlalchemy").select(TenantMembership).where(
                    TenantMembership.user_id == principal.user_id,
                    TenantMembership.tenant_id == principal.tenant_id,
                )
            )
            membership.status = "revoked"
    with pytest.raises(ValueError, match="active tenant membership"):
        await PortalSessionRepository(session_db).create_session(principal)


@pytest.mark.asyncio
async def test_session_lifetime_is_bounded(session_db):
    principal = await _principal(session_db)
    repository = PortalSessionRepository(session_db)
    with pytest.raises(ValueError):
        await repository.create_session(principal, ttl=timedelta(days=2))
    with pytest.raises(ValueError):
        await repository.create_session(principal, ttl=timedelta(minutes=1))
