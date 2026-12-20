from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.paper_btc_valuation_collector import collect_paper_btc_valuation_snapshot


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


class FakeStore:
    def __init__(self, *, positions=None):
        self.portfolio = {
            "strategy_id": "btc-collector-test",
            "base_currency": "BTC",
            "status": "ACTIVE",
            "cash_balance": "0.1",
            "positions": positions if positions is not None else [
                {"asset": "ETH", "quantity": "2", "average_cost": "0.02"}
            ],
            "live_execution_enabled": False,
        }
        self.saved = []

    async def get_paper_portfolio(self, strategy_id, *, event_limit=1):
        return self.portfolio if strategy_id == self.portfolio["strategy_id"] else None

    async def record_paper_portfolio_valuation_snapshot(
        self, *, strategy_id, snapshot_key, valuation
    ):
        self.saved.append((strategy_id, snapshot_key, valuation))
        return {"snapshot_key": snapshot_key, "replayed": False}


class FakeResearchStore:
    def __init__(self, count=3):
        self.count = count
        self.requested = []

    async def get_recent_spot_observations(self, instruments, *, since, limit):
        self.requested.append((instruments, since, limit))
        rows = []
        sources = [
            ("venue-a", "exchange:a", "0.02500"),
            ("venue-b", "exchange:b", "0.02502"),
            ("venue-c", "exchange:c", "0.02499"),
        ]
        for index, (source_id, upstream, price) in enumerate(sources[:self.count]):
            rows.append({
                "id": index + 1,
                "source_id": source_id,
                "source_version": 1,
                "provider_id": source_id,
                "instrument": "ETH/BTC",
                "market_type": "spot",
                "event_time": NOW - timedelta(seconds=1),
                "received_at": NOW,
                "persisted_at": NOW,
                "price": price,
                "upstream_ids": [upstream],
                "instrument_scope": ["ETH/BTC"],
                "endpoint": f"https://{source_id}.example.test/spot",
                "payload_hash": f"{index + 1:064x}",
                "revision": 0,
            })
        return rows


@pytest.mark.asyncio
async def test_collector_values_and_persists_btc_ledger_from_independent_quorum():
    store = FakeStore()
    research = FakeResearchStore()
    result = await collect_paper_btc_valuation_snapshot(
        store=store,
        research_store=research,
        strategy_id="btc-collector-test",
        approved_source_ids={"venue-a", "venue-b", "venue-c"},
        observed_at=NOW,
    )
    assert result["persisted"] is True
    assert result["evidence"]["status"] == "complete"
    assert result["valuation"]["status"] == "complete"
    assert Decimal(result["valuation"]["market_value"]) == Decimal("0.05000")
    assert Decimal(result["valuation"]["equity"]) == Decimal("0.15000")
    assert len(result["valuation"]["valued_positions"][0]["quorum_evidence"]) == 3
    assert len(store.saved) == 1
    assert result["live_execution_enabled"] is False


@pytest.mark.asyncio
async def test_collector_fails_closed_without_independent_quorum():
    store = FakeStore()
    research = FakeResearchStore(count=2)
    result = await collect_paper_btc_valuation_snapshot(
        store=store,
        research_store=research,
        strategy_id="btc-collector-test",
        approved_source_ids={"venue-a", "venue-b"},
        observed_at=NOW,
        required_sources=3,
    )
    assert result["persisted"] is False
    assert result["reason"] == "btc_quote_quorum_incomplete"
    assert store.saved == []


@pytest.mark.asyncio
async def test_cash_only_btc_portfolio_can_be_valued_without_quote_sources():
    store = FakeStore(positions=[])
    research = FakeResearchStore(count=0)
    result = await collect_paper_btc_valuation_snapshot(
        store=store,
        research_store=research,
        strategy_id="btc-collector-test",
        approved_source_ids=set(),
        observed_at=NOW,
    )
    assert result["persisted"] is True
    assert result["valuation"]["equity"] == "0.1"
    assert result["valuation"]["market_value"] == "0"
    assert research.requested == []
    assert len(store.saved) == 1


@pytest.mark.asyncio
async def test_collector_rejects_usd_portfolio_and_does_not_persist():
    store = FakeStore()
    store.portfolio["base_currency"] = "USD"
    with pytest.raises(ValueError, match="only BTC"):
        await collect_paper_btc_valuation_snapshot(
            store=store,
            research_store=FakeResearchStore(),
            strategy_id="btc-collector-test",
            approved_source_ids={"venue-a", "venue-b", "venue-c"},
            observed_at=NOW,
        )
    assert store.saved == []


@pytest.mark.asyncio
async def test_collector_rejects_inactive_portfolio_without_persisting():
    store = FakeStore()
    store.portfolio["status"] = "CLOSED"
    with pytest.raises(ValueError, match="active portfolio"):
        await collect_paper_btc_valuation_snapshot(
            store=store,
            research_store=FakeResearchStore(),
            strategy_id="btc-collector-test",
            approved_source_ids={"venue-a", "venue-b", "venue-c"},
            observed_at=NOW,
        )
    assert store.saved == []
