from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.models import MarketObservation
from bot.market_data_quality import MarketDataQualityReport
from market_data_fixtures import TestOnlyTrustedMarketDataReport, bind_test_market_observation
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


def healthy_market_data(now, observation):
    exchange_time = datetime.fromisoformat(observation.metadata["exchange_event_time"])
    report = TestOnlyTrustedMarketDataReport(
        symbol=observation.metadata["source_symbol"],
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
        book_sample_observed_at=observation.observed_at,
        book_best_bid=str(observation.bid),
        book_best_ask=str(observation.ask),
        book_sample_update_id=12345,
        book_sample_symbol=observation.metadata["source_symbol"],
        book_sample_venue=observation.metadata["source_venue"],
        book_sample_source=observation.metadata["source"],
        book_exchange_event_time=exchange_time,
    )
    return bind_test_market_observation(report, observation)


def context(market_observation=None, **overrides):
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
        "market_data_quality": healthy_market_data(now, market_observation) if market_observation is not None else None,
        "risk_gateway_healthy": True,
        "accounting_reconciled": True,
    }
    values.update(overrides)
    return PaperRiskContext(**values)


def market(*, observed_at=None, symbol="BTC/USD"):
    now = observed_at or datetime.now(UTC)
    is_usdt = symbol.endswith("/USDT")
    return MarketObservation(
        venue="paper",
        symbol=symbol,
        observed_at=now,
        bid=Decimal("59999"),
        ask=Decimal("60001"),
        metadata={
            "source": "binance_spot_diff_depth" if is_usdt else "test_usd_spot_depth",
            "source_venue": "binance" if is_usdt else "test-usd-venue",
            "source_symbol": "BTCUSDT" if is_usdt else "BTCUSD",
            "quote_currency": "USDT" if is_usdt else "USD",
            "source_update_id": "12345",
            "exchange_event_time": now.isoformat(),
        },
    )


def engine():
    return DeterministicMockPaperEngine(
        strategy_id=STRATEGY,
        quantity=Decimal("0.001"),
        estimated_fee=Decimal("0.06"),
        estimated_slippage_bps=Decimal("5"),
    )


@pytest.mark.parametrize(
    ("base_currency", "initial_cash"),
    [("USD", "1000"), ("BTC", "1")],
)
@pytest.mark.asyncio
async def test_controller_rejects_usdt_market_quote_for_non_usdt_portfolio(
    base_currency, initial_cash
):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY,
        initial_cash=initial_cash,
        base_currency=base_currency,
        event_key=f"controller-deposit-{base_currency.lower()}",
    )

    observation = market(symbol="BTC/USDT")
    result = await PaperExecutionController(store).execute_once(
        adapter=engine(),
        market=observation,
        risk_context=context(observation),
        intent_key="controller-risk-1",
        fill_event_key="controller-fill-1",
    )

    assert result.status == "rejected"
    assert result.risk is not None and result.risk.audit_persisted is True
    assert result.risk.report.decision.state is RiskState.NORMAL
    assert result.fill is None
    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal(initial_cash)
    assert portfolio["base_currency"] == base_currency
    assert portfolio["positions"] == []
    assert portfolio["live_execution_enabled"] is False
    await store.close()


@pytest.mark.asyncio
async def test_controller_blocks_when_typed_market_data_evidence_is_missing():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="controller-no-market-evidence"
    )
    observation = market()
    result = await PaperExecutionController(store).execute_once(
        adapter=engine(),
        market=observation,
        risk_context=context(market_data_quality=None),
        intent_key="controller-risk-no-market-evidence",
        fill_event_key="controller-fill-no-market-evidence",
    )
    assert result.status == "rejected"
    assert result.fill is None
    assert result.risk is not None
    assert result.risk.report.decision.state is RiskState.BLOCKED
    assert "market_data_stale" in result.risk.report.decision.reasons
    events = await store.get_risk_events(limit=5)
    assert events[0].payload["health"]["market_data_fresh"] is False
    assert events[0].payload["health"]["market_data_evidence"]["reasons"] == [
        "market_data_evidence_missing_or_invalid"
    ]
    await store.close()


