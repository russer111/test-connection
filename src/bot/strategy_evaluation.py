"""Deterministic capital-first strategy eligibility and scoring.

This module ranks only strategies whose upstream evidence has passed hard gates.
It does not calculate trading performance metrics or authorize live execution.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Mapping, Sequence

SCORE_MODEL_VERSION = "capital-first-v1"
WEIGHTS: Mapping[str, float] = {
    "risk": 0.30,
    "robustness": 0.25,
    "net_performance": 0.20,
    "liquidity": 0.15,
    "operations": 0.10,
}


@dataclass(frozen=True)
class StrategyEvaluation:
    """Immutable evaluation output suitable for persistence and audit."""

    strategy_id: str
    cohort_key: str
    eligible: bool
    blocked_reasons: tuple[str, ...]
    component_scores: tuple[tuple[str, float], ...]
    capital_first_score: float | None
    score_model_version: str = SCORE_MODEL_VERSION


def _validate_identity(strategy_id: str, cohort_key: str) -> None:
    if not isinstance(strategy_id, str) or not strategy_id.strip():
        raise ValueError("strategy_id must be a non-empty string")
    if not isinstance(cohort_key, str) or not cohort_key.strip():
        raise ValueError("cohort_key must be a non-empty string")


def evaluate_strategy(
    *,
    strategy_id: str,
    cohort_key: str,
    hard_gates: Mapping[str, bool],
    component_scores: Mapping[str, float],
) -> StrategyEvaluation:
    """Evaluate hard gates first; score only fully eligible candidates.

    Every gate must be explicitly present and boolean. Every component score
    must be present, finite and within [0, 100]. Unknown evidence fails closed.
    """
    _validate_identity(strategy_id, cohort_key)
    if not isinstance(hard_gates, Mapping):
        raise ValueError("hard_gates must be a mapping")
    if not isinstance(component_scores, Mapping):
        raise ValueError("component_scores must be a mapping")

    gate_errors: list[str] = []
    for name, passed in hard_gates.items():
        if not isinstance(name, str) or not name.strip():
            raise ValueError("gate names must be non-empty strings")
        if type(passed) is not bool:
            raise ValueError(f"gate {name} must have a boolean result")
        if not passed:
            gate_errors.append(f"gate_failed:{name}")

    missing_gates = sorted(set(("simulation_only", "data_quality", "cost_model",
                                "risk_limits", "accounting", "research_integrity"))
                           - set(hard_gates))
    gate_errors.extend(f"gate_missing:{name}" for name in missing_gates)

    normalized: dict[str, float] = {}
    score_errors: list[str] = []
    for name in WEIGHTS:
        if name not in component_scores:
            score_errors.append(f"score_missing:{name}")
            continue
        value = component_scores[name]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            score_errors.append(f"score_invalid:{name}")
            continue
        numeric = float(value)
        if not math.isfinite(numeric) or not 0.0 <= numeric <= 100.0:
            score_errors.append(f"score_out_of_range:{name}")
            continue
        normalized[name] = numeric

    extra_scores = set(component_scores) - set(WEIGHTS)
    score_errors.extend(f"score_unknown:{name}" for name in sorted(extra_scores))
    blocked = tuple(sorted(gate_errors + score_errors))
    if blocked:
        return StrategyEvaluation(
            strategy_id=strategy_id.strip(),
            cohort_key=cohort_key.strip(),
            eligible=False,
            blocked_reasons=blocked,
            component_scores=tuple(sorted(normalized.items())),
            capital_first_score=None,
        )

    score = sum(normalized[name] * weight for name, weight in WEIGHTS.items())
    return StrategyEvaluation(
        strategy_id=strategy_id.strip(),
        cohort_key=cohort_key.strip(),
        eligible=True,
        blocked_reasons=(),
        component_scores=tuple((name, normalized[name]) for name in WEIGHTS),
        capital_first_score=round(score, 6),
    )


def rank_eligible_strategies(
    evaluations: Sequence[StrategyEvaluation],
) -> tuple[StrategyEvaluation, ...]:
    """Return eligible evaluations sorted within one comparable cohort only."""
    rows = tuple(evaluations)
    if not rows:
        return ()
    cohorts = {row.cohort_key for row in rows}
    if len(cohorts) != 1:
        raise ValueError("cannot rank strategies from different cohorts")
    if any(not row.eligible or row.capital_first_score is None for row in rows):
        raise ValueError("ineligible evaluations cannot enter a leaderboard")
    return tuple(sorted(
        rows,
        key=lambda row: (-float(row.capital_first_score), row.strategy_id),
    ))
