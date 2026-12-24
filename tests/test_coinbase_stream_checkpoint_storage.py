"""Persistence tests for Coinbase heartbeat cursor evidence."""
from datetime import UTC, datetime, timedelta

import pytest

from bot.storage import MarketStore


def _checkpoint(now, sequence, trade_id, observed_trade_id, confirmed):
    return {
        "provider_id": "coinbase_exchange",
        "instrument": "BTCUSDT",
        "market_type": "spot",
        "endpoint_id": "coinbase_exchange_public_ws",
        "sequence": sequence,
        "last_trade_id": trade_id,
        "observed_trade_id": observed_trade_id,
        "cursor_confirmed": confirmed,
        "received_at": now.isoformat(),
        "persisted_at": (now + timedelta(milliseconds=1)).isoformat(),
        "heartbeat_payload": {
            "type": "heartbeat",
            "product_id": "BTC-USDT",
            "sequence": sequence,
            "last_trade_id": trade_id,
        },
    }


@pytest.mark.asyncio
async def test_coinbase_heartbeat_checkpoint_round_trip_and_hash_chain(tmp_path):
    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'coinbase-heartbeats.db'}")
    await store.initialize()
    try:
        now = datetime.now(UTC)
        first = await store.save_venue_spot_stream_checkpoint(
            _checkpoint(now, 100, 10, 10, True)
        )
        second = await store.save_venue_spot_stream_checkpoint(
            _checkpoint(now + timedelta(seconds=1), 101, 11, 11, True)
        )
        rows = await store.get_venue_spot_stream_checkpoints("BTCUSDT")
        assert [row.id for row in rows] == [second, first]
        assert rows[0].cursor_confirmed is True
        assert rows[0].last_trade_id == rows[0].observed_trade_id == 11
        assert rows[0].previous_evidence_sha256 == rows[1].evidence_sha256
        assert rows[0].raw_payload_sha256
        assert rows[0].evidence_sha256
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_coinbase_heartbeat_checkpoint_rejects_nonadvancing_sequence(tmp_path):
    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'coinbase-heartbeat-sequence.db'}")
    await store.initialize()
    try:
        now = datetime.now(UTC)
        await store.save_venue_spot_stream_checkpoint(
            _checkpoint(now, 100, 10, 10, True)
        )
        with pytest.raises(ValueError, match="sequence must advance"):
            await store.save_venue_spot_stream_checkpoint(
                _checkpoint(now + timedelta(seconds=1), 100, 10, 10, True)
            )
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_coinbase_heartbeat_checkpoint_persists_unconfirmed_gap(tmp_path):
    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'coinbase-heartbeat-gap.db'}")
    await store.initialize()
    try:
        now = datetime.now(UTC)
        row_id = await store.save_venue_spot_stream_checkpoint(
            _checkpoint(now, 101, 12, 10, False)
        )
        rows = await store.get_venue_spot_stream_checkpoints("BTCUSDT")
        assert rows[0].id == row_id
        assert rows[0].cursor_confirmed is False
        assert rows[0].last_trade_id == 12
        assert rows[0].observed_trade_id == 10
    finally:
        await store.close()