@pytest.mark.asyncio
async def test_controller_blocks_stale_market_and_does_not_write_a_fill():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="controller-deposit-2"
    )
    stale = market(observed_at=datetime.now(UTC) - timedelta(seconds=30))
    fresh_observation = market()

    result = await PaperExecutionController(store).execute_once(
        adapter=engine(),
        market=stale,
        risk_context=context(fresh_observation),
        intent_key="controller-risk-2",
        fill_event_key="controller-fill-2",
    )

    assert result.status == "rejected"
    assert result.fill is None
    assert "market_data_stale" in result.rejection_reasons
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

    observation = market()
    result = await PaperExecutionController(store).execute_once(
        adapter=engine(),
        market=observation,
        risk_context=context(observation, accounting_reconciled=False),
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

    observation = market()
    result = await PaperExecutionController(store).execute_once(
        adapter=wrong_engine,
        market=observation,
        risk_context=context(observation),
        intent_key="controller-risk-4",
        fill_event_key="controller-fill-4",
    )

    assert result.status == "rejected"
    assert result.rejection_reasons == ("accounting_unreconciled",)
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
    observation = market()
    first = await controller.execute_once(
        adapter=engine(),
        market=observation,
        risk_context=context(observation),
        intent_key="controller-risk-5",
        fill_event_key="controller-fill-5",
    )
    assert first.status == "filled"

    replay_with_changed_context = await controller.execute_once(
        adapter=engine(),
        market=observation,
        risk_context=context(observation, daily_loss_pct=0.2),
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

@pytest.mark.asyncio
async def test_controller_binds_risk_authorization_to_order_market_and_fill_key():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="controller-deposit-fingerprint"
    )
    controller = PaperExecutionController(store)
    observation = market()
    risk_context = context(observation)
    first = await controller.execute_once(
        adapter=engine(),
        market=observation,
        risk_context=risk_context,
        intent_key="controller-risk-fingerprint",
        fill_event_key="controller-fill-fingerprint",
    )
    assert first.status == "filled"

    changed_order = await controller.execute_once(
        adapter=DeterministicMockPaperEngine(
            strategy_id=STRATEGY,
            quantity=Decimal("0.002"),
            estimated_fee=Decimal("0.06"),
            estimated_slippage_bps=Decimal("5"),
        ),
        market=observation,
        risk_context=risk_context,
        intent_key="controller-risk-fingerprint",
        fill_event_key="controller-fill-fingerprint",
    )
    assert changed_order.status == "rejected"
    assert changed_order.risk is not None
    assert changed_order.risk.audit_persisted is False

    changed_fill_key = await controller.execute_once(
        adapter=engine(),
        market=observation,
        risk_context=risk_context,
        intent_key="controller-risk-fingerprint",
        fill_event_key="controller-fill-alternate",
    )
    assert changed_fill_key.status == "rejected"
    assert changed_fill_key.risk is not None
    assert changed_fill_key.risk.audit_persisted is False

    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal("939.94")
    assert len([event for event in portfolio["events"] if event["event_type"] == "FILL"]) == 1
    await store.close()


@pytest.mark.asyncio
async def test_controller_replay_with_same_order_and_event_keys_is_idempotent():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="controller-deposit-replay"
    )
    controller = PaperExecutionController(store)
    observation = market()
    risk_context = context(observation)
    first = await controller.execute_once(
        adapter=engine(),
        market=observation,
        risk_context=risk_context,
        intent_key="controller-risk-replay",
        fill_event_key="controller-fill-replay",
    )
    replay = await controller.execute_once(
        adapter=engine(),
        market=observation,
        risk_context=risk_context,
        intent_key="controller-risk-replay",
        fill_event_key="controller-fill-replay",
    )

    assert first.status == "filled"
    assert replay.status == "filled"
    assert replay.fill is not None
    assert replay.fill.ledger_event_id == first.fill.ledger_event_id
    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal("939.94")
    assert len([event for event in portfolio["events"] if event["event_type"] == "FILL"]) == 1
    await store.close()


