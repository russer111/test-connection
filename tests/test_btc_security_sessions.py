from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from bot.btc_security_identity import BtcSecurityIdentityResolver
from bot.btc_security_sessions import BtcAdminSession, BtcAdminSessionRepository
from bot.identity import ExternalIdentity, PortalUser
from bot.storage import MarketStore


@pytest.mark.asyncio
async def test_btc_admin_session_is_hashed_exactly_bound_and_revocable():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    try:
        async with store.sessions() as session:
            async with session.begin():
                session.add(PortalUser(id="btc-admin-user-1", status="active"))
                session.add(ExternalIdentity(
                    id="btc-admin-identity-1",
                    user_id="btc-admin-user-1",
                    issuer="https://idp.example/issuer-a",
                    subject="subject-1",
                ))

        principal = await BtcSecurityIdentityResolver(store.sessions).resolve(
            verified_issuer="https://idp.example/issuer-a",
            verified_subject="subject-1",
        )
        assert principal is not None
        repository = BtcAdminSessionRepository(store.sessions)
        credentials = await repository.create_session(
            principal,
            auth_time=now - timedelta(minutes=1),
            acr="urn:example:phishing-resistant",
            amr=["webauthn"],
            now=now,
        )

        resolved = await repository.resolve_session(credentials.session_token, now=now)
        assert resolved is not None
        assert resolved.principal_id == principal.principal_id
        assert resolved.issuer == principal.issuer
        assert resolved.amr == ("webauthn",)
        assert repository.verify_csrf(resolved, credentials.csrf_token)
        assert not repository.verify_csrf(resolved, "x" * 48)

        async with store.sessions() as session:
            stored = await session.get(BtcAdminSession, credentials.session_id)
            assert stored is not None
            assert stored.token_hash != credentials.session_token
            assert stored.csrf_hash != credentials.csrf_token

        assert await repository.record_step_up(
            credentials.session_token,
            auth_time=now - timedelta(minutes=2),
            acr="urn:example:phishing-resistant",
            amr=["webauthn"],
            now=now,
        )
        stepped_up = await repository.resolve_session(credentials.session_token, now=now)
        assert stepped_up is not None
        # SQLite drops timezone metadata on round-trip; compare normalized UTC instants.
        assert stepped_up.step_up_at.replace(tzinfo=UTC) == now
        assert stepped_up.acr == "urn:example:phishing-resistant"
        assert stepped_up.amr == ("webauthn",)
        with pytest.raises(ValueError, match="no older than 5 minutes"):
            await repository.record_step_up(
                credentials.session_token,
                auth_time=now - timedelta(minutes=6),
                acr="urn:example:phishing-resistant",
                amr=["webauthn"],
                now=now,
            )

        assert await repository.revoke_session(credentials.session_token, now=now)
        assert await repository.resolve_session(credentials.session_token, now=now) is None
        assert not await repository.revoke_session(credentials.session_token, now=now)
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_btc_admin_session_expires_and_rechecks_active_principal():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    try:
        async with store.sessions() as session:
            async with session.begin():
                session.add(PortalUser(id="btc-admin-user-2", status="active"))
                session.add(ExternalIdentity(
                    id="btc-admin-identity-2",
                    user_id="btc-admin-user-2",
                    issuer="https://idp.example",
                    subject="subject-2",
                ))
        principal = await BtcSecurityIdentityResolver(store.sessions).resolve(
            verified_issuer="https://idp.example",
            verified_subject="subject-2",
        )
        assert principal is not None
        repository = BtcAdminSessionRepository(store.sessions)
        credentials = await repository.create_session(
            principal,
            auth_time=now,
            acr="urn:example:baseline",
            amr=["pwd"],
            ttl=timedelta(minutes=5),
            now=now,
        )
        assert await repository.resolve_session(
            credentials.session_token, now=now + timedelta(minutes=5)
        ) is None

        async with store.sessions() as session:
            async with session.begin():
                user = await session.get(PortalUser, "btc-admin-user-2")
                user.status = "suspended"
        assert await repository.resolve_session(
            credentials.session_token, now=now + timedelta(minutes=1)
        ) is None
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_btc_admin_session_requires_exact_active_identity_binding():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    try:
        async with store.sessions() as session:
            async with session.begin():
                session.add(PortalUser(id="btc-admin-user-3", status="active"))
                session.add(ExternalIdentity(
                    id="btc-admin-identity-3",
                    user_id="btc-admin-user-3",
                    issuer="https://idp.example",
                    subject="subject-3",
                ))
        resolver = BtcSecurityIdentityResolver(store.sessions)
        principal = await resolver.resolve(
            verified_issuer="https://idp.example",
            verified_subject="subject-3",
        )
        assert principal is not None
        repository = BtcAdminSessionRepository(store.sessions)
        credentials = await repository.create_session(
            principal,
            auth_time=now,
            acr="urn:example:baseline",
            amr=["pwd"],
            now=now,
        )
        async with store.sessions() as session:
            async with session.begin():
                identity = await session.get(ExternalIdentity, "btc-admin-identity-3")
                await session.delete(identity)
        assert await repository.resolve_session(credentials.session_token, now=now) is None
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_btc_admin_session_rejects_bad_time_and_lifetime():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
    try:
        async with store.sessions() as session:
            async with session.begin():
                session.add(PortalUser(id="btc-admin-user-4", status="active"))
                session.add(ExternalIdentity(
                    id="btc-admin-identity-4",
                    user_id="btc-admin-user-4",
                    issuer="https://idp.example",
                    subject="subject-4",
                ))
        principal = await BtcSecurityIdentityResolver(store.sessions).resolve(
            verified_issuer="https://idp.example",
            verified_subject="subject-4",
        )
        assert principal is not None
        repository = BtcAdminSessionRepository(store.sessions)
        with pytest.raises(ValueError, match="timezone-aware"):
            await repository.create_session(
                principal,
                auth_time=datetime(2026, 12, 22, 11, 0),
                acr="urn:example:baseline",
                amr=["pwd"],
                now=now,
            )
        with pytest.raises(ValueError, match="between 5 minutes and 8 hours"):
            await repository.create_session(
                principal,
                auth_time=now,
                acr="urn:example:baseline",
                amr=["pwd"],
                ttl=timedelta(hours=9),
                now=now,
            )
        with pytest.raises(ValueError, match="future"):
            await repository.create_session(
                principal,
                auth_time=now + timedelta(seconds=1),
                acr="urn:example:baseline",
                amr=["pwd"],
                now=now,
            )
    finally:
        await store.close()
