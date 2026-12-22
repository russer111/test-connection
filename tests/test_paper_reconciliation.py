from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import event, select
from sqlalchemy.orm.attributes import flag_modified

from market_data_fixtures import TestOnlyTrustedMarketDataReport, bind_test_market_observation
from bot.models import MarketObservation
from bot.paper_controller import (
    DeterministicMockPaperEngine,
    PaperExecutionController,
    PaperRiskContext,
)
from bot.paper_reconciliation import reconcile_paper_portfolio
from bot.risk_policy import RiskProfile
from bot.storage import MarketStore, PaperLedgerEvent, PaperPortfolio, PaperPosition
from bot.strategy_performance import EquityPoint


PROFILE = RiskProfile(3.0, 6.0, 10.0, 4.0, 35.0)
STRATEGY = "paper-reconciliation-test"


def healthy_market_data_report(at, market):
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
        book_best_bid=str(market.bid),
        book_best_ask=str(market.ask),
        book_sample_update_id=12345,
        book_sample_symbol=market.metadata["source_symbol"],
        book_sample_venue=market.metadata["source_venue"],
        book_sample_source=market.metadata["source"],
        book_exchange_event_time=datetime.fromisoformat(market.metadata["exchange_event_time"]),
    )
    return bind_test_market_observation(report, market)


def risk_context(now, market):
    return PaperRiskContext(
        profile=PROFILE,
        profile_version="reconciliation-test-v1",
        equity_observations=(
            EquityPoint(now - timedelta(hours=1), 1000.0),
            EquityPoint(now, 1000.0),
        ),
        daily_loss_pct=0.0,
        max_asset_exposure_pct=10.0,
        market_data_quality=healthy_market_data_report(now, market),
        risk_gateway_healthy=True,
        accounting_reconciled=True,
    )


def market():
    now = datetime.now(UTC)
    return MarketObservation(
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


async def populated_store():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="reconcile-deposit"
    )
    observation = market()
    result = await PaperExecutionController(store).execute_once(
        adapter=DeterministicMockPaperEngine(
            strategy_id=STRATEGY,
            quantity=Decimal("0.001"),
            estimated_fee=Decimal("0.06"),
            estimated_slippage_bps=Decimal("5"),
        ),
        market=observation,
        risk_context=risk_context(observation.observed_at, observation),
        intent_key="reconcile-risk",
        fill_event_key="reconcile-fill",
    )
    assert result.status == "filled"
    return store


@pytest.mark.asyncio
async def test_reconciliation_rebuilds_cash_positions_and_realized_pnl():
    store = await populated_store()
    report = await reconcile_paper_portfolio(store, STRATEGY)
    assert report["status"] == "RECONCILED"
    assert report["events_checked"] == 2
    assert Decimal(report["expected_cash"]) == Decimal("939.94")
    assert Decimal(report["expected_positions"]["BTC"]["quantity"]) == Decimal("0.001")
    assert Decimal(report["expected_positions"]["BTC"]["average_cost"]) == Decimal("60060")
    assert Decimal(report["realized_pnl_from_fills"]) == Decimal("0")
    assert report["unrealized_pnl"] is None
    assert report["live_execution_enabled"] is False
    await store.close()


@pytest.mark.asyncio
async def test_reconciliation_blocks_cash_and_position_tampering():
    store = await populated_store()
    async with store.sessions() as session:
        async with session.begin():
            portfolio = await session.get(PaperPortfolio, STRATEGY)
            portfolio.cash_balance = Decimal("950")
            position = await session.scalar(
                select(PaperPosition).where(
                    PaperPosition.strategy_id == STRATEGY,
                    PaperPosition.asset == "BTC",
                )
            )
            position.quantity = Decimal("0.002")
    report = await reconcile_paper_portfolio(store, STRATEGY)
    assert report["status"] == "BLOCKED"
    assert "cash_balance_mismatch" in report["issues"]
    assert "position_value_mismatch:BTC" in report["issues"]
    await store.close()


@pytest.mark.asyncio
async def test_reconciliation_blocks_payload_tampering_without_repairing_it():
    store = await populated_store()
    async with store.sessions() as session:
        async with session.begin():
            portfolio = await session.get(PaperPortfolio, STRATEGY)
            original_cash = Decimal(portfolio.cash_balance)
            ledger_event = await session.scalar(
                select(PaperLedgerEvent).where(
                    PaperLedgerEvent.strategy_id == STRATEGY,
                    PaperLedgerEvent.event_type == "FILL",
                )
            )
            ledger_event.payload["quantity"] = "0.003"
            flag_modified(ledger_event, "payload")
    report = await reconcile_paper_portfolio(store, STRATEGY)
    assert report["status"] == "BLOCKED"
    assert any(issue.startswith("payload_hash_mismatch:") for issue in report["issues"])
    assert any(issue.startswith("fill_payload_mismatch:") for issue in report["issues"])
    async with store.sessions() as session:
        persisted = await session.get(PaperPortfolio, STRATEGY)
        assert Decimal(persisted.cash_balance) == original_cash
    await store.close()


