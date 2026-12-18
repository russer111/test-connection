"""Integration between observed equity performance and the capital-first risk policy.

This adapter is pure: it evaluates supplied observations and never routes orders.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Mapping

from bot.risk_policy import (
    RiskDecision,
    RiskInputs,
    RiskProfile,
    RiskState,
    evaluate_risk_state,
)
from bot.strategy_performance import EquityPoint, calculate_equity_risk_report


@dataclass(frozen=True, slots=True)
class IntegratedRiskReport:
    decision: RiskDecision
    current_drawdown_pct: float | None
    max_drawdown_pct: float | None
    observation_count: int
    accounting_reconciled: bool


def evaluate_equity_risk(
    *,
    profile: RiskProfile | None,
    observations: Iterable[EquityPoint],
    daily_loss_pct: float,
    max_asset_exposure_pct: float,
    market_data_fresh: bool,
    risk_gateway_healthy: bool,
    event_journal_healthy: bool,
    accounting_reconciled: bool,
) -> IntegratedRiskReport:
    """Derive drawdown from the equity curve, then evaluate the explicit policy.

    Invalid or insufficient equity history blocks new entries. Daily loss and
    exposure remain separately supplied portfolio measurements; this function
    does not infer them from an equity curve.
    """
    try:
        performance = calculate_equity_risk_report(observations)
    except (TypeError, ValueError, OverflowError) as exc:
        decision = RiskDecision(
            state=RiskState.BLOCKED,
            reasons=(f"invalid_equity_history:{str(exc)}",),
            allow_new_simulated_entries=False,
            stop_strategy=True,
            require_human_review=True,
        )
        return IntegratedRiskReport(
            decision=decision,
            current_drawdown_pct=None,
            max_drawdown_pct=None,
            observation_count=0,
            accounting_reconciled=accounting_reconciled is True,
        )

    inputs = RiskInputs(
        current_drawdown_pct=performance.current_drawdown_pct,
        daily_loss_pct=daily_loss_pct,
        max_asset_exposure_pct=max_asset_exposure_pct,
        market_data_fresh=market_data_fresh,
        risk_gateway_healthy=risk_gateway_healthy,
        event_journal_healthy=event_journal_healthy,
        accounting_reconciled=accounting_reconciled,
    )
    decision = evaluate_risk_state(profile, inputs)
    return IntegratedRiskReport(
        decision=decision,
        current_drawdown_pct=performance.current_drawdown_pct,
        max_drawdown_pct=performance.max_drawdown_pct,
        observation_count=performance.observation_count,
        accounting_reconciled=accounting_reconciled is True,
    )


def build_strategy_hard_gates(
    *,
    decision: RiskDecision,
    evidence: Mapping[str, bool],
) -> dict[str, bool]:
    """Build the six mandatory evaluation gates with risk_limits owned here."""
    required = {
        "simulation_only",
        "data_quality",
        "cost_model",
        "accounting",
        "research_integrity",
    }
    if not isinstance(evidence, Mapping):
        raise ValueError("evidence must be a mapping")
    missing = required - set(evidence)
    extra = set(evidence) - required
    if missing or extra:
        raise ValueError(
            f"evidence keys mismatch; missing={sorted(missing)}, extra={sorted(extra)}"
        )
    if any(type(value) is not bool for value in evidence.values()):
        raise ValueError("all evidence gates must be explicit booleans")
    if not isinstance(decision, RiskDecision):
        raise ValueError("a RiskDecision is required")
    return {
        **dict(evidence),
        "risk_limits": (
            decision.state is RiskState.NORMAL
            and decision.allow_new_simulated_entries is True
            and decision.stop_strategy is False
        ),
    }
