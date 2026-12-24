import asyncio
from datetime import UTC, datetime

import pytest

from bot.collector import (
    collect_once,
    bybit_spot_collector_enabled,
    parse_bybit_spot_markets,
    okx_spot_collector_enabled,
    parse_okx_spot_markets,
    run_okx_spot_market_collector,
    coinbase_exchange_spot_collector_enabled,
    parse_coinbase_exchange_spot_markets,
    parse_orderbook_symbols,
    run_bybit_spot_market_collector,
    parse_trade_flow_symbols,
    run_aggregate_trade_symbol,
    run_order_book_symbol,
)
from bot.trade_flow import normalize_aggregate_trade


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

    async def get_latest_btc_candle(self, symbol="BTCUSDT", interval="1m"):
        return None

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



def test_trade_flow_symbol_parser_defaults_and_normalizes():
    assert parse_trade_flow_symbols(None) == ["BTCUSDT", "ETHUSDT", "RUNEUSDT"]
    assert parse_trade_flow_symbols(" btcusdt, ETHUSDT,btcusdt ") == ["BTCUSDT", "ETHUSDT"]


def test_trade_flow_symbol_parser_rejects_malformed_symbols():
    with pytest.raises(ValueError, match="Invalid trade-flow symbol"):
        parse_trade_flow_symbols("BTCUSDT,ETH/USDT")


@pytest.mark.asyncio
async def test_aggregate_trade_collector_flushes_queued_trade_on_cancellation():
    class FakeStore:
        def __init__(self):
            self.saved = []
            self.venue_saved = []
            self.heartbeats = []

        async def get_latest_aggregate_trade_id(self, symbol):
            assert symbol == "BTCUSDT"
            return 0

        async def save_aggregate_trades(self, trades):
            self.saved.extend(trades)
            return len(trades)

        async def save_venue_spot_trade_evidence(self, trade):
            self.venue_saved.append(trade)
            return len(self.venue_saved)

        async def update_service_heartbeat(self, service_name, status, **kwargs):
            self.heartbeats.append((service_name, status, kwargs))

    class OneTradeThenCancel:
        async def run_once(self, symbol, on_trade, *, on_connected=None):
            if on_connected is not None:
                await on_connected()
            trade = normalize_aggregate_trade({
                "e": "aggTrade",
                "E": 1000,
                "s": symbol,
                "a": 1,
                "p": "100",
                "q": "2",
                "T": 1000,
                "m": False,
            })
            await on_trade(trade)
            raise asyncio.CancelledError

    store = FakeStore()
    with pytest.raises(asyncio.CancelledError):
        await run_aggregate_trade_symbol(
            "BTCUSDT",
            OneTradeThenCancel(),
            store,
            batch_size=1,
            flush_interval_seconds=0.01,
        )
    assert len(store.saved) == 1
    assert store.saved[0].symbol == "BTCUSDT"
    assert len(store.venue_saved) == 1
    assert store.venue_saved[0]["provider_id"] == "binance"
    assert store.venue_saved[0]["source_id"] == "binance_spot_trades"
    assert store.venue_saved[0]["venue_trade_id"] == "1"
    assert store.venue_saved[0]["endpoint_id"] == "binance_spot_ws_aggtrade"
    # A single trade cannot prove continuity; the collector must remain warming up.
    assert any(status == "starting" for _, status, _ in store.heartbeats)
    assert not any(status == "healthy" for _, status, _ in store.heartbeats)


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



