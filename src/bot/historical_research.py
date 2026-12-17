"""Research-only historical market statistics; never authorizes risk or execution."""
from __future__ import annotations

from datetime import UTC, datetime
from math import sqrt
from statistics import mean, median
from typing import Any, Iterable


def _value(item: Any, name: str) -> Any:
    return item.get(name) if isinstance(item, dict) else getattr(item, name)


def _timestamp(value: datetime) -> datetime:
    if not isinstance(value, datetime):
        raise ValueError("observation timestamp must be a datetime")
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def analyze_price_history(
    observations: Iterable[Any],
    *,
    horizons: tuple[int, ...] = (1, 5, 30),
    expected_interval_seconds: int | None = None,
    min_calibration_samples: int = 100,
    train_fraction: float = 0.7,
) -> dict[str, Any]:
    """Describe historical close-to-close returns and out-of-sample move tails.

    Thresholds are descriptive research outputs only. This function deliberately
    has no connection to the live risk gate and cannot authorize trading.
    """
    if not horizons or any(not isinstance(value, int) or value < 1 for value in horizons):
        raise ValueError("horizons must contain positive integers")
    if expected_interval_seconds is not None and expected_interval_seconds < 1:
        raise ValueError("expected_interval_seconds must be positive")
    if min_calibration_samples < 2:
        raise ValueError("min_calibration_samples must be at least 2")
    if not 0.5 <= train_fraction < 1:
        raise ValueError("train_fraction must be in [0.5, 1)")

    rows = []
    for item in observations:
        timestamp = _timestamp(_value(item, "timestamp"))
        close = float(_value(item, "close"))
        if close <= 0:
            raise ValueError("close prices must be positive")
        rows.append((timestamp, close))
    rows.sort(key=lambda row: row[0])
    if len({row[0] for row in rows}) != len(rows):
        raise ValueError("duplicate observation timestamps are not allowed")

    results: dict[str, Any] = {}
    for horizon in sorted(set(horizons)):
        returns: list[float] = []
        for index in range(horizon, len(rows)):
            start_time, start_close = rows[index - horizon]
            end_time, end_close = rows[index]
            if expected_interval_seconds is not None:
                elapsed = (end_time - start_time).total_seconds()
                if elapsed != expected_interval_seconds * horizon:
                    continue
                window = rows[index - horizon : index + 1]
                if any(
                    (window[pos][0] - window[pos - 1][0]).total_seconds()
                    != expected_interval_seconds
                    for pos in range(1, len(window))
                ):
                    continue
            returns.append((end_close / start_close - 1.0) * 100.0)

        absolute = [abs(value) for value in returns]
        split = int(len(returns) * train_fraction)
        train = absolute[:split]
        holdout = absolute[split:]
        enough = len(train) >= min_calibration_samples and len(holdout) >= 1
        threshold = _quantile(train, 0.99) if enough else None
        exceedances = sum(value > threshold for value in holdout) if enough else None
        results[str(horizon)] = {
            "horizon_observations": horizon,
            "sample_count": len(returns),
            "mean_return_pct": round(mean(returns), 8) if returns else None,
            "median_return_pct": round(median(returns), 8) if returns else None,
            "realized_volatility_pct": round(sqrt(mean(v * v for v in returns)), 8)
            if returns else None,
            "absolute_move_p95_pct": round(_quantile(absolute, 0.95), 8) if absolute else None,
            "absolute_move_p99_pct": round(_quantile(absolute, 0.99), 8) if absolute else None,
            "train_sample_count": len(train),
            "holdout_sample_count": len(holdout),
            "research_p99_threshold_pct": round(threshold, 8) if threshold is not None else None,
            "holdout_exceedance_count": exceedances,
            "holdout_exceedance_rate_pct": round(exceedances / len(holdout) * 100, 4)
            if enough else None,
            "calibration_status": "research_only" if enough else "insufficient_samples",
            "live_threshold_updated": False,
        }

    return {
        "schema_version": "1.0",
        "method": "chronological_close_to_close_returns",
        "observation_count": len(rows),
        "first_observation_at": rows[0][0].isoformat() if rows else None,
        "last_observation_at": rows[-1][0].isoformat() if rows else None,
        "expected_interval_seconds": expected_interval_seconds,
        "horizons": results,
        "research_only": True,
        "live_risk_gate_changed": False,
        "execution_authorized": False,
        "limitations": [
            "Historical distributions do not predict future returns.",
            "No fees, slippage, venue outages or survivorship adjustments are applied.",
            "The empirical 99th percentile is not a production safety threshold.",
        ],
    }


def _quantile(values: list[float], probability: float) -> float:
    """Linear-interpolated quantile for a non-empty, already finite sequence."""
    ordered = sorted(values)
    position = (len(ordered) - 1) * probability
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return ordered[lower] * (1 - weight) + ordered[upper] * weight
