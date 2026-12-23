"""Strict parser for Bybit V5 public Spot order-book and trade messages.

Pure state machines only: transport/reconnect and persistence are intentionally
separate. A reconnect must create a new parser and wait for a fresh snapshot.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any


def _decimal(value: Any, field: str) -> Decimal:
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        raise ValueError(f"{field} must be a decimal string/number")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid {field}") from exc
    if not result.is_finite():
        raise ValueError(f"non-finite {field}")
    return result


def _event_time(value: Any) -> datetime:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError("Bybit event timestamp must be positive milliseconds")
    return datetime.fromtimestamp(value / 1000, tz=UTC)


@dataclass(frozen=True, slots=True)
class BybitSpotBook:
    symbol: str
    event_time: datetime
    update_id: int
    cross_sequence: int
    bids: tuple[tuple[Decimal, Decimal], ...]
    asks: tuple[tuple[Decimal, Decimal], ...]
    message_type: str

    def __post_init__(self) -> None:
        if not self.bids or not self.asks or self.bids[0][0] >= self.asks[0][0]:
            raise ValueError("Bybit Spot book is empty or crossed")
        if self.update_id < 0 or self.cross_sequence < 0:
            raise ValueError("Bybit sequence values must be non-negative")


class BybitSpotOrderBook:
    """Bybit V5 orderbook snapshot/delta state machine for one Spot symbol."""

    def __init__(self, symbol: str, *, depth: int = 50) -> None:
        if not isinstance(symbol, str) or not symbol or symbol != symbol.upper():
            raise ValueError("symbol must be uppercase")
        if depth not in {1, 50, 200, 1000}:
            raise ValueError("unsupported Bybit Spot orderbook depth")
        self.symbol = symbol
        self.depth = depth
        self.bids: dict[Decimal, Decimal] = {}
        self.asks: dict[Decimal, Decimal] = {}
        self.update_id: int | None = None
        self.cross_sequence: int | None = None
        self.event_time: datetime | None = None
        self.ready = False

    def reset(self) -> None:
        self.bids.clear()
        self.asks.clear()
        self.update_id = None
        self.cross_sequence = None
        self.event_time = None
        self.ready = False

    @staticmethod
    def _levels(rows: Any, *, descending: bool) -> dict[Decimal, Decimal]:
        if not isinstance(rows, list) or not rows:
            raise ValueError("Bybit snapshot side must be a non-empty list")
        levels: dict[Decimal, Decimal] = {}
        for row in rows:
            if not isinstance(row, list) or len(row) != 2:
                raise ValueError("Bybit level must contain price and size")
            price, size = _decimal(row[0], "price"), _decimal(row[1], "size")
            if price <= 0 or size <= 0 or price in levels:
                raise ValueError("Bybit snapshot levels must be unique and positive")
            levels[price] = size
        if list(levels) != sorted(levels, reverse=descending):
            raise ValueError("Bybit snapshot levels are not price sorted")
        return levels

    def apply(self, message: dict[str, Any]) -> BybitSpotBook | None:
        if not isinstance(message, dict):
            raise ValueError("Bybit message must be an object")
        if message.get("topic") != f"orderbook.{self.depth}.{self.symbol}":
            return None
        kind = message.get("type")
        if kind not in {"snapshot", "delta"}:
            raise ValueError("unknown Bybit orderbook message type")
        data = message.get("data")
        if not isinstance(data, dict) or data.get("s") != self.symbol:
            raise ValueError("Bybit orderbook symbol mismatch")
        update_id = data.get("u")
        cross_sequence = data.get("seq")
        if type(update_id) is not int or update_id < 0:
            raise ValueError("invalid Bybit update ID")
        if type(cross_sequence) is not int or cross_sequence < 0:
            raise ValueError("invalid Bybit cross sequence")
        event_time = _event_time(message.get("ts"))

        if kind == "snapshot" or update_id == 1:
            bids = self._levels(data.get("b"), descending=True)
            asks = self._levels(data.get("a"), descending=False)
            if max(bids) >= min(asks):
                raise ValueError("Bybit snapshot is crossed")
            self.bids, self.asks = bids, asks
            self.update_id = update_id
            self.cross_sequence = cross_sequence
            self.event_time = event_time
            self.ready = True
            return self.snapshot(kind)

        if not self.ready or self.update_id is None:
            raise RuntimeError("Bybit delta received before snapshot")
        if update_id <= self.update_id:
            raise ValueError("Bybit update ID did not advance")
        next_bids, next_asks = dict(self.bids), dict(self.asks)
        self._apply_side(next_bids, data.get("b"), descending=True)
        self._apply_side(next_asks, data.get("a"), descending=False)
        if not next_bids or not next_asks or max(next_bids) >= min(next_asks):
            raise ValueError("Bybit delta makes book empty or crossed")
        self.bids, self.asks = next_bids, next_asks
        self.update_id = update_id
        self.cross_sequence = cross_sequence
        self.event_time = event_time
        return self.snapshot(kind)

    @staticmethod
    def _apply_side(book: dict[Decimal, Decimal], rows: Any, *, descending: bool) -> None:
        if not isinstance(rows, list):
            raise ValueError("Bybit delta side must be a list")
        for row in rows:
            if not isinstance(row, list) or len(row) != 2:
                raise ValueError("Bybit delta level must contain price and size")
            price, size = _decimal(row[0], "price"), _decimal(row[1], "size")
            if price <= 0 or size < 0:
                raise ValueError("invalid Bybit delta price or size")
            if size == 0:
                book.pop(price, None)
            else:
                book[price] = size

    def snapshot(self, message_type: str = "snapshot") -> BybitSpotBook:
        if not self.ready or self.event_time is None or self.update_id is None or self.cross_sequence is None:
            raise RuntimeError("Bybit book is not synchronized")
        bids = tuple(sorted(self.bids.items(), reverse=True)[:self.depth])
        asks = tuple(sorted(self.asks.items())[:self.depth])
        return BybitSpotBook(
            self.symbol, self.event_time, self.update_id, self.cross_sequence,
            bids, asks, message_type,
        )


@dataclass(frozen=True, slots=True)
class BybitSpotTrade:
    symbol: str
    trade_id: str
    side: str
    price: Decimal
    quantity: Decimal
    event_time: datetime


class BybitSpotTradeParser:
    """Validates and deduplicates Bybit publicTrade messages for one Spot symbol."""

    def __init__(self, symbol: str, *, dedupe_capacity: int = 10000) -> None:
        if not isinstance(symbol, str) or not symbol or symbol != symbol.upper():
            raise ValueError("symbol must be uppercase")
        if type(dedupe_capacity) is not int or dedupe_capacity < 100:
            raise ValueError("dedupe_capacity must be at least 100")
        self.symbol = symbol
        self.dedupe_capacity = dedupe_capacity
        self._seen: set[str] = set()
        self._order: list[str] = []

    def parse(self, message: dict[str, Any]) -> tuple[BybitSpotTrade, ...]:
        if not isinstance(message, dict):
            raise ValueError("Bybit trade message must be an object")
        if message.get("topic") != f"publicTrade.{self.symbol}":
            return ()
        rows = message.get("data")
        if not isinstance(rows, list) or not rows:
            raise ValueError("Bybit publicTrade data must be a non-empty list")
        parsed: list[BybitSpotTrade] = []
        batch_ids: set[str] = set()
        for row in rows:
            if not isinstance(row, dict) or row.get("s") != self.symbol:
                raise ValueError("Bybit trade symbol mismatch")
            trade_id, side = row.get("i"), row.get("S")
            if not isinstance(trade_id, str) or not trade_id:
                raise ValueError("Bybit trade ID is required")
            if side not in {"Buy", "Sell"}:
                raise ValueError("invalid Bybit trade side")
            price, quantity = _decimal(row.get("p"), "price"), _decimal(row.get("v"), "quantity")
            if price <= 0 or quantity <= 0:
                raise ValueError("Bybit trade price and quantity must be positive")
            trade = BybitSpotTrade(
                self.symbol, trade_id, side.lower(), price, quantity,
                _event_time(row.get("T")),
            )
            if trade_id not in self._seen and trade_id not in batch_ids:
                parsed.append(trade)
                batch_ids.add(trade_id)
        for trade in parsed:
            self._seen.add(trade.trade_id)
            self._order.append(trade.trade_id)
        if len(self._order) > self.dedupe_capacity:
            expired = self._order[:len(self._order) - self.dedupe_capacity]
            self._order = self._order[len(expired):]
            self._seen.difference_update(expired)
        return tuple(parsed)
