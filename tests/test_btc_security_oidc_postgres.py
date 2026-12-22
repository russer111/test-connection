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
