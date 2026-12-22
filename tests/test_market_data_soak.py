import asyncio
from datetime import UTC, datetime
from inspect import getsource

import pytest

from bot.market_data_soak import run_market_data_soak


def healthy_payloads():
    now = datetime.now(UTC)
    timestamp = now.isoformat()
    stream = {
        "status": "healthy",
        "heartbeat": {"status": "healthy", "age_seconds": 1, "future_dated": False},
        "sample": {"status": "healthy", "age_seconds": 1, "future_dated": False},
    }
    system = {
        "storage": "ready",
        "live_execution_enabled": False,
        "market_data": {
            "bitcoin_1m": {"status": "healthy", "age_seconds": 30, "future_dated": False, "history_status": "healthy", "history_count": 5, "history_gap_count": 0, "history_future_dated": False, "last_observed_at": timestamp, "last_candle_close_time": timestamp}
        },
        "stream_health": {
            "aggtrade_btcusdt": stream,
            "orderbook_btcusdt": stream,
        },
    }
    flow = {
        "symbol": "BTCUSDT",
        "data": {
            "trade_coverage": "contiguous_in_sample",
            "trades_truncated": False,
            "trade_id_gap_count": 0,
            "duplicate_trade_id_count": 0,
            "future_dated_trade_count": 0,
            "source_health": {
                "aggregate_trades": {
                    "status": "fresh",
                    "trade_freshness": "fresh",
                    "source_id": "binance_spot_aggtrade",
                    "provider": "binance",
                    "market_type": "spot",
                    "endpoint_ids": ["binance_spot_ws_aggtrade"],
                    "upstream_roots": ["binance.com"],
                    "payload_sha256": "b" * 64,
                    "ingested_at": timestamp,
                    "provenance_valid": True,
                    "heartbeat_future_dated": False,
                    "heartbeat_age_seconds": 1,
                    "trade_age_seconds": 1,
                    "last_trade_time": timestamp,
                },
                "orderbook": {
                    "status": "healthy",
                    "collector_heartbeat": "healthy",
                    "heartbeat_future_dated": False,
                    "heartbeat_age_seconds": 1,
                    "sample": {
                        "status": "healthy",
                        "age_seconds": 1,
                        "last_observed_at": timestamp,
                        "symbol": "BTCUSDT",
                        "venue": "binance",
                        "provider": "binance",
                        "source_id": "binance_spot_l2",
                        "source": "binance_spot_diff_depth",
                        "market_type": "spot",
                        "endpoint_id": "binance_spot_ws_diff_depth+rest_depth_snapshot",
                        "upstream_roots": ["binance.com"],
                        "payload_sha256": "a" * 64,
                        "provenance_sha256": "c" * 64,
                        "sequence_id": "12345",
                        "received_at": timestamp,
                        "provenance_valid": True,
                        "best_bid": "59999",
                        "best_ask": "60001",
                        "quote_currency": "USDT",
                        "last_update_id": 12345,
                        "exchange_event_time": timestamp,
                    },
                },
            },
            "data": [{ "orderbook_context": {
                "status": "fresh",
                "data_status": "sequence_synchronised",
                "quote_currency": "USDT",
                "spread_bps": "0.3333",
                "depth_imbalance": "0.1",
            }}],
        },
    }
    return system, flow, now


@pytest.mark.asyncio
async def test_soak_runs_bounded_healthy_cycles_and_only_fetches_read_only_evidence():
    system, flow, now = healthy_payloads()
    calls = []

    async def fetch_system():
        calls.append("system")
        return system

    async def fetch_flow(symbol):
        calls.append(("flow", symbol))
        return flow

    summary = await run_market_data_soak(
        fetch_system_status=fetch_system,
        fetch_flow_analytics=fetch_flow,
        cycles=3,
        interval_seconds=0,
        clock=lambda: now,
    )

    assert len(summary.cycles) == 3
    assert summary.healthy_count == 3
    assert summary.degraded_count == 0
    assert summary.blocked_count == 0
    assert summary.cancelled is False
    assert calls == ["system", ("flow", "BTCUSDT")] * 3
    assert summary.to_payload()["completed_cycles"] == 3
    assert summary.to_payload()["cycles"][0]["source_ages_seconds"]["trade"] == 1
    assert summary.to_payload()["cycles"][0]["source_metrics"]["candle_history_count"] == 5
    assert summary.to_payload()["cycles"][0]["source_metrics"]["candle_history_gap_count"] == 0
    assert 0 <= summary.to_payload()["cycles"][0]["source_ages_seconds"]["orderbook_sample"] <= 1


