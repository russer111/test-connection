import asyncio
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from market_data_fixtures import TestOnlyTrustedMarketDataReport, bind_test_market_observation
from bot.models import MarketObservation, Side, TradeProposal
from bot.paper import PaperBroker
from bot.paper_ledger import simulate_and_record_paper_fill
from bot.paper_intent import build_paper_intent_payload, fingerprint_paper_intent
from bot.paper_reconciliation import reconcile_paper_portfolio
from bot.risk_policy import RiskProfile
from bot.risk_runtime import evaluate_and_record_risk_decision
from bot.storage import MarketStore
from bot.strategy_performance import EquityPoint


PROFILE = RiskProfile(3.0, 6.0, 10.0, 4.0, 35.0)
STRATEGY = "thorchain-btc-accumulator"


def make_order(now, *, risk_event_key="paper-intent-001", symbol="BTC/USD"):
    proposal = TradeProposal(
        strategy=STRATEGY,
        venue="paper",
        symbol=symbol,
        side=Side.BUY,
        quantity=Decimal("0.01"),
        reference_price=Decimal("10000"),
        created_at=now,
        estimated_fee=Decimal("1"),
        estimated_slippage_bps=Decimal("5"),
        risk_event_key=risk_event_key,
    )
    market = MarketObservation(
        venue="paper",
        symbol=symbol,
        observed_at=now,
        bid=Decimal("9999"),
        ask=Decimal("10001"),
        metadata={
            "source": "test_usd_spot_depth",
            "source_venue": "test-usd-venue",
            "source_symbol": "BTCUSD",
            "quote_currency": "USD",
            "source_update_id": "12345",
            "exchange_event_time": now.isoformat(),
        },
    )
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


async def make_authorized_risk_event(
    store,
    event_key="paper-intent-001",
    market=None,
    *,
    fill_event_key="paper-fill-001",
    asset="BTC",
    quote_currency="USD",
    side="BUY",
    quantity="0.01",
    price="10000",
    fee="0",
):
    now = datetime.now(UTC)
    symbol = f"{asset}/{quote_currency}"
    market = market or make_order(now)[1]
    proposal = TradeProposal(
        strategy=STRATEGY,
        venue=market.venue,
        symbol=symbol,
        side=Side(side.lower()),
        quantity=Decimal(str(quantity)),
        reference_price=Decimal(str(price)),
        created_at=now,
        estimated_fee=Decimal(str(fee)),
        estimated_slippage_bps=Decimal("5"),
        risk_event_key=event_key,
    )
    intent_payload = build_paper_intent_payload(proposal, market, fill_event_key)
    result = await evaluate_and_record_risk_decision(
        store=store,
        event_key=event_key,
        strategy_id=STRATEGY,
        profile_version="capital-first-v1",
        profile=PROFILE,
        observations=[
            EquityPoint(now - timedelta(hours=1), 1000.0),
            EquityPoint(now, 1001.0),
        ],
        daily_loss_pct=0.1,
        max_asset_exposure_pct=10.0,
        market_data_evidence=healthy_market_data_report(market),
        market_observation=market,
        risk_gateway_healthy=True,
        accounting_reconciled=True,
        intent_fingerprint=fingerprint_paper_intent(intent_payload),
        intent_payload=intent_payload,
    )
    assert result.audit_persisted is True
    return result


@pytest.mark.asyncio
async def test_open_paper_portfolio_is_idempotent_and_records_virtual_deposit():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    first = await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="opening-deposit-001"
    )
    replay = await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000.00", event_key="opening-deposit-001"
    )
    assert first == replay
    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert portfolio["initial_cash"] == "1000.0000000000"
    assert portfolio["cash_balance"] == "1000.0000000000"
    assert len(portfolio["events"]) == 1
    assert portfolio["events"][0]["event_type"] == "INITIAL_DEPOSIT"
    assert portfolio["live_execution_enabled"] is False
    await store.close()


