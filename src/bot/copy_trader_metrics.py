"""Conservative, auditable metrics for reconstructed trader equity curves.

This module deliberately does not infer equity from headline ROI or closed PnL.
Callers must supply independently reconstructed, positive account-equity snapshots.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from statistics import mean, stdev
from typing import Iterable


@dataclass(frozen=True, slots=True)
class EquityObservation:
    observed_at: datetime
    equity: float


@dataclass(frozen=True, slots=True)
class TraderMetrics:
    observation_count: int
    return_observation_count: int
    history_days: int
    max_gap_hours: float | None
    cumulative_return: float | None
    max_drawdown: float | None
    annualized_volatility: float | None
    sharpe_ratio: float | None
    data_quality: str
    ranking_eligible: bool


def calculate_trader_metrics(
    observations: Iterable[EquityObservation],
    *,
    source_tier: str,
    transfers_reconciled: bool,
    fees_and_funding_reconciled: bool,
    minimum_history_days: int = 180,
    minimum_returns: int = 120,
) -> TraderMetrics:
    """Calculate risk metrics only from a validated equity curve.

    Annualized metrics are emitted only for approximately regular observations.
    The annualization frequency is derived from the observed mean interval rather
    than assuming every return interval is exactly one calendar day.
    Ranking additionally requires tier-A provenance, reconciled cash flows/costs,
    at least 180 days, at least 120 returns, and no gap above 36 hours.
    """
    if not isinstance(source_tier, str) or source_tier not in {"A", "B", "C", "D"}:
        raise ValueError("source_tier must be A, B, C, or D")
    if not isinstance(transfers_reconciled, bool) or not isinstance(
        fees_and_funding_reconciled, bool
    ):
        raise ValueError("reconciliation flags must be boolean")
    if (
        isinstance(minimum_history_days, bool)
        or not isinstance(minimum_history_days, int)
        or isinstance(minimum_returns, bool)
        or not isinstance(minimum_returns, int)
        or minimum_history_days < 1
        or minimum_returns < 2
    ):
        raise ValueError("minimum history and return thresholds are invalid")

    rows = list(observations)
    for row in rows:
        if not isinstance(row, EquityObservation):
            raise ValueError("observations must contain EquityObservation values")
        if (
            not isinstance(row.observed_at, datetime)
            or row.observed_at.tzinfo is None
            or row.observed_at.utcoffset() is None
        ):
            raise ValueError("equity observation timestamps must be timezone-aware")
        if isinstance(row.equity, bool) or not isinstance(row.equity, (int, float)):
            raise ValueError("equity values must be numeric and not boolean")
        try:
            numeric_equity = float(row.equity)
        except (OverflowError, TypeError, ValueError) as exc:
            raise ValueError("equity values must be finite and greater than zero") from exc
        if not math.isfinite(numeric_equity) or numeric_equity <= 0:
            raise ValueError("equity values must be finite and greater than zero")

    rows.sort(key=lambda row: row.observed_at)
    if any(a.observed_at == b.observed_at for a, b in zip(rows, rows[1:])):
        raise ValueError("duplicate equity observation timestamps are not allowed")

    if len(rows) < 2:
        return TraderMetrics(
            len(rows), 0, 0, None, None, None, None, None,
            "insufficient_history", False,
        )

    equity_values = [float(row.equity) for row in rows]
    gaps = [
        (b.observed_at - a.observed_at).total_seconds() / 3600
        for a, b in zip(rows, rows[1:])
    ]
    if any(not math.isfinite(gap) or gap <= 0 for gap in gaps):
        raise ValueError("equity observation intervals must be finite and positive")
    max_gap = max(gaps)
    history_days = max(0, (rows[-1].observed_at - rows[0].observed_at).days)
    returns = [
        (current / previous) - 1.0
        for previous, current in zip(equity_values, equity_values[1:])
    ]
    if any(not math.isfinite(value) for value in returns):
        raise ValueError("equity observations produce a non-finite return")

    peak = equity_values[0]
    max_drawdown = 0.0
    for equity in equity_values:
        peak = max(peak, equity)
        max_drawdown = max(max_drawdown, (peak - equity) / peak)

    cumulative_return = equity_values[-1] / equity_values[0] - 1.0
    mean_gap_hours = mean(gaps)
    sampling_tolerance_hours = max(2.0, mean_gap_hours * 0.10)
    regular_sampling = all(
        abs(gap - mean_gap_hours) <= sampling_tolerance_hours for gap in gaps
    )
    approximately_daily = 20 <= mean_gap_hours <= 28 and regular_sampling
    periods_per_year = (365.0 * 24.0) / mean_gap_hours
    period_std = stdev(returns) if len(returns) >= 2 else None
    # Floating-point compounding can make mathematically constant returns differ
    # by a few machine epsilons. Treat that as zero dispersion, not huge Sharpe.
    zero_dispersion = period_std is not None and math.isclose(
        period_std, 0.0, rel_tol=0.0, abs_tol=1e-12
    )
    volatility = (
        0.0 if zero_dispersion
        else period_std * math.sqrt(periods_per_year)
        if period_std is not None and approximately_daily
        else None
    )
    sharpe = None
    if period_std is not None and approximately_daily and not zero_dispersion:
        sharpe = (mean(returns) / period_std) * math.sqrt(periods_per_year)

    enough_history = history_days >= minimum_history_days and len(returns) >= minimum_returns
    complete = (
        max_gap <= 36
        and approximately_daily
        and transfers_reconciled
        and fees_and_funding_reconciled
    )
    eligible = source_tier == "A" and enough_history and complete
    if eligible:
        quality = "ranking_candidate"
    elif not enough_history:
        quality = "insufficient_history"
    elif not complete:
        quality = "incomplete_reconciliation_or_gaps_or_sampling"
    else:
        quality = "research_only_source_tier"

    return TraderMetrics(
        observation_count=len(rows),
        return_observation_count=len(returns),
        history_days=history_days,
        max_gap_hours=round(max_gap, 3),
        cumulative_return=cumulative_return,
        max_drawdown=max_drawdown,
        annualized_volatility=volatility,
        sharpe_ratio=sharpe,
        data_quality=quality,
        ranking_eligible=eligible,
    )
