from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.market_data_quality import MarketDataQualityReport
from market_data_fixtures import TestOnlyTrustedMarketDataReport, bind_test_market_observation
from bot.models import MarketObservation, Side, TradeProposal
from bot.paper import PaperBroker, PaperOrderRejected
from bot.paper_intent import build_paper_intent_payload, fingerprint_paper_intent
from bot.risk_policy import RiskProfile, RiskState
from bot.risk_runtime import evaluate_and_record_risk_decision
from bot.storage import MarketStore
from bot.strategy_performance import EquityPoint


PROFILE = RiskProfile(3.0, 6.0, 10.0, 4.0, 35.0)


def make_order(now, risk_event_key="paper-order-001", market=None):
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
    market = market or MarketObservation(
        venue="paper",
        symbol="BTC/USD",
        observed_at=now,
        bid=Decimal("59999"),
        ask=Decimal("60001"),
        metadata={
            "source": "test_usd_spot_depth",
            "source_venue": "test-usd-venue",
            "source_symbol": "BTCUSD",
            "quote_currency": "USD",
            "source_update_id": "12345",
            "exchange_event_time": now.isoformat(),
        },
    )
    proposal = replace(proposal, venue=market.venue, symbol=market.symbol)
    return proposal, market


def healthy_market_data_report(market):
    now = datetime.now(UTC)
    report = TestOnlyTrustedMarketDataReport(
        symbol="BTCUSDT",
        checked_at=now,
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
        book_sample_update_id=12345,
        book_sample_symbol=market.metadata["source_symbol"],
        book_sample_venue=market.metadata["source_venue"],
        book_sample_source=market.metadata["source"],
        book_exchange_event_time=datetime.fromisoformat(market.metadata["exchange_event_time"]),
    )
    return bind_test_market_observation(report, market)


async def make_risk_result(store, values, market, event_key="paper-order-001"):
    start = datetime.now(UTC) - timedelta(hours=len(values))
    observations = [
        EquityPoint(start + timedelta(hours=index), value)
        for index, value in enumerate(values)
    ]
    proposal, _ = make_order(market.observed_at, risk_event_key=event_key, market=market)
    intent_payload = build_paper_intent_payload(proposal, market, "paper-fill-001")
    return await evaluate_and_record_risk_decision(
        store=store,
        event_key=event_key,
        strategy_id="thorchain-btc-accumulator",
        profile_version="capital-first-v1",
        profile=PROFILE,
        observations=observations,
        daily_loss_pct=0.5,
        max_asset_exposure_pct=20.0,
        market_data_evidence=healthy_market_data_report(market),
        market_observation=market,
        risk_gateway_healthy=True,
        accounting_reconciled=True,
        intent_fingerprint=fingerprint_paper_intent(intent_payload),
        intent_payload=intent_payload,
    )


@pytest.mark.asyncio
async def test_risk_runtime_rejects_intent_with_substituted_market_snapshot():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    proposal, market = make_order(datetime.now(UTC), risk_event_key="paper-order-market-substitution")
    substituted_market = replace(market, bid=Decimal("59998"))
    intent_payload = build_paper_intent_payload(
        proposal, substituted_market, "paper-fill-001"
    )
    with pytest.raises(ValueError, match="market snapshot does not match"):
        await evaluate_and_record_risk_decision(
            store=store,
            event_key="paper-order-market-substitution",
            strategy_id=proposal.strategy,
            profile_version="capital-first-v1",
            profile=PROFILE,
            observations=[
                EquityPoint(datetime.now(UTC) - timedelta(hours=1), 100.0),
                EquityPoint(datetime.now(UTC), 101.0),
            ],
            daily_loss_pct=0.5,
            max_asset_exposure_pct=20.0,
            market_data_evidence=healthy_market_data_report(market),
            market_observation=market,
            risk_gateway_healthy=True,
            accounting_reconciled=True,
            intent_fingerprint=fingerprint_paper_intent(intent_payload),
            intent_payload=intent_payload,
        )
    await store.close()


@pytest.mark.asyncio
async def test_paper_broker_simulates_only_with_persisted_normal_risk_decision():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    proposal, market = make_order(datetime.now(UTC))
    risk_result = await make_risk_result(store, [100.0, 101.0], market)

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
    proposal, market = make_order(datetime.now(UTC))
    risk_result = await make_risk_result(store, [100.0, 101.0], market)
    missing_audit = replace(risk_result, audit_persisted=False, audit_event_id=None)

    with pytest.raises(PaperOrderRejected) as exc:
        PaperBroker().simulate(proposal, market, missing_audit)

    assert "risk_audit_not_persisted" in exc.value.reasons
    await store.close()


@pytest.mark.asyncio
async def test_paper_broker_rejects_defensive_portfolio_state():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    proposal, market = make_order(datetime.now(UTC), risk_event_key="paper-order-defensive")
    risk_result = await make_risk_result(
        store, [100.0, 110.0, 105.0], market, event_key="paper-order-defensive"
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
    proposal, market = make_order(datetime.now(UTC))
    risk_result = await make_risk_result(store, [100.0, 101.0], market)
    stale_market = replace(market, observed_at=datetime.now(UTC) - timedelta(seconds=30))

    with pytest.raises(PaperOrderRejected) as exc:
        PaperBroker().simulate(proposal, stale_market, risk_result)

    assert "market_observation_evidence_mismatch" in exc.value.reasons
    await store.close()


@pytest.mark.asyncio
async def test_paper_broker_rejects_market_with_substituted_depth_update_id():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    proposal, market = make_order(datetime.now(UTC))
    risk_result = await make_risk_result(store, [100.0, 101.0], market)
    substituted_market = replace(
        market,
        metadata={**market.metadata, "source_update_id": "12346"},
    )

    with pytest.raises(PaperOrderRejected) as exc:
        PaperBroker().simulate(proposal, substituted_market, risk_result)

    assert "market_observation_evidence_mismatch" in exc.value.reasons
    await store.close()


@pytest.mark.asyncio
async def test_paper_broker_rejects_proposal_market_mismatch():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    proposal, market = make_order(datetime.now(UTC))
    risk_result = await make_risk_result(store, [100.0, 101.0], market)
    mismatched_market = replace(market, symbol="ETH/USD")

    with pytest.raises(PaperOrderRejected) as exc:
        PaperBroker().simulate(proposal, mismatched_market, risk_result)

    assert "proposal_market_identity_mismatch" in exc.value.reasons
    await store.close()



@pytest.mark.asyncio
async def test_paper_broker_rejects_risk_event_from_another_strategy():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    proposal, market = make_order(datetime.now(UTC))
    risk_result = await make_risk_result(store, [100.0, 101.0], market)
    other_strategy = replace(proposal, strategy="different-strategy")

    with pytest.raises(PaperOrderRejected) as exc:
        PaperBroker().simulate(other_strategy, market, risk_result)

    assert "risk_event_strategy_mismatch" in exc.value.reasons
    await store.close()


@pytest.mark.asyncio
async def test_paper_broker_rejects_risk_event_from_another_order_intent():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    proposal, market = make_order(datetime.now(UTC))
    risk_result = await make_risk_result(store, [100.0, 101.0], market)
    other_intent = replace(proposal, risk_event_key="different-intent")

    with pytest.raises(PaperOrderRejected) as exc:
        PaperBroker().simulate(other_intent, market, risk_result)

    assert "risk_event_intent_mismatch" in exc.value.reasons
    await store.close()