@pytest.mark.asyncio
async def test_aggregate_trade_collector_rebaselines_after_restart_and_detects_live_gap():
    class FakeStore:
        def __init__(self):
            self.heartbeats = []

        async def get_latest_aggregate_trade_id(self, symbol):
            return None

        async def save_aggregate_trades(self, trades):
            return len(trades)

        async def save_venue_spot_trade_evidence(self, trade):

            return 1


        async def update_service_heartbeat(self, service_name, status, **kwargs):
            self.heartbeats.append((status, kwargs))

    class GapThenCancel:
        async def run_once(self, symbol, on_trade, *, on_connected=None):
            if on_connected is not None:
                await on_connected()
            for trade_id in (11, 12, 14):
                await on_trade(normalize_aggregate_trade({
                    "e": "aggTrade",
                    "E": 1000 + trade_id,
                    "s": symbol,
                    "a": trade_id,
                    "p": "100",
                    "q": "1",
                    "T": 1000 + trade_id,
                    "m": False,
                }))
                if trade_id == 12:
                    # Allow the writer to persist the contiguous prefix before the gap.
                    await asyncio.sleep(0.02)
            raise asyncio.CancelledError

    store = FakeStore()
    with pytest.raises(asyncio.CancelledError):
        await run_aggregate_trade_symbol(
            "BTCUSDT",
            GapThenCancel(),
            store,
            batch_size=1,
            flush_interval_seconds=0.01,
        )
    assert any(status == "healthy" for status, _ in store.heartbeats)
    assert any(
        status == "degraded" and "gaps=1" in (kwargs.get("last_error") or "")
        for status, kwargs in store.heartbeats
    )


def _candle_at(minute: int, interval: str = "1m") -> dict:
    open_time = datetime(2026, 12, 18, 12, minute, tzinfo=UTC)
    return {
        "symbol": "BTCUSDT",
        "interval": interval,
        "open_time": open_time,
        "close_time": open_time.replace(second=59, microsecond=999000),
        "open": "100",
        "high": "101",
        "low": "99",
        "close": "100",
        "volume": "1",
    }


@pytest.mark.asyncio
async def test_collect_once_marks_gap_from_last_persisted_candle_degraded():
    class GapBitcoin(FakeBitcoin):
        async def get_klines(self, symbol="BTCUSDT", interval="1m", limit=3):
            return [_candle_at(2), _candle_at(3), _candle_at(4)]

    class StoreWithPrevious(FakeStore):
        async def get_latest_btc_candle(self, symbol="BTCUSDT", interval="1m"):
            return type("PersistedCandle", (), {
                "open_time": _candle_at(0)["open_time"],
                "interval": "1m",
            })()

    store = StoreWithPrevious()
    result = await collect_once(GapBitcoin(), FakeThorchain(), store)
    assert result["source_status"]["bitcoin"] == "degraded"
    assert result["errors"] == [
        "btcusdt: kline_gaps=1",
        "btcusdt: kline_recovery_failed=TypeError",
    ]


@pytest.mark.asyncio
async def test_collect_once_accepts_contiguous_overlap_with_persisted_candle():
    class OverlapBitcoin(FakeBitcoin):
        async def get_klines(self, symbol="BTCUSDT", interval="1m", limit=3):
            return [_candle_at(0), _candle_at(1), _candle_at(2)]

    class StoreWithPrevious(FakeStore):
        async def get_latest_btc_candle(self, symbol="BTCUSDT", interval="1m"):
            # SQLite may return a naive datetime; it is interpreted as UTC.
            return type("PersistedCandle", (), {
                "open_time": _candle_at(1)["open_time"].replace(tzinfo=None),
                "interval": "1m",
            })()

    result = await collect_once(OverlapBitcoin(), FakeThorchain(), StoreWithPrevious())
    assert result["source_status"]["bitcoin"] == "ok"
    assert result["errors"] == []


@pytest.mark.asyncio
async def test_collect_once_rejects_stale_candle_batch_behind_persisted_data():
    class StaleBitcoin(FakeBitcoin):
        async def get_klines(self, symbol="BTCUSDT", interval="1m", limit=3):
            return [_candle_at(0), _candle_at(1)]

    class StoreWithPrevious(FakeStore):
        async def get_latest_btc_candle(self, symbol="BTCUSDT", interval="1m"):
            return type("PersistedCandle", (), {
                "open_time": _candle_at(2)["open_time"],
                "interval": "1m",
            })()

    result = await collect_once(StaleBitcoin(), FakeThorchain(), StoreWithPrevious())
    assert result["source_status"]["bitcoin"] == "error"
    assert any("older than persisted data" in error for error in result["errors"])


