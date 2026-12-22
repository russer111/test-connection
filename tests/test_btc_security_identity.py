from __future__ import annotations

import pytest

from bot.identity import ExternalIdentity, PortalUser
from bot.storage import MarketStore
from bot.btc_security_identity import BtcSecurityIdentityResolver


@pytest.mark.asyncio
async def test_resolver_uses_exact_issuer_and_subject_without_tenant_membership():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        async with store.sessions() as session:
            async with session.begin():
                session.add_all([
                    PortalUser(id="btc-principal-a", status="active"),
                    PortalUser(id="btc-principal-b", status="active"),
                    ExternalIdentity(
                        id="identity-a",
                        user_id="btc-principal-a",
                        issuer="https://idp.example/tenant-a",
                        subject="subject-123",
                    ),
                    ExternalIdentity(
                        id="identity-b",
                        user_id="btc-principal-b",
                        issuer="https://idp.example/tenant-b",
                        subject="subject-123",
                    ),
                ])

        resolver = BtcSecurityIdentityResolver(store.sessions)
        first = await resolver.resolve(
            verified_issuer="https://idp.example/tenant-a",
            verified_subject="subject-123",
        )
        second = await resolver.resolve(
            verified_issuer="https://idp.example/tenant-b",
            verified_subject="subject-123",
        )
        assert first is not None
        assert first.principal_id == "btc-principal-a"
        assert second is not None
        assert second.principal_id == "btc-principal-b"
        assert first.issuer != second.issuer
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_resolver_rejects_unknown_identity_without_auto_provisioning():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        resolver = BtcSecurityIdentityResolver(store.sessions)
        result = await resolver.resolve(
            verified_issuer="https://unknown.example",
            verified_subject="unknown-subject",
        )
        assert result is None
        async with store.sessions() as session:
            assert await session.get(PortalUser, "unknown-subject") is None
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_resolver_rejects_suspended_principal():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        async with store.sessions() as session:
            async with session.begin():
                session.add(PortalUser(id="suspended-principal", status="suspended"))
                session.add(ExternalIdentity(
                    id="suspended-identity",
                    user_id="suspended-principal",
                    issuer="https://idp.example",
                    subject="suspended-subject",
                ))

        resolver = BtcSecurityIdentityResolver(store.sessions)
        result = await resolver.resolve(
            verified_issuer="https://idp.example",
            verified_subject="suspended-subject",
        )
        assert result is None
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_resolver_rejects_noncanonical_or_invalid_identity_input():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        resolver = BtcSecurityIdentityResolver(store.sessions)
        assert await resolver.resolve(
            verified_issuer=" https://idp.example",
            verified_subject="subject",
        ) is None
        assert await resolver.resolve(
            verified_issuer="https://idp.example",
            verified_subject="subject ",
        ) is None
        assert await resolver.resolve(
            verified_issuer="",
            verified_subject="subject",
        ) is None
    finally:
        await store.close()
