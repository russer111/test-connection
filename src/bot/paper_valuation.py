"""Fail-closed valuation of virtual paper positions from identity-matched quotes."""
from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation, localcontext
from typing import Any, Mapping, Sequence


def _decimal(value: Any) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError("quote price must be a finite positive decimal") from exc
    if not result.is_finite() or result <= 0:
        raise ValueError("quote price must be a finite positive decimal")
    return result


def _timestamp(value: Any) -> datetime:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("quote timestamp must be ISO-8601") from exc
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("quote timestamp must be timezone-aware")
    return value.astimezone(UTC)


def value_paper_positions(
    *,
    cash_balance: Decimal | str | int,
    positions: Sequence[Mapping[str, Any]],
    quotes: Sequence[Mapping[str, Any]],
    asset_ids: Mapping[str, str],
    observed_at: datetime | None = None,
    max_quote_age_seconds: int = 180,
) -> dict[str, Any]:
    """Value positions only when ticker-to-provider identity is explicitly pinned.

    CoinGecko IDs are not inferred from symbols. A missing, stale, future-dated,
    ambiguous, or mismatched quote leaves total equity unavailable.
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

    by_id: dict[str, list[Mapping[str, Any]]] = {}
    for quote in quotes:
        provider_id = str(quote.get("id") or "").strip().lower()
        if provider_id:
            by_id.setdefault(provider_id, []).append(quote)

    valued: list[dict[str, Any]] = []
    missing: list[str] = []
    market_value = Decimal("0")
    unrealized_pnl = Decimal("0")
    for position in positions:
        asset = str(position.get("asset") or "").strip().upper()
        provider_id = str(asset_ids.get(asset) or "").strip().lower()
        if not asset or not provider_id:
            missing.append(asset or "UNKNOWN_ASSET")
            continue
        matches = by_id.get(provider_id, [])
        if len(matches) != 1:
            missing.append(asset)
            continue
        quote = matches[0]
        if str(quote.get("symbol") or "").strip().upper() != asset:
            missing.append(asset)
            continue
        try:
            price = _decimal(quote.get("current_price"))
            quoted_at = _timestamp(quote.get("last_updated"))
        except ValueError:
            missing.append(asset)
            continue
        age = (now - quoted_at).total_seconds()
        if age < 0 or age > max_quote_age_seconds:
            missing.append(asset)
            continue
        quantity = Decimal(str(position.get("quantity")))
        average_cost = Decimal(str(position.get("average_cost")))
        if (not quantity.is_finite() or quantity <= 0
                or not average_cost.is_finite() or average_cost <= 0):
            raise ValueError("position quantity and average_cost must be finite and positive")
        with localcontext() as context:
            context.prec = 80
            value = quantity * price
            cost_basis = quantity * average_cost
            pnl = value - cost_basis
            market_value += value
            unrealized_pnl += pnl
        valued.append({
            "asset": asset,
            "provider": "coingecko",
            "provider_asset_id": provider_id,
            "quantity": str(quantity),
            "price_usd": str(price),
            "market_value_usd": str(value),
            "cost_basis_usd": str(cost_basis),
            "unrealized_pnl_usd": str(pnl),
            "quote_timestamp": quoted_at.isoformat(),
            "quote_age_seconds": int(age),
            "status": "fresh",
        })

    complete = not missing
    with localcontext() as context:
        context.prec = 80
        equity = cash + market_value
    return {
        "status": "complete" if complete else ("unavailable" if not valued and positions else "partial"),
        "observed_at": now.isoformat(),
        "base_currency": "USD",
        "cash_balance_usd": str(cash),
        "market_value_usd": str(market_value) if complete else None,
        "unrealized_pnl_usd": str(unrealized_pnl) if complete else None,
        "equity_usd": str(equity) if complete else None,
        "valued_positions": valued,
        "unvalued_assets": sorted(set(missing)),
        "position_count": len(positions),
        "valued_position_count": len(valued),
        "max_quote_age_seconds": max_quote_age_seconds,
        "live_execution_enabled": False,
        "accounting_note": "Buy fees are already included in weighted-average cost basis.",
    }
