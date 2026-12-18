from dataclasses import replace

import pytest

from bot.risk_policy import (
    RiskInputs,
    RiskProfile,
    RiskState,
    evaluate_risk_state,
    validate_risk_profile,
)


PROFILE = RiskProfile(
    defensive_drawdown_pct=3.0,
    protect_drawdown_pct=6.0,
    emergency_drawdown_pct=10.0,
    max_daily_loss_pct=4.0,
    max_asset_exposure_pct=35.0,
)
HEALTHY = RiskInputs(
    current_drawdown_pct=0.0,
    daily_loss_pct=0.0,
    max_asset_exposure_pct=20.0,
    market_data_fresh=True,
    risk_gateway_healthy=True,
    event_journal_healthy=True,
    accounting_reconciled=True,
)


def test_normal_state_allows_simulated_entries_only():
    result = evaluate_risk_state(PROFILE, HEALTHY)
    assert result.state is RiskState.NORMAL
    assert result.allow_new_simulated_entries is True
    assert result.stop_strategy is False
    assert result.require_human_review is False


def test_defensive_state_blocks_new_entries_as_precaution():
    result = evaluate_risk_state(
        PROFILE, replace(HEALTHY, current_drawdown_pct=3.5)
    )
    assert result.state is RiskState.DEFENSIVE
    assert result.allow_new_simulated_entries is False
    assert result.stop_strategy is False


def test_protect_state_stops_strategy_and_requires_review():
    result = evaluate_risk_state(
        PROFILE, replace(HEALTHY, current_drawdown_pct=6.0)
    )
    assert result.state is RiskState.PROTECT
    assert result.allow_new_simulated_entries is False
    assert result.stop_strategy is True
    assert result.require_human_review is True


@pytest.mark.parametrize(
    ("inputs", "reason"),
    [
        (replace(HEALTHY, current_drawdown_pct=10.0), "emergency_drawdown_limit_reached"),
        (replace(HEALTHY, daily_loss_pct=4.0), "daily_loss_limit_reached"),
    ],
)
def test_emergency_limits_stop_strategy(inputs, reason):
    result = evaluate_risk_state(PROFILE, inputs)
    assert result.state is RiskState.EMERGENCY
    assert result.stop_strategy is True
    assert result.allow_new_simulated_entries is False
    assert reason in result.reasons


def test_excess_asset_exposure_enters_protect_state():
    result = evaluate_risk_state(
        PROFILE, replace(HEALTHY, max_asset_exposure_pct=36.0)
    )
    assert result.state is RiskState.PROTECT
    assert "asset_exposure_limit_exceeded" in result.reasons


@pytest.mark.parametrize(
    ("inputs", "reason"),
    [
        (replace(HEALTHY, market_data_fresh=False), "market_data_stale"),
        (replace(HEALTHY, risk_gateway_healthy=False), "risk_gateway_unhealthy"),
        (replace(HEALTHY, event_journal_healthy=False), "event_journal_unhealthy"),
        (replace(HEALTHY, accounting_reconciled=False), "accounting_unreconciled"),
    ],
)
def test_unhealthy_control_fails_closed(inputs, reason):
    result = evaluate_risk_state(PROFILE, inputs)
    assert result.state is RiskState.BLOCKED
    assert result.allow_new_simulated_entries is False
    assert result.stop_strategy is True
    assert reason in result.reasons


def test_missing_profile_or_inputs_fails_closed():
    for profile, inputs in ((None, HEALTHY), (PROFILE, None)):
        result = evaluate_risk_state(profile, inputs)
        assert result.state is RiskState.BLOCKED
        assert result.allow_new_simulated_entries is False


@pytest.mark.parametrize(
    "profile",
    [
        RiskProfile(3, 3, 10, 4, 35),
        RiskProfile(3, 6, 10, 0, 35),
        RiskProfile(3, 6, 10, 4, 101),
        RiskProfile(float("nan"), 6, 10, 4, 35),
    ],
)
def test_invalid_profile_is_rejected(profile):
    with pytest.raises(ValueError):
        validate_risk_profile(profile)


def test_invalid_input_fails_closed():
    result = evaluate_risk_state(
        PROFILE, replace(HEALTHY, current_drawdown_pct=float("nan"))
    )
    assert result.state is RiskState.BLOCKED
    assert result.allow_new_simulated_entries is False


def test_out_of_range_risk_percentages_fail_closed():
    result = evaluate_risk_state(
        PROFILE, replace(HEALTHY, max_asset_exposure_pct=101.0)
    )
    assert result.state is RiskState.BLOCKED
    assert result.allow_new_simulated_entries is False
