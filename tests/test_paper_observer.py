from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import event

from bot.models import MarketObservation
from bot.market_data_quality import MarketDataQualityReport
from market_data_fixtures import TestOnlyTrustedMarketDataReport, bind_test_market_observation
from bot.paper_controller import (
    DeterministicMockPaperEngine,
    PaperExecutionController,
    PaperRiskContext,
)
from bot.paper_observer import (
    PaperMarketMark,
    get_paper_run_status,
    record_paper_observation,
    run_paper_observer_loop,
    start_paper_run,
    stop_paper_run,
)
from bot.risk_policy import RiskProfile
from bot.storage import MarketStore, PaperPortfolio
from bot.strategy_performance import EquityPoint


STRATEGY = "paper-observer-test"
PROFILE = RiskProfile(3.0, 6.0, 10.0, 4.0, 35.0)


def healthy_market_data(at: datetime, market: MarketObservation) -> MarketDataQualityReport:
    report = TestOnlyTrustedMarketDataReport(
        symbol="BTCUSDT",
        checked_at=at,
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
        book_sample_update_id=12345,
        book_best_bid=str(market.bid),
        book_best_ask=str(market.ask),
        book_sample_symbol=market.metadata["source_symbol"],
        book_sample_venue=market.metadata["source_venue"],
        book_sample_source=market.metadata["source"],
        book_exchange_event_time=datetime.fromisoformat(market.metadata["exchange_event_time"]),
    )
    return bind_test_market_observation(report, market)


def context(at: datetime, market: MarketObservation) -> PaperRiskContext:
    return PaperRiskContext(
        profile=PROFILE,
        profile_version="observer-test-v1",
        equity_observations=(
            EquityPoint(at - timedelta(hours=1), 1000.0),
            EquityPoint(at, 1000.0),
        ),
        daily_loss_pct=0.0,
        max_asset_exposure_pct=10.0,
        market_data_quality=healthy_market_data(at, market),
        risk_gateway_healthy=True,
        accounting_reconciled=True,
    )


async def populated_store(database_url="sqlite+aiosqlite:///:memory:"):
    store = MarketStore(database_url)
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY,
        initial_cash="1000",
        event_key="observer-opening-deposit",
    )
    at = datetime.now(UTC)
    market = MarketObservation(
        venue="paper",
        symbol="BTC/USD",
        observed_at=at,
        bid=Decimal("59999"),
        ask=Decimal("60001"),
        metadata={
            "source": "test_usd_spot_depth",
            "source_venue": "test-usd-venue",
            "source_symbol": "BTCUSD",
            "quote_currency": "USD",
            "source_update_id": "12345",
            "exchange_event_time": at.isoformat(),
        },
    )
    result = await PaperExecutionController(store).execute_once(
        adapter=DeterministicMockPaperEngine(
            strategy_id=STRATEGY,
            quantity=Decimal("0.001"),
            estimated_fee=Decimal("0.06"),
        ),
        market=market,
        risk_context=context(at, market),
        intent_key="observer-risk-fill",
        fill_event_key="observer-paper-fill",
    )
    assert result.status == "filled"
    return store, at


def btc_mark(at: datetime, price="61000"):
    return PaperMarketMark(
        asset="BTC",
        source="binance_spot_public",
        venue="binance",
        symbol="BTCUSDT",
        observed_at=at,
        mark_price=Decimal(price),
        price_type="last",
    )


