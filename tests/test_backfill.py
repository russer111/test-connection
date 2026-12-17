import pytest

from bot.backfill import backfill_once


class FakeStore:
    def __init__(self):
        self.candles = []
        self.history = []

    async def save_btc_candles(self, candles):
        self.candles.extend(candles)
        return len(candles)

    async def save_pool_history(self, pool, intervals):
        self.history.extend((pool, item) for item in intervals)
        return len(intervals)


class FakeBitcoin:
    async def get_klines(self, interval="1d", limit=365):
        assert interval == "1d"
        return [{"symbol": "BTCUSDT", "interval": interval} for _ in range(limit)]


class FakeThorchain:
    async def get_pool_depth_history(self, pool, interval="day", count=365):
        assert pool == "BTC.BTC"
        assert interval == "day"
        return {"intervals": [{"endTime": "1797465600000"} for _ in range(count)]}


@pytest.mark.asyncio
async def test_backfill_persists_bounded_btc_and_pool_history():
    store = FakeStore()
    result = await backfill_once(store, FakeBitcoin(), FakeThorchain(), days=30)
    assert result == {
        "btc_candles_fetched": 30,
        "btc_candles_saved": 30,
        "pool_buckets_fetched": 30,
        "pool_buckets_saved": 30,
    }
    assert len(store.candles) == 30
    assert len(store.history) == 30


@pytest.mark.asyncio
async def test_backfill_rejects_unbounded_history_requests():
    with pytest.raises(ValueError, match="between 1 and 365"):
        await backfill_once(FakeStore(), FakeBitcoin(), FakeThorchain(), days=400)