@pytest.mark.asyncio
async def test_simulation_bridge_persists_fill_and_updates_virtual_cash():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="opening-deposit-002"
    )
    proposal, market = make_order(datetime.now(UTC))
    risk = await make_authorized_risk_event(store, market=market, fee="1")

    fill = await simulate_and_record_paper_fill(
        store=store,
        broker=PaperBroker(),
        proposal=proposal,
        market=market,
        risk_evaluation=risk,
        fill_event_key="paper-fill-001",
    )

    assert fill.ledger_event_id is not None
    assert fill.risk_event_id == risk.audit_event_id
    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal("899")
    assert Decimal(portfolio["positions"][0]["quantity"]) == Decimal("0.01")
    assert portfolio["events"][0]["risk_event_key"] == risk.event_key
    await store.close()


@pytest.mark.asyncio
async def test_paper_ledger_allows_only_one_fill_per_risk_authorization():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="opening-single-use-risk"
    )
    risk = await make_authorized_risk_event(store, fill_event_key="single-use-fill-1")
    args = {
        "strategy_id": STRATEGY,
        "risk_event_key": risk.event_key,
        "risk_event_id": risk.audit_event_id,
        "intent_fingerprint": risk.intent_fingerprint,
        "asset": "BTC",
        "side": "BUY",
        "quantity": "0.01",
        "price": "10000",
    }
    await store.record_paper_fill(**{**args, "event_key": "single-use-fill-1"})
    with pytest.raises(ValueError, match="already been consumed"):
        await store.record_paper_fill(**{**args, "event_key": "single-use-fill-2"})
    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal("900")
    assert len(portfolio["events"]) == 2  # initial deposit + exactly one fill
    await store.close()


@pytest.mark.asyncio
async def test_paper_ledger_concurrent_fill_cannot_reuse_single_risk_authorization():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY,
        initial_cash="1000",
        event_key="opening-concurrent-single-use-risk",
    )
    risk = await make_authorized_risk_event(
        store,
        "concurrent-single-use-risk",
        fill_event_key="concurrent-single-use-fill-a",
    )
    common = {
        "strategy_id": STRATEGY,
        "risk_event_key": risk.event_key,
        "risk_event_id": risk.audit_event_id,
        "intent_fingerprint": risk.intent_fingerprint,
        "asset": "BTC",
        "side": "BUY",
        "quantity": "0.01",
        "price": "10000",
    }

    outcomes = await asyncio.gather(
        store.record_paper_fill(**{**common, "event_key": "concurrent-single-use-fill-a"}),
        store.record_paper_fill(**{**common, "event_key": "concurrent-single-use-fill-b"}),
        return_exceptions=True,
    )
    successes = [item for item in outcomes if isinstance(item, int)]
    failures = [item for item in outcomes if isinstance(item, Exception)]
    assert len(successes) == 1
    assert len(failures) == 1
    assert isinstance(failures[0], ValueError)
    assert "already been consumed" in str(failures[0])

    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal("900")
    assert len([event for event in portfolio["events"] if event["event_type"] == "FILL"]) == 1
    await store.close()


@pytest.mark.asyncio
async def test_paper_ledger_rejects_direct_fill_parameter_substitution():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="opening-direct-tamper"
    )
    risk = await make_authorized_risk_event(
        store, "direct-tamper-risk", fill_event_key="direct-tamper-fill"
    )
    with pytest.raises(ValueError, match="does not match the persisted authorized intent"):
        await store.record_paper_fill(
            strategy_id=STRATEGY,
            event_key="direct-tamper-fill",
            risk_event_key=risk.event_key,
            risk_event_id=risk.audit_event_id,
            intent_fingerprint=risk.intent_fingerprint,
            asset="BTC",
            side="BUY",
            quantity="0.02",
            price="10000",
            fee="1",
        )
    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal("1000")
    assert portfolio["positions"] == []
    await store.close()


@pytest.mark.asyncio
async def test_paper_ledger_rejects_missing_or_non_normal_risk_authorization():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="opening-deposit-003"
    )
    with pytest.raises(ValueError, match="matching persisted NORMAL"):
        await store.record_paper_fill(
            strategy_id=STRATEGY,
            event_key="fill-no-risk",
            risk_event_key="missing-risk",
            risk_event_id=999,
            intent_fingerprint="0" * 64,
            asset="BTC",
            side="BUY",
            quantity="0.01",
            price="10000",
        )
    await store.close()


