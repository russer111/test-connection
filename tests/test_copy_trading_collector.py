from datetime import UTC, datetime

import pytest

from bot.copy_trading_collector import (
    collect_copy_traders_once,
    get_refresh_interval_seconds,
    run_collection,
)
from bot.providers.okx_copytrading import OKXLeadTrader, OKXLeaderboardPage
from bot.storage import MarketStore


class FakeCopyTradingClient:
    def __init__(self):
        self.profile_calls = []

    async def get_leaderboard(self, *, inst_type, **kwargs):
        trader = OKXLeadTrader(
            venue="okx",
            unique_code="ABCDEF0123456789",
            nickname="Test",
            aum=None,
            pnl_90d=None,
            pnl_ratio_90d=None,
            win_ratio=None,
            lead_days=120,
            copy_trader_count=1,
            instruments=("BTC-USDT-SWAP",),
            profile_image_url=None,
            data_version="v1",
            observed_at=datetime.now(UTC),
        )
        return OKXLeaderboardPage((trader,), 1, 1, "v1")

    async def get_trader_profile(self, unique_code, *, inst_type, **kwargs):
        self.profile_calls.append((unique_code, inst_type))
        return {
            "venue": "okx",
            "unique_code": unique_code,
            "inst_type": inst_type,
            "source": "okx_public_copytrading_profile",
            "observed_at": datetime(2026, 12, 17, tzinfo=UTC).isoformat(),
            "trust_tier": "B",
            "ranking_eligible": False,
        }


@pytest.mark.asyncio
async def test_copy_trading_discovery_persists_bounded_profiles():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    client = FakeCopyTradingClient()
    result = await collect_copy_traders_once(
        store, client, markets=("SWAP",), per_market=5
    )
    assert result == {"discovered": 1, "snapshots_saved": 1, "failed": 0}
    assert client.profile_calls == [("ABCDEF0123456789", "SWAP")]
    rows = await store.get_copy_trader_snapshots("okx", "ABCDEF0123456789")
    assert len(rows) == 1
    assert rows[0].ranking_eligible is False
    await store.close()


@pytest.mark.asyncio
async def test_copy_trading_discovery_validates_bounds():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    with pytest.raises(ValueError):
        await collect_copy_traders_once(store, FakeCopyTradingClient(), per_market=21)
    await store.close()


def test_copy_trading_refresh_interval_defaults_to_six_hours():
    assert get_refresh_interval_seconds(None) == 21600
    assert get_refresh_interval_seconds("900") == 900
    assert get_refresh_interval_seconds("86400") == 86400


@pytest.mark.parametrize("value", ["0", "899", "86401", "invalid"])
def test_copy_trading_refresh_interval_rejects_unsafe_values(value):
    with pytest.raises(ValueError):
        get_refresh_interval_seconds(value)



@pytest.mark.asyncio
async def test_copy_trading_run_collection_marks_partial_results_degraded(monkeypatch):
    class HeartbeatStore:
        is_sqlite = True

        def __init__(self):
            self.heartbeats = []

        async def initialize(self):
            return None

        async def update_service_heartbeat(self, service_name, status, **kwargs):
            self.heartbeats.append((service_name, status, kwargs))

        async def close(self):
            return None

    store = HeartbeatStore()
    monkeypatch.setattr("bot.copy_trading_collector.MarketStore", lambda: store)
    monkeypatch.setattr("bot.copy_trading_collector.OKXCopyTradingPublicClient", lambda: object())

    async def partial_result(*args, **kwargs):
        return {"discovered": 2, "snapshots_saved": 1, "failed": 1}

    monkeypatch.setattr("bot.copy_trading_collector.collect_copy_traders_once", partial_result)
    await run_collection()

    assert [item[1] for item in store.heartbeats] == ["starting", "degraded"]
    assert store.heartbeats[-1][2]["mark_success"] is False
    assert "1 profile/leaderboard" in store.heartbeats[-1][2]["last_error"]
