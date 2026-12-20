"""Point-in-time, read-only aggregation of executed flow and sampled L2 context."""
from __future__ import annotations

from collections import defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

ALGORITHM_VERSION = "flow-liquidity-v2"

def _aggregate_trade_id(value: Any) -> int:
    if type(value) is not int or value < 0:
        raise ValueError("Aggregate trade IDs must be non-negative integers")
    return value



def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Market event timestamps must be timezone-aware")
    return value.astimezone(UTC)


def _decimal(value: Any) -> Decimal:
    result = Decimal(str(value))
    if not result.is_finite():
        raise ValueError("Market event values must be finite")
    return result


def _get(row: Any, name: str) -> Any:
    return row.get(name) if isinstance(row, dict) else getattr(row, name, None)


def _book_exchange_event_time(sample: Any) -> datetime | None:
    """Return Binance depth event time; local sample time is a different clock."""
    payload = _get(sample, "payload")
    if not isinstance(payload, dict):
        return None
    value = payload.get("last_exchange_event_time_ms")
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    try:
        return datetime.fromtimestamp(value / 1000, UTC)
    except (OverflowError, OSError, ValueError):
        return None


def _book_metrics(payload: Any) -> tuple[str | None, str | None]:
    """Derive top-of-book spread and 0.5%-band quote-notional depth imbalance from stored L2."""
    if not isinstance(payload, dict):
        return None, None
    try:
        bids = payload.get("bids")
        asks = payload.get("asks")
        if isinstance(bids, list) and isinstance(asks, list) and bids and asks:
            def levels(rows: list[Any], *, reverse: bool) -> list[tuple[Decimal, Decimal]]:
                parsed = []
                for row in rows[:5000]:
                    if not isinstance(row, (list, tuple)) or len(row) < 2:
                        raise ValueError("Malformed order-book level")
                    price, quantity = _decimal(row[0]), _decimal(row[1])
                    if price <= 0 or quantity <= 0:
                        raise ValueError("Invalid order-book level")
                    parsed.append((price, quantity))
                return sorted(parsed, key=lambda item: item[0], reverse=reverse)
            bid_levels = levels(bids, reverse=True)
            ask_levels = levels(asks, reverse=False)
            best_bid, best_ask = bid_levels[0][0], ask_levels[0][0]
            if best_bid >= best_ask:
                return None, None
            midpoint = (best_bid + best_ask) / Decimal(2)
            spread_bps = (best_ask - best_bid) / midpoint * Decimal(10000)
            # Match market_liquidity's persisted depth_usd["0.5"] definition.
            bid_edge = midpoint * Decimal("0.995")
            ask_edge = midpoint * Decimal("1.005")
            bid_quote = sum((price * qty for price, qty in bid_levels if price >= bid_edge), Decimal(0))
            ask_quote = sum((price * qty for price, qty in ask_levels if price <= ask_edge), Decimal(0))
            total = bid_quote + ask_quote
            imbalance = (bid_quote - ask_quote) / total if total > 0 else None
            return str(spread_bps), str(imbalance) if imbalance is not None else None
        # New samples store quote-asset depth; legacy imbalance is dimensionless,
        # so it may be read without reinterpreting legacy notional units.
        spread = payload.get("spread_bps")
        imbalance = payload.get("depth_imbalance")
        if imbalance is None:
            depth = payload.get("depth_quote")
            half_percent = depth.get("0.5") if isinstance(depth, dict) else None
            if not isinstance(half_percent, dict):
                legacy_depth = payload.get("depth_usd")
                half_percent = legacy_depth.get("0.5") if isinstance(legacy_depth, dict) else None
            if isinstance(half_percent, dict):
                imbalance = half_percent.get("imbalance")
        spread_value = _decimal(spread) if spread is not None else None
        imbalance_value = _decimal(imbalance) if imbalance is not None else None
        if spread_value is not None and spread_value < 0:
            spread_value = None
        if imbalance_value is not None and not Decimal("-1") <= imbalance_value <= Decimal("1"):
            imbalance_value = None
        return (str(spread_value) if spread_value is not None else None,
                str(imbalance_value) if imbalance_value is not None else None)
    except (ArithmeticError, TypeError, ValueError):
        return None, None


