from datetime import UTC, datetime, timedelta

import pytest

from bot.okx_spot_adapter import OKXSpotBTCUSDTAdapter, okx_l2_observation_to_storage_payload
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
    payload = okx_l2_observation_to_storage_payload(typed_observation)

    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        row_id = await store.save_okx_order_book_observation(payload)
        replay_id = await store.save_okx_order_book_observation(payload)
        assert replay_id == row_id
        latest = await store.get_latest_okx_order_book_observation()
        assert latest is not None
        assert latest.id == row_id
        assert latest.provider_id == typed_observation.lineage.provider_id == "okx"
        assert latest.source_id == typed_observation.source_id == "okx_spot_l2"
        assert latest.endpoint == typed_observation.lineage.endpoint == "/ws/v5/public#books"
        assert latest.sequence_id == typed_observation.sequence_id == "987654321"
        assert latest.observation_payload["upstream_ids"] == list(
            typed_observation.lineage.upstream_ids
        ) == ["okx.com"]
        assert latest.observation_payload["raw_payload_sha256"] == (
            typed_observation.raw_payload_sha256
        )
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