@pytest.mark.asyncio
async def test_aggregate_trade_collector_backfills_persisted_gap_before_live_events():
    base_ms = int(datetime.now(UTC).timestamp() * 1000) - 3_000

    class RecoveryStore:
        def __init__(self):
            self.latest_id = 10
            self.saved = []
            self.heartbeats = []
        async def get_latest_aggregate_trade_id(self, symbol):
            assert symbol == "BTCUSDT"
            return self.latest_id
        async def save_aggregate_trades(self, trades):
            self.saved.extend(trades)
            self.latest_id = max(item.aggregate_trade_id for item in trades)
            return len(trades)
        async def save_venue_spot_trade_evidence(self, trade):
            return 1

        async def update_service_heartbeat(self, service_name, status, **kwargs):
            self.heartbeats.append((status, kwargs))

    class HistoryClient:
        async def get_aggregate_trades(self, symbol, from_id, limit):
            assert (symbol, from_id, limit) == ("BTCUSDT", 11, 1000)
            return [
                {"a": 11, "p": "100", "q": "1", "T": base_ms + 1000, "m": False},
                {"a": 12, "p": "101", "q": "1", "T": base_ms + 2000, "m": True},
            ]

    class LiveThenCancel:
        async def run_once(self, symbol, on_trade, *, on_connected=None):
            high_water = await on_connected() if on_connected is not None else None
            assert high_water == 12
            await on_trade(normalize_aggregate_trade({
                "e": "aggTrade", "E": base_ms + 3000, "s": symbol, "a": 13,
                "p": "102", "q": "1", "T": base_ms + 3000, "m": False,
            }))
            raise asyncio.CancelledError

    store = RecoveryStore()
    with pytest.raises(asyncio.CancelledError):
        await run_aggregate_trade_symbol(
            "BTCUSDT", LiveThenCancel(), store,
            batch_size=1, flush_interval_seconds=0.01,
            history_client=HistoryClient(),
        )
    assert [item.aggregate_trade_id for item in store.saved] == [11, 12, 13]
    assert [item.source for item in store.saved[:2]] == [
        "binance_spot_aggtrade_rest", "binance_spot_aggtrade_rest"
    ]



@pytest.mark.asyncio
async def test_aggregate_trade_recovery_paginates_full_pages_and_delivers_live_tail():
    base_ms = int(datetime.now(UTC).timestamp() * 1000) - 3_000

    class RecoveryStore:
        def __init__(self):
            self.latest_id = 10
            self.saved = []
            self.heartbeats = []
        async def get_latest_aggregate_trade_id(self, symbol):
            return self.latest_id
        async def save_aggregate_trades(self, trades):
            self.saved.extend(trades)
            self.latest_id = max(item.aggregate_trade_id for item in trades)
            return len(trades)
        async def save_venue_spot_trade_evidence(self, trade):
            return 1

        async def update_service_heartbeat(self, service_name, status, **kwargs):
            self.heartbeats.append((status, kwargs))

    class HistoryClient:
        def __init__(self):
            self.calls = []
        async def get_aggregate_trades(self, symbol, from_id, limit):
            self.calls.append((symbol, from_id, limit))
            end = min(from_id + limit, 1013)
            return [
                {"a": trade_id, "p": "100", "q": "1",
                 "T": base_ms + trade_id, "m": False}
                for trade_id in range(from_id, end)
            ]

    class LiveTail:
        async def run_once(self, symbol, on_trade, *, on_connected=None):
            high_water = await on_connected()
            assert high_water == 1012
            for trade_id in (1013, 1014):
                await on_trade(normalize_aggregate_trade({
                    "e": "aggTrade", "E": base_ms + 2_000 + trade_id, "s": symbol,
                    "a": trade_id, "p": "100", "q": "1",
                    "T": base_ms + 2_000 + trade_id, "m": False,
                }))
            # Keep the mock WebSocket active until the writer has persisted
            # the recovered history and live tail, then assert the healthy
            # transition before simulating a disconnect.
            for _ in range(200):
                if any(status == "healthy" for status, _ in store.heartbeats):
                    break
                await asyncio.sleep(0.01)
            assert any(status == "healthy" for status, _ in store.heartbeats)
            raise asyncio.CancelledError

    store = RecoveryStore()
    history = HistoryClient()
    with pytest.raises(asyncio.CancelledError):
        await run_aggregate_trade_symbol(
            "BTCUSDT", LiveTail(), store,
            batch_size=2000, flush_interval_seconds=0.01,
            history_client=history,
        )

    assert history.calls == [
        ("BTCUSDT", 11, 1000),
        ("BTCUSDT", 1011, 1000),
    ]
    assert [item.aggregate_trade_id for item in store.saved] == list(range(11, 1015))
    assert all(item.source == "binance_spot_aggtrade_rest" for item in store.saved[:1002])
    assert [item.source for item in store.saved[-2:]] == [
        "binance_spot_aggtrade", "binance_spot_aggtrade"
    ]
    assert any(status == "healthy" for status, _ in store.heartbeats)


