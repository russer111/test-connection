import asyncio

import pytest

from bot import btc_feed_probe


class FakeStore:
    def __init__(self):
        self.ready = False
        self.closed = False

    async def check_ready(self):
        self.ready = True

    async def close(self):
        self.closed = True


def test_probe_rejects_duration_outside_hard_limit(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused")

    with pytest.raises(ValueError, match="duration_seconds"):
        asyncio.run(btc_feed_probe.run_btc_feed_probe(duration_seconds=3601))


def test_probe_requires_postgresql_database(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///./test.db")

    with pytest.raises(RuntimeError, match="PostgreSQL"):
        asyncio.run(btc_feed_probe.run_btc_feed_probe(duration_seconds=30))


@pytest.mark.asyncio
async def test_probe_runs_only_three_btc_sources_and_cancels_at_limit(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused")
    store = FakeStore()
    started = []
    cancelled = []

    async def wait_forever(label, symbols):
        started.append((label, symbols))
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.append(label)
            raise

    async def orderbook(client, selected_store, symbols):
        await wait_forever("orderbook", symbols)

    probe_client = object()

    async def trades(selected_store, symbols, *, history_client=None):
        assert history_client is probe_client
        await wait_forever("aggtrade", symbols)

    async def candles(client, selected_store):
        await wait_forever("candles", ["BTCUSDT"])

    monkeypatch.setattr(btc_feed_probe, "run_order_book_collector", orderbook)
    monkeypatch.setattr(btc_feed_probe, "run_aggregate_trade_collector", trades)
    monkeypatch.setattr(btc_feed_probe, "_run_btc_candle_collector", candles)

    async def immediate_timeout(tasks, timeout, return_when):
        await asyncio.sleep(0)
        return set(), set(tasks)

    monkeypatch.setattr(btc_feed_probe.asyncio, "wait", immediate_timeout)
    await btc_feed_probe.run_btc_feed_probe(
        duration_seconds=30,
        store_factory=lambda: store,
        client_factory=lambda: probe_client,
    )

    assert store.ready is True
    assert store.closed is True
    assert sorted(item for item in started if item[0] in {"aggtrade", "orderbook", "candles"}) == [
        ("aggtrade", ["BTCUSDT"]),
        ("candles", ["BTCUSDT"]),
        ("orderbook", ["BTCUSDT"]),
    ]
    assert sorted(cancelled) == ["aggtrade", "candles", "orderbook"]


def test_probe_is_disabled_without_explicit_opt_in(monkeypatch):
    monkeypatch.delenv("BTC_FEED_PROBE_ENABLED", raising=False)
    assert asyncio.run(btc_feed_probe._run_from_environment()) == 0


@pytest.mark.asyncio
async def test_concurrent_soak_runs_inside_collector_window(monkeypatch):
    monkeypatch.setenv("BTC_FEED_PROBE_CONCURRENT_SOAK_ENABLED", "true")
    monkeypatch.setenv("MARKET_DATA_SOAK_ENABLED", "true")
    monkeypatch.setenv("MARKET_DATA_API_BASE_URL", "http://internal-api")
    monkeypatch.setenv("BTC_FEED_PROBE_SOAK_START_DELAY_SECONDS", "0")
    monkeypatch.setenv("MARKET_DATA_SOAK_MAX_CYCLES", "1")
    monkeypatch.setenv("MARKET_DATA_SOAK_INTERVAL_SECONDS", "0")
    monkeypatch.setenv("MARKET_DATA_SOAK_REQUEST_TIMEOUT_SECONDS", "0.1")

    from bot import market_data_soak

    called = []

    async def fake_soak():
        called.append(True)
        return 0

    monkeypatch.setattr(market_data_soak, "_run_http_soak", fake_soak)
    task = btc_feed_probe._start_concurrent_soak(duration_seconds=60)

    assert task is not None
    assert await task == 0
    assert called == [True]


def test_concurrent_soak_rejects_schedule_that_outlives_collectors(monkeypatch):
    monkeypatch.setenv("BTC_FEED_PROBE_CONCURRENT_SOAK_ENABLED", "true")
    monkeypatch.setenv("MARKET_DATA_SOAK_ENABLED", "true")
    monkeypatch.setenv("MARKET_DATA_API_BASE_URL", "http://internal-api")
    monkeypatch.setenv("BTC_FEED_PROBE_SOAK_START_DELAY_SECONDS", "50")
    monkeypatch.setenv("MARKET_DATA_SOAK_MAX_CYCLES", "10")
    monkeypatch.setenv("MARKET_DATA_SOAK_INTERVAL_SECONDS", "15")
    monkeypatch.setenv("MARKET_DATA_SOAK_REQUEST_TIMEOUT_SECONDS", "5")

    with pytest.raises(ValueError, match="finish at least 30 seconds"):
        btc_feed_probe._start_concurrent_soak(duration_seconds=60)


@pytest.mark.asyncio
async def test_probe_finishes_concurrent_soak_before_stopping_collectors(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused")
    monkeypatch.setenv("BTC_FEED_PROBE_CONCURRENT_SOAK_ENABLED", "true")
    monkeypatch.setenv("MARKET_DATA_SOAK_ENABLED", "true")
    monkeypatch.setenv("MARKET_DATA_API_BASE_URL", "http://internal-api")
    monkeypatch.setenv("BTC_FEED_PROBE_SOAK_START_DELAY_SECONDS", "0")
    monkeypatch.setenv("MARKET_DATA_SOAK_MAX_CYCLES", "1")
    monkeypatch.setenv("MARKET_DATA_SOAK_INTERVAL_SECONDS", "0")
    monkeypatch.setenv("MARKET_DATA_SOAK_REQUEST_TIMEOUT_SECONDS", "0.1")

    store = FakeStore()
    started = []
    cancelled = []
    soak_observations = []

    async def collector(label):
        started.append(label)
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            cancelled.append(label)
            raise

    async def orderbook(client, selected_store, symbols):
        await collector("orderbook")

    async def trades(selected_store, symbols, *, history_client=None):
        await collector("aggtrade")

    async def candles(client, selected_store):
        await collector("candles")

    async def fake_soak():
        soak_observations.append((set(started), list(cancelled)))
        return 0

    from bot import market_data_soak

    monkeypatch.setattr(btc_feed_probe, "run_order_book_collector", orderbook)
    monkeypatch.setattr(btc_feed_probe, "run_aggregate_trade_collector", trades)
    monkeypatch.setattr(btc_feed_probe, "_run_btc_candle_collector", candles)
    monkeypatch.setattr(market_data_soak, "_run_http_soak", fake_soak)

    async def finish_probe_window(tasks, timeout, return_when):
        await asyncio.sleep(0)
        return set(), set(tasks)

    monkeypatch.setattr(btc_feed_probe.asyncio, "wait", finish_probe_window)
    await btc_feed_probe.run_btc_feed_probe(
        duration_seconds=60,
        store_factory=lambda: store,
        client_factory=object,
    )

    assert soak_observations == [
        ({"orderbook", "aggtrade", "candles"}, [])
    ]
    assert sorted(cancelled) == ["aggtrade", "candles", "orderbook"]
