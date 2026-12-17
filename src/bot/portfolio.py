"""Read-only, configuration-driven portfolio exposure and NAV calculations."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
import re
from typing import Any

import yaml


@dataclass(frozen=True, slots=True)
class PortfolioPosition:
    asset: str
    quantity: Decimal
    price_source: str
    reference: str


def load_portfolio_positions(path: str | Path) -> tuple[PortfolioPosition, ...]:
    """Load public holdings quantities only; private keys and credentials are forbidden."""
    try:
        raw = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    except yaml.YAMLError as exc:
        raise ValueError("Portfolio config is not valid YAML") from exc
    if not isinstance(raw, dict) or set(raw) - {"portfolio"}:
        raise ValueError("Portfolio config may contain only a portfolio mapping")
    portfolio = raw.get("portfolio")
    if not isinstance(portfolio, dict):
        raise ValueError("Portfolio config must contain a portfolio mapping")
    if set(portfolio) - {"base_currency", "positions"}:
        raise ValueError("Unsupported portfolio-level fields")
    if portfolio.get("base_currency", "USD") != "USD":
        raise ValueError("Only USD base currency is currently supported")
    raw_positions = portfolio.get("positions", [])
    if not isinstance(raw_positions, list) or len(raw_positions) > 100:
        raise ValueError("portfolio.positions must be a list of at most 100 positions")
    positions: list[PortfolioPosition] = []
    seen: set[str] = set()
    for item in raw_positions:
        if not isinstance(item, dict):
            raise ValueError("Each portfolio position must be a mapping")
        if not all(isinstance(key, str) for key in item):
            raise ValueError("Portfolio position keys must be strings")
        if any(key.lower() in {"private_key", "seed", "mnemonic", "password", "secret"} for key in item):
            raise ValueError("Portfolio config must not contain secrets or signing material")
        allowed_fields = {"asset", "quantity", "price_source", "reference"}
        if set(item) - allowed_fields:
            raise ValueError("Unsupported portfolio fields; only public quantities and quote references are allowed")
        asset = str(item.get("asset", "")).strip().upper()
        source = str(item.get("price_source", "")).strip().lower()
        reference = str(item.get("reference", "")).strip().upper()
        if not asset or len(asset) > 40 or asset in seen:
            raise ValueError("Portfolio assets must be non-empty, <=40 chars and unique")
        if source not in {"binance", "stablecoin", "thorchain_pool"}:
            raise ValueError(f"Unsupported portfolio price source for {asset}")
        if not reference or len(reference) > 100:
            raise ValueError(f"Missing or invalid price reference for {asset}")
        if source == "binance" and not re.fullmatch(r"[A-Z0-9]{2,20}", reference):
            raise ValueError(f"Invalid Binance market symbol for {asset}")
        if source == "stablecoin" and not re.fullmatch(r"[A-Z0-9]{2,20}", reference):
            raise ValueError(f"Invalid stablecoin symbol for {asset}")
        if source == "thorchain_pool" and not re.fullmatch(r"[A-Z0-9.]{3,100}", reference):
            raise ValueError(f"Invalid THORChain pool identifier for {asset}")
        try:
            quantity = Decimal(str(item.get("quantity")))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError(f"Invalid quantity for {asset}") from exc
        if not quantity.is_finite() or quantity <= 0:
            raise ValueError(f"Quantity for {asset} must be a positive finite number")
        positions.append(
            PortfolioPosition(
                asset=asset,
                quantity=quantity,
                price_source=source,
                reference=reference,
            )
        )
        seen.add(asset)
    return tuple(positions)


def calculate_portfolio_nav(
    positions: tuple[PortfolioPosition, ...],
    quotes: dict[tuple[str, str], dict[str, Any]],
    *,
    now: datetime | None = None,
    max_age_seconds: int = 180,
) -> dict[str, Any]:
    """Return a NAV only when every configured position has a fresh valid quote."""
    timestamp = now or datetime.now(UTC)
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=UTC)
    else:
        timestamp = timestamp.astimezone(UTC)
    if not positions:
        return {
            "status": "unknown",
            "reason": "portfolio_positions_not_configured",
            "position_count": 0,
            "total_nav_usd": None,
            "new_risk_allowed": False,
        }
    values: list[dict[str, Any]] = []
    missing: list[str] = []
    stale: list[str] = []
    invalid: list[str] = []
    total = Decimal("0")
    for position in positions:
        quote = quotes.get((position.price_source, position.reference))
        if quote is None:
            missing.append(position.asset)
            continue
        observed_at = quote["observed_at"]
        if observed_at.tzinfo is None:
            observed_at = observed_at.replace(tzinfo=UTC)
        else:
            observed_at = observed_at.astimezone(UTC)
        age = (timestamp - observed_at).total_seconds()
        if age < -1 or age > max_age_seconds:
            stale.append(position.asset)
            continue
        try:
            price = Decimal(str(quote["price_usd"]))
        except (InvalidOperation, TypeError, ValueError):
            invalid.append(position.asset)
            continue
        if not price.is_finite() or price <= 0:
            invalid.append(position.asset)
            continue
        market_value = position.quantity * price
        total += market_value
        values.append({
            "asset": position.asset,
            "quantity": str(position.quantity),
            "price_usd": str(price),
            "market_value_usd": str(market_value),
            "age_seconds": max(0, int(age)),
            "source": quote.get("source", position.price_source),
        })
    if invalid:
        status = "invalid"
    elif stale:
        status = "stale"
    elif missing or len(values) != len(positions):
        status = "unknown"
    else:
        status = "healthy"
    complete = status == "healthy"
    if complete and total > 0:
        for value in values:
            value["portfolio_weight_pct"] = str(
                (Decimal(value["market_value_usd"]) / total) * 100
            )
    return {
        "status": status,
        "position_count": len(positions),
        "priced_position_count": len(values),
        "missing_assets": sorted(missing),
        "stale_assets": sorted(stale),
        "invalid_assets": sorted(invalid),
        "positions": values,
        "total_nav_usd": str(total) if complete else None,
        "coverage_complete": complete,
        "new_risk_allowed": False,
        "note": "NAV is withheld unless every configured position has a fresh valid quote.",
    }