@pytest.mark.parametrize("live_count", [0, 1])
@pytest.mark.asyncio
async def test_aggregate_trade_rest_backfill_alone_does_not_mark_live_heartbeat_healthy(live_count):
    base_ms = int(datetime.now(UTC).timestamp() * 1000) - 3_000

    class RecoveryStore:
        def __init__(self):
            self.heartbeats = []
        async def get_latest_aggregate_trade_id(self, symbol):
            return 10
        async def save_aggregate_trades(self, trades):
            return len(trades)
        async def save_venue_spot_trade_evidence(self, trade):
            return 1

        async def update_service_heartbeat(self, service_name, status, **kwargs):
            self.heartbeats.append((status, kwargs))

    class HistoryClient:
        async def get_aggregate_trades(self, symbol, from_id, limit):
            return [
                {"a": 11, "p": "100", "q": "1", "T": base_ms + 1000, "m": False},
                {"a": 12, "p": "101", "q": "1", "T": base_ms + 2000, "m": True},
            ]

    class StopAfterRecovery:
        async def run_once(self, symbol, on_trade, *, on_connected=None):
            await on_connected()
            for trade_id in range(13, 13 + live_count):
                await on_trade(normalize_aggregate_trade({
                    "e": "aggTrade", "E": base_ms + 3000 + trade_id, "s": symbol,
                    "a": trade_id, "p": "102", "q": "1",
                    "T": base_ms + 3000 + trade_id, "m": False,
                }))
            raise asyncio.CancelledError

    store = RecoveryStore()
    with pytest.raises(asyncio.CancelledError):
        await run_aggregate_trade_symbol(
            "BTCUSDT", StopAfterRecovery(), store,
            batch_size=1, flush_interval_seconds=0.01,
            history_client=HistoryClient(),
        )
    assert store.heartbeats
    assert all(status != "healthy" for status, _ in store.heartbeats)
    assert any(
        kwargs.get("last_error") == "awaiting_two_live_websocket_events"
        for _, kwargs in store.heartbeats
    )


@pytest.mark.asyncio
async def test_aggregate_trade_pending_batch_cannot_restore_healthy_after_disconnect():
    class RecoveryStore:
        def __init__(self):
            self.heartbeats = []
        async def get_latest_aggregate_trade_id(self, symbol):
            return 10
        async def save_aggregate_trades(self, trades):
            return len(trades)
        async def save_venue_spot_trade_evidence(self, trade):
            return 1

        async def update_service_heartbeat(self, service_name, status, **kwargs):
            self.heartbeats.append((status, kwargs))
            if status == "degraded" and kwargs.get("last_error", "").startswith("RuntimeError:"):
                raise asyncio.CancelledError

    class HistoryClient:
        async def get_aggregate_trades(self, symbol, from_id, limit):
            return []

    class DisconnectAfterTwoLiveEvents:
        async def run_once(self, symbol, on_trade, *, on_connected=None):
            await on_connected()
            for trade_id in (11, 12):
                await on_trade(normalize_aggregate_trade({
                    "e": "aggTrade", "E": 3000 + trade_id, "s": symbol,
                    "a": trade_id, "p": "102", "q": "1",
                    "T": 3000 + trade_id, "m": False,
                }))
            raise RuntimeError("websocket disconnected")

    store = RecoveryStore()
    with pytest.raises(asyncio.CancelledError):
        await run_aggregate_trade_symbol(
            "BTCUSDT", DisconnectAfterTwoLiveEvents(), store,
            batch_size=100, flush_interval_seconds=60,
            history_client=HistoryClient(),
        )
    assert store.heartbeats
    assert all(status != "healthy" for status, _ in store.heartbeats)
    assert store.heartbeats[-1][0] == "degraded"
    assert store.heartbeats[-1][1]["last_error"] == "aggregate_trade_websocket_disconnected"


