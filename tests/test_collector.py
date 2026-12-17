import pytest

from bot.collector import collect_once


class FakeBitcoin:
    async def get_klines(self, interval="1m", limit=3):
        return [{"symbol": "BTCUSDT", "interval": interval}]


class FakeThorchain:
    async def get_pools(self, status="available"):
        return [{"asset": "BTC.BTC", "status": status, "assetDepth": "10"}]


class FakeStore:
    def __init__(self):
        self.candles = []
        self.pools = []

    async def save_btc_candles(self, rows):
        self.candles.extend(rows)
        return len(rows)

    async def save_pool_snapshots(self, rows):
        self.pools.extend(rows)
        return len(rows)


@pytest.mark.asyncio
async def test_collect_once_persists_both_market_sources():
    store = FakeStore()
    result = await collect_once(FakeBitcoin(), FakeThorchain(), store)
    assert result["btc_candles"] == 1\n    assert result["thorchain_pools"] == 1\n    assert result["source_status"] == {"bitcoin": "ok", "thorchain": "ok"}\n    assert result["errors"] == []
    assert store.candles[0]["symbol"] == "BTCUSDT"
    assert store.pools[0]["asset"] == "BTC.BTC"
