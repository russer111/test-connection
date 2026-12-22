from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal
import hashlib

import pytest

from bot.independent_orderbook_observations import (
    coinbase_exchange_l2_observation,
    kraken_spot_v2_l2_observation,
)
from bot.independent_orderbook_streams import ParsedBook
from bot.independent_orderbook_transports import BookTransportSample
from bot.market_data_evidence import canonical_payload_sha256
from bot.market_data_sources import SourceLineage
from bot.storage import IndependentSpotBookObservation, MarketStore

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


def _observation(provider: str):
    instrument = "BTC-USD" if provider == "coinbase_exchange" else "BTC/USD"
    checksum = None if provider == "coinbase_exchange" else 974947235
    book = ParsedBook(
        provider=provider,
        instrument=instrument,
        event_time=NOW,
        bids=((Decimal("100.00"), Decimal("2.000")),),
        asks=((Decimal("101.00"), Decimal("3.000")),),
        checksum=checksum,
    )
    snapshot_digest = "b" * 64
    event_digest = "e" * 64
    previous_evidence = hashlib.sha256(
        f"{provider}-spot-l2-snapshot-v1:".encode("ascii")
        + bytes.fromhex(snapshot_digest)
    ).hexdigest()
    chain = hashlib.sha256(
        f"{provider}-spot-l2-update-v1:".encode("ascii")
        + bytes.fromhex(previous_evidence) + bytes.fromhex(event_digest)
    ).hexdigest()
    sample = BookTransportSample(
        book=book,
        received_at=NOW + timedelta(seconds=1),
        snapshot_received_at=NOW - timedelta(seconds=1),
        raw_payload_sha256=event_digest,
        snapshot_payload_sha256=snapshot_digest,
        previous_evidence_sha256=previous_evidence,
        evidence_chain_sha256=chain,
        update_event_count=1,
    )
    if provider == "coinbase_exchange":
        return coinbase_exchange_l2_observation(sample)
    return kraken_spot_v2_l2_observation(sample)


@pytest.mark.asyncio
async def test_independent_spot_l2_storage_is_idempotent_and_provider_isolated():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        coinbase = _observation("coinbase_exchange")
        kraken = _observation("kraken_spot")

        coinbase_id = await store.save_independent_spot_book_observation(coinbase)
        assert await store.save_independent_spot_book_observation(coinbase) == coinbase_id
        kraken_id = await store.save_independent_spot_book_observation(kraken)
        assert kraken_id != coinbase_id

        coinbase_row = await store.get_latest_independent_spot_book_observation(
            "coinbase_exchange", "BTC-USD"
        )
        kraken_row = await store.get_latest_independent_spot_book_observation(
            "kraken_spot", "BTC/USD"
        )
        assert isinstance(coinbase_row, IndependentSpotBookObservation)
        assert isinstance(kraken_row, IndependentSpotBookObservation)
        assert coinbase_row.sequence_id is None
        assert kraken_row.sequence_id is None
        assert coinbase_row.sequence_semantics == "venue_protocol_has_no_monotonic_sequence_cursor"
        assert kraken_row.previous_evidence_sha256 == _observation("kraken_spot").previous_evidence_sha256
        assert coinbase_row.provider_id != kraken_row.provider_id
        assert coinbase_row.observation_payload["endpoint"].endswith("#level2_batch")
        assert kraken_row.observation_payload["endpoint"].endswith("#book")
    finally:
        await store.engine.dispose()


@pytest.mark.asyncio
async def test_independent_spot_l2_storage_rejects_unallowlisted_or_forged_evidence():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        observation = _observation("coinbase_exchange")
        unknown_lineage = SourceLineage(
            provider_id="unknown",
            upstream_ids=("exchange:unknown",),
            instrument=observation.instrument,
            market_type="spot",
            endpoint=observation.lineage.endpoint,
        )
        unknown_seed = hashlib.sha256(
            b"unknown-spot-l2-snapshot-v1:"
            + bytes.fromhex(observation.snapshot_payload_sha256)
        ).hexdigest()
        unknown_chain = hashlib.sha256(
            b"unknown-spot-l2-update-v1:"
            + bytes.fromhex(unknown_seed)
            + bytes.fromhex(observation.raw_payload_sha256)
        ).hexdigest()
        unknown_observation = replace(
            observation,
            lineage=unknown_lineage,
            previous_evidence_sha256=unknown_seed,
            evidence_sha256=unknown_chain,
            evidence_hash_semantics="unknown_spot_l2_snapshot_update_chain_v1",
        )
        with pytest.raises(ValueError, match="not allowlisted"):
            await store.save_independent_spot_book_observation(unknown_observation)

        with pytest.raises(ValueError, match="normalized book digest"):
            await store.save_independent_spot_book_observation(
                replace(observation, normalized_book_sha256="f" * 64)
            )

        with pytest.raises(ValueError, match="lineage or sequence semantics"):
            await store.save_independent_spot_book_observation(
                replace(observation, sequence_id="123")
            )

        with pytest.raises(ValueError, match="lineage or sequence semantics"):
            await store.save_independent_spot_book_observation(
                replace(observation, provider_metadata=(("channel", "ticker"),))
            )
    finally:
        await store.engine.dispose()


@pytest.mark.asyncio
async def test_independent_spot_l2_storage_rejects_conflicting_same_evidence_checkpoint():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        observation = _observation("coinbase_exchange")
        await store.save_independent_spot_book_observation(observation)

        changed_bids = ((Decimal("100.00"), Decimal("9.000")),)
        changed_digest = canonical_payload_sha256({
            "provider_id": "coinbase_exchange",
            "instrument": observation.instrument,
            "bids": [[str(price), str(quantity)] for price, quantity in changed_bids],
            "asks": [[str(price), str(quantity)] for price, quantity in observation.asks],
        })
        conflicting = replace(
            observation,
            bids=changed_bids,
            normalized_book_sha256=changed_digest,
        )
        with pytest.raises(ValueError, match="Conflicting independent Spot L2"):
            await store.save_independent_spot_book_observation(conflicting)
    finally:
        await store.engine.dispose()
