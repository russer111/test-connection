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

    Ranking eligibility requires tier-A provenance, reconciled transfers and costs,
    at least 180 calendar days, at least 120 return observations, and no observation
    gap above 36 hours. These defaults are intentionally conservative.
    """
    if source_tier not in {"A", "B", "C", "D"}:
        raise ValueError("source_tier must be A, B, C, or D")
    if minimum_history_days < 1 or minimum_returns < 2:
        raise ValueError("minimum history and return thresholds are invalid")

    rows = list(observations)
    for row in rows:
        if (
            not isinstance(row.observed_at, datetime)
            or row.observed_at.tzinfo is None
            or row.observed_at.utcoffset() is None
        ):
            raise ValueError("equity observation timestamps must be timezone-aware")
    rows.sort(key=lambda row: row.observed_at)
    if any(not math.isfinite(row.equity) or row.equity <= 0 for row in rows):
        raise ValueError("equity values must be finite and greater than zero")
    if any(a.observed_at == b.observed_at for a, b in zip(rows, rows[1:])):
        raise ValueError("duplicate equity observation timestamps are not allowed")

    if len(rows) < 2:
        return TraderMetrics(
            len(rows), 0, 0, None, None, None, None, None,
            "insufficient_history", False,
        )

    gaps = [
        (b.observed_at - a.observed_at).total_seconds() / 3600
        for a, b in zip(rows, rows[1:])
    ]
    max_gap = max(gaps)
    history_days = max(0, (rows[-1].observed_at - rows[0].observed_at).days)
    returns = [
        (current.equity / previous.equity) - 1.0
        for previous, current in zip(rows, rows[1:])
    ]
    if any(not math.isfinite(value) for value in returns):
        raise ValueError("equity observations produce a non-finite return")

    peak = rows[0].equity
    max_drawdown = 0.0
    for row in rows:
        peak = max(peak, row.equity)
        max_drawdown = max(max_drawdown, (peak - row.equity) / peak)

    cumulative_return = rows[-1].equity / rows[0].equity - 1.0
    # sqrt(365) annualization is valid only for approximately daily samples.
    # Never silently treat intraday, irregular, or multi-day returns as daily.
    daily_sampling = all(20 <= gap <= 28 for gap in gaps)
    volatility = (
        stdev(returns) * math.sqrt(365)
        if len(returns) >= 2 and daily_sampling
        else None
    )
    sharpe = None
    if volatility is not None and volatility > 0:
        daily_std = stdev(returns)
        sharpe = (mean(returns) / daily_std) * math.sqrt(365)

    enough_history = history_days >= minimum_history_days and len(returns) >= minimum_returns
    complete = (
        max_gap <= 36
        and daily_sampling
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