@pytest.mark.asyncio
async def test_aggregate_trade_recovery_fails_closed_on_rest_id_gap():
    class RecoveryStore:
        async def get_latest_aggregate_trade_id(self, symbol):
            return 10
        async def save_aggregate_trades(self, trades):
            pytest.fail("No rows may be persisted after an invalid REST recovery page")
        async def save_venue_spot_trade_evidence(self, trade):
            return 1

        async def update_service_heartbeat(self, service_name, status, **kwargs):
            pass

    class HistoryClient:
        async def get_aggregate_trades(self, symbol, from_id, limit):
            return [{"a": 12, "p": "100", "q": "1", "T": 1000, "m": False}]

    class CaptureRecoveryError:
        def __init__(self):
            self.error = None
        async def run_once(self, symbol, on_trade, *, on_connected=None):
            try:
                await on_connected()
            except Exception as exc:
                self.error = exc
                raise asyncio.CancelledError

    stream = CaptureRecoveryError()
    with pytest.raises(asyncio.CancelledError):
        await run_aggregate_trade_symbol(
            "BTCUSDT", stream, RecoveryStore(),
            batch_size=1, flush_interval_seconds=0.01,
            history_client=HistoryClient(),
        )
    assert stream.error is not None
    assert "REST recovery sequence mismatch: expected 11, received 12" in str(stream.error)



@pytest.mark.asyncio
async def test_collect_once_recovers_exact_missing_minute_at_persisted_boundary():
    class RecoveringBitcoin(FakeBitcoin):
        def __init__(self):
            self.calls = []

        async def get_klines(
            self, symbol="BTCUSDT", interval="1m", limit=3, *,
            start_time=None, end_time=None,
        ):
            self.calls.append((limit, start_time, end_time))
            if start_time is None:
                return [_candle_at(2), _candle_at(3), _candle_at(4)]
            assert limit == 1
            assert start_time == _candle_at(1)["open_time"]
            assert end_time == _candle_at(1)["close_time"]
            return [_candle_at(1)]

    class StoreWithPrevious(FakeStore):
        async def get_latest_btc_candle(self, symbol="BTCUSDT", interval="1m"):
            return type("PersistedCandle", (), {
                "open_time": _candle_at(0)["open_time"],
                "interval": "1m",
            })()

    bitcoin = RecoveringBitcoin()
    store = StoreWithPrevious()
    result = await collect_once(bitcoin, FakeThorchain(), store)
    assert result["source_status"]["bitcoin"] == "ok"
    assert result["errors"] == []
    assert [row["open_time"] for row in store.candles] == [
        _candle_at(minute)["open_time"] for minute in (1, 2, 3, 4)
    ]
    assert len(bitcoin.calls) == 2


@pytest.mark.asyncio
async def test_collect_once_keeps_gap_degraded_when_targeted_recovery_is_incomplete():
    class IncompleteRecoveryBitcoin(FakeBitcoin):
        async def get_klines(
            self, symbol="BTCUSDT", interval="1m", limit=3, *,
            start_time=None, end_time=None,
        ):
            if start_time is not None:
                return []
            return [_candle_at(2), _candle_at(3), _candle_at(4)]

    class StoreWithPrevious(FakeStore):
        async def get_latest_btc_candle(self, symbol="BTCUSDT", interval="1m"):
            return type("PersistedCandle", (), {
                "open_time": _candle_at(0)["open_time"],
                "interval": "1m",
            })()

    store = StoreWithPrevious()
    result = await collect_once(IncompleteRecoveryBitcoin(), FakeThorchain(), store)
    assert result["source_status"]["bitcoin"] == "degraded"
    assert result["errors"] == [
        "btcusdt: kline_gaps=1",
        "btcusdt: kline_recovery_failed=ValueError",
    ]
    assert [row["open_time"] for row in store.candles] == [
        _candle_at(minute)["open_time"] for minute in (2, 3, 4)
    ]



@pytest.mark.asyncio
async def test_collect_once_does_not_mark_empty_candle_batch_healthy():
    class EmptyBitcoin(FakeBitcoin):
        async def get_klines(self, symbol="BTCUSDT", interval="1m", limit=3):
            return []

    result = await collect_once(EmptyBitcoin(), FakeThorchain(), FakeStore())

    assert result["source_status"]["bitcoin"] == "error"
    assert result["btc_candles"] == 0
    assert any("ValueError: Binance returned no klines" in error for error in result["errors"])


