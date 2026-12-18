from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.models import MarketObservation
from bot.paper_controller import (
    DeterministicMockPaperEngine,
    PaperExecutionController,
    PaperRiskContext,
)
from bot.risk_policy import RiskProfile, RiskState
from bot.storage import MarketStore
from bot.strategy_performance import EquityPoint


PROFILE = RiskProfile(3.0, 6.0, 10.0, 4.0, 35.0)
STRATEGY = "thorchain-btc-accumulator"


def context(**overrides):
    now = datetime.now(UTC)
    values = {
        "profile": PROFILE,
        "profile_version": "capital-first-v1",
        "equity_observations": (
            EquityPoint(now - timedelta(hours=1), 1000.0),
            EquityPoint(now, 1001.0),
        ),
        "daily_loss_pct": 0.1,
        "max_asset_exposure_pct": 10.0,
        "market_data_fresh": True,
        "risk_gateway_healthy": True,
        "accounting_reconciled": True,
    }
    values.update(overrides)
    return PaperRiskContext(**values)


def market(*, observed_at=None):
    now = observed_at or datetime.now(UTC)
    return MarketObservation(
        venue="paper",
        symbol="BTC/USD",
        observed_at=now,
        bid=Decimal("59999"),
        ask=Decimal("60001"),
    )


def engine():
    return DeterministicMockPaperEngine(
        strategy_id=STRATEGY,
        quantity=Decimal("0.001"),
        estimated_fee=Decimal("0.06"),
        estimated_slippage_bps=Decimal("5"),
    )


@pytest.mark.asyncio
async def test_controller_runs_complete_risk_to_paper_ledger_vertical_slice():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="controller-deposit-1"
    )

    result = await PaperExecutionController(store).execute_once(
        adapter=engine(),
        market=market(),
        risk_context=context(),
        intent_key="controller-risk-1",
        fill_event_key="controller-fill-1",
    )

    assert result.status == "filled"
    assert result.risk is not None and result.risk.audit_persisted is True
    assert result.risk.report.decision.state is RiskState.NORMAL
    assert result.fill is not None and result.fill.ledger_event_id is not None
    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal("939.94")
    assert Decimal(portfolio["positions"][0]["quantity"]) == Decimal("0.001")
    assert portfolio["live_execution_enabled"] is False
    await store.close()


@pytest.mark.asyncio
async def test_controller_blocks_stale_market_and_does_not_write_a_fill():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="controller-deposit-2"
    )
    stale = market(observed_at=datetime.now(UTC) - timedelta(seconds=30))

    result = await PaperExecutionController(store).execute_once(
        adapter=engine(),
        market=stale,
        risk_context=context(),
        intent_key="controller-risk-2",
        fill_event_key="controller-fill-2",
    )

    assert result.status == "rejected"
    assert result.fill is None
    assert "market_data_stale_or_future_dated" in result.rejection_reasons
    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal("1000")
    assert len(portfolio["events"]) == 1
    await store.close()


@pytest.mark.asyncio
async def test_controller_blocks_when_accounting_evidence_is_not_reconciled():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="controller-deposit-3"
    )

    result = await PaperExecutionController(store).execute_once(
        adapter=engine(),
        market=market(),
        risk_context=context(accounting_reconciled=False),
        intent_key="controller-risk-3",
        fill_event_key="controller-fill-3",
    )

    assert result.status == "rejected"
    assert result.risk is not None
    assert result.risk.report.decision.state is RiskState.BLOCKED
    assert result.fill is None
    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal("1000")
    await store.close()


@pytest.mark.asyncio
async def test_controller_rejects_adapter_strategy_identity_mismatch():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="controller-deposit-4"
    )
    wrong_engine = DeterministicMockPaperEngine(
        strategy_id="unexpected-strategy", quantity=Decimal("0.001")
    )

    result = await PaperExecutionController(store).execute_once(
        adapter=wrong_engine,
        market=market(),
        risk_context=context(),
        intent_key="controller-risk-4",
        fill_event_key="controller-fill-4",
    )

    assert result.status == "rejected"
    assert result.rejection_reasons == ("paper_ledger_write_failed:ValueError",)
    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal("1000")
    await store.close()


@pytest.mark.asyncio
async def test_controller_requires_unique_intent_keys_to_be_immutable():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="controller-deposit-5"
    )
    controller = PaperExecutionController(store)
    first = await controller.execute_once(
        adapter=engine(),
        market=market(),
        risk_context=context(),
        intent_key="controller-risk-5",
        fill_event_key="controller-fill-5",
    )
    assert first.status == "filled"

    replay_with_changed_context = await controller.execute_once(
        adapter=engine(),
        market=market(),
        risk_context=context(daily_loss_pct=0.2),
        intent_key="controller-risk-5",
        fill_event_key="controller-fill-5",
    )

    assert replay_with_changed_context.status == "rejected"
    assert replay_with_changed_context.fill is None
    assert replay_with_changed_context.risk is not None
    assert replay_with_changed_context.risk.audit_persisted is False
    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal("939.94")
    assert len([e for e in portfolio["events"] if e["event_type"] == "FILL"]) == 1
    await store.close()
