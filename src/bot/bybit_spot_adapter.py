"""Strict parser state machines for Bybit V5 public Spot order book and trades.

No sockets, credentials, private channels, or order placement live here. A transport
must discard this parser after any disconnect/protocol fault and obtain a fresh snapshot.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any


class BybitProtocolError(ValueError):
    """Malformed or instrument-mismatched Bybit V5 public message."""


class BybitSequenceError(ConnectionError):
    """Book update cursor moved backwards or the local book needs a new snapshot."""


def _decimal(value: Any, field: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise BybitProtocolError(f"{field} must be a decimal string/number")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise BybitProtocolError(f"invalid {field}") from exc
    if not result.is_finite():
        raise BybitProtocolError(f"non-finite {field}")
    return result


def _timestamp_ms(value: Any, field: str) -> datetime:
    if type(value) is not int or value <= 0:
        raise BybitProtocolError(f"{field} must be a positive integer millisecond timestamp")
    try:
        return datetime.fromtimestamp(value / 1000, tz=UTC)
    except (OverflowError, OSError, ValueError) as exc:
        raise BybitProtocolError(f"invalid {field}") from exc


def _levels(rows: Any, *, descending: bool) -> dict[Decimal, Decimal]:
    if not isinstance(rows, list) or not rows:
        raise BybitProtocolError("book side must be a non-empty list")
    result: dict[Decimal, Decimal] = {}
    for row in rows:
        if not isinstance(row, list) or len(row) != 2:
            raise BybitProtocolError("book level must contain price and size")
        price, size = _decimal(row[0], "price"), _decimal(row[1], "size")
        if price <= 0 or size <= 0 or price in result:
            raise BybitProtocolError("snapshot levels must be unique and positive")
        result[price] = size
    if list(result) != sorted(result, reverse=descending):
        raise BybitProtocolError("snapshot levels are not price sorted")
    return result


@dataclass(frozen=True, slots=True)
class BybitSpotBook:
    provider: str
    instrument: str
    event_time: datetime
    bids: tuple[tuple[Decimal, Decimal], ...]
    asks: tuple[tuple[Decimal, Decimal], ...]
    update_id: int
    cross_sequence: int

    def __post_init__(self) -> None:
        if not self.bids or not self.asks or self.bids[0][0] >= self.asks[0][0]:
            raise BybitProtocolError("book is empty or crossed")
        if type(self.update_id) is not int or self.update_id < 0:
            raise BybitProtocolError("invalid Bybit update ID")
        if type(self.cross_sequence) is not int or self.cross_sequence < 0:
            raise BybitProtocolError("invalid Bybit cross sequence")


@dataclass(frozen=True, slots=True)
class BybitSpotTrade:
    provider: str
    instrument: str
    trade_id: str
    side: str
    price: Decimal
    quantity: Decimal
    event_time: datetime


class BybitSpotBookAdapter:
    """Apply Bybit V5 Spot snapshot/delta messages without guessing continuity."""

    WS_URL = "wss://stream.bybit.com/v5/public/spot"
    CATEGORY = "spot"

    def __init__(self, symbol: str, *, max_levels: int = 5000) -> None:
        if not isinstance(symbol, str) or not symbol or symbol != symbol.upper():
            raise ValueError("symbol must be a non-empty uppercase Bybit Spot symbol")
        if type(max_levels) is not int or not 10 <= max_levels <= 5000:
            raise ValueError("max_levels must be between 10 and 5000")
        self.symbol = symbol
        self.max_levels = max_levels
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

    def apply(self, message: dict[str, Any]) -> BybitSpotBook | None:
        if not isinstance(message, dict):
            raise BybitProtocolError("Bybit message must be an object")
        if message.get("topic") != f"orderbook.50.{self.symbol}":
            return None
        if message.get("type") not in {"snapshot", "delta"}:
            raise BybitProtocolError("unknown Bybit order-book message type")
        data = message.get("data")
        if not isinstance(data, dict) or data.get("s") != self.symbol:
            raise BybitProtocolError("Bybit book instrument mismatch")
        update_id, cross_sequence = data.get("u"), data.get("seq")
        if type(update_id) is not int or update_id < 0:
            raise BybitProtocolError("Bybit update ID is invalid")
        if type(cross_sequence) is not int or cross_sequence < 0:
            raise BybitProtocolError("Bybit cross sequence is invalid")
        event_time = _timestamp_ms(message.get("ts"), "ts")
        kind = message["type"]

        # Bybit documents u=1 as a service-restart/reset signal. Never apply
        # such a delta to the old local book; require a new authoritative snapshot.
        if kind == "delta" and update_id == 1:
            self.reset()
            raise BybitSequenceError("Bybit u=1 reset signal; fresh snapshot required")

        if kind == "snapshot":
            bids = _levels(data.get("b"), descending=True)
            asks = _levels(data.get("a"), descending=False)
            if max(bids) >= min(asks):
                raise BybitProtocolError("Bybit snapshot is crossed")
            self.bids, self.asks = bids, asks
            self.update_id, self.cross_sequence = update_id, cross_sequence
            self.event_time = event_time
            self.ready = True
            self._trim()
            return self.snapshot()

        if not self.ready or self.update_id is None or self.cross_sequence is None:
            raise BybitSequenceError("Bybit delta received before snapshot")
        if update_id <= self.update_id or cross_sequence < self.cross_sequence:
            self.reset()
            raise BybitSequenceError("Bybit order-book cursor moved backwards or did not advance; resnapshot required")

        next_bids, next_asks = dict(self.bids), dict(self.asks)
        for side_key, target in (("b", next_bids), ("a", next_asks)):
            rows = data.get(side_key, [])
            if not isinstance(rows, list):
                raise BybitProtocolError("Bybit delta side must be a list")
            for row in rows:
                if not isinstance(row, list) or len(row) != 2:
                    raise BybitProtocolError("Bybit delta level must contain price and size")
                price, size = _decimal(row[0], "price"), _decimal(row[1], "size")
                if price <= 0 or size < 0:
                    raise BybitProtocolError("Bybit delta price/size is invalid")
                if size == 0:
                    target.pop(price, None)
                else:
                    target[price] = size
        if not next_bids or not next_asks or max(next_bids) >= min(next_asks):
            self.reset()
            raise BybitSequenceError("Bybit delta emptied or crossed book; resnapshot required")
        self.bids, self.asks = next_bids, next_asks
        self.update_id, self.cross_sequence = update_id, cross_sequence
        self.event_time = event_time
        self._trim()
        return self.snapshot()

    def _trim(self) -> None:
        self.bids = dict(sorted(self.bids.items(), reverse=True)[:self.max_levels])
        self.asks = dict(sorted(self.asks.items())[:self.max_levels])

    def snapshot(self) -> BybitSpotBook:
        if not self.ready or self.event_time is None or self.update_id is None or self.cross_sequence is None:
            raise RuntimeError("Bybit book is not initialized by a snapshot")
        return BybitSpotBook(
            "bybit_spot", self.symbol, self.event_time,
            tuple(sorted(self.bids.items(), reverse=True)),
            tuple(sorted(self.asks.items())),
            self.update_id, self.cross_sequence,
        )


class BybitSpotTradeAdapter:
    """Parse/deduplicate Bybit V5 publicTrade messages for one Spot symbol."""

    def __init__(self, symbol: str, *, dedupe_window: int = 10000) -> None:
        if not isinstance(symbol, str) or not symbol or symbol != symbol.upper():
            raise ValueError("symbol must be a non-empty uppercase Bybit Spot symbol")
        if type(dedupe_window) is not int or not 100 <= dedupe_window <= 100000:
            raise ValueError("dedupe_window must be between 100 and 100000")
        self.symbol = symbol
        self.dedupe_window = dedupe_window
        self._seen: set[str] = set()
        self._order: deque[str] = deque()

    def apply(self, message: dict[str, Any]) -> tuple[BybitSpotTrade, ...]:
        if not isinstance(message, dict):
            raise BybitProtocolError("Bybit trade message must be an object")
        if message.get("topic") != f"publicTrade.{self.symbol}":
            return ()
        data = message.get("data")
        if not isinstance(data, list):
            raise BybitProtocolError("Bybit trade data must be a list")
        parsed: list[BybitSpotTrade] = []
        for row in data:
            if not isinstance(row, dict) or row.get("s") != self.symbol:
                raise BybitProtocolError("Bybit trade instrument mismatch")
            trade_id, side = row.get("i"), row.get("S")
            if not isinstance(trade_id, str) or not trade_id:
                raise BybitProtocolError("Bybit trade ID is missing")
            if side not in {"Buy", "Sell"}:
                raise BybitProtocolError("Bybit trade side is invalid")
            price, quantity = _decimal(row.get("p"), "price"), _decimal(row.get("v"), "quantity")
            if price <= 0 or quantity <= 0:
                raise BybitProtocolError("Bybit trade price/quantity must be positive")
            event_time = _timestamp_ms(row.get("T"), "trade timestamp")
            if trade_id in self._seen:
                continue
            self._seen.add(trade_id)
            self._order.append(trade_id)
            if len(self._order) > self.dedupe_window:
                self._seen.discard(self._order.popleft())
            parsed.append(BybitSpotTrade(
                "bybit_spot", self.symbol, trade_id,
                "buy" if side == "Buy" else "sell", price, quantity, event_time,
            ))
        return tuple(parsed)