@pytest.mark.asyncio
async def test_observer_records_provenance_mark_and_equity_atomically():
    store, at = await populated_store()
    started = await start_paper_run(
        store,
        run_id="observer-run-complete",
        strategy_id=STRATEGY,
        config={"interval_seconds": 15, "mark_max_age_seconds": 30},
        started_at=at,
    )
    assert started["status"] == "RUNNING"
    cycle_time = datetime.now(UTC)
    mark = btc_mark(cycle_time - timedelta(seconds=1))
    result = await record_paper_observation(
        store,
        run_id="observer-run-complete",
        observation_key="cycle-0001",
        marks=[mark],
        observed_at=cycle_time,
    )
    assert result["status"] == "COMPLETE"
    assert Decimal(result["equity_usd"]) == Decimal("1000.94")
    assert Decimal(result["unrealized_pnl_usd"]) == Decimal("0.94")

    replay = await record_paper_observation(
        store,
        run_id="observer-run-complete",
        observation_key="cycle-0001",
        marks=[mark],
        observed_at=cycle_time,
    )
    assert replay["replayed"] is True
    assert replay["payload_hash"] == result["payload_hash"]

    second_cycle_time = datetime.now(UTC)
    second = await record_paper_observation(
        store,
        run_id="observer-run-complete",
        observation_key="cycle-0002",
        marks=[btc_mark(second_cycle_time - timedelta(seconds=1), price="60000")],
        observed_at=second_cycle_time,
    )
    assert second["status"] == "COMPLETE"
    status = await get_paper_run_status(store, run_id="observer-run-complete")
    assert status["observations_count"] == 2
    assert status["complete_count"] == 2
    assert status["equity_snapshot_count"] == 2
    assert Decimal(status["max_drawdown_pct"]) > 0
    assert Decimal(status["period_return_pct"]) < 0
    history = await store.get_paper_equity_history(STRATEGY)
    assert history["snapshot_count"] == 2
    assert Decimal(history["points"][0]["equity_usd"]) == Decimal("1000.94")
    await store.close()


@pytest.mark.asyncio
async def test_observer_persists_blocked_cycle_for_missing_or_stale_marks():
    store, at = await populated_store()
    await start_paper_run(
        store,
        run_id="observer-run-stale",
        strategy_id=STRATEGY,
        config={"interval_seconds": 15},
        started_at=at,
    )
    result = await record_paper_observation(
        store,
        run_id="observer-run-stale",
        observation_key="cycle-stale",
        marks=[btc_mark(datetime.now(UTC) - timedelta(seconds=60), price="61000")],
        observed_at=datetime.now(UTC),
        max_mark_age_seconds=30,
    )
    assert result["status"] == "BLOCKED"
    assert "stale_mark" in result["block_reasons"]
    assert result["equity_usd"] is None
    status = await get_paper_run_status(store, run_id="observer-run-stale")
    assert status["blocked_count"] == 1
    history = await store.get_paper_equity_history(STRATEGY)
    assert history["snapshot_count"] == 0
    await store.close()


@pytest.mark.asyncio
async def test_observer_blocks_unreconciled_ledger_without_creating_equity():
    store, at = await populated_store()
    await start_paper_run(
        store,
        run_id="observer-run-corrupt",
        strategy_id=STRATEGY,
        config={},
        started_at=at,
    )
    async with store.sessions() as session:
        async with session.begin():
            portfolio = await session.get(PaperPortfolio, STRATEGY)
            portfolio.cash_balance = Decimal("999")

    result = await record_paper_observation(
        store,
        run_id="observer-run-corrupt",
        observation_key="cycle-corrupt",
        marks=[btc_mark(datetime.now(UTC) - timedelta(seconds=1))],
        observed_at=datetime.now(UTC),
    )
    assert result["status"] == "BLOCKED"
    assert "accounting_unreconciled" in result["block_reasons"]
    assert result["equity_usd"] is None
    await store.close()


