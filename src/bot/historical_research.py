"""Research-only historical market statistics; never authorizes risk or execution."""
from __future__ import annotations

from datetime import UTC, datetime
from math import isfinite, sqrt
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
        if not isfinite(close):
            raise ValueError("close prices must be finite")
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
            percentage_change = (end_close / start_close - 1.0) * 100.0
            if not isfinite(percentage_change):
                raise ValueError("calculated returns must be finite")
            returns.append(percentage_change)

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


def correlate_daily_returns(
    btc_observations: Iterable[Any],
    pool_observations: Iterable[Any],
    *,
    pool_fields: tuple[str, ...] = ("asset_depth", "rune_depth", "liquidity_usd"),
    min_samples: int = 30,
) -> dict[str, Any]:
    """Correlate same-day BTC and pool percentage changes on exact UTC daily buckets.

    Midgard depth values describe the end of each interval. Their end timestamp is
    mapped to the UTC day just completed; BTC daily candles are keyed by open day.
    Only adjacent 24-hour observations are used. This is descriptive, not causal.
    """
    if min_samples < 3:
        raise ValueError("min_samples must be at least 3")

    def returns_by_day(observations: Iterable[Any], *, end_bucket: bool, field: str) -> dict[Any, float]:
        rows = []
        for item in observations:
            raw_time = _value(item, "timestamp")
            timestamp = _timestamp(raw_time)
            raw_value = _value(item, field)
            if raw_value is None:
                continue
            value = float(raw_value)
            if not isfinite(value):
                raise ValueError(f"{field} observations must be finite")
            if value <= 0:
                continue
            rows.append((timestamp, value))
        rows.sort(key=lambda row: row[0])
        if len({row[0] for row in rows}) != len(rows):
            raise ValueError("duplicate timestamps are not allowed in correlation inputs")
        result: dict[Any, float] = {}
        for previous, current in zip(rows, rows[1:]):
            elapsed = (current[0] - previous[0]).total_seconds()
            if elapsed != 86400:
                continue
            bucket_time = current[0] - (timedelta(seconds=1) if end_bucket else timedelta(0))
            percentage_change = (current[1] / previous[1] - 1.0) * 100.0
            if not isfinite(percentage_change):
                raise ValueError(f"{field} percentage changes must be finite")
            result[bucket_time.date()] = percentage_change
        return result

    from datetime import timedelta

    btc_returns = returns_by_day(btc_observations, end_bucket=False, field="close")
    reports: dict[str, Any] = {}
    for field in pool_fields:
        pool_returns = returns_by_day(pool_observations, end_bucket=True, field=field)
        common_days = sorted(set(btc_returns) & set(pool_returns))
        x = [btc_returns[day] for day in common_days]
        y = [pool_returns[day] for day in common_days]
        status = "insufficient_samples"
        coefficient = None
        if len(common_days) >= min_samples:
            x_mean = mean(x)
            y_mean = mean(y)
            x_var = sum((value - x_mean) ** 2 for value in x)
            y_var = sum((value - y_mean) ** 2 for value in y)
            if x_var > 0 and y_var > 0:
                coefficient = sum((a - x_mean) * (b - y_mean) for a, b in zip(x, y)) / sqrt(x_var * y_var)
                coefficient = round(max(-1.0, min(1.0, coefficient)), 8)
                status = "calculated"
            else:
                status = "zero_variance"
        reports[field] = {
            "status": status,
            "method": "pearson_correlation_of_same_day_percentage_changes",
            "paired_sample_count": len(common_days),
            "min_required_samples": min_samples,
            "pearson_r": coefficient,
            "first_paired_day": common_days[0].isoformat() if common_days else None,
            "last_paired_day": common_days[-1].isoformat() if common_days else None,
            "research_only": True,
        }
    return {
        "method": "same_utc_day_returns; Midgard end-of-day bucket aligned to completed UTC day",
        "btc_series": "BTCUSDT daily close-to-close percentage change",
        "pool_series": "BTC.BTC Midgard daily end-of-interval percentage change",
        "metrics": reports,
        "interpretation": "Correlation is descriptive, not causal or predictive. It is not a trading signal or protection threshold.",
        "research_only": True,
        "live_threshold_updated": False,
        "live_risk_gate_changed": False,
        "execution_authorized": False,
    }
