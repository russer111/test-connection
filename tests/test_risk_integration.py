from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from bot.risk_integration import (
    build_strategy_hard_gates,
    evaluate_equity_risk,
)
from bot.risk_policy import RiskDecision, RiskProfile, RiskState


PROFILE = RiskProfile(3.0, 6.0, 10.0, 4.0, 35.0)
EVIDENCE = {
    "simulation_only": True,
    "data_quality": True,
    "cost_model": True,
    "accounting": True,
    "research_integrity": True,
}


def curve(values):
    start = datetime(2026, 1, 1, tzinfo=UTC)
    return [
        __import__("bot.strategy_performance", fromlist=["EquityPoint"]).EquityPoint(
            start + timedelta(hours=index), value
        )
        for index, value in enumerate(values)
    ]


def evaluate(values, **overrides):
    args = {
        "profile": PROFILE,
        "observations": curve(values),
        "daily_loss_pct": 0.5,
        "max_asset_exposure_pct": 20.0,
        "market_data_fresh": True,
        "risk_gateway_healthy": True,
        "event_journal_healthy": True,
        "accounting_reconciled": True,
    }
    args.update(overrides)
    return evaluate_equity_risk(**args)


def test_current_drawdown_is_derived_from_equity_curve():
    report = evaluate([100, 110, 105])
    assert report.current_drawdown_pct == pytest.approx(4.54545455)
    assert report.max_drawdown_pct == pytest.approx(4.54545455)
    assert report.observation_count == 3
    assert report.decision.state is RiskState.DEFENSIVE
    assert report.decision.allow_new_simulated_entries is False


def test_recovered_curve_has_zero_current_drawdown():
    report = evaluate([100, 80, 105])
    assert report.current_drawdown_pct == pytest.approx(0.0)
    assert report.max_drawdown_pct == pytest.approx(20.0)
    assert report.decision.state is RiskState.NORMAL


def test_bad_equity_history_fails_closed():
    report = evaluate([100])
    assert report.current_drawdown_pct is None
    assert report.decision.state is RiskState.BLOCKED
    assert report.decision.stop_strategy is True


def test_unhealthy_gateway_blocks_even_with_healthy_equity_curve():
    report = evaluate([100, 101], risk_gateway_healthy=False)
    assert report.decision.state is RiskState.BLOCKED
    assert report.decision.allow_new_simulated_entries is False


def test_risk_gate_is_derived_from_authoritative_decision():
    normal = evaluate([100, 101])
    gates = build_strategy_hard_gates(decision=normal.decision, evidence=EVIDENCE)
    assert gates["risk_limits"] is True

    defensive = evaluate([100, 96])
    gates = build_strategy_hard_gates(decision=defensive.decision, evidence=EVIDENCE)
    assert gates["risk_limits"] is False


def test_caller_cannot_override_risk_gate_or_omit_evidence():
    decision = RiskDecision(
        state=RiskState.BLOCKED,
        reasons=("blocked",),
        allow_new_simulated_entries=False,
        stop_strategy=True,
        require_human_review=True,
    )
    with pytest.raises(ValueError):
        build_strategy_hard_gates(decision=decision, evidence={**EVIDENCE, "risk_limits": True})
    with pytest.raises(ValueError):
        build_strategy_hard_gates(decision=decision, evidence={})


def test_invalid_health_boolean_fails_closed():
    report = evaluate([100, 101], accounting_reconciled=1)
    assert report.decision.state is RiskState.BLOCKED
