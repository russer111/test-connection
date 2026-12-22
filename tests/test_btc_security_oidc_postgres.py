"""PostgreSQL race coverage for single-use OIDC login transactions."""
import asyncio
import os
import subprocess
from datetime import UTC, datetime, timedelta

import pytest

from bot.btc_security_oidc_transactions import BtcOidcLoginTransactionRepository
from bot.storage import MarketStore


def _migrate(database_url: str) -> None:
    subprocess.run(
        ["alembic", "upgrade", "head"],
        check=True,
        env={**os.environ, "DATABASE_URL": database_url},
    )


@pytest.mark.asyncio
async def test_postgres_concurrent_oidc_transaction_consumption_has_one_winner():
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")
    _migrate(database_url)

    store_a = MarketStore(database_url)
    store_b = MarketStore(database_url)
    key = b"oidc-postgres-race-key-32-bytes!"
    assert len(key) == 32
    await store_a.check_ready()
    await store_b.check_ready()
    try:
        creator = BtcOidcLoginTransactionRepository(
            store_a.sessions, encryption_key=key
        )
        now = datetime.now(UTC)
        started = await creator.create(
            provider_id="postgres-race-idp",
            redirect_uri="https://portal.example/v1/admin/auth/oidc/callback",
            ttl=timedelta(minutes=2),
            now=now,
        )
        repository_a = BtcOidcLoginTransactionRepository(
            store_a.sessions, encryption_key=key
        )
        repository_b = BtcOidcLoginTransactionRepository(
            store_b.sessions, encryption_key=key
        )
        barrier = asyncio.Barrier(2)

        async def consume(repository):
            await barrier.wait()
            return await repository.consume(
                state=started.state,
                browser_binding=started.browser_binding,
                now=now + timedelta(seconds=1),
            )

        outcomes = await asyncio.gather(
            consume(repository_a),
            consume(repository_b),
            return_exceptions=True,
        )
        winners = [item for item in outcomes if item is not None and not isinstance(item, Exception)]
        errors = [item for item in outcomes if isinstance(item, Exception)]
        assert errors == [], repr(outcomes)
        assert len(winners) == 1, repr(outcomes)
        assert winners[0].transaction_id == started.transaction_id
        assert winners[0].pkce_verifier == started.pkce_verifier
        assert await creator.consume(
            state=started.state,
            browser_binding=started.browser_binding,
            now=now + timedelta(seconds=2),
        ) is None
    finally:
        await store_b.close()
        await store_a.close()

@pytest.mark.asyncio
async def test_postgres_oidc_cleanup_deletes_bounded_old_batch_and_preserves_live_rows():
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")
    _migrate(database_url)

    store = MarketStore(database_url)
    key = b"oidc-postgres-cleanup-key-32byte"
    assert len(key) == 32
    await store.check_ready()
    try:
        repository = BtcOidcLoginTransactionRepository(
            store.sessions, encryption_key=key
        )
        now = datetime.now(UTC)
        expired = await repository.create(
            provider_id="postgres-cleanup-idp",
            redirect_uri="https://portal.example/v1/admin/auth/oidc/callback",
            ttl=timedelta(minutes=1),
            now=now - timedelta(hours=3),
        )
        consumed = await repository.create(
            provider_id="postgres-cleanup-idp",
            redirect_uri="https://portal.example/v1/admin/auth/oidc/callback",
            now=now - timedelta(hours=3),
        )
        recent = await repository.create(
            provider_id="postgres-cleanup-idp",
            redirect_uri="https://portal.example/v1/admin/auth/oidc/callback",
            now=now - timedelta(minutes=2),
        )
        active = await repository.create(
            provider_id="postgres-cleanup-idp",
            redirect_uri="https://portal.example/v1/admin/auth/oidc/callback",
            now=now,
        )
        assert await repository.consume(
            state=consumed.state,
            browser_binding=consumed.browser_binding,
            now=now - timedelta(hours=3) + timedelta(minutes=1),
        ) is not None
        assert await repository.consume(
            state=recent.state,
            browser_binding=recent.browser_binding,
            now=now - timedelta(minutes=1, seconds=30),
        ) is not None

        deleted_first = await repository.cleanup(
            now=now, retention=timedelta(hours=1), batch_size=1
        )
        deleted_second = await repository.cleanup(
            now=now, retention=timedelta(hours=1), batch_size=1
        )
        assert deleted_first == 1
        assert deleted_second == 1
        async with store.sessions() as session:
            from sqlalchemy import select
            from bot.btc_security_oidc_transactions import BtcOidcLoginTransaction

            remaining = set((await session.scalars(
                select(BtcOidcLoginTransaction.id)
            )).all())
        assert expired.transaction_id not in remaining
        assert consumed.transaction_id not in remaining
        assert recent.transaction_id in remaining
        assert active.transaction_id in remaining
    finally:
        await store.close()