@pytest.mark.asyncio
async def test_soak_classifies_unhealthy_source_evidence_as_degraded():
    system, flow, now = healthy_payloads()
    system["market_data"]["bitcoin_1m"]["status"] = "stale"

    async def fetch_system():
        return system

    async def fetch_flow(symbol):
        return flow

    summary = await run_market_data_soak(
        fetch_system_status=fetch_system,
        fetch_flow_analytics=fetch_flow,
        cycles=1,
        interval_seconds=0,
        clock=lambda: now,
    )

    assert summary.degraded_count == 1
    assert "bitcoin_candle_not_healthy" in summary.cycles[0].reason_codes


@pytest.mark.asyncio
async def test_soak_classifies_endpoint_failure_and_timeout_as_blocked():
    _, flow, now = healthy_payloads()

    async def failed_system():
        raise RuntimeError("do not expose this provider error")

    async def slow_flow(symbol):
        await asyncio.sleep(1)
        return flow

    summary = await run_market_data_soak(
        fetch_system_status=failed_system,
        fetch_flow_analytics=slow_flow,
        cycles=1,
        interval_seconds=0,
        request_timeout_seconds=0.1,
        clock=lambda: now,
    )

    assert summary.blocked_count == 1
    assert "system_status_fetch_failed" in summary.cycles[0].reason_codes
    assert "flow_analytics_fetch_failed" in summary.cycles[0].reason_codes
    assert "do not expose" not in repr(summary.to_payload())


@pytest.mark.asyncio
async def test_soak_cancellation_is_graceful_and_returns_partial_summary():
    started = asyncio.Event()

    async def waiting_system():
        started.set()
        await asyncio.Event().wait()

    async def unused_flow(symbol):
        raise AssertionError("flow fetch should not follow cancelled system fetch")

    task = asyncio.create_task(
        run_market_data_soak(
            fetch_system_status=waiting_system,
            fetch_flow_analytics=unused_flow,
            cycles=5,
            interval_seconds=0,
            request_timeout_seconds=10,
        )
    )
    await started.wait()
    task.cancel()
    summary = await task

    assert summary.cancelled is True
    assert summary.cycles == ()


def test_soak_validates_cycle_interval_timeout_and_symbol_bounds():
    async def empty_system():
        return {}

    async def empty_flow(symbol):
        return {}

    common = {
        "fetch_system_status": empty_system,
        "fetch_flow_analytics": empty_flow,
        "interval_seconds": 0,
    }
    with pytest.raises(ValueError, match="cycles"):
        asyncio.run(run_market_data_soak(**common, cycles=0))
    with pytest.raises(ValueError, match="interval_seconds"):
        asyncio.run(run_market_data_soak(**{**common, "interval_seconds": -1}, cycles=1))
    with pytest.raises(ValueError, match="request_timeout_seconds"):
        asyncio.run(run_market_data_soak(**common, cycles=1, request_timeout_seconds=31))
    with pytest.raises(ValueError, match="symbol"):
        asyncio.run(run_market_data_soak(**common, cycles=1, symbol="BTC-USDT"))


def test_soak_module_has_no_paper_execution_or_live_order_dependencies():
    import bot.market_data_soak as soak_module

    source = getsource(soak_module)
    forbidden = (
        "PaperExecutionController",
        "PaperBroker",
        "paper_ledger",
        "RiskRuntime",
        "create_order",
        "place_order",
    )
    assert all(name not in source for name in forbidden)



@pytest.mark.asyncio
async def test_soak_classifies_malformed_flow_payload_as_degraded():
    system, _, now = healthy_payloads()

    async def fetch_system():
        return system

    async def malformed_flow(symbol):
        return {"symbol": symbol, "data": {"unexpected": "shape"}}

    summary = await run_market_data_soak(
        fetch_system_status=fetch_system,
        fetch_flow_analytics=malformed_flow,
        cycles=1,
        interval_seconds=0,
        clock=lambda: now,
    )

    assert summary.degraded_count == 1
    assert "flow_buckets_missing" in summary.cycles[0].reason_codes


def test_soak_cli_is_disabled_by_default(monkeypatch):
    from bot.market_data_soak import _run_http_soak

    monkeypatch.delenv("MARKET_DATA_SOAK_ENABLED", raising=False)
    assert asyncio.run(_run_http_soak()) == 0



@pytest.mark.parametrize("value", [float("nan"), float("inf"), float("-inf")])
def test_soak_rejects_non_finite_timing_limits(value):
    from bot.market_data_soak import _validate_limits

    with pytest.raises(ValueError, match="interval_seconds"):
        _validate_limits(1, value, 5)
    with pytest.raises(ValueError, match="request_timeout_seconds"):
        _validate_limits(1, 0, value)


@pytest.mark.parametrize("raw", ["nan", "inf", "-inf"])
def test_soak_environment_float_rejects_non_finite_values(monkeypatch, raw):
    from bot.market_data_soak import _env_float

    monkeypatch.setenv("TEST_SOAK_FLOAT", raw)
    with pytest.raises(ValueError, match="finite"):
        _env_float("TEST_SOAK_FLOAT", 1.0, 0.1, 10.0)