@pytest.mark.asyncio
async def test_observer_run_recovers_after_database_restart_and_can_stop(tmp_path):
    database_url = f"sqlite+aiosqlite:///{tmp_path / 'observer.sqlite3'}"
    store, at = await populated_store(database_url)
    await start_paper_run(
        store,
        run_id="observer-run-restart",
        strategy_id=STRATEGY,
        config={"interval_seconds": 10},
        started_at=at,
    )
    result = await record_paper_observation(
        store,
        run_id="observer-run-restart",
        observation_key="cycle-before-restart",
        marks=[btc_mark(datetime.now(UTC) - timedelta(seconds=1))],
        observed_at=datetime.now(UTC),
    )
    assert result["status"] == "COMPLETE"
    await store.close()

    recovered = MarketStore(database_url)
    await recovered.initialize()
    status = await get_paper_run_status(recovered, run_id="observer-run-restart")
    assert status["status"] == "RUNNING"
    assert status["observations_count"] == 1
    assert status["complete_count"] == 1

    stopped = await stop_paper_run(
        recovered,
        run_id="observer-run-restart",
        ended_at=at + timedelta(minutes=1),
    )
    assert stopped["status"] == "STOPPED"
    assert stopped["observations_count"] == 1
    await recovered.close()


@pytest.mark.asyncio
async def test_observer_requires_complete_marks_and_rejects_changed_replay():
    store, at = await populated_store()
    await start_paper_run(
        store,
        run_id="observer-run-idempotency",
        strategy_id=STRATEGY,
        config={},
        started_at=at,
    )
    cycle_time = datetime.now(UTC)
    missing = await record_paper_observation(
        store,
        run_id="observer-run-idempotency",
        observation_key="cycle-missing",
        marks=[],
        observed_at=cycle_time,
    )
    assert missing["status"] == "BLOCKED"
    assert "missing_marks:BTC" in missing["block_reasons"]

    second_cycle_time = datetime.now(UTC)
    first_mark = btc_mark(second_cycle_time - timedelta(seconds=1), price="61000")
    first = await record_paper_observation(
        store,
        run_id="observer-run-idempotency",
        observation_key="cycle-immutable",
        marks=[first_mark],
        observed_at=second_cycle_time,
    )
    with pytest.raises(ValueError, match="different content"):
        await record_paper_observation(
            store,
            run_id="observer-run-idempotency",
            observation_key="cycle-immutable",
            marks=[btc_mark(second_cycle_time - timedelta(seconds=1), price="62000")],
            observed_at=second_cycle_time,
        )
    assert first["status"] == "COMPLETE"
    await store.close()


@pytest.mark.asyncio
async def test_scheduled_observer_loop_persists_a_cycle_and_can_resume():
    store, at = await populated_store()
    await start_paper_run(
        store,
        run_id="observer-run-loop",
        strategy_id=STRATEGY,
        config={"interval_seconds": 1},
        started_at=at,
    )

    async def provider(strategy_id):
        assert strategy_id == STRATEGY
        return [btc_mark(datetime.now(UTC))]

    result = await run_paper_observer_loop(
        store,
        run_id="observer-run-loop",
        mark_provider=provider,
        interval_seconds=1,
        max_cycles=1,
    )
    assert result["cycles_this_process"] == 1
    assert result["run"]["status"] == "RUNNING"
    assert result["run"]["complete_count"] == 1
    await store.close()


@pytest.mark.asyncio
async def test_scheduled_observer_records_provider_failures_as_blocked_cycles():
    store, at = await populated_store()
    await start_paper_run(
        store,
        run_id="observer-run-provider-error",
        strategy_id=STRATEGY,
        config={"interval_seconds": 1},
        started_at=at,
    )

    async def broken_provider(strategy_id):
        raise RuntimeError("provider credentials or network must not be persisted")

    result = await run_paper_observer_loop(
        store,
        run_id="observer-run-provider-error",
        mark_provider=broken_provider,
        max_cycles=1,
    )
    assert result["cycles_this_process"] == 1
    assert result["run"]["blocked_count"] == 1
    assert result["run"]["complete_count"] == 0
    await store.close()