@pytest.mark.asyncio
async def test_paper_ledger_rejects_overspend_and_short_sell_without_mutation():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="50", event_key="opening-deposit-004"
    )
    risk = await make_authorized_risk_event(store, fill_event_key="fill-overspend", quantity="1", price="100", fee="0")
    with pytest.raises(ValueError, match="insufficient virtual cash"):
        await store.record_paper_fill(
            strategy_id=STRATEGY,
            event_key="fill-overspend",
            risk_event_key=risk.event_key,
            risk_event_id=risk.audit_event_id,
            intent_fingerprint=risk.intent_fingerprint,
            asset="BTC",
            side="BUY",
            quantity="1",
            price="100",
        )
    short_risk = await make_authorized_risk_event(store, "paper-intent-short", fill_event_key="fill-short", side="SELL", quantity="0.01", price="100", fee="0")
    with pytest.raises(ValueError, match="exceeds available virtual position"):
        await store.record_paper_fill(
            strategy_id=STRATEGY,
            event_key="fill-short",
            risk_event_key=short_risk.event_key,
            risk_event_id=short_risk.audit_event_id,
            intent_fingerprint=short_risk.intent_fingerprint,
            asset="BTC",
            side="SELL",
            quantity="0.01",
            price="100",
        )
    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal("50")
    assert portfolio["positions"] == []
    assert len(portfolio["events"]) == 1
    await store.close()


@pytest.mark.asyncio
async def test_paper_ledger_rejects_reused_event_key_with_changed_fill():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="opening-deposit-005"
    )
    risk = await make_authorized_risk_event(store, fill_event_key="fill-key-reuse")
    args = {
        "strategy_id": STRATEGY,
        "event_key": "fill-key-reuse",
        "risk_event_key": risk.event_key,
        "risk_event_id": risk.audit_event_id,
        "intent_fingerprint": risk.intent_fingerprint,
        "asset": "BTC",
        "side": "BUY",
        "quantity": "0.01",
        "price": "10000",
    }
    await store.record_paper_fill(**args)
    with pytest.raises(ValueError, match="different content"):
        await store.record_paper_fill(**{**args, "quantity": "0.02"})
    await store.close()


@pytest.mark.asyncio
async def test_paper_ledger_rejects_risk_authorization_for_another_strategy():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="opening-deposit-006"
    )
    now = datetime.now(UTC)
    market = make_order(now)[1]
    risk = await evaluate_and_record_risk_decision(
        store=store,
        event_key="foreign-risk-event",
        strategy_id="other-strategy",
        profile_version="capital-first-v1",
        profile=PROFILE,
        observations=[
            EquityPoint(now - timedelta(hours=1), 1000.0),
            EquityPoint(now, 1001.0),
        ],
        daily_loss_pct=0.1,
        max_asset_exposure_pct=10.0,
        market_data_evidence=healthy_market_data_report(market),
        market_observation=market,
        risk_gateway_healthy=True,
        accounting_reconciled=True,
    )
    with pytest.raises(ValueError, match="matching persisted NORMAL"):
        await store.record_paper_fill(
            strategy_id=STRATEGY,
            event_key="fill-foreign-risk",
            risk_event_key=risk.event_key,
            risk_event_id=risk.audit_event_id,
            intent_fingerprint="0" * 64,
            asset="BTC",
            side="BUY",
            quantity="0.01",
            price="10000",
        )
    await store.close()


@pytest.mark.asyncio
async def test_paper_execution_bridge_rejects_quote_not_matching_portfolio_base_currency():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY,
        initial_cash="1000",
        base_currency="EUR",
        event_key="opening-deposit-007",
    )
    proposal, market = make_order(datetime.now(UTC))
    risk = await make_authorized_risk_event(store, market=market)
    with pytest.raises(ValueError, match="quote currency must match portfolio base currency"):
        await simulate_and_record_paper_fill(
            store=store,
            broker=PaperBroker(),
            proposal=proposal,
            market=market,
            risk_evaluation=risk,
            fill_event_key="paper-fill-eur",
        )
    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal("1000")
    assert len(portfolio["events"]) == 1
    await store.close()


