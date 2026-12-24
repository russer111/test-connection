from datetime import UTC, datetime, timedelta

import pytest

from bot.okx_spot_adapter import OKXSpotBTCUSDTAdapter, okx_l2_observation_to_venue_evidence_payload
from bot.storage import MarketStore


NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


def _okx_observation(**overrides):
    value = {
        "schema_version": 1,
        "source_id": "okx_spot_l2",
        "provider_id": "okx",
        "upstream_ids": ["okx.com"],
        "instrument": "BTC-USDT",
        "market_type": "spot",
        "endpoint": "/ws/v5/public#books",
        "base_asset": "BTC",
        "quote_asset": "USDT",
        "event_time": NOW.isoformat(),
        "received_at": (NOW + timedelta(milliseconds=5)).isoformat(),
        "sequence_id": "987654321",
        "bids": [["65000.0", "0.5"], ["64999.0", "1.25"]],
        "asks": [["65001.0", "0.4"], ["65002.0", "1.5"]],
        "raw_payload_sha256": "a" * 64,
    }
    value.update(overrides)
    return value


@pytest.mark.asyncio
async def test_real_okx_adapter_observation_converts_and_persists_without_lineage_rewrite():
    adapter = OKXSpotBTCUSDTAdapter()
    typed_observation = adapter.apply_book_message(
        {
            "arg": {"channel": "books", "instId": "BTC-USDT"},
            "action": "snapshot",
            "data": [{
                "ts": str(int((NOW - timedelta(milliseconds=100)).timestamp() * 1000)),
                "seqId": 987654321,
                "prevSeqId": -1,
                "bids": [["65000.0", "0.5"], ["64999.0", "1.25"]],
                "asks": [["65001.0", "0.4"], ["65002.0", "1.5"]],
                "checksum": 0,
            }],
        },
        received_at=NOW,
    )
    assert typed_observation is not None
    payload = okx_l2_observation_to_venue_evidence_payload(typed_observation)

    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        row_id = await store.save_venue_spot_l2_evidence(payload)
        replay_id = await store.save_venue_spot_l2_evidence(payload)
        assert replay_id == row_id
        rows = await store.get_venue_spot_l2_evidence("BTCUSDT", provider_id="okx_spot")
        assert len(rows) == 1
        latest = rows[0]
        assert latest.id == row_id
        assert latest.provider_id == typed_observation.lineage.provider_id == "okx_spot"
        assert latest.source_id == typed_observation.source_id == "okx_spot_l2"
        assert latest.endpoint_id == "okx_spot_public_ws"
        assert latest.sequence_id == typed_observation.sequence_id == "987654321"
        assert latest.sequence_metadata == {
            "seq_id": 987654321, "prev_seq_id": -1, "action": "snapshot",
        }
        assert latest.upstream_ids == ["exchange:okx"]
        assert latest.observation_payload["bids"][0] == ["65000.0", "0.5"]
    finally:
        await store.close()