@pytest.mark.asyncio
async def test_orderbook_collector_preserves_ws_receive_time_and_distinct_evidence_hashes():
    received_at = datetime(2026, 12, 21, 12, 0, 1, tzinfo=UTC).isoformat()
    snapshot_received_at = datetime(2026, 12, 21, 12, 0, 0, tzinfo=UTC).isoformat()
    sampled_at = datetime(2026, 12, 21, 12, 0, 2, tzinfo=UTC).isoformat()
    bridge_digest = "a" * 64
    snapshot_digest = "b" * 64
    latest_event_digest = "c" * 64

    class FakeStore:
        def __init__(self):
            self.samples = []
            self.heartbeats = []

        async def save_venue_spot_l2_evidence(self, evidence):
            self.venue_evidence = getattr(self, "venue_evidence", [])
            self.venue_evidence.append(evidence)

        async def save_order_book_sample(self, symbol, payload):
            self.samples.append((symbol, payload))

        async def save_venue_spot_trade_evidence(self, trade):

            return 1


        async def update_service_heartbeat(self, service_name, status, **kwargs):
            self.heartbeats.append((service_name, status, kwargs))

        async def prune_order_book_samples(self, retention_days):
            return 0

    class OneSampleThenCancel:
        async def run_once(self, symbol, on_sample, *, sample_interval_seconds):
            await on_sample({
                "symbol": symbol,
                "sampled_at": sampled_at,
                "lastUpdateId": 101,
                "event_time_ms": 1_797_854_400_000,
                "sequence_status": "synchronised",
                "bids": [["100", "2"], ["99", "4"]],
                "asks": [["101", "3"], ["102", "5"]],
                "snapshot_received_at": snapshot_received_at,
                "snapshot_payload_sha256": snapshot_digest,
                "latest_update_received_at": received_at,
                "latest_update_payload_sha256": latest_event_digest,
                "bridge_evidence_sha256": bridge_digest,
                "bridge_previous_evidence_sha256": "b" * 64,
                "bridge_event_payload_sha256": [latest_event_digest],
                "normalized_book_sha256": "f" * 64,
                "bridge_snapshot_update_id": 100,
                "bridge_first_update_id": 101,
                "bridge_latest_update_id": 101,
                "bridge_applied_event_count": 1,
            })
            raise asyncio.CancelledError

    store = FakeStore()
    with pytest.raises(asyncio.CancelledError):
        await run_order_book_symbol(
            "BTCUSDT", OneSampleThenCancel(), store, sample_interval_seconds=0.01
        )

    assert len(store.samples) == 1
    assert store.venue_evidence[0]["received_at"] == datetime.fromisoformat(sampled_at)
    symbol, payload = store.samples[0]
    provenance = payload["evidence_provenance"]
    assert symbol == "BTCUSDT"
    assert provenance["schema_version"] == 2
    assert provenance["received_at"] == received_at
    assert provenance["snapshot_received_at"] == snapshot_received_at
    assert provenance["payload_sha256"] == bridge_digest
    assert provenance["payload_hash_semantics"] == (
        "binance_spot_l2_snapshot_ws_event_chain_normalized_book_checkpoint_v3"
    )
    assert provenance["snapshot_payload_sha256"] == snapshot_digest
    assert provenance["snapshot_payload_hash_semantics"] == "canonical_json_response_object_v1"
    assert provenance["latest_update_payload_sha256"] == latest_event_digest
    assert provenance["normalized_sample_sha256"] != bridge_digest
    assert provenance["bridge_applied_event_count"] == 1
    observation = payload["l2_observation"]
    assert observation["schema_version"] == 2
    assert observation["source_id"] == "binance_spot_l2"
    assert observation["provider_id"] == "binance"
    assert observation["upstream_ids"] == ["exchange:binance"]
    assert observation["instrument"] == "BTCUSDT"
    assert observation["base_asset"] == "BTC"
    assert observation["quote_asset"] == "USDT"
    assert observation["received_at"] == received_at
    assert observation["sequence_id"] == "101"
    assert observation["raw_payload_sha256"] == latest_event_digest
    assert observation["evidence_sha256"] == bridge_digest
    assert observation["normalized_book_sha256"] == "f" * 64
    assert observation["evidence_hash_semantics"] == (
        "binance_spot_l2_snapshot_ws_event_chain_normalized_book_checkpoint_v3"
    )
    assert observation["bids"] == [["100", "2"], ["99", "4"]]



