"""Versioned, fail-closed snapshot of capital-protection input coverage."""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from math import log, sqrt
from typing import Any



def calculate_btc_risk_metrics(
    candles: list[Any],
    *,
    now: datetime | None = None,
    expected_interval_seconds: int = 60,
    max_age_seconds: int = 180,
) -> dict[str, Any]:
    """Calculate a five-minute move and realized volatility from six 1m closes."""
    timestamp = now or datetime.now(UTC)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    else:
        timestamp = timestamp.astimezone(UTC)
    closed_candles = []
    for candle in candles:
        close_time = candle.close_time
        if close_time.tzinfo is None:
            close_time = close_time.replace(tzinfo=UTC)
        else:
            close_time = close_time.astimezone(UTC)
        if close_time <= timestamp + timedelta(seconds=1):
            closed_candles.append(candle)
    if len(closed_candles) < 6:
        return {"status": "unknown", "reason": "need_six_closed_one_minute_candles"}
    window = closed_candles[-6:]
    opens = []
    close_times = []
    closes = []
    for candle in window:
        opened = candle.open_time
        closed = candle.close_time
        if opened.tzinfo is None:
            opened = opened.replace(tzinfo=UTC)
        if closed.tzinfo is None:
            closed = closed.replace(tzinfo=UTC)
        opens.append(opened)
        close_times.append(closed)
        closes.append(float(candle.close))
    has_gap = any(
        (opens[index] - opens[index - 1]).total_seconds() != expected_interval_seconds
        for index in range(1, 6)
    )
    if has_gap:
        return {"status": "unknown", "reason": "one_minute_candle_gap"}
    age = (timestamp - close_times[-1]).total_seconds()
    if age < -1 or age > max_age_seconds:
        return {
            "status": "stale",
            "reason": "latest_candle_not_fresh",
            "age_seconds": max(0, int(age)),
        }
    if any(value <= 0 for value in closes):
        return {"status": "invalid", "reason": "non_positive_close"}
    returns = [log(closes[index] / closes[index - 1]) for index in range(1, 6)]
    realized_volatility_pct = sqrt(sum(value * value for value in returns)) * 100
    move_pct = (closes[-1] / closes[0] - 1) * 100
    return {
        "status": "healthy",
        "window_candles": 6,
        "window_seconds": expected_interval_seconds * 5,
        "five_minute_move_pct": round(move_pct, 6),
        "realized_volatility_5m_pct": round(realized_volatility_pct, 6),
        "latest_close": closes[-1],
        "latest_close_at": close_times[-1].isoformat(),
        "age_seconds": max(0, int(age)),
        "method": "sqrt_sum_squared_log_returns",
    }


def calculate_pool_liquidity_change(
    snapshots: list[Any],
    *,
    now: datetime | None = None,
    max_age_seconds: int = 180,
) -> dict[str, Any]:
    """Compare the two latest valid pool liquidity observations."""
    timestamp = now or datetime.now(UTC)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    if len(snapshots) < 2:
        return {"status": "unknown", "reason": "need_two_pool_observations"}
    previous, latest = snapshots[-2:]
    observed = latest.observed_at
    if observed.tzinfo is None:
        observed = observed.replace(tzinfo=UTC)
    age = (timestamp - observed).total_seconds()
    if age < -1 or age > max_age_seconds:
        return {
            "status": "stale",
            "reason": "latest_pool_observation_not_fresh",
            "age_seconds": max(0, int(age)),
        }
    if previous.liquidity_usd is None or latest.liquidity_usd is None:
        return {"status": "unknown", "reason": "liquidity_value_missing"}
    previous_value = float(previous.liquidity_usd)
    latest_value = float(latest.liquidity_usd)
    if previous_value <= 0 or latest_value < 0:
        return {"status": "invalid", "reason": "invalid_liquidity_value"}
    previous_observed = previous.observed_at
    if previous_observed.tzinfo is None:
        previous_observed = previous_observed.replace(tzinfo=UTC)
    elapsed = (observed - previous_observed).total_seconds()
    if elapsed <= 0:
        return {"status": "unknown", "reason": "non_increasing_observation_time"}
    return {
        "status": "healthy",
        "pool": latest.pool,
        "previous_liquidity_usd": previous_value,
        "latest_liquidity_usd": latest_value,
        "change_pct": round((latest_value / previous_value - 1) * 100, 6),
        "elapsed_seconds": int(elapsed),
        "age_seconds": max(0, int(age)),
    }



def calculate_oracle_divergence(
    reference_price: Any,
    pool_price: Any,
    *,
    max_divergence_pct: float = 1.0,
) -> dict[str, Any]:
    """Compare Midgard BTC pool USD price with independent Binance BTC reference."""
    if reference_price is None or pool_price is None:
        return {"status": "unknown", "reason": "price_reference_missing"}
    reference = float(reference_price)
    observed = float(pool_price)
    if reference <= 0 or observed <= 0:
        return {"status": "invalid", "reason": "non_positive_price"}
    divergence = (observed / reference - 1) * 100
    return {
        "status": "healthy" if abs(divergence) <= max_divergence_pct else "review_required",
        "reference_price_usd": reference,
        "pool_price_usd": observed,
        "divergence_pct": round(divergence, 6),
        "review_threshold_pct": max_divergence_pct,
        "threshold_calibrated": False,
        "method": "midgard_btc_pool_vs_binance_btcusdt",
    }



