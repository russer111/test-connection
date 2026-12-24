from datetime import UTC, datetime, timedelta

import pytest

from bot.okx_spot_adapter import OKXSpotBTCUSDTAdapter
from bot.okx_spot_evidence_collector import run_okx_spot_evidence_collector
from bot.storage import MarketStore


class FakeSupervisor:
    def __init__(self, book, trade):
        self.book = book
        self.trade = trade
        self.on_book = None
        self.on_trade = None
        self.on_session_start = None

    async def run_forever(self):
        await self.on_session_start()
        await self.on_book(self.book)
        await self.on_trade(self.trade)


def make_observations(instrument="BTC-USDT"):
    now = datetime.now(UTC)
    adapter = OKXSpotBTCUSDTAdapter(instrument=instrument)
    snapshot = {
        "arg": {"channel": "books", "instId": instrument},
        "action": "snapshot",
        "data": [{
            "ts": str(int((now - timedelta(milliseconds=100)).timestamp() * 1000)),
            "seqId": 100, "prevSeqId": -1,
            "bids": [["60000", "1"]], "asks": [["60001", "2"]],
        }],
    }
    book = adapter.apply_book_message(snapshot, received_at=now)
    trade_message = {
        "arg": {"channel": "trades", "instId": instrument},
        "data": [{
            "instId": instrument, "tradeId": "123", "px": "60000.5",
            "sz": "0.1", "side": "buy", "count": "1", "source": "0",
            "ts": str(int((now - timedelta(milliseconds=50)).timestamp() * 1000)),
        }],
    }
    trade = adapter.parse_trade_message(trade_message, received_at=now)
    base, quote = instrument.split("-", 1)
    return book, trade, base, quote


@pytest.mark.asyncio
async def test_okx_collector_reports_healthy_only_after_both_channels_persist(tmp_path):
    book, trade, _, _ = make_observations("ETH-USDC")
    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'okx-collector.db'}")
    await store.initialize()
    health = []

    async def on_health(provider, instrument, state, detail, row_id):
        health.append((provider, instrument, state, detail, row_id))

    try:
        await run_okx_spot_evidence_collector(
            store=store,
            instrument="ETH-USDC",
            on_health=on_health,
            supervisor=FakeSupervisor(book, trade),
        )
        assert [item[2] for item in health] == ["starting", "healthy"]
        assert health[-1][0:2] == ("okx_spot", "ETH-USDC")
        assert health[-1][4] is not None
        books = await store.get_venue_spot_l2_evidence("ETHUSDC", provider_id="okx_spot")
        trades = await store.get_venue_spot_trade_evidence(
            "ETHUSDC", provider_id="okx_spot", limit_per_provider=5,
        )
        assert len(books) == 1
        assert len(trades["okx_spot"]) == 1
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_okx_collector_resets_channel_readiness_on_each_session(tmp_path):
    book, trade, _, _ = make_observations()
    store = MarketStore(f"sqlite+aiosqlite:///{tmp_path / 'okx-session.db'}")
    await store.initialize()
    health = []

    async def on_health(provider, instrument, state, detail, row_id):
        health.append(state)

    class TwoSessionSupervisor:
        def __init__(self):
            self.on_book = None
            self.on_trade = None
            self.on_session_start = None

        async def run_forever(self):
            await self.on_session_start()
            await self.on_book(book)
            await self.on_trade(trade)
            await self.on_session_start()
            await self.on_trade(trade)

    try:
        await run_okx_spot_evidence_collector(
            store=store, instrument="BTC-USDT", on_health=on_health,
            supervisor=TwoSessionSupervisor(),
        )
        assert health == ["starting", "healthy", "starting"]
    finally:
        await store.close()