@pytest.mark.asyncio
async def test_reconciliation_reports_missing_portfolio_as_blocked():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    report = await reconcile_paper_portfolio(store, "does-not-exist")
    assert report["status"] == "BLOCKED"
    assert report["issues"] == ["portfolio_missing"]
    await store.close()


@pytest.mark.asyncio
async def test_controller_blocks_new_paper_entry_when_independent_reconciliation_fails():
    store = await populated_store()
    async with store.sessions() as session:
        async with session.begin():
            portfolio = await session.get(PaperPortfolio, STRATEGY)
            portfolio.cash_balance = Decimal("999")

    result = await PaperExecutionController(store).execute_once(
        adapter=DeterministicMockPaperEngine(
            strategy_id=STRATEGY,
            quantity=Decimal("0.001"),
            estimated_fee=Decimal("0.06"),
            estimated_slippage_bps=Decimal("5"),
        ),
        market=(observation := market()),
        risk_context=risk_context(observation.observed_at, observation),
        intent_key="reconcile-blocked-risk",
        fill_event_key="reconcile-blocked-fill",
    )
    assert result.status == "rejected"
    assert result.fill is None
    assert result.risk is not None
    assert result.risk.report.decision.allow_new_simulated_entries is False
    report = await reconcile_paper_portfolio(store, STRATEGY)
    assert report["status"] == "BLOCKED"
    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert len([event for event in portfolio["events"] if event["event_type"] == "FILL"]) == 1
    await store.close()



@pytest.mark.asyncio
async def test_reconciliation_starts_explicit_sqlite_read_snapshot():
    store = await populated_store()
    statements = []

    def capture_sql(_connection, _cursor, statement, _parameters, _context, _executemany):
        statements.append(statement.strip().upper())

    event.listen(store.engine.sync_engine, "before_cursor_execute", capture_sql)
    try:
        report = await reconcile_paper_portfolio(store, STRATEGY)
    finally:
        event.remove(store.engine.sync_engine, "before_cursor_execute", capture_sql)

    assert report["status"] == "RECONCILED"
    assert statements
    assert statements[0] == "BEGIN"
    await store.close()



@pytest.mark.asyncio
async def test_initial_deposit_replay_rejects_tampered_persisted_payload():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY,
        initial_cash="1000",
        event_key="deposit-replay-integrity",
    )
    async with store.sessions() as session:
        async with session.begin():
            deposit = await session.scalar(
                select(PaperLedgerEvent).where(
                    PaperLedgerEvent.event_key == "deposit-replay-integrity"
                )
            )
            deposit.payload["tampered_marker"] = True
            flag_modified(deposit, "payload")

    with pytest.raises(ValueError, match="deposit replay integrity"):
        await store.open_paper_portfolio(
            strategy_id=STRATEGY,
            initial_cash="1000",
            event_key="deposit-replay-integrity",
        )
    await store.close()


@pytest.mark.asyncio
async def test_initial_deposit_replay_rejects_inconsistent_portfolio_identity():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY,
        initial_cash="1000",
        event_key="deposit-portfolio-identity",
    )
    async with store.sessions() as session:
        async with session.begin():
            portfolio = await session.get(PaperPortfolio, STRATEGY)
            portfolio.initial_cash = Decimal("999")

    with pytest.raises(ValueError, match="deposit replay integrity"):
        await store.open_paper_portfolio(
            strategy_id=STRATEGY,
            initial_cash="1000",
            event_key="deposit-portfolio-identity",
        )
    await store.close()


@pytest.mark.asyncio
async def test_initial_deposit_replay_rejects_missing_portfolio():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY,
        initial_cash="1000",
        event_key="deposit-missing-portfolio",
    )
    async with store.sessions() as session:
        async with session.begin():
            portfolio = await session.get(PaperPortfolio, STRATEGY)
            await session.delete(portfolio)

    with pytest.raises(ValueError, match="deposit replay integrity"):
        await store.open_paper_portfolio(
            strategy_id=STRATEGY,
            initial_cash="1000",
            event_key="deposit-missing-portfolio",
        )
    await store.close()


@pytest.mark.asyncio
async def test_paper_fill_replay_rejects_tampered_persisted_payload():
    store = await populated_store()
    async with store.sessions() as session:
        async with session.begin():
            fill = await session.scalar(
                select(PaperLedgerEvent).where(
                    PaperLedgerEvent.strategy_id == STRATEGY,
                    PaperLedgerEvent.event_type == "FILL",
                )
            )
            fill.payload["tampered_marker"] = True
            flag_modified(fill, "payload")
            fill_payload = dict(fill.payload)
            fill_values = {
                "event_key": fill.event_key,
                "risk_event_key": fill.risk_event_key,
                "risk_event_id": fill.risk_event_id,
                "asset": fill.asset,
                "side": fill.side,
                "quantity": str(fill.quantity),
                "price": str(fill.price),
                "fee": str(fill.fee),
            }

    with pytest.raises(ValueError, match="fill replay integrity"):
        await store.record_paper_fill(
            strategy_id=STRATEGY,
            **fill_values,
            intent_fingerprint=fill_payload["intent_fingerprint"],
            quote_currency=fill_payload["quote_currency"],
        )
    await store.close()
