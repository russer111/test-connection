"""PostgreSQL integration coverage for concurrent paper-ledger writes.

These tests use independent MarketStore instances to exercise database-level
serialization rather than the per-instance SQLite asyncio lock.
"""
import asyncio
import os
import subprocess
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest

from market_data_fixtures import TestOnlyTrustedMarketDataReport, bind_test_market_observation
from bot.models import MarketObservation, Side, TradeProposal
from bot.paper_intent import build_paper_intent_payload, fingerprint_paper_intent
from bot.paper_reconciliation import reconcile_paper_portfolio
from bot.risk_policy import RiskProfile
from bot.risk_runtime import evaluate_and_record_risk_decision
from bot.storage import MarketStore
from bot.strategy_performance import EquityPoint


PROFILE = RiskProfile(3.0, 6.0, 10.0, 4.0, 35.0)


def _market(now: datetime) -> MarketObservation:
    return MarketObservation(
        venue="paper",
        symbol="BTC/USD",
        observed_at=now,
        bid=Decimal("69.99"),
        ask=Decimal("70.01"),
        metadata={
            "source": "test_usd_spot_depth",
            "source_venue": "test-usd-venue",
            "source_symbol": "BTCUSD",
            "quote_currency": "USD",
            "source_update_id": str(int(now.timestamp() * 1_000_000)),
            "exchange_event_time": now.isoformat(),
        },
    )


def _healthy_market_data_report(market: MarketObservation):
    checked_at = datetime.now(UTC)
    report = TestOnlyTrustedMarketDataReport(
        symbol="BTCUSDT",
        checked_at=checked_at,
        status="healthy",
        reasons=(),
        candle_status="healthy",
        candle_history_status="healthy",
        candle_history_count=5,
        candle_history_gap_count=0,
        candle_history_future_dated=False,
        aggregate_trade_stream_status="healthy",
        orderbook_stream_status="healthy",
        flow_trade_status="fresh",
        flow_orderbook_status="healthy",
        trade_coverage="contiguous_in_sample",
        trade_age_seconds=1.0,
        trade_heartbeat_age_seconds=1.0,
        book_sample_age_seconds=1.0,
        book_heartbeat_age_seconds=1.0,
        book_sample_observed_at=market.observed_at,
        book_best_bid=str(market.bid),
        book_best_ask=str(market.ask),
        book_sample_update_id=int(market.metadata["source_update_id"]),
        book_sample_symbol=market.metadata["source_symbol"],
        book_sample_venue=market.metadata["source_venue"],
        book_sample_source=market.metadata["source"],
        book_exchange_event_time=datetime.fromisoformat(market.metadata["exchange_event_time"]),
    )
    return bind_test_market_observation(report, market)


async def _authorize_fill(
    store: MarketStore,
    *,
    strategy_id: str,
    risk_event_key: str,
    fill_event_key: str,
    quantity: str,
    price: str,
):
    now = datetime.now(UTC)
    market = _market(now)
    proposal = TradeProposal(
        strategy=strategy_id,
        venue=market.venue,
        symbol="BTC/USD",
        side=Side.BUY,
        quantity=Decimal(quantity),
        reference_price=Decimal(price),
        created_at=now,
        estimated_fee=Decimal("0"),
        estimated_slippage_bps=Decimal("5"),
        risk_event_key=risk_event_key,
    )
    intent = build_paper_intent_payload(proposal, market, fill_event_key)
    result = await evaluate_and_record_risk_decision(
        store=store,
        event_key=risk_event_key,
        strategy_id=strategy_id,
        profile_version="capital-first-v1",
        profile=PROFILE,
        observations=[
            EquityPoint(now - timedelta(hours=1), 1000.0),
            EquityPoint(now, 1001.0),
        ],
        daily_loss_pct=0.1,
        max_asset_exposure_pct=10.0,
        market_data_evidence=_healthy_market_data_report(market),
        market_observation=market,
        risk_gateway_healthy=True,
        accounting_reconciled=True,
        intent_fingerprint=fingerprint_paper_intent(intent),
        intent_payload=intent,
    )
    assert result.audit_persisted is True
    assert result.audit_event_id is not None
    assert result.report.decision.allow_new_simulated_entries is True
    return result


async def _record(store: MarketStore, *, strategy_id: str, risk, fill_event_key: str,
                  quantity: str, price: str):
    return await store.record_paper_fill(
        strategy_id=strategy_id,
        event_key=fill_event_key,
        risk_event_key=risk.event_key,
        risk_event_id=risk.audit_event_id,
        intent_fingerprint=risk.intent_fingerprint,
        asset="BTC",
        side="BUY",
        quantity=quantity,
        price=price,
        fee="0",
        quote_currency="USD",
    )


