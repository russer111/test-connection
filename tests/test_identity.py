from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.identity import (
    ExternalIdentity,
    IdentityRepository,
    PortalUser,
    Tenant,
    TenantMembership,
)
from bot.storage import Base


@pytest.fixture
async def identity_db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    yield sessions
    await engine.dispose()


async def _seed_identity(sessions, *, tenant_status="active", membership_status="active"):
    user_id, tenant_id = str(uuid4()), str(uuid4())
    now = datetime.now(UTC)
    async with sessions() as session:
        async with session.begin():
            session.add(PortalUser(id=user_id, status="active", created_at=now, updated_at=now))
            session.add(Tenant(id=tenant_id, display_name="Test tenant", status=tenant_status, created_at=now))
            session.add(ExternalIdentity(
                id=str(uuid4()), user_id=user_id, issuer="https://issuer.example/",
                subject="subject-123", created_at=now,
            ))
            session.add(TenantMembership(
                id=str(uuid4()), tenant_id=tenant_id, user_id=user_id, role="owner",
                status=membership_status, created_at=now,
            ))
    return user_id, tenant_id


@pytest.mark.asyncio
async def test_resolve_verified_identity_to_active_membership(identity_db):
    user_id, tenant_id = await _seed_identity(identity_db)
    principal = await IdentityRepository(identity_db).resolve_principal(
        verified_issuer="https://issuer.example/",
        verified_subject="subject-123",
        tenant_id=tenant_id,
    )
    assert principal is not None
    assert (principal.user_id, principal.tenant_id, principal.role) == (user_id, tenant_id, "owner")


@pytest.mark.asyncio
async def test_unverified_or_unmapped_identity_fails_closed(identity_db):
    _, tenant_id = await _seed_identity(identity_db)
    repo = IdentityRepository(identity_db)
    assert await repo.resolve_principal(
        verified_issuer="https://attacker.example/",
        verified_subject="subject-123",
        tenant_id=tenant_id,
    ) is None
    assert await repo.resolve_principal(
        verified_issuer="https://issuer.example/",
        verified_subject="unknown",
        tenant_id=tenant_id,
    ) is None
    assert await repo.resolve_principal(
        verified_issuer="https://issuer.example/",
        verified_subject="subject-123",
        tenant_id=str(uuid4()),
    ) is None


@pytest.mark.asyncio
async def test_suspended_membership_or_tenant_is_denied(identity_db):
    _, tenant_id = await _seed_identity(identity_db, membership_status="suspended")
    repo = IdentityRepository(identity_db)
    assert await repo.resolve_principal(
        verified_issuer="https://issuer.example/", verified_subject="subject-123", tenant_id=tenant_id
    ) is None


@pytest.mark.asyncio
async def test_suspended_user_and_tenant_are_denied(identity_db):
    user_id, tenant_id = await _seed_identity(identity_db)
    async with identity_db() as session:
        async with session.begin():
            user = await session.get(PortalUser, user_id)
            user.status = "suspended"
    assert await IdentityRepository(identity_db).resolve_principal(
        verified_issuer="https://issuer.example/", verified_subject="subject-123", tenant_id=tenant_id
    ) is None


@pytest.mark.asyncio
async def test_external_identity_cannot_be_linked_to_two_users(identity_db):
    user_id, _ = await _seed_identity(identity_db)
    now = datetime.now(UTC)
    second_user_id = str(uuid4())
    async with identity_db() as session:
        session.add(PortalUser(id=second_user_id, status="active", created_at=now, updated_at=now))
        await session.commit()
    with pytest.raises(IntegrityError):
        async with identity_db() as session:
            session.add(ExternalIdentity(
                id=str(uuid4()), user_id=second_user_id, issuer="https://issuer.example/",
                subject="subject-123", created_at=now,
            ))
            await session.commit()
    assert user_id



@pytest.mark.asyncio
async def test_suspended_tenant_is_denied(identity_db):
    _, tenant_id = await _seed_identity(identity_db, tenant_status="suspended")
    assert await IdentityRepository(identity_db).resolve_principal(
        verified_issuer="https://issuer.example/", verified_subject="subject-123", tenant_id=tenant_id
    ) is None
