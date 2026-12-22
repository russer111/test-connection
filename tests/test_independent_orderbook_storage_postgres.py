from __future__ import annotations

import hashlib
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.independent_orderbook_observations import coinbase_exchange_l2_observation
from bot.independent_orderbook_streams import ParsedBook
from bot.independent_orderbook_transports import BookTransportSample
from bot.storage import IndependentSpotBookObservation, MarketStore

DATABASE_URL = os.getenv("TEST_DATABASE_URL")


@pytest.mark.asyncio
async def test_postgres_independent_spot_l2_persistence_and_idempotency():
    if not DATABASE_URL:
        pytest.skip("TEST_DATABASE_URL is not configured")

    url = DATABASE_URL
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)

    schema = "ind_l2_" + uuid4().hex
    admin_engine = create_async_engine(url, pool_pre_ping=True)
    scoped_engine = None
    store = None
    try:
        async with admin_engine.begin() as connection:
            await connection.execute(text(f'CREATE SCHEMA "{schema}"'))

        scoped_engine = create_async_engine(
            url,
            pool_pre_ping=True,
            connect_args={"server_settings": {"search_path": schema}},
        )
        async with scoped_engine.begin() as connection:
            await connection.run_sync(IndependentSpotBookObservation.__table__.create)

        store = MarketStore(url)
        await store.engine.dispose()
        store.engine = scoped_engine
        store.sessions = async_sessionmaker(scoped_engine, expire_on_commit=False)

        suffix = uuid4().hex[:8].upper()
        instrument = f"TST{suffix}-USD"
        now = datetime.now(UTC)
        snapshot_digest = hashlib.sha256((suffix + "-snapshot").encode()).hexdigest()
        event_digest = hashlib.sha256((suffix + "-delta").encode()).hexdigest()
        chain = hashlib.sha256(
            b"coinbase_exchange-spot-l2-snapshot-v1:"
            + bytes.fromhex(snapshot_digest)
        ).hexdigest()
        chain = hashlib.sha256(
            b"coinbase_exchange-spot-l2-update-v1:"
            + bytes.fromhex(chain) + bytes.fromhex(event_digest)
        ).hexdigest()
        book = ParsedBook(
            provider="coinbase_exchange",
            instrument=instrument,
            event_time=now,
            bids=((__import__("decimal").Decimal("100.00"), __import__("decimal").Decimal("2.000")),),
            asks=((__import__("decimal").Decimal("101.00"), __import__("decimal").Decimal("3.000")),),
        )
        sample = BookTransportSample(
            book=book,
            received_at=now + timedelta(milliseconds=10),
            snapshot_received_at=now - timedelta(milliseconds=10),
            raw_payload_sha256=event_digest,
            snapshot_payload_sha256=snapshot_digest,
            event_payload_sha256=(event_digest,),
            evidence_chain_sha256=chain,
            update_event_count=1,
        )
        observation = coinbase_exchange_l2_observation(sample)

        first_id = await store.save_independent_spot_book_observation(observation)
        second_id = await store.save_independent_spot_book_observation(observation)
        assert first_id == second_id

        row = await store.get_latest_independent_spot_book_observation(
            "coinbase_exchange", instrument
        )
        assert isinstance(row, IndependentSpotBookObservation)
        assert row.id == first_id
        assert row.sequence_id is None
        assert row.event_payload_sha256 == [event_digest]
        assert row.observation_payload["evidence_sha256"] == chain
    finally:
        if store is not None:
            await store.engine.dispose()
        elif scoped_engine is not None:
            await scoped_engine.dispose()
        async with admin_engine.begin() as connection:
            await connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        await admin_engine.dispose()
