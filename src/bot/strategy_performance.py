"""Equity-curve risk diagnostics for research and paper-trading evaluations.

Metrics are descriptive only. They do not establish profitability or authorize
strategy promotion; data provenance, costs and independent evaluation gates
must be checked by the caller.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from typing import Iterable


@dataclass(frozen=True, slots=True)
class EquityPoint:
    observed_at: datetime
    equity: float


@dataclass(frozen=True, slots=True)
class DrawdownEpisode:
    peak_at: datetime
    trough_at: datetime
    recovered_at: datetime | None
    depth_pct: float
    duration_hours: float
    recovery_hours: float | None


@dataclass(frozen=True, slots=True)
class EquityRiskReport:
    observation_count: int
    return_count: int
    cumulative_return_pct: float
    current_drawdown_pct: float
    max_drawdown_pct: float
    max_drawdown_duration_hours: float
    longest_recovery_hours: float | None
    worst_observation_return_pct: float
    drawdown_episodes: tuple[DrawdownEpisode, ...]


def calculate_equity_risk_report(
    observations: Iterable[EquityPoint],
) -> EquityRiskReport:
    """Calculate drawdown episodes from a chronological, positive equity curve.

    A recovery is recorded only when equity returns to or exceeds the prior
    running peak. An unrecovered episode has recovered_at=None and its
    duration is measured through the final observation.
    """
    rows = list(observations)
    if len(rows) < 2:
        raise ValueError("at least two equity observations are required")

    for row in rows:
        if not isinstance(row, EquityPoint):
            raise ValueError("observations must contain EquityPoint values")
        if (
            not isinstance(row.observed_at, datetime)
            or row.observed_at.tzinfo is None
            or row.observed_at.utcoffset() is None
        ):
            raise ValueError("timestamps must be timezone-aware")
        if isinstance(row.equity, bool) or not isinstance(row.equity, (int, float)):
            raise ValueError("equity must be numeric and not boolean")
        try:
            numeric_equity = float(row.equity)
        except (OverflowError, TypeError, ValueError) as exc:
            raise ValueError("equity must be finite and greater than zero") from exc
        if not math.isfinite(numeric_equity) or numeric_equity <= 0:
            raise ValueError("equity must be finite and greater than zero")

    for previous, current in zip(rows, rows[1:]):
        if current.observed_at <= previous.observed_at:
            raise ValueError("timestamps must be strictly increasing")

    values = [float(row.equity) for row in rows]
    returns = [current / previous - 1.0 for previous, current in zip(values, values[1:])]
    if any(not math.isfinite(value) for value in returns):
        raise ValueError("equity observations produce a non-finite return")

    peak_value = values[0]
    peak_index = 0
    active_peak_index: int | None = None
    trough_index: int | None = None
    trough_value: float | None = None
    episodes: list[DrawdownEpisode] = []

    for index, value in enumerate(values[1:], start=1):
        if value >= peak_value:
            if active_peak_index is not None and trough_index is not None and trough_value is not None:
                recovered_at = rows[index].observed_at
                duration = (
                    recovered_at - rows[active_peak_index].observed_at
                ).total_seconds() / 3600
                recovery = (
                    recovered_at - rows[trough_index].observed_at
                ).total_seconds() / 3600
                depth = (peak_value - trough_value) / peak_value * 100
                episodes.append(DrawdownEpisode(
                    peak_at=rows[active_peak_index].observed_at,
                    trough_at=rows[trough_index].observed_at,
                    recovered_at=recovered_at,
                    depth_pct=round(depth, 8),
                    duration_hours=round(duration, 6),
                    recovery_hours=round(recovery, 6),
                ))
                active_peak_index = None
                trough_index = None
                trough_value = None
            peak_value = value
            peak_index = index
        elif active_peak_index is None:
            active_peak_index = peak_index
            trough_index = index
            trough_value = value
        elif trough_value is None or value < trough_value:
            trough_index = index
            trough_value = value

    if active_peak_index is not None and trough_index is not None and trough_value is not None:
        end_at = rows[-1].observed_at
        duration = (end_at - rows[active_peak_index].observed_at).total_seconds() / 3600
        depth = (peak_value - trough_value) / peak_value * 100
        episodes.append(DrawdownEpisode(
            peak_at=rows[active_peak_index].observed_at,
            trough_at=rows[trough_index].observed_at,
            recovered_at=None,
            depth_pct=round(depth, 8),
            duration_hours=round(duration, 6),
            recovery_hours=None,
        ))

    cumulative_return = values[-1] / values[0] - 1.0
    if not math.isfinite(cumulative_return):
        raise ValueError("equity observations produce a non-finite cumulative return")

    running_peak = max(values)
    current_drawdown = (running_peak - values[-1]) / running_peak * 100
    max_drawdown = max((episode.depth_pct for episode in episodes), default=0.0)
    max_duration = max((episode.duration_hours for episode in episodes), default=0.0)
    recoveries = [
        episode.recovery_hours for episode in episodes
        if episode.recovery_hours is not None
    ]
    return EquityRiskReport(
        observation_count=len(rows),
        return_count=len(returns),
        cumulative_return_pct=round(cumulative_return * 100, 8),
        current_drawdown_pct=round(current_drawdown, 8),
        max_drawdown_pct=max_drawdown,
        max_drawdown_duration_hours=round(max_duration, 6),
        longest_recovery_hours=max(recoveries) if recoveries else None,
        worst_observation_return_pct=round(min(returns) * 100, 8),
        drawdown_episodes=tuple(episodes),
    )