def _migrate(database_url: str) -> None:
    subprocess.run(
        ["alembic", "upgrade", "head"],
        check=True,
        env={**os.environ, "DATABASE_URL": database_url},
    )


@pytest.mark.asyncio
async def test_postgres_independent_store_instances_serialize_distinct_fills():
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")
    _migrate(database_url)

    suffix = uuid4().hex[:12]
    strategy_id = f"pg-paper-race-{suffix}"
    store_a = MarketStore(database_url)
    store_b = MarketStore(database_url)
    await store_a.check_ready()
    try:
        await store_a.open_paper_portfolio(
            strategy_id=strategy_id,
            initial_cash="100",
            event_key=f"pg-paper-race-opening-{suffix}",
        )
        risk_a = await _authorize_fill(
            store_a, strategy_id=strategy_id,
            risk_event_key=f"pg-paper-race-risk-a-{suffix}",
            fill_event_key=f"pg-paper-race-fill-a-{suffix}",
            quantity="1", price="70",
        )
        risk_b = await _authorize_fill(
            store_a, strategy_id=strategy_id,
            risk_event_key=f"pg-paper-race-risk-b-{suffix}",
            fill_event_key=f"pg-paper-race-fill-b-{suffix}",
            quantity="1", price="70",
        )

        outcomes = await asyncio.gather(
            _record(store_a, strategy_id=strategy_id, risk=risk_a,
                    fill_event_key=f"pg-paper-race-fill-a-{suffix}",
                    quantity="1", price="70"),
            _record(store_b, strategy_id=strategy_id, risk=risk_b,
                    fill_event_key=f"pg-paper-race-fill-b-{suffix}",
                    quantity="1", price="70"),
            return_exceptions=True,
        )
        successes = [item for item in outcomes if isinstance(item, int)]
        rejected = [item for item in outcomes if isinstance(item, ValueError)]
        assert len(successes) == 1, repr(outcomes)
        assert len(rejected) == 1, repr(outcomes)
        assert "insufficient virtual cash" in str(rejected[0])

        portfolio = await store_a.get_paper_portfolio(strategy_id)
        assert Decimal(portfolio["cash_balance"]) == Decimal("30")
        assert Decimal(portfolio["positions"][0]["quantity"]) == Decimal("1")
        assert len([item for item in portfolio["events"] if item["event_type"] == "FILL"]) == 1
        report = await reconcile_paper_portfolio(store_a, strategy_id)
        assert report["status"] == "RECONCILED"
        assert report["issues"] == []
    finally:
        await store_b.close()
        await store_a.close()


@pytest.mark.asyncio
async def test_postgres_independent_store_instances_make_same_fill_retry_idempotent():
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")
    _migrate(database_url)

    suffix = uuid4().hex[:12]
    strategy_id = f"pg-paper-replay-{suffix}"
    fill_event_key = f"pg-paper-replay-fill-{suffix}"
    store_a = MarketStore(database_url)
    store_b = MarketStore(database_url)
    await store_a.check_ready()
    try:
        await store_a.open_paper_portfolio(
            strategy_id=strategy_id,
            initial_cash="1000",
            event_key=f"pg-paper-replay-opening-{suffix}",
        )
        risk = await _authorize_fill(
            store_a,
            strategy_id=strategy_id,
            risk_event_key=f"pg-paper-replay-risk-{suffix}",
            fill_event_key=fill_event_key,
            quantity="0.01",
            price="10000",
        )
        outcomes = await asyncio.gather(
            _record(store_a, strategy_id=strategy_id, risk=risk,
                    fill_event_key=fill_event_key, quantity="0.01", price="10000"),
            _record(store_b, strategy_id=strategy_id, risk=risk,
                    fill_event_key=fill_event_key, quantity="0.01", price="10000"),
            return_exceptions=True,
        )
        assert all(isinstance(item, int) for item in outcomes), repr(outcomes)
        assert outcomes[0] == outcomes[1]

        portfolio = await store_a.get_paper_portfolio(strategy_id)
        assert Decimal(portfolio["cash_balance"]) == Decimal("900")
        assert len([item for item in portfolio["events"] if item["event_type"] == "FILL"]) == 1
        report = await reconcile_paper_portfolio(store_a, strategy_id)
        assert report["status"] == "RECONCILED"
        assert report["issues"] == []
    finally:
        await store_b.close()
        await store_a.close()
