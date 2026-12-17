from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from bot.risk_snapshot import (
    build_risk_snapshot,
    calculate_btc_risk_metrics,
    calculate_pool_liquidity_change,
    calculate_oracle_divergence,
    calculate_stablecoin_depeg,
    calculate_protocol_incident_status,
)


def test_incomplete_risk_snapshot_fails_closed():
    snapshot = build_risk_snapshot(
        inputs={"bitcoin_1m": {"status": "healthy"}},
        missing_inputs=["portfolio_exposure", "oracle_divergence"],
        generated_at=datetime(2026, 12, 17, tzinfo=UTC),
    )
    assert snapshot["schema_version"] == "1.0"
    assert snapshot["state"] == "blocked_incomplete_inputs"
    assert snapshot["coverage_complete"] is False
    assert snapshot["new_risk_allowed"] is False
    assert snapshot["execution_authorized"] is False
    assert snapshot["missing_inputs"] == ["oracle_divergence", "portfolio_exposure"]


def test_unhealthy_input_blocks_even_when_required_metrics_are_present():
    snapshot = build_risk_snapshot(
        inputs={"bitcoin_1m": {"status": "stale"}, "thorchain_pool": {"status": "healthy"}},
        missing_inputs=[],
    )
    assert snapshot["state"] == "blocked_unhealthy_inputs"
    assert snapshot["unhealthy_inputs"] == ["bitcoin_1m"]
    assert snapshot["new_risk_allowed"] is False


def test_complete_inputs_only_become_ready_for_manual_review_not_trade_authorized():
    snapshot = build_risk_snapshot(
        inputs={"bitcoin_1m": {"status": "healthy"}, "thorchain_pool": {"status": "healthy"}},
        missing_inputs=[],
    )
    assert snapshot["state"] == "ready_for_manual_review"
    assert snapshot["coverage_complete"] is True
    assert snapshot["new_risk_allowed"] is False
    assert snapshot["execution_authorized"] is False


def test_btc_risk_metrics_calculate_five_minute_move_and_realized_volatility():
    now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=UTC)
    candles = [
        SimpleNamespace(
            open_time=now - timedelta(minutes=6 - index),
            close_time=now - timedelta(minutes=6 - index) + timedelta(seconds=59),
            close=Decimal(str(100 + index)),
        )
        for index in range(6)
    ]
    metrics = calculate_btc_risk_metrics(candles, now=now)
    assert metrics["status"] == "healthy"
    assert metrics["window_candles"] == 6
    assert metrics["five_minute_move_pct"] > 0
    assert metrics["realized_volatility_5m_pct"] > 0
    assert metrics["method"] == "sqrt_sum_squared_log_returns"


def test_btc_risk_metrics_fail_closed_on_candle_gap():
    now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=UTC)
    candles = [
        SimpleNamespace(
            open_time=(
                now - timedelta(minutes=6 - index)
                + (timedelta(minutes=1) if index == 3 else timedelta())
            ),
            close_time=now - timedelta(minutes=6 - index) + timedelta(seconds=59),
            close=Decimal("100"),
        )
        for index in range(6)
    ]
    metrics = calculate_btc_risk_metrics(candles, now=now)
    assert metrics["status"] == "unknown"
    assert metrics["reason"] == "one_minute_candle_gap"


def test_pool_liquidity_change_uses_two_fresh_observations():
    now = datetime(2026, 12, 17, 12, 0, 0, tzinfo=UTC)
    snapshots = [
        SimpleNamespace(
            pool="BTC.BTC",
            observed_at=now - timedelta(minutes=2),
            liquidity_usd=Decimal("1000000"),
        ),
        SimpleNamespace(
            pool="BTC.BTC",
            observed_at=now - timedelta(seconds=30),
            liquidity_usd=Decimal("900000"),
        ),
    ]
    metrics = calculate_pool_liquidity_change(snapshots, now=now)
    assert metrics["status"] == "healthy"
    assert metrics["change_pct"] == -10
    assert metrics["elapsed_seconds"] == 90


def test_pool_liquidity_change_requires_two_observations():
    metrics = calculate_pool_liquidity_change([])
    assert metrics["status"] == "unknown"
    assert metrics["reason"] == "need_two_pool_observations"


def test_oracle_divergence_accepts_small_deviation_and_flags_large_deviation():
    normal = calculate_oracle_divergence(100_000, 100_500)
    alert = calculate_oracle_divergence(100_000, 102_000)
    assert normal["status"] == "healthy"
    assert normal["divergence_pct"] == 0.5
    assert normal["threshold_calibrated"] is False
    assert alert["status"] == "review_required"
    assert alert["divergence_pct"] == 2.0


def test_oracle_divergence_fails_closed_when_reference_price_is_missing():
    result = calculate_oracle_divergence(None, 100_000)
    assert result["status"] == "unknown"


def test_stablecoin_depeg_marks_fresh_prices_healthy_and_depeg_for_review():
    now = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
    observations = [
        SimpleNamespace(
            symbol="USDC",
            name="USD Coin",
            price_usd=Decimal("0.999"),
            observed_at=now - timedelta(seconds=20),
        ),
        SimpleNamespace(
            symbol="USDT",
            name="Tether",
            price_usd=Decimal("0.98"),
            observed_at=now - timedelta(seconds=15),
        ),
    ]
    result = calculate_stablecoin_depeg(observations, ["USDC", "USDT"], now=now)
    assert result["status"] == "review_required"
    assert result["review_symbols"] == ["USDT"]
    assert result["prices"]["USDC"]["depeg_pct"] == -0.1
    assert result["reserve_attestation_checked"] is False
    assert result["threshold_calibrated"] is False


def test_stablecoin_depeg_fails_closed_for_missing_or_stale_quotes():
    now = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
    missing = calculate_stablecoin_depeg([], ["USDC"], now=now)
    stale = calculate_stablecoin_depeg(
        [SimpleNamespace(
            symbol="USDC",
            name="USD Coin",
            price_usd=Decimal("1"),
            observed_at=now - timedelta(minutes=10),
        )],
        ["USDC"],
        now=now,
    )
    assert missing["status"] == "unknown"
    assert stale["status"] == "stale"


def test_protocol_incident_triage_blocks_on_high_priority_news():
    now = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
    heartbeat = SimpleNamespace(
        last_success_at=now - timedelta(seconds=30),
        status="healthy",
    )
    article = SimpleNamespace(
        title="THORChain security breach reported",
        source_name="Protocol feed",
        trust_tier="primary",
        severity="critical_review",
        tags="|THORCHAIN|SECURITY|",
        url="https://example.com/incident",
        fetched_at=now - timedelta(seconds=20),
    )
    result = calculate_protocol_incident_status([article], heartbeat, now=now)
    assert result["status"] == "review_required"
    assert result["incident_count"] == 1
    assert result["incidents"][0]["trust_tier"] == "primary"


def test_protocol_incident_triage_requires_fresh_news_collection():
    now = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
    heartbeat = SimpleNamespace(
        last_success_at=now - timedelta(minutes=20),
        status="healthy",
    )
    result = calculate_protocol_incident_status([], heartbeat, now=now)
    assert result["status"] == "stale"
