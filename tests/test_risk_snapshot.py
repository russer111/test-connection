from datetime import UTC, datetime

from bot.risk_snapshot import build_risk_snapshot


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