@pytest.mark.asyncio
async def test_paper_ledger_records_negative_realized_pnl_without_corrupting_cash():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY, initial_cash="1000", event_key="opening-deposit-loss"
    )
    buy_risk = await make_authorized_risk_event(store, "paper-intent-loss-buy", fill_event_key="fill-loss-buy", fee="1")
    await store.record_paper_fill(
        strategy_id=STRATEGY,
        event_key="fill-loss-buy",
        risk_event_key=buy_risk.event_key,
        risk_event_id=buy_risk.audit_event_id,
        intent_fingerprint=buy_risk.intent_fingerprint,
        asset="BTC",
        side="BUY",
        quantity="0.01",
        price="10000",
        fee="1",
    )
    sell_risk = await make_authorized_risk_event(store, "paper-intent-loss-sell", fill_event_key="fill-loss-sell", side="SELL", price="9000", fee="1")
    await store.record_paper_fill(
        strategy_id=STRATEGY,
        event_key="fill-loss-sell",
        risk_event_key=sell_risk.event_key,
        risk_event_id=sell_risk.audit_event_id,
        intent_fingerprint=sell_risk.intent_fingerprint,
        asset="BTC",
        side="SELL",
        quantity="0.01",
        price="9000",
        fee="1",
    )
    portfolio = await store.get_paper_portfolio(STRATEGY)
    sell_event = next(item for item in portfolio["events"] if item["event_key"] == "fill-loss-sell")
    assert Decimal(sell_event["realized_pnl"]) == Decimal("-12")
    assert Decimal(portfolio["cash_balance"]) == Decimal("988")
    assert portfolio["positions"] == []
    await store.close()


@pytest.mark.asyncio
async def test_btc_base_portfolio_accounts_for_altcoin_trade_and_fee_in_btc():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY,
        initial_cash="0.135",
        base_currency="BTC",
        event_key="opening-btc-deposit-001",
    )
    risk = await make_authorized_risk_event(store, fill_event_key="paper-fill-rune-btc-001", asset="RUNE", quote_currency="BTC", quantity="100", price="0.0001", fee="0.00001")
    await store.record_paper_fill(
        strategy_id=STRATEGY,
        event_key="paper-fill-rune-btc-001",
        risk_event_key=risk.event_key,
        risk_event_id=risk.audit_event_id,
        intent_fingerprint=risk.intent_fingerprint,
        asset="RUNE",
        side="BUY",
        quantity="100",
        price="0.0001",
        fee="0.00001",
        quote_currency="BTC",
    )

    portfolio = await store.get_paper_portfolio(STRATEGY)
    reconciliation = await reconcile_paper_portfolio(store, STRATEGY)
    assert portfolio["base_currency"] == "BTC"
    assert Decimal(portfolio["cash_balance"]) == Decimal("0.12499")
    assert Decimal(portfolio["positions"][0]["quantity"]) == Decimal("100")
    assert Decimal(portfolio["positions"][0]["average_cost"]) == Decimal("0.0001001")
    fill_event = next(item for item in portfolio["events"] if item["event_key"] == "paper-fill-rune-btc-001")
    assert fill_event["quote_currency"] == "BTC"
    assert reconciliation["status"] == "RECONCILED"
    assert Decimal(reconciliation["expected_cash"]) == Decimal("0.12499")
    await store.close()

@pytest.mark.asyncio
async def test_btc_base_portfolio_rejects_usd_quoted_fill_without_mutation():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY,
        initial_cash="0.135",
        base_currency="BTC",
        event_key="opening-btc-deposit-002",
    )
    risk = await make_authorized_risk_event(store, fill_event_key="btc-portfolio-usd-fill", quantity="0.001", price="60000", fee="0")
    with pytest.raises(ValueError, match="quote currency must match portfolio base currency"):
        await store.record_paper_fill(
            strategy_id=STRATEGY,
            event_key="btc-portfolio-usd-fill",
            risk_event_key=risk.event_key,
            risk_event_id=risk.audit_event_id,
        intent_fingerprint=risk.intent_fingerprint,
            asset="BTC",
            side="BUY",
            quantity="0.001",
            price="60000",
            quote_currency="USD",
        )
    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal("0.135")
    assert portfolio["positions"] == []
    assert len(portfolio["events"]) == 1
    await store.close()



