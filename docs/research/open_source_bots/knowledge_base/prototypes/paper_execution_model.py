"""Conservative offline marketable-order book simulator.

Research-only. Uses a supplied synchronized snapshot; no network, venue, wallet,
database or execution adapter. It does not model passive queue priority.
"""
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


class SimulationError(ValueError):
    pass


def dec(value, field, *, positive=False, non_negative=False):
    if isinstance(value, (bool, float)):
        raise SimulationError(f"{field} must not be bool or float")
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError):
        raise SimulationError(f"{field} is not a valid decimal") from None
    if not result.is_finite():
        raise SimulationError(f"{field} must be finite")
    if positive and result <= 0:
        raise SimulationError(f"{field} must be positive")
    if non_negative and result < 0:
        raise SimulationError(f"{field} must be non-negative")
    return result


@dataclass(frozen=True)
class BookLevel:
    price: Decimal
    quantity: Decimal

    def __post_init__(self):
        object.__setattr__(self, "price", dec(self.price, "price", positive=True))
        object.__setattr__(self, "quantity", dec(self.quantity, "quantity", positive=True))


@dataclass(frozen=True)
class BookSnapshot:
    venue: str
    symbol: str
    observed_at_epoch: int
    sequence_status: str
    sequence_id: str
    bids: tuple[BookLevel, ...]
    asks: tuple[BookLevel, ...]

    def __post_init__(self):
        if not self.venue.strip() or not self.symbol.strip() or not self.sequence_id.strip():
            raise SimulationError("venue, symbol and sequence_id are required")
        if type(self.observed_at_epoch) is not int or self.observed_at_epoch <= 0:
            raise SimulationError("observed_at_epoch must be a positive integer")
        if self.sequence_status != "sequence_synchronised":
            raise SimulationError("book sequence is not synchronized")
        if not self.bids or not self.asks:
            raise SimulationError("both sides of the book are required")
        if any(not isinstance(level, BookLevel) for level in (*self.bids, *self.asks)):
            raise SimulationError("book levels must be typed BookLevel values")
        if any(left.price < right.price for left, right in zip(self.bids, self.bids[1:])):
            raise SimulationError("bid levels must be sorted from highest to lowest")
        if any(left.price > right.price for left, right in zip(self.asks, self.asks[1:])):
            raise SimulationError("ask levels must be sorted from lowest to highest")
        if self.bids[0].price >= self.asks[0].price:
            raise SimulationError("book is crossed or locked")


@dataclass(frozen=True)
class SimulatedFill:
    side: str
    requested_quantity: Decimal
    filled_quantity: Decimal
    remaining_quantity: Decimal
    vwap: Decimal | None
    quote_notional: Decimal
    fee_quote: Decimal
    reference_mid: Decimal
    effective_slippage_bps: Decimal | None
    fill_ratio_pct: Decimal
    fully_filled: bool
    sequence_id: str


def simulate_marketable_order(
    snapshot: BookSnapshot,
    *,
    side: str,
    quantity: Decimal,
    now_epoch: int,
    max_age_seconds: int = 5,
    fee_bps: Decimal = Decimal("0"),
    adverse_buffer_bps: Decimal = Decimal("0"),
    limit_price: Decimal | None = None,
) -> SimulatedFill:
    """Consume visible asks for BUY or bids for SELL; preserve partial remainder."""
    if side not in ("BUY", "SELL"):
        raise SimulationError("side must be BUY or SELL")
    qty = dec(quantity, "quantity", positive=True)
    fee_rate = dec(fee_bps, "fee_bps", non_negative=True)
    adverse = dec(adverse_buffer_bps, "adverse_buffer_bps", non_negative=True)
    if fee_rate >= Decimal("10000") or adverse >= Decimal("10000"):
        raise SimulationError("fee and adverse buffer must be below 10000 bps")
    if type(now_epoch) is not int or now_epoch <= 0:
        raise SimulationError("now_epoch must be a positive integer")
    if type(max_age_seconds) is not int or max_age_seconds < 0:
        raise SimulationError("max_age_seconds must be a non-negative integer")
    age = now_epoch - snapshot.observed_at_epoch
    if age < -1 or age > max_age_seconds:
        raise SimulationError("book snapshot is stale or future-dated")

    best_bid, best_ask = snapshot.bids[0].price, snapshot.asks[0].price
    mid = (best_bid + best_ask) / Decimal("2")
    levels = snapshot.asks if side == "BUY" else snapshot.bids
    remaining = qty
    filled = Decimal("0")
    notional = Decimal("0")
    for level in levels:
        stressed_price = (
            level.price * (Decimal("1") + adverse / Decimal("10000"))
            if side == "BUY"
            else level.price * (Decimal("1") - adverse / Decimal("10000"))
        )
        if limit_price is not None:
            limit = dec(limit_price, "limit_price", positive=True)
            if side == "BUY" and stressed_price > limit:
                break
            if side == "SELL" and stressed_price < limit:
                break
        take = min(remaining, level.quantity)
        if take <= 0:
            break
        filled += take
        notional += take * stressed_price
        remaining -= take
        if remaining == 0:
            break
    vwap = notional / filled if filled else None
    fee = notional * fee_rate / Decimal("10000")
    effective_slippage = (
        ((vwap / mid) - 1) * Decimal("10000")
        if vwap is not None and side == "BUY"
        else ((mid / vwap) - 1) * Decimal("10000")
        if vwap is not None
        else None
    )
    ratio = filled / qty * Decimal("100")
    return SimulatedFill(
        side=side,
        requested_quantity=qty,
        filled_quantity=filled,
        remaining_quantity=remaining,
        vwap=vwap,
        quote_notional=notional,
        fee_quote=fee,
        reference_mid=mid,
        effective_slippage_bps=effective_slippage,
        fill_ratio_pct=ratio,
        fully_filled=remaining == 0,
        sequence_id=snapshot.sequence_id,
    )
