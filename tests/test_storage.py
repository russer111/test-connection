from datetime import UTC, datetime
from decimal import Decimal

import pytest

from bot.storage import MarketStore


@pytest.mark.asyncio
async def test_btc_candles_round_trip_and_upsert():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    candle = {
        "symbol": "BTCUSDT",
        "interval": "1d",
        "open_time": datetime(2026, 12, 16, tzinfo=UTC),
        "close_time": datetime(2026, 12, 16, 23, 59, tzinfo=UTC),
        "open": Decimal("64000"),
        "high": Decimal("66000"),
        "low": Decimal("63500"),
        "close": Decimal("65000"),
        "volume": Decimal("12.5"),
        "quote_volume": Decimal("800000"),
        "trades": 100,
        "source": "test",
    }
    await store.save_btc_candles([candle])
    await store.save_btc_candles([{**candle, "close": Decimal("65100")}])
    rows = await store.get_btc_candles()
    assert len(rows) == 1
    assert rows[0].close == Decimal("65100.0000000000")
    await store.close()


@pytest.mark.asyncio
async def test_thorchain_pool_snapshot_round_trip():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.save_pool_snapshots([{
        "asset": "BTC.BTC",
        "status": "Available",
        "assetDepth": "123456",
        "runeDepth": "789012",
        "assetPriceUSD": "65000",
        "liquidityInUSD": "1000000",
        "volume24h": "250000",
    }])
    rows = await store.get_pool_snapshots("BTC.BTC")
    assert len(rows) == 1
    assert rows[0].asset_depth == Decimal("123456.0000000000")
    await store.close()


@pytest.mark.asyncio
async def test_midgard_historical_depth_buckets_are_persisted_idempotently():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    interval = {
        "startTime": "1797379200000",
        "endTime": "1797465600000",
        "assetDepth": "123456",
        "runeDepth": "789012",
        "assetPriceUSD": "65000",
    }
    await store.save_pool_history("BTC.BTC", [interval])
    await store.save_pool_history("BTC.BTC", [interval])
    rows = await store.get_pool_snapshots("BTC.BTC")
    assert len(rows) == 1
    assert rows[0].asset_price_usd == Decimal("65000.0000000000")
    await store.close()


@pytest.mark.asyncio
async def test_service_heartbeat_tracks_startup_and_success():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.update_service_heartbeat("market_collector", "starting", started=True)
    await store.update_service_heartbeat("market_collector", "healthy", mark_success=True)
    heartbeat = await store.get_service_heartbeat("market_collector")
    assert heartbeat is not None
    assert heartbeat.status == "healthy"
    assert heartbeat.last_success_at is not None
    assert heartbeat.last_heartbeat_at >= heartbeat.started_at
    await store.close()
