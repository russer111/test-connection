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
        asyncio.run(btc_feed_probe.run_btc_feed_probe(duration_seconds=901))


def test_probe_requires_postgresql_database(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "sqlite+aiosqlite:///./test.db")

    with pytest.raises(RuntimeError, match="PostgreSQL"):
        asyncio.run(btc_feed_probe.run_btc_feed_probe(duration_seconds=30))


@pytest.mark.asyncio
async def test_probe_runs_only_two_btc_collectors_and_cancels_at_limit(monkeypatch):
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

    async def trades(selected_store, symbols):
        await wait_forever("aggtrade", symbols)

    monkeypatch.setattr(btc_feed_probe, "run_order_book_collector", orderbook)
    monkeypatch.setattr(btc_feed_probe, "run_aggregate_trade_collector", trades)

    async def immediate_timeout(tasks, timeout, return_when):
        await asyncio.sleep(0)
        return set(), set(tasks)

    monkeypatch.setattr(btc_feed_probe.asyncio, "wait", immediate_timeout)
    await btc_feed_probe.run_btc_feed_probe(
        duration_seconds=30,
        store_factory=lambda: store,
        client_factory=lambda: object(),
    )

    assert store.ready is True
    assert store.closed is True
    assert sorted(started) == [("aggtrade", ["BTCUSDT"]), ("orderbook", ["BTCUSDT"])]
    assert sorted(cancelled) == ["aggtrade", "orderbook"]


def test_probe_is_disabled_without_explicit_opt_in(monkeypatch):
    monkeypatch.delenv("BTC_FEED_PROBE_ENABLED", raising=False)
    assert asyncio.run(btc_feed_probe._run_from_environment()) == 0
