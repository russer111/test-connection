from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.paper_valuation_collector import collect_paper_equity_snapshot


NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)


class FakeStore:
    def __init__(self, *, positions=None):
        self.portfolio = {
            "strategy_id": "collector-test",
            "base_currency": "USD",
            "cash_balance": "300",
            "positions": positions if positions is not None else [
                {"asset": "BTC", "quantity": "0.01", "average_cost": "60000"}
            ],
            "live_execution_enabled": False,
        }
        self.saved = []

    async def get_paper_portfolio(self, strategy_id, *, event_limit=1):
        return self.portfolio if strategy_id == self.portfolio["strategy_id"] else None

    async def record_paper_equity_snapshot(self, *, strategy_id, snapshot_key, valuation):
        self.saved.append((strategy_id, snapshot_key, valuation))
        return {"snapshot_key": snapshot_key, "replayed": False}


class FakeQuotes:
    def __init__(self, *, stale=False, price="65000", quote_time=None):
        self.stale = stale
        self.price = price
        self.quote_time = quote_time or NOW - timedelta(seconds=20)
        self.requested_ids = None

    async def get_assets_by_ids(self, asset_ids):
        self.requested_ids = asset_ids
        return {
            "data": [{
                "id": "bitcoin",
                "symbol": "BTC",
                "current_price": self.price,
                "last_updated": self.quote_time.isoformat(),
            }],
            "source": "test fixture",
            "status": "stale" if self.stale else "fresh",
            "stale": self.stale,
            "age_seconds": 200 if self.stale else 0,
        }


@pytest.mark.asyncio
async def test_collector_persists_complete_fresh_identity_matched_valuation():
    store = FakeStore()
    quotes = FakeQuotes()
    result = await collect_paper_equity_snapshot(
        store=store,
        quote_client=quotes,
        strategy_id="collector-test",
        asset_ids={"BTC": "bitcoin"},
        observed_at=NOW,
    )
    assert result["persisted"] is True
    assert Decimal(result["valuation"]["equity_usd"]) == Decimal("950")
    assert quotes.requested_ids == ["bitcoin"]
    assert len(store.saved) == 1
    assert store.saved[0][1] == result["snapshot"]["snapshot_key"]
    assert result["live_execution_enabled"] is False


@pytest.mark.asyncio
async def test_collector_never_persists_stale_provider_cache():
    store = FakeStore()
    result = await collect_paper_equity_snapshot(
        store=store,
        quote_client=FakeQuotes(stale=True),
        strategy_id="collector-test",
        asset_ids={"BTC": "bitcoin"},
        observed_at=NOW,
    )
    assert result["persisted"] is False
    assert result["valuation"]["equity_usd"] is None
    assert store.saved == []


@pytest.mark.asyncio
async def test_collector_does_not_guess_missing_asset_mapping_or_persist():
    store = FakeStore()
    quotes = FakeQuotes()
    result = await collect_paper_equity_snapshot(
        store=store,
        quote_client=quotes,
        strategy_id="collector-test",
        asset_ids={},
        observed_at=NOW,
    )
    assert result["persisted"] is False
    assert result["valuation"]["status"] == "unavailable"
    assert result["unmapped_assets"] == ["BTC"]
    assert quotes.requested_ids is None
    assert store.saved == []


@pytest.mark.asyncio
async def test_collector_rejects_missing_portfolio_and_naive_time():
    store = FakeStore()
    with pytest.raises(ValueError, match="does not exist"):
        await collect_paper_equity_snapshot(
            store=store,
            quote_client=FakeQuotes(),
            strategy_id="missing",
            asset_ids={"BTC": "bitcoin"},
            observed_at=NOW,
        )
    with pytest.raises(ValueError, match="timezone-aware"):
        await collect_paper_equity_snapshot(
            store=store,
            quote_client=FakeQuotes(),
            strategy_id="collector-test",
            asset_ids={"BTC": "bitcoin"},
            observed_at=datetime(2026, 12, 18, 12, 0),
        )


@pytest.mark.asyncio
async def test_collector_does_not_persist_quote_with_wrong_symbol():
    store = FakeStore()
    quotes = FakeQuotes()
    original = quotes.get_assets_by_ids

    async def wrong_symbol(asset_ids):
        result = await original(asset_ids)
        result["data"][0]["symbol"] = "WBTC"
        return result

    quotes.get_assets_by_ids = wrong_symbol
    result = await collect_paper_equity_snapshot(
        store=store,
        quote_client=quotes,
        strategy_id="collector-test",
        asset_ids={"BTC": "bitcoin"},
        observed_at=NOW,
    )
    assert result["persisted"] is False
    assert result["valuation"]["equity_usd"] is None
    assert store.saved == []


@pytest.mark.asyncio
async def test_collector_accepts_non_stale_provider_cache_but_checks_quote_timestamp():
    store = FakeStore()
    quotes = FakeQuotes()
    original = quotes.get_assets_by_ids

    async def cached_fresh(asset_ids):
        result = await original(asset_ids)
        result["status"] = "cached"
        result["stale"] = False
        return result

    quotes.get_assets_by_ids = cached_fresh
    result = await collect_paper_equity_snapshot(
        store=store,
        quote_client=quotes,
        strategy_id="collector-test",
        asset_ids={"BTC": "bitcoin"},
        observed_at=NOW,
    )
    assert result["persisted"] is True
    assert result["valuation"]["valued_positions"][0]["quote_age_seconds"] == 20
