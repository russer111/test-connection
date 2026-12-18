"""Shared, venue-neutral data contracts."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import StrEnum


class Side(StrEnum):
    BUY = "buy"
    SELL = "sell"


@dataclass(frozen=True, slots=True)
class MarketObservation:
    venue: str
    symbol: str
    observed_at: datetime
    bid: Decimal | None = None
    ask: Decimal | None = None
    last: Decimal | None = None
    volume_24h: Decimal | None = None
    liquidity_usd: Decimal | None = None
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class TradeProposal:
    strategy: str
    venue: str
    symbol: str
    side: Side
    quantity: Decimal
    reference_price: Decimal
    created_at: datetime
    estimated_fee: Decimal = Decimal("0")
    estimated_slippage_bps: Decimal = Decimal("0")
    rationale: str = ""
    risk_event_key: str | None = None