@pytest.mark.asyncio
async def test_observer_rolls_back_equity_snapshot_when_observation_insert_fails():
    store, at = await populated_store()
    run_id = "observer-run-atomic-failure"
    await start_paper_run(
        store,
        run_id=run_id,
        strategy_id=STRATEGY,
        config={"interval_seconds": 15},
        started_at=at,
    )
    cycle_time = datetime.now(UTC)
    mark = btc_mark(cycle_time - timedelta(seconds=1))
    failed = False

    def fail_observation_insert(
        connection, cursor, statement, parameters, context, executemany
    ):
        nonlocal failed
        if "INSERT INTO paper_run_observations" in statement:
            failed = True
            raise RuntimeError("injected observation persistence failure")

    event.listen(store.engine.sync_engine, "before_cursor_execute", fail_observation_insert)
    try:
        with pytest.raises(RuntimeError, match="injected observation persistence failure"):
            await record_paper_observation(
                store,
                run_id=run_id,
                observation_key="cycle-atomic-failure",
                marks=[mark],
                observed_at=cycle_time,
            )
    finally:
        event.remove(
            store.engine.sync_engine,
            "before_cursor_execute",
            fail_observation_insert,
        )

    assert failed is True
    status = await get_paper_run_status(store, run_id=run_id)
    assert status["observations_count"] == 0
    assert status["blocked_count"] == 0
    assert status["equity_snapshot_count"] == 0
    history = await store.get_paper_equity_history(STRATEGY)
    assert history["snapshot_count"] == 0
    await store.close()


@pytest.mark.asyncio
async def test_observer_status_bounds_recent_rows_and_reports_scheduler_and_quote_health():
    store, at = await populated_store()
    run_id = "observer-run-telemetry"
    await start_paper_run(
        store,
        run_id=run_id,
        strategy_id=STRATEGY,
        config={"interval_seconds": 15, "max_mark_age_seconds": 10},
        started_at=at,
    )
    for index in range(3):
        cycle_time = datetime.now(UTC) + timedelta(microseconds=index)
        result = await record_paper_observation(
            store,
            run_id=run_id,
            observation_key=f"cycle-telemetry-{index}",
            marks=[btc_mark(cycle_time - timedelta(seconds=1))],
            observed_at=cycle_time,
            max_mark_age_seconds=10,
        )
        assert result["status"] == "COMPLETE"

    status = await get_paper_run_status(
        store, run_id=run_id, recent_observation_limit=2
    )
    assert status["observations_count"] == 3
    assert status["complete_count"] == 3
    assert status["equity_snapshot_count"] == 3
    assert len(status["recent_observations"]) == 2
    assert [row["observation_key"] for row in status["recent_observations"]] == [
        "cycle-telemetry-1", "cycle-telemetry-2"
    ]
    assert status["scheduler_health"]["status"] == "healthy"
    assert status["scheduler_health"]["expected_interval_seconds"] == 15
    assert status["quote_freshness"]["status"] == "fresh"
    assert status["quote_freshness"]["mark_count"] == 1
    assert status["quote_freshness"]["max_mark_age_seconds"] <= 10
    assert status["live_execution_enabled"] is False
    await store.close()



@pytest.mark.asyncio
async def test_observer_rolls_back_when_equity_snapshot_insert_fails():
    store, at = await populated_store()
    run_id = "observer-run-snapshot-insert-failure"
    await start_paper_run(
        store,
        run_id=run_id,
        strategy_id=STRATEGY,
        config={"interval_seconds": 15},
        started_at=at,
    )
    cycle_time = datetime.now(UTC)
    failed = False

    def fail_snapshot_insert(
        connection, cursor, statement, parameters, context, executemany
    ):
        nonlocal failed
        if "INSERT INTO paper_equity_snapshots" in statement:
            failed = True
            raise RuntimeError("injected equity snapshot persistence failure")

    event.listen(store.engine.sync_engine, "before_cursor_execute", fail_snapshot_insert)
    try:
        with pytest.raises(RuntimeError, match="injected equity snapshot persistence failure"):
            await record_paper_observation(
                store,
                run_id=run_id,
                observation_key="cycle-snapshot-insert-failure",
                marks=[btc_mark(cycle_time - timedelta(seconds=1))],
                observed_at=cycle_time,
            )
    finally:
        event.remove(
            store.engine.sync_engine,
            "before_cursor_execute",
            fail_snapshot_insert,
        )

    assert failed is True
    status = await get_paper_run_status(store, run_id=run_id)
    assert status["observations_count"] == 0
    assert status["blocked_count"] == 0
    assert status["equity_snapshot_count"] == 0
    history = await store.get_paper_equity_history(STRATEGY)
    assert history["snapshot_count"] == 0
    await store.close()


