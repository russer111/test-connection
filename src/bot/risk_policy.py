"""Fail-closed risk state evaluation for simulation and paper environments.

Thresholds are supplied by an explicitly reviewed risk profile. This module
never submits orders and never enables live execution.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math


class RiskState(str, Enum):
    NORMAL = "NORMAL"
    DEFENSIVE = "DEFENSIVE"
    PROTECT = "PROTECT"
    EMERGENCY = "EMERGENCY"
    BLOCKED = "BLOCKED"


@dataclass(frozen=True, slots=True)
class RiskProfile:
    defensive_drawdown_pct: float
    protect_drawdown_pct: float
    emergency_drawdown_pct: float
    max_daily_loss_pct: float
    max_asset_exposure_pct: float


@dataclass(frozen=True, slots=True)
class RiskInputs:
    current_drawdown_pct: float
    daily_loss_pct: float
    max_asset_exposure_pct: float
    market_data_fresh: bool
    risk_gateway_healthy: bool
    event_journal_healthy: bool
    accounting_reconciled: bool


@dataclass(frozen=True, slots=True)
class RiskDecision:
    state: RiskState
    reasons: tuple[str, ...]
    allow_new_simulated_entries: bool
    stop_strategy: bool
    require_human_review: bool


def _finite_nonnegative(name: str, value: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be numeric")
    numeric = float(value)
    if not math.isfinite(numeric) or numeric < 0:
        raise ValueError(f"{name} must be finite and non-negative")
    return numeric


def validate_risk_profile(profile: RiskProfile) -> None:
    if not isinstance(profile, RiskProfile):
        raise ValueError("an explicit RiskProfile is required")
    defensive = _finite_nonnegative(
        "defensive_drawdown_pct", profile.defensive_drawdown_pct
    )
    protect = _finite_nonnegative(
        "protect_drawdown_pct", profile.protect_drawdown_pct
    )
    emergency = _finite_nonnegative(
        "emergency_drawdown_pct", profile.emergency_drawdown_pct
    )
    daily = _finite_nonnegative("max_daily_loss_pct", profile.max_daily_loss_pct)
    exposure = _finite_nonnegative(
        "max_asset_exposure_pct", profile.max_asset_exposure_pct
    )
    if not 0 < defensive < protect < emergency <= 100:
        raise ValueError("drawdown thresholds must satisfy 0 < defensive < protect < emergency <= 100")
    if daily <= 0 or daily > 100:
        raise ValueError("max_daily_loss_pct must be in (0, 100]")
    if exposure <= 0 or exposure > 100:
        raise ValueError("max_asset_exposure_pct must be in (0, 100]")


def evaluate_risk_state(
    profile: RiskProfile | None,
    inputs: RiskInputs | None,
) -> RiskDecision:
    """Return a deterministic risk decision; unknown/failed controls block entries."""
    if profile is None or inputs is None:
        return RiskDecision(
            state=RiskState.BLOCKED,
            reasons=("missing_risk_profile_or_inputs",),
            allow_new_simulated_entries=False,
            stop_strategy=True,
            require_human_review=True,
        )
    try:
        validate_risk_profile(profile)
        drawdown = _finite_nonnegative(
            "current_drawdown_pct", inputs.current_drawdown_pct
        )
        daily_loss = _finite_nonnegative("daily_loss_pct", inputs.daily_loss_pct)
        exposure = _finite_nonnegative(
            "max_asset_exposure_pct", inputs.max_asset_exposure_pct
        )
        if drawdown > 100 or daily_loss > 100 or exposure > 100:
            raise ValueError("drawdown, daily loss and exposure cannot exceed 100%")
    except (TypeError, ValueError, OverflowError) as exc:
        return RiskDecision(
            state=RiskState.BLOCKED,
            reasons=(f"invalid_risk_input:{str(exc)}",),
            allow_new_simulated_entries=False,
            stop_strategy=True,
            require_human_review=True,
        )

    health = {
        "market_data_stale": inputs.market_data_fresh,
        "risk_gateway_unhealthy": inputs.risk_gateway_healthy,
        "event_journal_unhealthy": inputs.event_journal_healthy,
        "accounting_unreconciled": inputs.accounting_reconciled,
    }
    failed_health = tuple(
        reason for reason, passed in health.items() if type(passed) is not bool or not passed
    )
    if failed_health:
        return RiskDecision(
            state=RiskState.BLOCKED,
            reasons=failed_health,
            allow_new_simulated_entries=False,
            stop_strategy=True,
            require_human_review=True,
        )

    reasons: list[str] = []
    state = RiskState.NORMAL
    stop = False
    review = False

    if drawdown >= profile.emergency_drawdown_pct:
        state = RiskState.EMERGENCY
        reasons.append("emergency_drawdown_limit_reached")
        stop = True
        review = True
    elif daily_loss >= profile.max_daily_loss_pct:
        state = RiskState.EMERGENCY
        reasons.append("daily_loss_limit_reached")
        stop = True
        review = True
    elif exposure > profile.max_asset_exposure_pct:
        state = RiskState.PROTECT
        reasons.append("asset_exposure_limit_exceeded")
        stop = True
        review = True
    elif drawdown >= profile.protect_drawdown_pct:
        state = RiskState.PROTECT
        reasons.append("protect_drawdown_threshold_reached")
        stop = True
        review = True
    elif drawdown >= profile.defensive_drawdown_pct:
        state = RiskState.DEFENSIVE
        reasons.append("defensive_drawdown_threshold_reached")

    return RiskDecision(
        state=state,
        reasons=tuple(reasons),
        allow_new_simulated_entries=state is RiskState.NORMAL,
        stop_strategy=stop,
        require_human_review=review,
    )