@pytest.mark.asyncio
async def test_okx_snapshot_update_chain_and_trade_evidence_use_provider_neutral_store():
    from bot.okx_spot_adapter import (
        okx_l2_observation_to_venue_evidence_payload,
        okx_trade_observation_to_storage_payload,
    )

    adapter = OKXSpotBTCUSDTAdapter(instrument="ETH-USDC")
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        snapshot_message = {
            "arg": {"channel": "books", "instId": "ETH-USDC"},
            "action": "snapshot",
            "data": [{
                "ts": str(int((NOW - timedelta(milliseconds=100)).timestamp() * 1000)),
                "seqId": 100, "prevSeqId": -1,
                "bids": [["3000", "2"]], "asks": [["3001", "3"]],
            }],
        }
        snapshot = adapter.apply_book_message(snapshot_message, received_at=NOW)
        assert snapshot is not None
        first_id = await store.save_venue_spot_l2_evidence(
            okx_l2_observation_to_venue_evidence_payload(snapshot)
        )
        update_message = {
            "arg": {"channel": "books", "instId": "ETH-USDC"},
            "action": "update",
            "data": [{
                "ts": str(int((NOW - timedelta(milliseconds=50)).timestamp() * 1000)),
                "seqId": 101, "prevSeqId": 100,
                "bids": [["3000", "2.5"]], "asks": [],
            }],
        }
        update = adapter.apply_book_message(update_message, received_at=NOW)
        assert update is not None
        second_id = await store.save_venue_spot_l2_evidence(
            okx_l2_observation_to_venue_evidence_payload(update)
        )
        assert second_id != first_id
        book_rows = await store.get_venue_spot_l2_evidence("ETHUSDC", provider_id="okx_spot")
        assert len(book_rows) == 1
        assert book_rows[0].sequence_id == "101"
        assert book_rows[0].sequence_metadata == {
            "seq_id": 101, "prev_seq_id": 100, "action": "update",
        }
        assert book_rows[0].applied_event_count == 1
        assert book_rows[0].previous_evidence_sha256 is not None

        trade_message = {
            "arg": {"channel": "trades", "instId": "ETH-USDC"},
            "data": [{
                "instId": "ETH-USDC", "tradeId": "987", "px": "3000.5",
                "sz": "0.2", "side": "buy", "count": "2", "source": "0",
                "ts": str(int((NOW - timedelta(milliseconds=25)).timestamp() * 1000)),
            }],
        }
        trade = adapter.parse_trade_message(trade_message, received_at=NOW)
        trade_id = await store.save_venue_spot_trade_evidence(
            okx_trade_observation_to_storage_payload(trade)
        )
        rows = await store.get_venue_spot_trade_evidence(
            "ETHUSDC", provider_id="okx_spot", limit_per_provider=5,
        )
        assert len(rows["okx_spot"]) == 1
        assert rows["okx_spot"][0].id == trade_id
        assert rows["okx_spot"][0].venue_trade_id == "987"
        assert rows["okx_spot"][0].trade_payload["count"] == "2"
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_okx_l2_observation_is_persisted_separately_and_idempotently():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        observation = _okx_observation()
        first_id = await store.save_okx_order_book_observation(observation)
        replay_id = await store.save_okx_order_book_observation(observation)
        assert replay_id == first_id
        latest = await store.get_latest_okx_order_book_observation()
        assert latest is not None
        assert latest.id == first_id
        assert latest.provider_id == "okx"
        assert latest.source_id == "okx_spot_l2"
        assert latest.endpoint == "/ws/v5/public#books"
        assert latest.sequence_id == "987654321"
        assert latest.observation_payload["upstream_ids"] == ["okx.com"]
        assert latest.observation_payload["normalized_book_sha256"]
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_okx_l2_rejects_foreign_lineage_and_malformed_books():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        with pytest.raises(ValueError, match="lineage or instrument"):
            await store.save_okx_order_book_observation(
                _okx_observation(provider_id="binance", upstream_ids=["exchange:binance"])
            )
        with pytest.raises(ValueError, match="crossed"):
            await store.save_okx_order_book_observation(
                _okx_observation(asks=[["65000.0", "0.4"]])
            )
        with pytest.raises(ValueError, match="strictly price sorted"):
            await store.save_okx_order_book_observation(
                _okx_observation(bids=[["64999.0", "1"], ["65000.0", "1"]])
            )
        assert await store.get_latest_okx_order_book_observation() is None
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_okx_l2_rejects_conflicting_payload_for_same_sequence():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        await store.save_okx_order_book_observation(_okx_observation())
        with pytest.raises(ValueError, match="Conflicting OKX L2"):
            await store.save_okx_order_book_observation(
                _okx_observation(raw_payload_sha256="b" * 64)
            )
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_okx_l2_rejects_unordered_or_naive_timestamps():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        with pytest.raises(ValueError, match="aware and ordered"):
            await store.save_okx_order_book_observation(
                _okx_observation(received_at=(NOW - timedelta(seconds=1)).isoformat())
            )
        with pytest.raises(ValueError, match="aware and ordered"):
            await store.save_okx_order_book_observation(
                _okx_observation(event_time="2026-12-22T12:00:00")
            )
    finally:
        await store.close()