@pytest.mark.asyncio
async def test_observer_streams_full_equity_history_for_metrics_beyond_recent_window():
    store, at = await populated_store()
    run_id = "observer-run-streamed-equity-history"
    await start_paper_run(
        store,
        run_id=run_id,
        strategy_id=STRATEGY,
        config={"interval_seconds": 15},
        started_at=at,
    )
    prices = ["61000", "50000", "62000", "63000", "64000"]
    for index, price in enumerate(prices):
        cycle_time = datetime.now(UTC) + timedelta(seconds=index + 1)
        result = await record_paper_observation(
            store,
            run_id=run_id,
            observation_key=f"cycle-streamed-{index}",
            marks=[btc_mark(cycle_time - timedelta(milliseconds=100), price=price)],
            observed_at=cycle_time,
        )
        assert result["status"] == "COMPLETE"

    status = await get_paper_run_status(
        store, run_id=run_id, recent_observation_limit=2
    )
    equities = [
        Decimal("1000.94"),
        Decimal("989.94"),
        Decimal("1001.94"),
        Decimal("1002.94"),
        Decimal("1003.94"),
    ]
    expected_drawdown = (
        (max(equities[:2]) - equities[1]) / max(equities[:2]) * Decimal("100")
    )
    expected_return = (
        (equities[-1] - equities[0]) / equities[0] * Decimal("100")
    )
    assert len(status["recent_observations"]) == 2
    assert status["equity_snapshot_count"] == 5
    assert Decimal(status["latest_equity_usd"]) == equities[-1]
    assert Decimal(status["max_drawdown_pct"]) == expected_drawdown
    assert Decimal(status["period_return_pct"]) == expected_return
    await store.close()


@pytest.mark.asyncio
async def test_observer_refuses_btc_base_portfolio_until_btc_valuation_exists():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY,
        initial_cash="0.135",
        base_currency="BTC",
        event_key="observer-btc-deposit",
    )
    with pytest.raises(ValueError, match="BTC valuation is not implemented"):
        await start_paper_run(
            store,
            run_id="observer-btc-run",
            strategy_id=STRATEGY,
            config={"live_execution_enabled": False},
        )
    await store.close()


@pytest.mark.asyncio
async def test_usd_observer_refuses_non_usd_portfolio_without_writing_usd_equity(monkeypatch):
    store, at = await populated_store()
    run_id = "observer-run-currency-guard"
    await start_paper_run(
        store,
        run_id=run_id,
        strategy_id=STRATEGY,
        config={},
        started_at=at,
    )
    original_get_portfolio = store.get_paper_portfolio

    async def report_btc_base_currency(*args, **kwargs):
        result = await original_get_portfolio(*args, **kwargs)
        result["base_currency"] = "BTC"
        return result

    monkeypatch.setattr(store, "get_paper_portfolio", report_btc_base_currency)
    with pytest.raises(ValueError, match="USD paper observer cannot value a non-USD portfolio"):
        await record_paper_observation(
            store,
            run_id=run_id,
            observation_key="cycle-wrong-currency",
            marks=[btc_mark(datetime.now(UTC) - timedelta(seconds=1))],
            observed_at=datetime.now(UTC),
        )

    history = await store.get_paper_equity_history(STRATEGY)
    assert history["snapshot_count"] == 0
    status = await get_paper_run_status(store, run_id=run_id)
    assert status["observations_count"] == 0
    await store.close()
