from __future__ import annotations

from datetime import date

import pytest
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.ai_hub_ledger import SQLAlchemyUsageLedger
from bot.storage import Base


@pytest.fixture
async def durable_ledger():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    sessions = async_sessionmaker(engine, expire_on_commit=False)
    yield SQLAlchemyUsageLedger(sessions)
    await engine.dispose()


@pytest.mark.asyncio
async def test_durable_ledger_persists_quota_and_tokens(durable_ledger):
    day = date(2026, 12, 19)
    assert await durable_ledger.reserve_request(principal_id="tenant-a", day=day, request_id="r-1", daily_limit=2)
    await durable_ledger.settle_request(principal_id="tenant-a", day=day, request_id="r-1", total_tokens=123)
    snapshot = await durable_ledger.snapshot(principal_id="tenant-a", day=day)
    assert (snapshot.request_count, snapshot.total_tokens) == (1, 123)


@pytest.mark.asyncio
async def test_quota_isolated_per_principal_and_day(durable_ledger):
    day = date(2026, 12, 19)
    assert await durable_ledger.reserve_request(principal_id="tenant-a", day=day, request_id="a-1", daily_limit=1)
    assert not await durable_ledger.reserve_request(principal_id="tenant-a", day=day, request_id="a-2", daily_limit=1)
    assert await durable_ledger.reserve_request(principal_id="tenant-b", day=day, request_id="a-1", daily_limit=1)
    assert await durable_ledger.reserve_request(principal_id="tenant-a", day=date(2026, 12, 20), request_id="a-2", daily_limit=1)


@pytest.mark.asyncio
async def test_request_id_is_idempotent_even_after_failure(durable_ledger):
    day = date(2026, 12, 19)
    assert await durable_ledger.reserve_request(principal_id="tenant-a", day=day, request_id="retry-me", daily_limit=3)
    await durable_ledger.release_request(principal_id="tenant-a", day=day, request_id="retry-me")
    assert not await durable_ledger.reserve_request(principal_id="tenant-a", day=day, request_id="retry-me", daily_limit=3)
    snapshot = await durable_ledger.snapshot(principal_id="tenant-a", day=day)
    assert snapshot.request_count == 1


@pytest.mark.asyncio
async def test_duplicate_settlement_does_not_double_count_tokens(durable_ledger):
    day = date(2026, 12, 19)
    assert await durable_ledger.reserve_request(principal_id="tenant-a", day=day, request_id="r-1", daily_limit=3)
    await durable_ledger.settle_request(principal_id="tenant-a", day=day, request_id="r-1", total_tokens=9)
    await durable_ledger.settle_request(principal_id="tenant-a", day=day, request_id="r-1", total_tokens=9)
    snapshot = await durable_ledger.snapshot(principal_id="tenant-a", day=day)
    assert (snapshot.request_count, snapshot.total_tokens) == (1, 9)


@pytest.mark.asyncio
async def test_concurrent_reservations_cannot_exceed_daily_limit(durable_ledger):
    import asyncio

    day = date(2026, 12, 19)
    results = await asyncio.gather(*[
        durable_ledger.reserve_request(principal_id="tenant-a", day=day, request_id=f"r-{i}", daily_limit=3)
        for i in range(12)
    ])
    assert sum(results) == 3
    snapshot = await durable_ledger.snapshot(principal_id="tenant-a", day=day)
    assert snapshot.request_count == 3
