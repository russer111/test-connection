"""Canonical, hash-bound intent payloads for paper-only execution authorization."""
from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from typing import Any

from bot.models import MarketObservation, TradeProposal


def _decimal_text(value: Decimal | None) -> str | None:
    if value is None:
        return None
    rendered = format(value, "f")
    if "." in rendered:
        rendered = rendered.rstrip("0").rstrip(".")
    return rendered or "0"


def build_paper_intent_payload(
    proposal: TradeProposal, market: MarketObservation, fill_event_key: str
) -> dict[str, Any]:
    """Capture every proposal and market field that can affect a paper fill."""
    if not isinstance(proposal, TradeProposal) or not isinstance(market, MarketObservation):
        raise ValueError("valid proposal and market observation are required")
    fill_key = str(fill_event_key or "").strip()
    if not fill_key or len(fill_key) > 64:
        raise ValueError("fill_event_key must contain 1 to 64 characters")
    return {
        "strategy": proposal.strategy,
        "venue": proposal.venue,
        "symbol": proposal.symbol,
        "side": proposal.side.value.upper(),
        "quantity": _decimal_text(proposal.quantity),
        "reference_price": _decimal_text(proposal.reference_price),
        "estimated_fee": _decimal_text(proposal.estimated_fee),
        "estimated_slippage_bps": _decimal_text(proposal.estimated_slippage_bps),
        "risk_event_key": proposal.risk_event_key,
        "fill_event_key": fill_key,
        "market": {
            "venue": market.venue,
            "symbol": market.symbol,
            "observed_at": market.observed_at.isoformat(),
            "bid": _decimal_text(market.bid),
            "ask": _decimal_text(market.ask),
            "last": _decimal_text(market.last),
            "volume_24h": _decimal_text(market.volume_24h),
            "liquidity_usd": _decimal_text(market.liquidity_usd),
            "metadata": dict(sorted(market.metadata.items())),
        },
    }


def fingerprint_paper_intent(payload: dict[str, Any]) -> str:
    """Return a deterministic SHA-256 digest of a JSON-safe intent payload."""
    if not isinstance(payload, dict):
        raise ValueError("paper intent payload must be an object")
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def paper_intent_matches_market(
    payload: dict[str, Any], market: MarketObservation | None
) -> bool:
    """Ensure the persisted intent carries the exact market snapshot risk evaluated."""
    if not isinstance(market, MarketObservation):
        return False
    expected = {
        "venue": market.venue,
        "symbol": market.symbol,
        "observed_at": market.observed_at.isoformat(),
        "bid": _decimal_text(market.bid),
        "ask": _decimal_text(market.ask),
        "last": _decimal_text(market.last),
        "volume_24h": _decimal_text(market.volume_24h),
        "liquidity_usd": _decimal_text(market.liquidity_usd),
        "metadata": dict(sorted(market.metadata.items())),
    }
    return payload.get("market") == expected


def paper_intent_fill_mismatches(
    payload: dict[str, Any],
    *,
    strategy_id: str,
    event_key: str,
    risk_event_key: str,
    asset: str,
    quote_currency: str,
    side: str,
    quantity: Decimal,
    price: Decimal,
    fee: Decimal,
) -> tuple[str, ...]:
    """Describe which ledger fields differ from the persisted authorized intent."""
    try:
        pair = str(payload["symbol"]).strip().upper().split("/")
        comparisons = {
            "strategy": str(payload.get("strategy", "")).strip() == strategy_id,
            "fill_event_key": str(payload.get("fill_event_key", "")).strip() == event_key,
            "risk_event_key": str(payload.get("risk_event_key", "")).strip() == risk_event_key,
            "asset": len(pair) == 2 and pair[0] == asset,
            "quote_currency": len(pair) == 2 and pair[1] == quote_currency,
            "side": str(payload.get("side", "")).strip().upper() == side,
            "quantity": Decimal(str(payload.get("quantity"))) == quantity,
            "price": Decimal(str(payload.get("reference_price"))) == price,
            "fee": Decimal(str(payload.get("estimated_fee"))) == fee,
        }
        return tuple(name for name, matches in comparisons.items() if not matches)
    except (KeyError, TypeError, ValueError, ArithmeticError):
        return ("malformed_intent_payload",)


def paper_intent_matches_fill(
    payload: dict[str, Any],
    *,
    strategy_id: str,
    event_key: str,
    risk_event_key: str,
    asset: str,
    quote_currency: str,
    side: str,
    quantity: Decimal,
    price: Decimal,
    fee: Decimal,
) -> bool:
    """Compare persisted authorized intent with the exact ledger write arguments."""
    return not paper_intent_fill_mismatches(
        payload,
        strategy_id=strategy_id,
        event_key=event_key,
        risk_event_key=risk_event_key,
        asset=asset,
        quote_currency=quote_currency,
        side=side,
        quantity=quantity,
        price=price,
        fee=fee,
    )
