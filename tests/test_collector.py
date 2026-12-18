from datetime import UTC, datetime

import pytest

from bot.collector import collect_once, parse_orderbook_symbols


class FakeBitcoin:
    async def get_klines(self, symbol="BTCUSDT", interval="1m", limit=3):
        return [{"symbol": symbol, "interval": interval}]


class FakeThorchain:
    async def get_pools(self, status="available"):
        return [{"asset": "BTC.BTC", "status": status, "assetDepth": "10"}]


class FakeStore:
    def __init__(self):
        self.candles = []
        self.pools = []
        self.stablecoins = []

    async def save_btc_candles(self, rows):
        self.candles.extend(rows)
        return len(rows)

    async def save_pool_snapshots(self, rows):
        self.pools.extend(rows)
        return len(rows)

    async def save_stablecoin_prices(self, rows):
        self.stablecoins.extend(rows)
        return len(rows)


@pytest.mark.asyncio
async def test_collect_once_persists_both_market_sources():
    store = FakeStore()
    result = await collect_once(FakeBitcoin(), FakeThorchain(), store)
    assert result["btc_candles"] == 1
    assert result["thorchain_pools"] == 1
    assert result["source_status"] == {"bitcoin": "ok", "thorchain": "ok"}
    assert result["errors"] == []
    assert store.candles[0]["symbol"] == "BTCUSDT"
    assert store.pools[0]["asset"] == "BTC.BTC"


class FakeStablecoins:
    async def get_prices(self, symbols):
        return [
            {
                "symbol": "USDC",
                "name": "USD Coin",
                "price_usd": "1.0001",
                "observed_at": datetime.now(UTC),
                "source": "test",
            }
        ]


@pytest.mark.asyncio
async def test_collect_once_persists_stablecoin_quotes_when_provider_is_enabled():
    store = FakeStore()
    result = await collect_once(
        FakeBitcoin(),
        FakeThorchain(),
        store,
        FakeStablecoins(),
        ["USDC"],
    )
    assert result["stablecoin_prices"] == 1
    assert result["source_status"]["stablecoins"] == "ok"
    assert store.stablecoins[0]["symbol"] == "USDC"


@pytest.mark.asyncio
async def test_collect_once_fetches_configured_portfolio_markets():
    store = FakeStore()
    result = await collect_once(
        FakeBitcoin(),
        FakeThorchain(),
        store,
        binance_symbols=["BTCUSDT", "RUNEUSDT"],
    )
    assert result["btc_candles"] == 1
    assert result["portfolio_candles"] == {"RUNEUSDT": 1}
    assert result["source_status"]["binance_runeusdt"] == "ok"
    assert {row["symbol"] for row in store.candles} == {"BTCUSDT", "RUNEUSDT"}



def test_orderbook_symbol_defaults_include_btc_and_eth():
    assert parse_orderbook_symbols(None) == ["BTCUSDT", "ETHUSDT", "RUNEUSDT"]
    assert parse_orderbook_symbols(" , ") == ["BTCUSDT", "ETHUSDT", "RUNEUSDT"]


def test_orderbook_symbol_parser_normalizes_and_deduplicates():
    assert parse_orderbook_symbols(" btcusdt, ETHUSDT,btcusdt ") == [
        "BTCUSDT",
        "ETHUSDT",
    ]


def test_orderbook_symbol_parser_rejects_malformed_symbols():
    with pytest.raises(ValueError, match="Invalid order-book symbol"):
        parse_orderbook_symbols("BTCUSDT,ETH/USDT")
