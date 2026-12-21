from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.market_data_quality import MarketDataQualityReport
from bot.models import MarketObservation
from bot.risk_policy import RiskProfile, RiskState
from bot.risk_runtime import evaluate_and_record_risk_decision
from bot.storage import MarketStore
from bot.strategy_performance import EquityPoint


PROFILE = RiskProfile(3.0, 6.0, 10.0, 4.0, 35.0)


def equity_curve(values):
    start = datetime(2026, 12, 1, tzinfo=UTC)
    return [
        EquityPoint(start + timedelta(hours=index), value)
        for index, value in enumerate(values)
    ]


def healthy_market_data_report(market):
    now = datetime.now(UTC)
    report = MarketDataQualityReport(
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
        book_sample_source_id="binance_spot_l2",
        book_sample_provider="binance",
        book_sample_market_type="spot",
        book_sample_endpoint_id="binance_spot_ws_diff_depth+rest_depth_snapshot",
        book_sample_upstream_roots=("binance.com",),
        book_sample_payload_sha256="a" * 64,
        book_sample_provenance_sha256="c" * 64,
        book_sample_sequence_id="12345",
        book_sample_received_at=datetime.fromisoformat(market.metadata["source_received_at"]),
        book_exchange_event_time=datetime.fromisoformat(market.metadata["exchange_event_time"]),
        trade_source_id="binance_spot_aggtrade",
        trade_provider="binance",
        trade_market_type="spot",
        trade_endpoint_ids=("binance_spot_ws_aggtrade",),
        trade_upstream_roots=("binance.com",),
        trade_payload_sha256="b" * 64,
        trade_ingested_at=now,
    )
    return report.bind_market_observation(market)


def market_observation():
    now = datetime.now(UTC)
    return MarketObservation(
        venue="paper",
        symbol="BTC/USDT",
        observed_at=now,
        bid=Decimal("59999"),
        ask=Decimal("60001"),
        metadata={
            "source": "binance_spot_diff_depth",
            "source_id": "binance_spot_l2",
            "source_provider": "binance",
            "source_market_type": "spot",
            "source_endpoint_id": "binance_spot_ws_diff_depth+rest_depth_snapshot",
            "source_upstream_roots": "binance.com",
            "source_payload_sha256": "a" * 64,
            "source_provenance_sha256": "c" * 64,
            "source_sequence_id": "12345",
            "source_received_at": now.isoformat(),
            "source_venue": "binance",
            "source_symbol": "BTCUSDT",
            "quote_currency": "USDT",
            "source_update_id": "12345",
            "exchange_event_time": now.isoformat(),
        },
    )


def runtime_args(**overrides):
    market = market_observation()
    args = {
        "event_key": "paper-btc-001",
        "strategy_id": "thorchain-btc-accumulator",
        "profile_version": "capital-first-v1",
        "profile": PROFILE,
        "observations": equity_curve([100.0, 101.0, 102.0]),
        "daily_loss_pct": 0.5,
        "max_asset_exposure_pct": 20.0,
        "market_data_evidence": healthy_market_data_report(market),
        "market_observation": market,
        "risk_gateway_healthy": True,
        "accounting_reconciled": True,
    }
    args.update(overrides)
    return args


@pytest.mark.asyncio
async def test_runtime_persists_decision_and_returns_event_id():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    result = await evaluate_and_record_risk_decision(
        store=store, **runtime_args()
    )
    events = await store.get_risk_events(limit=10)

    assert result.audit_persisted is True
    assert result.event_key == "paper-btc-001"
    assert result.strategy_id == "thorchain-btc-accumulator"
    assert result.audit_event_id == events[0].id
    assert result.report.decision.state is RiskState.NORMAL
    assert result.report.decision.allow_new_simulated_entries is True
    assert events[0].state == "NORMAL"
    assert events[0].profile_version == "capital-first-v1"
    assert events[0].payload["strategy_id"] == "thorchain-btc-accumulator"
    assert events[0].payload["decision"]["reasons"] == []
    await store.close()


