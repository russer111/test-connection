"""Read-only order-book liquidity metrics. Visible depth is indicative, not guaranteed."""
from __future__ import annotations

import math
from datetime import UTC, datetime
from decimal import Decimal
from statistics import median
from typing import Any

BANDS = (Decimal("0.001"), Decimal("0.005"), Decimal("0.01"))
DEFAULT_NOTIONALS_QUOTE = (Decimal("10000"), Decimal("50000"), Decimal("100000"))
_SUPPORTED_QUOTE_CURRENCIES = ("USDT", "USDC", "FDUSD", "BUSD", "TUSD", "USD", "BTC", "ETH", "BNB", "RUNE")


def quote_currency_for_symbol(symbol: str) -> str:
    """Resolve a known quote-asset suffix; never assume a stablecoin equals USD."""
    normalized = str(symbol or "").strip().upper()
    for quote in _SUPPORTED_QUOTE_CURRENCIES:
        if normalized.endswith(quote) and len(normalized) > len(quote):
            return quote
    raise ValueError("Unsupported or ambiguous quote currency in market symbol")


def _levels(raw: list[list[Any]], *, descending: bool) -> list[tuple[Decimal, Decimal]]:
    levels: list[tuple[Decimal, Decimal]] = []
    for row in raw:
        if len(row) < 2:
            raise ValueError("Malformed order-book level")
        price, quantity = Decimal(str(row[0])), Decimal(str(row[1]))
        if not price.is_finite() or not quantity.is_finite() or price <= 0 or quantity <= 0:
            raise ValueError("Order-book levels must contain finite positive values")
        levels.append((price, quantity))
    levels.sort(key=lambda item: item[0], reverse=descending)
    return levels


def _depth_quote(levels: list[tuple[Decimal, Decimal]], mid: Decimal, band: Decimal, side: str) -> Decimal:
    edge = mid * (Decimal(1) - band if side == "bid" else Decimal(1) + band)
    selected = (p * q for p, q in levels if (p >= edge if side == "bid" else p <= edge))
    return sum(selected, Decimal(0))


def _simulate(levels: list[tuple[Decimal, Decimal]], mid: Decimal, notional: Decimal, side: str) -> dict[str, Any]:
    base_filled = Decimal(0)
    quote_used = Decimal(0)
    if side == "sell":
        remaining_base = notional / mid
        requested_base = remaining_base
        for price, quantity in levels:
            take_base = min(remaining_base, quantity)
            if take_base <= 0:
                break
            base_filled += take_base
            quote_used += take_base * price
            remaining_base -= take_base
            if remaining_base <= Decimal("0.00000001"):
                break
        fill_ratio = (base_filled / requested_base * 100) if requested_base else Decimal(0)
        vwap = quote_used / base_filled if base_filled else None
        impact = (1 - vwap / mid) * 100 if vwap is not None else None
        fully_filled = remaining_base <= Decimal("0.00000001")
    else:
        remaining_quote = notional
        for price, quantity in levels:
            take_quote = min(remaining_quote, price * quantity)
            if take_quote <= 0:
                break
            base_filled += take_quote / price
            quote_used += take_quote
            remaining_quote -= take_quote
            if remaining_quote <= Decimal("0.00000001"):
                break
        fill_ratio = (quote_used / notional * 100) if notional else Decimal(0)
        vwap = quote_used / base_filled if base_filled else None
        impact = (vwap / mid - 1) * 100 if vwap is not None else None
        fully_filled = remaining_quote <= Decimal("0.00000001")
    return {
        "requested_notional_quote": float(notional),
        "filled_notional_quote": float(quote_used),
        "quote_amount": float(quote_used),
        "base_quantity": float(base_filled),
        "fill_ratio_pct": float(fill_ratio),
        "vwap": float(vwap) if vwap is not None else None,
        "estimated_slippage_pct": float(impact) if impact is not None else None,
        "fully_filled": fully_filled,
    }

