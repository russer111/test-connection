"""Isolated reference model for ambiguous order submission and safe replacement.
Original research code; no venue, wallet, database, or execution adapter connection.
"""
from dataclasses import dataclass, field
from decimal import Decimal
from enum import Enum


class OrderStatus(str, Enum):
    UNKNOWN = "UNKNOWN"
    OPEN = "OPEN"
    PARTIALLY_FILLED = "PARTIALLY_FILLED"
    FILLED = "FILLED"
    CANCELED = "CANCELED"
    REJECTED = "REJECTED"


TERMINAL = {OrderStatus.FILLED, OrderStatus.CANCELED, OrderStatus.REJECTED}


class ReconciliationError(ValueError):
    pass


@dataclass
class OrderIntent:
    client_order_id: str
    requested_qty: Decimal
    status: OrderStatus = OrderStatus.OPEN
    unresolved: bool = False
    _trade_qty: dict[str, Decimal] = field(default_factory=dict)

    def __post_init__(self):
        if not self.client_order_id:
            raise ValueError("client_order_id is required")
        if not self.requested_qty.is_finite() or self.requested_qty <= 0:
            raise ValueError("requested_qty must be finite and positive")

    @property
    def filled_qty(self) -> Decimal:
        return sum(self._trade_qty.values(), Decimal("0"))

    @property
    def remaining_qty(self) -> Decimal:
        return max(Decimal("0"), self.requested_qty - self.filled_qty)

    def mark_submit_timeout(self) -> None:
        if self.status in TERMINAL:
            raise ReconciliationError("cannot time out an already terminal order")
        self.status = OrderStatus.UNKNOWN
        self.unresolved = True

    def record_fill(self, trade_id: str, qty: Decimal) -> bool:
        if not trade_id:
            raise ValueError("trade_id is required")
        if not qty.is_finite() or qty <= 0:
            raise ValueError("fill quantity must be finite and positive")
        previous = self._trade_qty.get(trade_id)
        if previous is not None:
            if previous != qty:
                raise ReconciliationError("duplicate trade ID has conflicting quantity")
            return False
        if self.filled_qty + qty > self.requested_qty:
            raise ReconciliationError("fill would overrun requested quantity")
        self._trade_qty[trade_id] = qty
        if self.filled_qty == self.requested_qty:
            self.status = OrderStatus.FILLED
            self.unresolved = False
        elif self.filled_qty > 0:
            self.status = OrderStatus.PARTIALLY_FILLED
        return True

    def apply_venue_status(self, status: OrderStatus, cumulative_filled_qty: Decimal, *, authoritative: bool) -> None:
        if not authoritative:
            raise ReconciliationError("non-authoritative evidence cannot resolve an order")
        if status == OrderStatus.UNKNOWN:
            raise ReconciliationError("UNKNOWN is not a venue resolution")
        if not cumulative_filled_qty.is_finite() or cumulative_filled_qty < 0:
            raise ValueError("cumulative fill quantity must be finite and non-negative")
        if cumulative_filled_qty < self.filled_qty:
            raise ReconciliationError("venue cumulative fill is below locally observed fills")
        if cumulative_filled_qty > self.requested_qty:
            raise ReconciliationError("venue reports an overfill")
        if cumulative_filled_qty != self.filled_qty:
            raise ReconciliationError("unaccounted cumulative fill requires trade-level evidence")
        if status == OrderStatus.OPEN and self.filled_qty > 0:
            status = OrderStatus.PARTIALLY_FILLED
        if status == OrderStatus.FILLED and self.filled_qty != self.requested_qty:
            raise ReconciliationError("FILLED status lacks complete trade-level fill evidence")
        if status == OrderStatus.PARTIALLY_FILLED and self.filled_qty == 0:
            raise ReconciliationError("PARTIALLY_FILLED status lacks fill evidence")
        self.status = status
        self.unresolved = False

    def may_retry_same_command(self, *, venue_idempotency_proven: bool) -> bool:
        return self.status == OrderStatus.UNKNOWN and venue_idempotency_proven

    def may_submit_replacement(self) -> bool:
        return (not self.unresolved and self.status in {OrderStatus.CANCELED, OrderStatus.REJECTED}
                and self.remaining_qty > 0)