def test_bybit_spot_collector_is_disabled_by_default_and_requires_explicit_flag():
    assert bybit_spot_collector_enabled(None) is False
    assert bybit_spot_collector_enabled("true") is True
    assert bybit_spot_collector_enabled("1") is True
    assert bybit_spot_collector_enabled("off") is False
    with pytest.raises(ValueError, match="must be a boolean"):
        bybit_spot_collector_enabled("sometimes")


def test_bybit_spot_market_parser_requires_explicit_base_and_quote():
    assert parse_bybit_spot_markets("BTC:USDT, ETH:USDC, BTC:USDT") == [
        ("BTCUSDT", "BTC", "USDT"),
        ("ETHUSDC", "ETH", "USDC"),
    ]
    with pytest.raises(ValueError, match="BASE:QUOTE"):
        parse_bybit_spot_markets("BTCUSDT")
    with pytest.raises(ValueError, match="must differ"):
        parse_bybit_spot_markets("BTC:BTC")


@pytest.mark.asyncio
async def test_bybit_spot_market_collector_records_per_instrument_health(monkeypatch):
    import bot.collector as collector_module

    class HeartbeatStore:
        def __init__(self):
            self.heartbeats = []

        async def save_venue_spot_trade_evidence(self, trade):

            return 1


        async def update_service_heartbeat(self, service_name, status, **kwargs):
            self.heartbeats.append((service_name, status, kwargs))

    ready_markets = set()
    all_ready = asyncio.Event()

    async def fake_evidence_collector(*, store, instrument, base_asset, quote_asset, on_health):
        await on_health("bybit_spot", instrument, "starting", "connecting", None)
        await on_health("bybit_spot", instrument, "healthy", None, 123)
        ready_markets.add(instrument)
        if len(ready_markets) == 2:
            all_ready.set()
        # The real evidence collector is a long-running service. Keep the fake
        # alive until the test explicitly cancels the supervisor.
        await asyncio.Event().wait()

    monkeypatch.setattr(
        collector_module, "run_bybit_spot_evidence_collector", fake_evidence_collector
    )
    store = HeartbeatStore()
    task = asyncio.create_task(run_bybit_spot_market_collector(
        store, [("BTCUSDT", "BTC", "USDT"), ("ETHUSDC", "ETH", "USDC")]
    ))
    try:
        await asyncio.wait_for(all_ready.wait(), timeout=3.0)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    assert [(name, status) for name, status, _ in store.heartbeats] == [
        ("venue_bybit_spot_btcusdt", "starting"),
        ("venue_bybit_spot_btcusdt", "healthy"),
        ("venue_bybit_spot_ethusdc", "starting"),
        ("venue_bybit_spot_ethusdc", "healthy"),
    ]
    assert store.heartbeats[1][2]["mark_success"] is True
    assert store.heartbeats[0][2]["started"] is True



@pytest.mark.asyncio
async def test_bybit_market_failure_isolated_and_retried_without_stopping_peer(monkeypatch):
    import bot.collector as collector_module

    class HeartbeatStore:
        def __init__(self):
            self.heartbeats = []

        async def save_venue_spot_trade_evidence(self, trade):

            return 1


        async def update_service_heartbeat(self, service_name, status, **kwargs):
            self.heartbeats.append((service_name, status, kwargs))

    store = HeartbeatStore()
    healthy_markets = set()
    retry_attempts = {"ETHUSDC": 0}
    both_healthy = asyncio.Event()

    async def fake_evidence_collector(*, store, instrument, base_asset, quote_asset, on_health):
        if instrument == "ETHUSDC":
            retry_attempts[instrument] += 1
            if retry_attempts[instrument] == 1:
                raise RuntimeError("simulated isolated persistence failure")
        await on_health("bybit_spot", instrument, "healthy", None, 123)
        healthy_markets.add(instrument)
        if {"BTCUSDT", "ETHUSDC"}.issubset(healthy_markets):
            both_healthy.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(
        collector_module, "run_bybit_spot_evidence_collector", fake_evidence_collector
    )
    task = asyncio.create_task(run_bybit_spot_market_collector(
        store, [("BTCUSDT", "BTC", "USDT"), ("ETHUSDC", "ETH", "USDC")]
    ))
    try:
        await asyncio.wait_for(both_healthy.wait(), timeout=3.0)
        assert retry_attempts["ETHUSDC"] >= 2
        assert any(name == "venue_bybit_spot_btcusdt" and status == "healthy"
                   for name, status, _ in store.heartbeats)
        assert any(name == "venue_bybit_spot_ethusdc" and status == "healthy"
                   for name, status, _ in store.heartbeats)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)