@pytest.mark.asyncio
async def test_missing_market_data_evidence_forces_block_and_is_audited():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    result = await evaluate_and_record_risk_decision(
        store=store,
        **runtime_args(market_data_evidence=None),
    )
    events = await store.get_risk_events(limit=5)
    assert result.report.decision.state is RiskState.BLOCKED
    assert "market_data_stale" in result.report.decision.reasons
    assert events[0].payload["health"]["market_data_fresh"] is False
    assert events[0].payload["health"]["market_data_evidence"]["reasons"] == [
        "market_data_evidence_missing_or_invalid"
    ]
    await store.close()


@pytest.mark.asyncio
async def test_substituted_depth_update_id_forces_block_and_is_audited():
    from dataclasses import replace

    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    args = runtime_args()
    args["market_observation"] = replace(
        args["market_observation"],
        metadata={**args["market_observation"].metadata, "source_update_id": "12346"},
    )
    result = await evaluate_and_record_risk_decision(store=store, **args)
    events = await store.get_risk_events(limit=5)

    assert result.report.decision.state is RiskState.BLOCKED
    assert "market_data_stale" in result.report.decision.reasons
    assert events[0].payload["health"]["market_observation_binding_valid"] is False
    assert "market_observation_evidence_mismatch" in events[0].payload["health"]["market_data_evidence"]["reasons"]
    assert events[0].payload["health"]["market_data_evidence"]["execution_authorized"] is False
    await store.close()


@pytest.mark.asyncio
async def test_unhealthy_journal_probe_forces_block_even_if_append_recovers():
    class RecoveringStore:
        async def get_risk_events(self, *, limit):
            raise RuntimeError("database read unavailable")

        async def record_risk_event(self, **kwargs):
            assert kwargs["state"] == "BLOCKED"
            return 7

    result = await evaluate_and_record_risk_decision(
        store=RecoveringStore(), **runtime_args()
    )

    assert result.audit_persisted is True
    assert result.audit_event_id == 7
    assert result.audit_error == "journal_preflight_failed:RuntimeError"
    assert result.report.decision.state is RiskState.BLOCKED
    assert result.report.decision.allow_new_simulated_entries is False
    assert "event_journal_unhealthy" in result.report.decision.reasons


@pytest.mark.asyncio
async def test_append_failure_downgrades_normal_decision_to_blocked():
    class FailingAppendStore:
        async def get_risk_events(self, *, limit):
            return []

        async def record_risk_event(self, **kwargs):
            raise RuntimeError("database write unavailable")

    result = await evaluate_and_record_risk_decision(
        store=FailingAppendStore(), **runtime_args()
    )

    assert result.audit_persisted is False
    assert result.audit_event_id is None
    assert result.audit_error == "risk_event_persistence_failed:RuntimeError"
    assert result.report.decision.state is RiskState.BLOCKED
    assert result.report.decision.allow_new_simulated_entries is False
    assert result.report.decision.stop_strategy is True
    assert "risk_event_persistence_failed" in result.report.decision.reasons


@pytest.mark.asyncio
async def test_defensive_equity_curve_is_recorded_as_non_permissive():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    result = await evaluate_and_record_risk_decision(
        store=store,
        **runtime_args(
            event_key="paper-btc-defensive",
            observations=equity_curve([100.0, 110.0, 105.0]),
        ),
    )
    events = await store.get_risk_events(limit=10)

    assert result.audit_persisted is True
    assert result.report.decision.state is RiskState.DEFENSIVE
    assert result.report.decision.allow_new_simulated_entries is False
    assert events[0].state == "DEFENSIVE"
    await store.close()



@pytest.mark.asyncio
async def test_market_observation_quote_mismatch_forces_block_and_is_audited():
    from dataclasses import replace

    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    args = runtime_args()
    args["market_observation"] = replace(args["market_observation"], bid=Decimal("59998"))
    result = await evaluate_and_record_risk_decision(store=store, **args)
    events = await store.get_risk_events(limit=5)

    assert result.report.decision.state is RiskState.BLOCKED
    assert "market_data_stale" in result.report.decision.reasons
    assert events[0].payload["health"]["market_observation_binding_valid"] is False
    assert "market_observation_evidence_mismatch" in events[0].payload["health"]["market_data_evidence"]["reasons"]
    assert events[0].payload["health"]["market_data_evidence"]["execution_authorized"] is False
    await store.close()
