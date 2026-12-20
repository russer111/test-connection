"""Fail-closed BTC-denominated mark-to-market for paper portfolios.

Only direct, explicitly identified spot ASSET/BTC quotes are accepted. USD prices
and inferred ticker conversions are deliberately not supported here.
"""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping, Sequence


def _positive_decimal(value: Any, label: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a finite positive decimal") from exc
    if not result.is_finite() or result <= 0:
        raise ValueError(f"{label} must be a finite positive decimal")
    return result


def _aware_timestamp(value: Any) -> datetime:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("quote timestamp must be ISO-8601") from exc
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("quote timestamp must be timezone-aware")
    return value.astimezone(UTC)


def value_paper_positions_in_btc(
    *,
    cash_balance: Decimal | str | int,
    positions: Sequence[Mapping[str, Any]],
    quotes: Sequence[Mapping[str, Any]],
    approved_source_ids: set[str] | frozenset[str],
    observed_at: datetime | None = None,
    max_quote_age_seconds: int = 180,
) -> dict[str, Any]:
    """Value each position only from a fresh direct spot ASSET/BTC observation.

    Quote fields: base_asset, quote_asset, price, event_time, market_type,
    source_id, source_version, upstream_ids. Exactly one approved quote per asset
    is required. Any incomplete position makes total equity unavailable.
    """
    now = observed_at or datetime.now(UTC)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("observed_at must be timezone-aware")
    now = now.astimezone(UTC)
    if isinstance(max_quote_age_seconds, bool) or max_quote_age_seconds < 1:
        raise ValueError("max_quote_age_seconds must be positive")
    cash = Decimal(str(cash_balance))
    if not cash.is_finite() or cash < 0:
        raise ValueError("cash_balance must be finite and non-negative")

    by_asset: dict[str, list[Mapping[str, Any]]] = {}
    for quote in quotes:
        asset = str(quote.get("base_asset") or "").strip().upper()
        if asset:
            by_asset.setdefault(asset, []).append(quote)

    valued: list[dict[str, Any]] = []
    missing: list[str] = []
    market_value = Decimal("0")
    unrealized_pnl = Decimal("0")
    for position in positions:
        asset = str(position.get("asset") or "").strip().upper()
        matches = by_asset.get(asset, [])
        if not asset or len(matches) != 1:
            missing.append(asset or "UNKNOWN_ASSET")
            continue
        quote = matches[0]
        source_id = str(quote.get("source_id") or "").strip()
        source_version = quote.get("source_version")
        upstream_ids = quote.get("upstream_ids")
        if (
            str(quote.get("quote_asset") or "").strip().upper() != "BTC"
            or str(quote.get("market_type") or "").strip().lower() != "spot"
            or source_id not in approved_source_ids
            or not isinstance(source_version, int) or isinstance(source_version, bool)
            or source_version < 1
            or not isinstance(upstream_ids, list) or not upstream_ids
            or any(not isinstance(item, str) or not item.strip() for item in upstream_ids)
        ):
            missing.append(asset)
            continue
        try:
            price = _positive_decimal(quote.get("price"), "quote price")
            quoted_at = _aware_timestamp(quote.get("event_time"))
        except ValueError:
            missing.append(asset)
            continue
        age = (now - quoted_at).total_seconds()
        if age < 0 or age > max_quote_age_seconds:
            missing.append(asset)
            continue
        quantity = _positive_decimal(position.get("quantity"), "position quantity")
        average_cost = _positive_decimal(position.get("average_cost"), "average_cost")
        value = quantity * price
        cost_basis = quantity * average_cost
        pnl = value - cost_basis
        market_value += value
        unrealized_pnl += pnl
        valued.append({
            "asset": asset, "instrument": f"{asset}/BTC", "quantity": str(quantity),
            "price_btc": str(price), "market_value_btc": str(value),
            "cost_basis_btc": str(cost_basis), "unrealized_pnl_btc": str(pnl),
            "source_id": source_id, "source_version": source_version,
            "upstream_ids": list(upstream_ids), "quote_timestamp": quoted_at.isoformat(),
            "quote_age_seconds": int(age), "market_type": "spot", "status": "fresh",
        })

    complete = not missing
    return {
        "status": "complete" if complete else ("unavailable" if not valued and positions else "partial"),
        "observed_at": now.isoformat(), "base_currency": "BTC",
        "cash_balance": str(cash),
        "market_value": str(market_value) if complete else None,
        "unrealized_pnl": str(unrealized_pnl) if complete else None,
        "equity": str(cash + market_value) if complete else None,
        "valued_positions": valued, "unvalued_assets": sorted(set(missing)),
        "position_count": len(positions), "valued_position_count": len(valued),
        "max_quote_age_seconds": max_quote_age_seconds,
        "live_execution_enabled": False,
        "accounting_note": "BTC-denominated fees are already included in weighted-average cost basis.",
    }
