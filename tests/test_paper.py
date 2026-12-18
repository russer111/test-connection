from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.market_data_quality import MarketDataQualityReport
from bot.models import MarketObservation, Side, TradeProposal
from bot.paper import PaperBroker, PaperOrderRejected
from bot.risk_policy import RiskProfile, RiskState
from bot.risk_runtime import evaluate_and_record_risk_decision
from bot.storage import MarketStore
from bot.strategy_performance import EquityPoint


PROFILE = RiskProfile(3.0, 6.0, 10.0, 4.0, 35.0)


def make_order(now, risk_event_key="paper-order-001"):
    proposal = TradeProposal(
        strategy="thorchain-btc-accumulator",
        venue="paper",
        symbol="BTC/USD",
        side=Side.BUY,
        quantity=Decimal("0.001"),
        reference_price=Decimal("60000"),
        created_at=now,
        estimated_fee=Decimal("0.06"),
        estimated_slippage_bps=Decimal("5"),
        risk_event_key=risk_event_key,
    )
    market = MarketObservation(
        venue="paper",
        symbol="BTC/USD",
        observed_at=now,
        bid=Decimal("59999"),
        ask=Decimal("60001"),
    )
    return proposal, market


def healthy_market_data_report():
    now = datetime.now(UTC)
    return MarketDataQualityReport(
        symbol="BTCUSDT",
        checked_at=now,
        status="healthy",
        reasons=(),
        candle_status="healthy",
        aggregate_trade_stream_status="healthy",
        orderbook_stream_status="healthy",
        flow_trade_status="fresh",
        flow_orderbook_status="healthy",
        trade_coverage="contiguous_in_sample",
        trade_age_seconds=1.0,
        trade_heartbeat_age_seconds=1.0,
        book_sample_age_seconds=1.0,
        book_heartbeat_age_seconds=1.0,
    )


async def make_risk_result(store, values, event_key="paper-order-001"):
    start = datetime.now(UTC) - timedelta(hours=len(values))
    observations = [
        EquityPoint(start + timedelta(hours=index), value)
        for index, value in enumerate(values)
    ]
    return await evaluate_and_record_risk_decision(
        store=store,
        event_key=event_key,
        strategy_id="thorchain-btc-accumulator",
        profile_version="capital-first-v1",
        profile=PROFILE,
        observations=observations,
        daily_loss_pct=0.5,
        max_asset_exposure_pct=20.0,
        market_data_evidence=healthy_market_data_report(),
        risk_gateway_healthy=True,
        accounting_reconciled=True,
    )


@pytest.mark.asyncio
async def test_paper_broker_simulates_only_with_persisted_normal_risk_decision():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    risk_result = await make_risk_result(store, [100.0, 101.0])
    proposal, market = make_order(datetime.now(UTC))

    fill = PaperBroker().simulate(proposal, market, risk_result)

    assert fill.notional == Decimal("60.000")
    assert fill.fee == Decimal("0.06")
    assert fill.risk_event_id == risk_result.audit_event_id
    assert fill.risk_state == "NORMAL"
    await store.close()


@pytest.mark.asyncio
async def test_paper_broker_rejects_missing_persisted_audit():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    risk_result = await make_risk_result(store, [100.0, 101.0])
    proposal, market = make_order(datetime.now(UTC))
    missing_audit = replace(risk_result, audit_persisted=False, audit_event_id=None)

    with pytest.raises(PaperOrderRejected) as exc:
        PaperBroker().simulate(proposal, market, missing_audit)

    assert "risk_audit_not_persisted" in exc.value.reasons
    await store.close()


@pytest.mark.asyncio
async def test_paper_broker_rejects_defensive_portfolio_state():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    risk_result = await make_risk_result(
        store, [100.0, 110.0, 105.0], event_key="paper-order-defensive"
    )
    proposal, market = make_order(
        datetime.now(UTC), risk_event_key="paper-order-defensive"
    )

    assert risk_result.report.decision.state is RiskState.DEFENSIVE
    with pytest.raises(PaperOrderRejected) as exc:
        PaperBroker().simulate(proposal, market, risk_result)

    assert "portfolio_risk_gate_blocked" in exc.value.reasons
    await store.close()


@pytest.mark.asyncio
async def test_paper_broker_rejects_stale_market_even_with_normal_portfolio_state():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    risk_result = await make_risk_result(store, [100.0, 101.0])
    proposal, market = make_order(datetime.now(UTC))
    stale_market = replace(market, observed_at=datetime.now(UTC) - timedelta(seconds=30))

    with pytest.raises(PaperOrderRejected) as exc:
        PaperBroker().simulate(proposal, stale_market, risk_result)

    assert "market_data_stale_or_future_dated" in exc.value.reasons
    await store.close()


@pytest.mark.asyncio
async def test_paper_broker_rejects_proposal_market_mismatch():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    risk_result = await make_risk_result(store, [100.0, 101.0])
    proposal, market = make_order(datetime.now(UTC))
    mismatched_market = replace(market, symbol="ETH/USD")

    with pytest.raises(PaperOrderRejected) as exc:
        PaperBroker().simulate(proposal, mismatched_market, risk_result)

    assert "proposal_market_identity_mismatch" in exc.value.reasons
    await store.close()



@pytest.mark.asyncio
async def test_paper_broker_rejects_risk_event_from_another_strategy():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    risk_result = await make_risk_result(store, [100.0, 101.0])
    proposal, market = make_order(datetime.now(UTC))
    other_strategy = replace(proposal, strategy="different-strategy")

    with pytest.raises(PaperOrderRejected) as exc:
        PaperBroker().simulate(other_strategy, market, risk_result)

    assert "risk_event_strategy_mismatch" in exc.value.reasons
    await store.close()


@pytest.mark.asyncio
async def test_paper_broker_rejects_risk_event_from_another_order_intent():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    risk_result = await make_risk_result(store, [100.0, 101.0])
    proposal, market = make_order(datetime.now(UTC))
    other_intent = replace(proposal, risk_event_key="different-intent")

    with pytest.raises(PaperOrderRejected) as exc:
        PaperBroker().simulate(other_intent, market, risk_result)

    assert "risk_event_intent_mismatch" in exc.value.reasons
    await store.close()