@pytest.mark.asyncio
async def test_paper_ledger_preserves_high_precision_btc_price_and_quantity():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY,
        initial_cash="0.135",
        base_currency="BTC",
        event_key="opening-high-precision-btc",
    )
    risk = await make_authorized_risk_event(store, "high-precision-btc-intent", fill_event_key="high-precision-btc-fill", asset="RUNE", quote_currency="BTC", quantity="0.123456789012345678", price="0.000000012345678901", fee="0.0000000001")
    quantity = Decimal("0.123456789012345678")
    price = Decimal("0.000000012345678901")
    await store.record_paper_fill(
        strategy_id=STRATEGY,
        event_key="high-precision-btc-fill",
        risk_event_key=risk.event_key,
        risk_event_id=risk.audit_event_id,
        intent_fingerprint=risk.intent_fingerprint,
        asset="RUNE",
        side="BUY",
        quantity=str(quantity),
        price=str(price),
        fee="0.0000000001",
        quote_currency="BTC",
    )

    portfolio = await store.get_paper_portfolio(STRATEGY)
    position = portfolio["positions"][0]
    event = next(item for item in portfolio["events"] if item["event_key"] == "high-precision-btc-fill")
    expected_average_cost = (
        Decimal("0.0000000016") / quantity
    ).quantize(Decimal("0.000000000000000001"))

    assert Decimal(portfolio["cash_balance"]) == Decimal("0.1349999984")
    assert Decimal(position["quantity"]) == quantity
    assert Decimal(position["average_cost"]) == expected_average_cost
    assert Decimal(event["price"]) == price
    assert Decimal(event["quantity"]) == quantity
    assert event["accounting_version"] == 2

    reconciliation = await reconcile_paper_portfolio(store, STRATEGY)
    assert reconciliation["status"] == "RECONCILED"
    assert reconciliation["issues"] == []
    await store.close()


@pytest.mark.asyncio
async def test_high_precision_btc_sell_pnl_matches_rounded_cash_proceeds():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY,
        initial_cash="0.135",
        base_currency="BTC",
        event_key="opening-high-precision-sell",
    )
    quantity = "0.123456789012345678"
    price = "0.000000012345678901"
    buy_risk = await make_authorized_risk_event(store, "high-precision-sell-buy", fill_event_key="high-precision-sell-buy-fill", asset="RUNE", quote_currency="BTC", quantity=quantity, price=price, fee="0.0000000001")
    await store.record_paper_fill(
        strategy_id=STRATEGY,
        event_key="high-precision-sell-buy-fill",
        risk_event_key=buy_risk.event_key,
        risk_event_id=buy_risk.audit_event_id,
        intent_fingerprint=buy_risk.intent_fingerprint,
        asset="RUNE",
        side="BUY",
        quantity=quantity,
        price=price,
        fee="0.0000000001",
        quote_currency="BTC",
    )
    sell_risk = await make_authorized_risk_event(store, "high-precision-sell-exit", fill_event_key="high-precision-sell-exit-fill", asset="RUNE", quote_currency="BTC", side="SELL", quantity=quantity, price=price, fee="0.0000000001")
    await store.record_paper_fill(
        strategy_id=STRATEGY,
        event_key="high-precision-sell-exit-fill",
        risk_event_key=sell_risk.event_key,
        risk_event_id=sell_risk.audit_event_id,
        intent_fingerprint=sell_risk.intent_fingerprint,
        asset="RUNE",
        side="SELL",
        quantity=quantity,
        price=price,
        fee="0.0000000001",
        quote_currency="BTC",
    )

    portfolio = await store.get_paper_portfolio(STRATEGY)
    sell_event = next(
        item for item in portfolio["events"]
        if item["event_key"] == "high-precision-sell-exit-fill"
    )
    assert Decimal(portfolio["cash_balance"]) == Decimal("0.1349999998")
    assert Decimal(sell_event["cash_delta"]) == Decimal("0.0000000014")
    assert Decimal(sell_event["realized_pnl"]) == Decimal("-0.0000000002")
    assert portfolio["positions"] == []

    reconciliation = await reconcile_paper_portfolio(store, STRATEGY)
    assert reconciliation["status"] == "RECONCILED"
    assert reconciliation["issues"] == []
    await store.close()