def test_okx_spot_collector_is_disabled_by_default_and_requires_explicit_flag():
    assert okx_spot_collector_enabled(None) is False
    assert okx_spot_collector_enabled("true") is True
    assert okx_spot_collector_enabled("1") is True
    assert okx_spot_collector_enabled("off") is False
    with pytest.raises(ValueError, match="must be a boolean"):
        okx_spot_collector_enabled("sometimes")


def test_okx_spot_market_parser_requires_explicit_base_and_quote():
    assert parse_okx_spot_markets("BTC:USDT, ETH:USDC, BTC:USDT") == [
        "BTC-USDT", "ETH-USDC",
    ]
    with pytest.raises(ValueError, match="BASE:QUOTE"):
        parse_okx_spot_markets("BTCUSDT")
    with pytest.raises(ValueError, match="must differ"):
        parse_okx_spot_markets("BTC:BTC")


@pytest.mark.asyncio
async def test_okx_spot_market_collector_records_per_instrument_health(monkeypatch):
    import bot.collector as collector_module

    class HeartbeatStore:
        def __init__(self):
            self.heartbeats = []

        async def update_service_heartbeat(self, service_name, status, **kwargs):
            self.heartbeats.append((service_name, status, kwargs))

    ready_markets = set()
    all_ready = asyncio.Event()

    async def fake_evidence_collector(*, store, instrument, on_health):
        await on_health("okx_spot", instrument, "starting", "connecting", None)
        await on_health("okx_spot", instrument, "healthy", None, 123)
        ready_markets.add(instrument)
        if len(ready_markets) == 2:
            all_ready.set()
        await asyncio.Event().wait()

    monkeypatch.setattr(
        collector_module, "run_okx_spot_evidence_collector", fake_evidence_collector
    )
    store = HeartbeatStore()
    task = asyncio.create_task(
        run_okx_spot_market_collector(store, ["BTC-USDT", "ETH-USDC"])
    )
    try:
        await asyncio.wait_for(all_ready.wait(), timeout=3.0)
    finally:
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    assert {(name, status) for name, status, _ in store.heartbeats} == {
        ("venue_okx_spot_btc-usdt", "starting"),
        ("venue_okx_spot_btc-usdt", "healthy"),
        ("venue_okx_spot_eth-usdc", "starting"),
        ("venue_okx_spot_eth-usdc", "healthy"),
    }
    assert all(
        kwargs["mark_success"] is (status == "healthy")
        for _, status, kwargs in store.heartbeats
    )




def test_coinbase_spot_collector_is_opt_in_and_market_identity_is_explicit():
    assert coinbase_exchange_spot_collector_enabled() is False
    assert coinbase_exchange_spot_collector_enabled("true") is True
    assert coinbase_exchange_spot_collector_enabled("0") is False
    assert parse_coinbase_exchange_spot_markets("BTC:USD,ETH:USD") == [
        ("BTCUSD", "BTC", "USD"),
        ("ETHUSD", "ETH", "USD"),
    ]


@pytest.mark.parametrize("value", ["BTCUSD", "BTC:USD:USDT", "BTC:BTC", "BTC:USD-PERP"])
def test_coinbase_spot_collector_rejects_ambiguous_markets(value):
    with pytest.raises(ValueError):
        parse_coinbase_exchange_spot_markets(value)



def test_coinbase_spot_market_parser_normalizes_lowercase_input():
    assert parse_coinbase_exchange_spot_markets("btc:usd") == [
        ("BTCUSD", "BTC", "USD"),
    ]