def analyze_order_book(payload: dict[str, Any], *, symbol: str, observed_at: str,
                       max_age_seconds: int = 10) -> dict[str, Any]:
    """Calculate spread, banded depth, imbalance, visible walls and indicative exit cost."""
    quote_currency = quote_currency_for_symbol(symbol)
    bids = _levels(payload.get("bids", []), descending=True)
    asks = _levels(payload.get("asks", []), descending=False)
    if not bids or not asks or bids[0][0] >= asks[0][0]:
        raise ValueError("Order book is empty or crossed")
    best_bid, best_ask = bids[0][0], asks[0][0]
    mid = (best_bid + best_ask) / 2
    spread_bps = (best_ask - best_bid) / mid * Decimal(10000)
    depth = {}
    for band in BANDS:
        bid_quote = _depth_quote(bids, mid, band, "bid")
        ask_quote = _depth_quote(asks, mid, band, "ask")
        total = bid_quote + ask_quote
        depth[f"{format(band * 100, 'f').rstrip('0').rstrip('.')}"] = {
            "bid_quote": float(bid_quote),
            "ask_quote": float(ask_quote),
            "total_quote": float(total),
            "imbalance": float((bid_quote - ask_quote) / total) if total else None,
        }
    visible = [(p, p * q, side) for side, levels in (("bid", bids), ("ask", asks)) for p, q in levels]
    median_notional = sorted(x[1] for x in visible)[len(visible) // 2]
    walls = [
        {"side": side, "price": float(price), "notional_quote": float(notional)}
        for price, notional, side in visible
        if notional >= median_notional * 5 and notional >= Decimal("10000")
    ]
    sequence_synchronised = payload.get("sequence_status") == "synchronised"
    simulations = {
        str(int(size)): {
            "buy": _simulate(asks, mid, size, "buy"),
            "sell": _simulate(bids, mid, size, "sell"),
        }
        for size in DEFAULT_NOTIONALS_QUOTE
    }
    return {
        "symbol": symbol.upper(),
        "quote_currency": quote_currency,
        "source": (
            "Binance Spot diff-depth WebSocket + REST snapshot bridge"
            if sequence_synchronised else "Binance Spot public REST depth snapshot"
        ),
        "observed_at": observed_at,
        "data_status": "sequence_synchronised" if sequence_synchronised else "snapshot_only",
        "best_bid": float(best_bid),
        "best_ask": float(best_ask),
        "mid_price": float(mid),
        "spread_bps": float(spread_bps),
        "depth_quote": depth,
        "visible_large_orders": walls[:20],
        "simulated_execution": simulations,
        "book_levels": {"bids": len(bids), "asks": len(asks)},
        "limitations": [
            (
                "Sequence-synchronised local book; snapshot bridge and update continuity validated"
                if sequence_synchronised else "REST snapshot only; no sequence-synchronised stream state"
            ),
            "Displayed orders can be cancelled or spoofed before execution",
            "Depth and slippage estimates exclude fees, latency and market impact",
            "Not an execution guarantee or a trading instruction",
        ],
        "max_age_seconds": max_age_seconds,
    }



def analyze_order_book_history(samples: list[Any], *, max_samples: int = 240) -> dict[str, Any]:
    """Describe depth regime and visible-wall changes; qualify alerts only on dense, ordered history."""
    selected = samples[-max_samples:]
    if len(selected) < 4:
        return {
            "status": "warming_up",
            "sample_count": len(selected),
            "minimum_samples": 4,
            "thresholds_calibrated": False,
        }

    def payload_of(item: Any) -> dict[str, Any]:
        return item.get("payload", {}) if isinstance(item, dict) else item.payload

    def depth_of(payload: dict[str, Any], side: str) -> float | None:
        value = payload.get("depth_quote", {}).get("0.5", {}).get(f"{side}_quote")
        if value is None or isinstance(value, bool):
            return None
        try:
            amount = Decimal(str(value))
        except (ArithmeticError, TypeError, ValueError):
            return None
        if not amount.is_finite() or amount < 0:
            return None
        numeric = float(amount)
        return numeric if math.isfinite(numeric) else None

    timestamps = []
    for item in selected:
        stamp = item.get("observed_at") if isinstance(item, dict) else getattr(item, "observed_at", None)
        if stamp is None and isinstance(item, dict):
            stamp = item.get("sampled_at") or payload_of(item).get("sampled_at")
        if isinstance(stamp, str):
            try:
                stamp = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            except ValueError:
                stamp = None
        if isinstance(stamp, datetime):
            stamp = stamp.replace(tzinfo=UTC) if stamp.tzinfo is None else stamp.astimezone(UTC)
            timestamps.append(stamp)
    complete_depth_samples = sum(
        1
        for item in selected
        if depth_of(payload_of(item), "bid") is not None
        and depth_of(payload_of(item), "ask") is not None
    )
    depth_coverage_pct = complete_depth_samples / len(selected) * 100 if selected else 0.0
    history_quality = {"timestamp_coverage": "missing", "sample_timestamps": 0}
    history_qualified = False
    if len(timestamps) == len(selected) and len(timestamps) >= 2:
        raw_gaps = [
            (right - left).total_seconds()
            for left, right in zip(timestamps, timestamps[1:])
        ]
        monotonic = all(gap > 0 for gap in raw_gaps)
        span_seconds = (timestamps[-1] - timestamps[0]).total_seconds()
        gaps = [gap for gap in raw_gaps if gap > 0]
        max_gap = max(gaps, default=0)
        expected_intervals = max(1.0, span_seconds / 15.0)
        coverage_pct = (
            min(100.0, (len(timestamps) - 1) / expected_intervals * 100)
            if span_seconds > 0 else 0.0
        )
        history_qualified = (
            len(timestamps) >= 200
            and span_seconds >= 2700
            and monotonic
            and max_gap <= 45
            and coverage_pct >= 75
            and complete_depth_samples == len(selected)
        )
        history_quality = {
            "timestamp_coverage": "checked",
            "timestamp_order": "strictly_increasing" if monotonic else "invalid",
            "window_span_seconds": max(0, int(span_seconds)),
            "max_sample_gap_seconds": int(max_gap),
            "expected_15s_sampling_coverage_pct": round(coverage_pct, 2),
            "minimum_samples": 200,
            "minimum_window_seconds": 2700,
            "maximum_gap_seconds": 45,
        }
    elif timestamps:
        history_quality = {
            "timestamp_coverage": "incomplete",
            "sample_timestamps": len(timestamps),
            "expected_timestamps": len(selected),
        }
    current = payload_of(selected[-1])
    previous = payload_of(selected[-2])
    sides: dict[str, Any] = {}
    collapse = False
    for side in ("bid", "ask"):
        values = [depth_of(payload_of(item), side) for item in selected]
        valid = [value for value in values if value is not None and value >= 0]
        current_value = depth_of(current, side)
        previous_value = depth_of(previous, side)
        baseline = median(valid) if valid else None
        change = (
            (current_value / previous_value - 1) * 100
            if current_value is not None and previous_value not in (None, 0)
            else None
        )
        baseline_change = (
            (current_value / baseline - 1) * 100
            if current_value is not None and baseline not in (None, 0)
            else None
        )
        collapsed = (
            len(valid) >= 4
            and current_value is not None
            and baseline is not None
            and baseline > 0
            and current_value < baseline * 0.5
        )
        collapse = collapse or collapsed
        sides[side] = {
            "latest_depth_quote": current_value,
            "previous_depth_quote": previous_value,
            "rolling_median_depth_quote": baseline,
            "change_since_previous_pct": change,
            "change_vs_rolling_median_pct": baseline_change,
            "depth_collapse_review": collapsed,
        }

    current_walls = current.get("visible_large_orders", [])
    previous_walls = previous.get("visible_large_orders", [])

    def same_wall(left: dict[str, Any], right: dict[str, Any]) -> bool:
        if left.get("side") != right.get("side"):
            return False
        left_price, right_price = float(left.get("price", 0)), float(right.get("price", 0))
        return left_price > 0 and right_price > 0 and abs(left_price / right_price - 1) * 10000 <= 5

    vanished = [
        wall for wall in previous_walls
        if not any(same_wall(wall, candidate) for candidate in current_walls)
    ]
    vanished_notional = sum(float(wall.get("notional_quote", 0)) for wall in vanished)
    wall_disappearance_review = vanished_notional >= 50000
    persistence = []
    for wall in current_walls[:20]:
        occurrences = sum(
            1
            for item in selected
            if any(same_wall(wall, candidate) for candidate in payload_of(item).get("visible_large_orders", []))
        )
        persistence.append({
            **wall,
            "observed_samples": occurrences,
            "persistence_pct": round(occurrences / len(selected) * 100, 2),
        })
    return {
        "status": "review_required" if (collapse or wall_disappearance_review) and history_qualified else "observed" if history_qualified else "warming_up",
        "sample_count": len(selected),
        "window_samples": len(selected),
        "depth_0_5pct": sides,
        "depth_collapse_detected": collapse,
        "previous_sample_walls_disappeared": vanished[:20],
        "vanished_wall_notional_quote": vanished_notional,
        "wall_disappearance_review": wall_disappearance_review,
        "wall_disappearance_review_threshold_quote": 50000,
        "current_wall_persistence": persistence,
        "wall_match_tolerance_bps": 5,
        "depth_collapse_threshold_vs_rolling_median_pct": -50,
        "thresholds_calibrated": False,
        "history_qualified": history_qualified,
        "depth_data_status": "complete" if complete_depth_samples == len(selected) else "incomplete",
        "depth_data_coverage_pct": round(depth_coverage_pct, 2),
        "depth_data_sample_count": complete_depth_samples,
        "history_quality": history_quality,
        "notice": "Descriptive heuristics only. A vanished visible order is not proof of spoofing or manipulation.",
    }