def analyze_flow_liquidity(
    trades: list[Any],
    book_samples: list[Any],
    *,
    now: datetime | None = None,
    bucket_seconds: int = 60,
    max_book_age_seconds: int = 20,
    trades_truncated: bool = False,
) -> dict[str, Any]:
    """Aggregate trades into UTC buckets and attach only prior, fresh book samples.

    A book observation is eligible only when observed_at <= bucket_end. This prevents
    historical look-ahead. Sampled L2 context is not a full event archive or L3 feed.
    """
    if bucket_seconds not in {60, 300}:
        raise ValueError("bucket_seconds must be 60 or 300")
    if max_book_age_seconds < 1:
        raise ValueError("max_book_age_seconds must be positive")
    observed_now = _utc(now or datetime.now(UTC))

    ordered = sorted(
        trades,
        key=lambda row: (_utc(_get(row, "trade_time")), _aggregate_trade_id(_get(row, "aggregate_trade_id"))),
    )
    buckets: dict[int, list[Any]] = defaultdict(list)
    bucket_duplicate_counts: dict[int, int] = defaultdict(int)
    future_dated = 0
    duplicate_trade_id_count = 0
    seen_trade_ids: set[int] = set()
    for trade in ordered:
        event_time = _utc(_get(trade, "trade_time"))
        if event_time > observed_now:
            future_dated += 1
            continue
        trade_id = _aggregate_trade_id(_get(trade, "aggregate_trade_id"))
        # Validate every accepted event before duplicate suppression. Otherwise a
        # malformed replay could be silently discarded while hiding bad stored data.
        price = _decimal(_get(trade, "price"))
        quote_quantity = _decimal(_get(trade, "quote_quantity"))
        aggressor_side = _get(trade, "aggressor_side")
        if price <= 0:
            raise ValueError("Trade prices must be positive")
        if quote_quantity <= 0:
            raise ValueError("Trade quote quantities must be positive")
        if aggressor_side not in {"buy", "sell"}:
            raise ValueError("Unknown aggressor side in normalized trade")
        epoch = int(event_time.timestamp())
        bucket_key = (epoch // bucket_seconds) * bucket_seconds
        if trade_id in seen_trade_ids:
            duplicate_trade_id_count += 1
            bucket_duplicate_counts[bucket_key] += 1
            continue
        seen_trade_ids.add(trade_id)
        buckets[bucket_key].append(trade)

    books = []
    for sample in book_samples:
        sample_time = _utc(_get(sample, "observed_at"))
        exchange_time = _book_exchange_event_time(sample)
        # Sample capture time is local; trade_time and depth event time are
        # exchange-clock timestamps. Never compare the two clocks for bucket joins.
        if sample_time <= observed_now and exchange_time is not None and exchange_time <= observed_now:
            books.append((exchange_time, sample_time, sample))
    books.sort(key=lambda item: (item[0], item[1]))

    ordered_ids = [
        (_aggregate_trade_id(_get(row, "aggregate_trade_id")), key)
        for key in sorted(buckets)
        for row in buckets[key]
    ]
    total_gap_count = 0
    bucket_gap_counts: dict[int, int] = defaultdict(int)
    for (previous, _), (current, current_bucket) in zip(ordered_ids, ordered_ids[1:]):
        if current != previous + 1:
            total_gap_count += 1
            bucket_gap_counts[current_bucket] += 1
    all_ids = [trade_id for trade_id, _ in ordered_ids]
    total_buy = Decimal(0)
    total_sell = Decimal(0)
    result_buckets = []

    for bucket_start in sorted(buckets):
        rows = buckets[bucket_start]
        rows.sort(key=lambda row: (_utc(_get(row, "trade_time")), _aggregate_trade_id(_get(row, "aggregate_trade_id"))))
        buy = sum(
            (_decimal(_get(row, "quote_quantity")) for row in rows if _get(row, "aggressor_side") == "buy"),
            Decimal(0),
        )
        sell = sum(
            (_decimal(_get(row, "quote_quantity")) for row in rows if _get(row, "aggressor_side") == "sell"),
            Decimal(0),
        )
        if any(_get(row, "aggressor_side") not in {"buy", "sell"} for row in rows):
            raise ValueError("Unknown aggressor side in normalized trade")
        total_buy += buy
        total_sell += sell
        first_price = _decimal(_get(rows[0], "price"))
        last_price = _decimal(_get(rows[-1], "price"))
        if first_price <= 0 or last_price <= 0:
            raise ValueError("Trade prices must be positive")
        price_change_bps = (last_price / first_price - Decimal(1)) * Decimal(10000)
        nominal_end = datetime.fromtimestamp(bucket_start + bucket_seconds, UTC)
        effective_end = min(nominal_end, observed_now)

        eligible = [
            (exchange_time, sample_time, sample)
            for exchange_time, sample_time, sample in books
            if exchange_time <= effective_end
        ]
        book_context: dict[str, Any] = {
            "status": "unknown",
            "observed_at": None,
            "age_seconds": None,
            "spread_bps": None,
            "depth_imbalance": None,
            "quote_currency": None,
            "data_status": "unknown",
        }
        if eligible:
            exchange_time, sample_time, sample = eligible[-1]
            age = (effective_end - exchange_time).total_seconds()
            sample_status = str(_get(sample, "data_status"))
            status = (
                "fresh"
                if age <= max_book_age_seconds and sample_status == "sequence_synchronised"
                else "stale"
            )
            payload = _get(sample, "payload") or {}
            spread_bps, depth_imbalance = _book_metrics(payload)
            book_context = {
                "status": status,
                "observed_at": sample_time.isoformat(),
                "exchange_event_time": exchange_time.isoformat(),
                "alignment_basis": "binance_exchange_event_time",
                "age_seconds": round(age, 3),
                "spread_bps": spread_bps,
                "depth_imbalance": depth_imbalance,
                "quote_currency": payload.get("quote_currency") if isinstance(payload, dict) else None,
                "last_update_id": (
                    _get(sample, "last_update_id")
                    if type(_get(sample, "last_update_id")) is int and _get(sample, "last_update_id") >= 0
                    else None
                ),
                "data_status": sample_status,
            }

        result_buckets.append({
            "bucket_start": datetime.fromtimestamp(bucket_start, UTC).isoformat(),
            "bucket_end": nominal_end.isoformat(),
            "trade_count": len(rows),
            "buy_aggressor_quote_volume": str(buy),
            "sell_aggressor_quote_volume": str(sell),
            "cvd_quote": str(buy - sell),
            "cumulative_cvd_quote": str(total_buy - total_sell),
            "average_trade_quote": str((buy + sell) / len(rows)),
            "first_price": str(first_price),
            "last_price": str(last_price),
            "price_change_bps": str(price_change_bps),
            "trade_id_gap_count": bucket_gap_counts[bucket_start],
            "trade_coverage": "incomplete" if bucket_gap_counts[bucket_start] or bucket_duplicate_counts[bucket_start] else "contiguous_in_sample",
            "duplicate_trade_id_count": bucket_duplicate_counts[bucket_start],
            "orderbook_context": book_context,
            "interpretation": "Observed trades and prior sampled L2 context; price change is descriptive, not causal market impact.",
        })

    coverage = "unknown" if not all_ids else (
        "incomplete" if total_gap_count or duplicate_trade_id_count or trades_truncated or future_dated else "contiguous_in_sample"
    )
    return {
        "algorithm_version": ALGORITHM_VERSION,
        "bucket_seconds": bucket_seconds,
        "bucket_count": len(result_buckets),
        "trade_count": len(all_ids),
        "trade_coverage": coverage,
        "trade_id_gap_count": total_gap_count,
        "duplicate_trade_id_count": duplicate_trade_id_count,
        "trades_truncated": trades_truncated,
        "future_dated_trade_count": future_dated,
        "buy_aggressor_quote_volume": str(total_buy),
        "sell_aggressor_quote_volume": str(total_sell),
        "cvd_quote": str(total_buy - total_sell),
        "data_quality_policy": "No book sample after a bucket end is used; missing or stale book context remains unknown/stale.",
        "data": result_buckets,
        "live_execution_enabled": False,
    }
