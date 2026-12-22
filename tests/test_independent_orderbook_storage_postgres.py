from __future__ import annotations

import asyncio
import hashlib
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from bot.independent_orderbook_observations import (
    coinbase_exchange_l2_observation,
    kraken_spot_v2_l2_observation,
)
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

        def make_observation(provider: str, instrument: str):
            now = datetime.now(UTC)
            snapshot_digest = hashlib.sha256(
                (suffix + provider + "-snapshot").encode()
            ).hexdigest()
            event_digest = hashlib.sha256(
                (suffix + provider + "-delta").encode()
            ).hexdigest()
            previous_evidence = hashlib.sha256(
                f"{provider}-spot-l2-snapshot-v1:".encode("ascii")
                + bytes.fromhex(snapshot_digest)
            ).hexdigest()
            chain = hashlib.sha256(
                f"{provider}-spot-l2-update-v1:".encode("ascii")
                + bytes.fromhex(previous_evidence) + bytes.fromhex(event_digest)
            ).hexdigest()
            book = ParsedBook(
                provider=provider,
                instrument=instrument,
                event_time=now,
                bids=((Decimal("100.00"), Decimal("2.000")),),
                asks=((Decimal("101.00"), Decimal("3.000")),),
                checksum=974947235 if provider == "kraken_spot" else None,
            )
            sample = BookTransportSample(
                book=book,
                received_at=now + timedelta(milliseconds=10),
                snapshot_received_at=now - timedelta(milliseconds=10),
                raw_payload_sha256=event_digest,
                snapshot_payload_sha256=snapshot_digest,
                previous_evidence_sha256=previous_evidence,
                evidence_chain_sha256=chain,
                update_event_count=1,
            )
            if provider == "coinbase_exchange":
                return coinbase_exchange_l2_observation(sample)
            return kraken_spot_v2_l2_observation(sample)

        coinbase_instrument = f"TST{suffix}-USD"
        kraken_instrument = f"TST{suffix}/USD"
        coinbase_observation = make_observation("coinbase_exchange", coinbase_instrument)
        kraken_observation = make_observation("kraken_spot", kraken_instrument)

        coinbase_ids = await asyncio.gather(*[
            store.save_independent_spot_book_observation(coinbase_observation)
            for _ in range(4)
        ])
        assert len(set(coinbase_ids)) == 1

        kraken_ids = await asyncio.gather(*[
            store.save_independent_spot_book_observation(kraken_observation)
            for _ in range(4)
        ])
        assert len(set(kraken_ids)) == 1
        assert coinbase_ids[0] != kraken_ids[0]

        coinbase_row = await store.get_latest_independent_spot_book_observation(
            "coinbase_exchange", coinbase_instrument
        )
        kraken_row = await store.get_latest_independent_spot_book_observation(
            "kraken_spot", kraken_instrument
        )
        assert isinstance(coinbase_row, IndependentSpotBookObservation)
        assert isinstance(kraken_row, IndependentSpotBookObservation)
        assert coinbase_row.id == coinbase_ids[0]
        assert kraken_row.id == kraken_ids[0]
        assert coinbase_row.sequence_id is None
        assert kraken_row.sequence_id is None
        assert coinbase_row.previous_evidence_sha256 == (
            coinbase_observation.previous_evidence_sha256
        )
        assert kraken_row.previous_evidence_sha256 == (
            kraken_observation.previous_evidence_sha256
        )
        assert coinbase_row.observation_payload["evidence_sha256"] == (
            coinbase_observation.evidence_sha256
        )
        assert kraken_row.observation_payload["evidence_sha256"] == (
            kraken_observation.evidence_sha256
        )
    finally:
        if store is not None:
            await store.engine.dispose()
        elif scoped_engine is not None:
            await scoped_engine.dispose()
        async with admin_engine.begin() as connection:
            await connection.execute(text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        await admin_engine.dispose()