@pytest.mark.asyncio
async def test_concurrent_distinct_authorizations_cannot_overspend_one_portfolio(tmp_path):
    database_url = f"sqlite+aiosqlite:///{tmp_path / 'paper-concurrency.db'}"
    store = MarketStore(database_url)
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY,
        initial_cash="100",
        event_key="opening-concurrent-fills",
    )
    risk_a = await make_authorized_risk_event(
        store,
        "concurrent-risk-a",
        fill_event_key="concurrent-fill-a",
        quantity="1",
        price="70",
        fee="0",
    )
    risk_b = await make_authorized_risk_event(
        store,
        "concurrent-risk-b",
        fill_event_key="concurrent-fill-b",
        quantity="1",
        price="70",
        fee="0",
    )

    async def record(risk, event_key):
        return await store.record_paper_fill(
            strategy_id=STRATEGY,
            event_key=event_key,
            risk_event_key=risk.event_key,
            risk_event_id=risk.audit_event_id,
            intent_fingerprint=risk.intent_fingerprint,
            asset="BTC",
            side="BUY",
            quantity="1",
            price="70",
            fee="0",
        )

    outcomes = await asyncio.gather(
        record(risk_a, "concurrent-fill-a"),
        record(risk_b, "concurrent-fill-b"),
        return_exceptions=True,
    )
    successful = [item for item in outcomes if not isinstance(item, BaseException)]
    assert len(successful) == 1

    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal("30")
    assert Decimal(portfolio["positions"][0]["quantity"]) == Decimal("1")
    assert len(portfolio["events"]) == 2
    reconciliation = await reconcile_paper_portfolio(store, STRATEGY)
    assert reconciliation["status"] == "RECONCILED"
    assert reconciliation["issues"] == []
    await store.close()


@pytest.mark.asyncio
async def test_storage_rejects_normal_risk_event_with_unhealthy_persisted_evidence():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id=STRATEGY,
        initial_cash="1000",
        event_key="opening-forged-risk-health",
    )
    now = datetime.now(UTC)
    proposal, market = make_order(now, risk_event_key="forged-risk-health")
    fill_key = "forged-risk-health-fill"
    intent_payload = build_paper_intent_payload(proposal, market, fill_key)
    fingerprint = fingerprint_paper_intent(intent_payload)
    risk_id = await store.record_risk_event(
        event_key="forged-risk-health",
        state="NORMAL",
        payload={
            "strategy_id": STRATEGY,
            "intent_payload": intent_payload,
            "intent_fingerprint": fingerprint,
            "decision": {
                "state": "NORMAL",
                "allow_new_simulated_entries": True,
                "stop_strategy": False,
                "require_human_review": False,
            },
            "health": {
                "market_data_fresh": False,
                "market_observation_binding_valid": False,
                "risk_gateway_healthy": False,
                "event_journal_healthy": True,
                "accounting_reconciled": False,
                "market_data_evidence": {
                    "status": "blocked",
                    "execution_authorized": False,
                },
            },
        },
    )
    with pytest.raises(ValueError, match="health evidence is not fully healthy"):
        await store.record_paper_fill(
            strategy_id=STRATEGY,
            event_key=fill_key,
            risk_event_key="forged-risk-health",
            risk_event_id=risk_id,
            intent_fingerprint=fingerprint,
            asset="BTC",
            side="BUY",
            quantity="0.01",
            price="10000",
            fee="1",
            quote_currency="USD",
        )
    portfolio = await store.get_paper_portfolio(STRATEGY)
    assert Decimal(portfolio["cash_balance"]) == Decimal("1000")
    assert portfolio["positions"] == []
    await store.close()