def calculate_stablecoin_depeg(
    observations: list[Any],
    expected_symbols: list[str],
    *,
    now: datetime | None = None,
    max_age_seconds: int = 180,
    max_depeg_pct: float = 0.5,
) -> dict[str, Any]:
    """Assess configured USD stablecoin prices without implying reserve solvency."""
    timestamp = now or datetime.now(UTC)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    else:
        timestamp = timestamp.astimezone(UTC)
    expected = sorted({symbol.strip().upper() for symbol in expected_symbols if symbol.strip()})
    if not expected:
        return {"status": "unknown", "reason": "empty_stablecoin_watchlist"}
    by_symbol = {str(item.symbol).upper(): item for item in observations}
    missing = [symbol for symbol in expected if symbol not in by_symbol]
    if missing:
        return {
            "status": "unknown",
            "reason": "stablecoin_quotes_missing",
            "missing_symbols": missing,
        }
    prices: dict[str, dict[str, Any]] = {}
    worst_depeg = 0.0
    stale_symbols = []
    review_symbols = []
    invalid_symbols = []
    for symbol in expected:
        item = by_symbol[symbol]
        observed_at = item.observed_at
        if observed_at.tzinfo is None:
            observed_at = observed_at.replace(tzinfo=UTC)
        else:
            observed_at = observed_at.astimezone(UTC)
        age = (timestamp - observed_at).total_seconds()
        if age < -1 or age > max_age_seconds:
            stale_symbols.append(symbol)
            continue
        price = float(item.price_usd)
        if price <= 0:
            invalid_symbols.append(symbol)
            continue
        depeg_pct = (price - 1.0) * 100
        worst_depeg = max(worst_depeg, abs(depeg_pct))
        prices[symbol] = {
            "name": item.name,
            "price_usd": price,
            "depeg_pct": round(depeg_pct, 6),
            "age_seconds": max(0, int(age)),
        }
        if abs(depeg_pct) > max_depeg_pct:
            review_symbols.append(symbol)
    if invalid_symbols:
        status = "invalid"
    elif stale_symbols:
        status = "stale"
    elif review_symbols:
        status = "review_required"
    else:
        status = "healthy"
    return {
        "status": status,
        "prices": prices,
        "expected_symbols": expected,
        "missing_symbols": [],
        "stale_symbols": stale_symbols,
        "invalid_symbols": invalid_symbols,
        "review_symbols": review_symbols,
        "worst_absolute_depeg_pct": round(worst_depeg, 6),
        "review_threshold_pct": max_depeg_pct,
        "threshold_calibrated": False,
        "source": "DeFiLlama stablecoins API",
        "reserve_attestation_checked": False,
    }



def calculate_protocol_incident_status(
    items: list[Any],
    news_heartbeat: Any | None,
    *,
    now: datetime | None = None,
    max_age_seconds: int = 600,
) -> dict[str, Any]:
    """Conservatively triage recent high-priority news; never infer global safety."""
    timestamp = now or datetime.now(UTC)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    else:
        timestamp = timestamp.astimezone(UTC)
    if news_heartbeat is None or news_heartbeat.last_success_at is None:
        return {"status": "unknown", "reason": "news_collector_has_no_successful_poll"}
    last_success = news_heartbeat.last_success_at
    if last_success.tzinfo is None:
        last_success = last_success.replace(tzinfo=UTC)
    else:
        last_success = last_success.astimezone(UTC)
    age = (timestamp - last_success).total_seconds()
    if age < -1 or age > max_age_seconds:
        return {
            "status": "stale",
            "reason": "news_collection_not_fresh",
            "age_seconds": max(0, int(age)),
        }
    incidents = [
        {
            "title": item.title,
            "source_name": item.source_name,
            "trust_tier": item.trust_tier,
            "severity": item.severity,
            "tags": [tag for tag in item.tags.strip("|").split("|") if tag],
            "url": item.url,
            "fetched_at": item.fetched_at.isoformat(),
        }
        for item in items
    ]
    if incidents:
        return {
            "status": "review_required",
            "incident_count": len(incidents),
            "incidents": incidents,
            "news_heartbeat_status": news_heartbeat.status,
            "age_seconds": max(0, int(age)),
            "note": "Keyword-triaged reports require human verification; not confirmed incidents.",
        }
    if news_heartbeat.status != "healthy":
        return {
            "status": "degraded",
            "reason": "one_or_more_news_sources_unavailable",
            "news_heartbeat_status": news_heartbeat.status,
            "age_seconds": max(0, int(age)),
        }
    return {
        "status": "healthy",
        "incident_count": 0,
        "incidents": [],
        "news_heartbeat_status": news_heartbeat.status,
        "age_seconds": max(0, int(age)),
        "window_hours": 24,
        "note": "No high-priority reports detected in monitored feeds; not proof that no incident exists.",
    }


def build_risk_snapshot(
    *,
    inputs: dict[str, dict[str, Any]],
    missing_inputs: list[str],
    generated_at: datetime | None = None,
) -> dict[str, Any]:
    """Build a transparent snapshot; incomplete inputs can never green-light risk."""
    timestamp = generated_at or datetime.now(UTC)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    unhealthy = sorted(
        name for name, value in inputs.items() if value.get("status") != "healthy"
    )
    missing = sorted(set(missing_inputs))
    if unhealthy:
        state = "blocked_unhealthy_inputs"
    elif missing:
        state = "blocked_incomplete_inputs"
    else:
        state = "ready_for_manual_review"
    return {
        "schema_version": "1.0",
        "generated_at": timestamp.isoformat(),
        "state": state,
        "inputs": inputs,
        "unhealthy_inputs": unhealthy,
        "missing_inputs": missing,
        "coverage_complete": not missing and not unhealthy,
        "new_risk_allowed": False,
        "execution_authorized": False,
        "note": (
            "Observability snapshot only; not a trading signal or proof of capital safety. "
            "Risk remains blocked until all required inputs are integrated and reviewed."
        ),
    }