@pytest.mark.asyncio
async def test_controller_recovers_paper_portfolio_after_database_restart(tmp_path):
    database_path = tmp_path / "paper-restart.sqlite3"
    database_url = f"sqlite+aiosqlite:///{database_path}"
    observed_at = datetime.now(UTC)
    observation = market(observed_at=observed_at)
    risk_context = context(observation)
    controller_keys = {
        "intent_key": "controller-restart-risk",
        "fill_event_key": "controller-restart-fill",
    }

    first_store = MarketStore(database_url)
    await first_store.initialize()
    await first_store.open_paper_portfolio(
        strategy_id=STRATEGY,
        initial_cash="1000",
        event_key="controller-restart-deposit",
    )
    first_result = await PaperExecutionController(first_store).execute_once(
        adapter=engine(),
        market=observation,
        risk_context=risk_context,
        **controller_keys,
    )
    assert first_result.status == "filled"
    assert first_result.fill is not None
    original_fill_id = first_result.fill.ledger_event_id
    before_restart = await first_store.get_paper_portfolio(STRATEGY)
    assert Decimal(before_restart["cash_balance"]) == Decimal("939.94")
    assert Decimal(before_restart["positions"][0]["quantity"]) == Decimal("0.001")
    assert Decimal(before_restart["positions"][0]["average_cost"]) == Decimal("60060")
    await first_store.close()

    # A new engine and repository instance simulate a full process restart.
    recovered_store = MarketStore(database_url)
    await recovered_store.initialize()
    recovered_before_replay = await recovered_store.get_paper_portfolio(STRATEGY)
    assert recovered_before_replay is not None
    assert Decimal(recovered_before_replay["cash_balance"]) == Decimal("939.94")
    assert len([
        event for event in recovered_before_replay["events"]
        if event["event_type"] == "FILL"
    ]) == 1

    replay = await PaperExecutionController(recovered_store).execute_once(
        adapter=engine(),
        market=observation,
        risk_context=risk_context,
        **controller_keys,
    )
    assert replay.status == "filled"
    assert replay.fill is not None
    assert replay.fill.ledger_event_id == original_fill_id

    # A changed quote under the same intent identity must fail closed after restart.
    changed_quote = market(observed_at=observed_at + timedelta(seconds=1))
    changed_replay = await PaperExecutionController(recovered_store).execute_once(
        adapter=engine(),
        market=changed_quote,
        risk_context=risk_context,
        **controller_keys,
    )
    assert changed_replay.status == "rejected"
    assert changed_replay.fill is None
    assert changed_replay.risk is not None
    assert changed_replay.risk.audit_persisted is False

    recovered = await recovered_store.get_paper_portfolio(STRATEGY)
    assert recovered is not None
    assert Decimal(recovered["initial_cash"]) == Decimal("1000")
    assert Decimal(recovered["cash_balance"]) == Decimal("939.94")
    assert len([
        event for event in recovered["events"]
        if event["event_type"] == "FILL"
    ]) == 1
    fill_event = next(
        event for event in recovered["events"]
        if event["event_type"] == "FILL"
    )
    assert Decimal(fill_event["fee"]) == Decimal("0.06")
    assert Decimal(fill_event["realized_pnl"]) == Decimal("0")
    assert Decimal(recovered["positions"][0]["quantity"]) == Decimal("0.001")
    assert Decimal(recovered["positions"][0]["average_cost"]) == Decimal("60060")

    # Mark-to-market is explicit and persisted as a complete USD snapshot.
    mark_price = Decimal("61000")
    market_value = Decimal(recovered["positions"][0]["quantity"]) * mark_price
    unrealized_pnl = market_value - Decimal(recovered["positions"][0]["cost_basis"])
    valuation = {
        "status": "complete",
        "base_currency": "USD",
        "live_execution_enabled": False,
        "observed_at": (observed_at + timedelta(minutes=1)).isoformat(),
        "equity_usd": str(Decimal(recovered["cash_balance"]) + market_value),
        "cash_balance_usd": recovered["cash_balance"],
        "market_value_usd": str(market_value),
        "unrealized_pnl_usd": str(unrealized_pnl),
    }
    snapshot = await recovered_store.record_paper_equity_snapshot(
        strategy_id=STRATEGY,
        snapshot_key="controller-restart-equity",
        valuation=valuation,
    )
    assert snapshot["replayed"] is False
    history = await recovered_store.get_paper_equity_history(STRATEGY)
    assert history is not None
    assert history["snapshot_count"] == 1
    point = history["points"][0]
    assert Decimal(point["equity_usd"]) == Decimal("1000.94")
    assert Decimal(point["cash_balance_usd"]) == Decimal("939.94")
    assert Decimal(point["market_value_usd"]) == Decimal("61")
    assert Decimal(point["unrealized_pnl_usd"]) == Decimal("0.94")
    assert history["live_execution_enabled"] is False
    await recovered_store.close()
