"""Strict, provider-isolated parsers for Coinbase Exchange and Kraken Spot L2 feeds.

These state machines are pure and deliberately do not open sockets or persist data.
A transport reconnect must discard the instance and wait for a fresh snapshot.
"""
from __future__ import annotations

import zlib
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any


def _decimal(value: Any, field: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise ValueError(f"{field} must be a decimal string/number")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"invalid {field}") from exc
    if not result.is_finite():
        raise ValueError(f"non-finite {field}")
    return result


def _timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value:
        raise ValueError("event timestamp is required")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("invalid RFC3339 event timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("event timestamp must include a timezone")
    return parsed


def _side(rows: Any, *, descending: bool) -> dict[Decimal, Decimal]:
    if not isinstance(rows, list):
        raise ValueError("book side must be a list")
    result: dict[Decimal, Decimal] = {}
    for row in rows:
        if not isinstance(row, (list, tuple)) or len(row) != 2:
            raise ValueError("book level must contain price and quantity")
        price, quantity = (_decimal(row[0], "price"), _decimal(row[1], "quantity"))
        if price <= 0 or quantity <= 0 or price in result:
            raise ValueError("snapshot levels must be unique and positive")
        result[price] = quantity
    if not result:
        raise ValueError("snapshot side cannot be empty")
    ordered = sorted(result, reverse=descending)
    if list(result) != ordered:
        raise ValueError("snapshot levels are not price sorted")
    return result


@dataclass(frozen=True, slots=True)
class ParsedBook:
    provider: str
    instrument: str
    event_time: datetime | None
    bids: tuple[tuple[Decimal, Decimal], ...]
    asks: tuple[tuple[Decimal, Decimal], ...]
    checksum: int | None = None

    def __post_init__(self) -> None:
        if not self.bids or not self.asks or self.bids[0][0] >= self.asks[0][0]:
            raise ValueError("book is empty or crossed")


class CoinbaseExchangeL2Book:
    """Coinbase Exchange level2 channel; protocol guarantees delivery, no L2 seq field."""

    def __init__(self, product_id: str, *, max_levels: int = 5000) -> None:
        if not isinstance(product_id, str) or not product_id or max_levels < 10:
            raise ValueError("invalid product_id or max_levels")
        self.product_id = product_id
        self.max_levels = max_levels
        self.bids: dict[Decimal, Decimal] = {}
        self.asks: dict[Decimal, Decimal] = {}
        self.event_time: datetime | None = None
        self.ready = False

    def reset(self) -> None:
        self.bids.clear()
        self.asks.clear()
        self.event_time = None
        self.ready = False

    def apply(self, message: dict[str, Any]) -> ParsedBook | None:
        if not isinstance(message, dict):
            raise ValueError("Coinbase message must be an object")
        kind = message.get("type")
        if message.get("product_id") != self.product_id:
            return None
        if kind == "snapshot":
            bids = _side(message.get("bids"), descending=True)
            asks = _side(message.get("asks"), descending=False)
            if max(bids) >= min(asks):
                raise ValueError("Coinbase snapshot is crossed")
            self.bids, self.asks = bids, asks
            self._trim()
            # Coinbase L2 snapshots carry no exchange event timestamp. Keep the
            # image buffered, but do not publish it as a timestamped observation
            # until the first timestamped delta arrives.
            self.event_time = None
            self.ready = True
            return None
        if kind != "l2update":
            return None
        if not self.ready:
            raise RuntimeError("Coinbase delta received before snapshot")
        event_time = _timestamp(message.get("time"))
        changes = message.get("changes")
        if not isinstance(changes, list):
            raise ValueError("Coinbase changes must be a list")
        next_bids, next_asks = dict(self.bids), dict(self.asks)
        for change in changes:
            if not isinstance(change, (list, tuple)) or len(change) != 3:
                raise ValueError("Coinbase change must contain side, price, size")
            side, raw_price, raw_size = change
            if side not in ("buy", "sell"):
                raise ValueError("unknown Coinbase side")
            price, size = _decimal(raw_price, "price"), _decimal(raw_size, "size")
            if price <= 0 or size < 0:
                raise ValueError("invalid Coinbase price or size")
            book = next_bids if side == "buy" else next_asks
            if size == 0:
                book.pop(price, None)
            else:
                book[price] = size
        self._validate(next_bids, next_asks)
        self.bids, self.asks = next_bids, next_asks
        self._trim()
        self.event_time = event_time
        return self.snapshot()

    @staticmethod
    def _validate(bids: dict[Decimal, Decimal], asks: dict[Decimal, Decimal]) -> None:
        if not bids or not asks or max(bids) >= min(asks):
            raise ValueError("Coinbase update makes book empty or crossed")

    def _trim(self) -> None:
        self.bids = dict(sorted(self.bids.items(), reverse=True)[:self.max_levels])
        self.asks = dict(sorted(self.asks.items())[:self.max_levels])

    def snapshot(self) -> ParsedBook:
        if not self.ready or self.event_time is None:
            raise RuntimeError("Coinbase book has no timestamped delta yet")
        return ParsedBook(
            "coinbase_exchange", self.product_id, self.event_time,
            tuple(sorted(self.bids.items(), reverse=True)),
            tuple(sorted(self.asks.items())),
        )


def _kraken_checksum_text(value: Decimal) -> str:
    # Preserve scale from JSON parse_float=Decimal; Kraken includes trailing zeros.
    return format(value, "f").replace(".", "").lstrip("0")


def kraken_v2_book_checksum(
    bids: dict[Decimal, Decimal], asks: dict[Decimal, Decimal]
) -> int:
    ask_text = "".join(
        _kraken_checksum_text(price) + _kraken_checksum_text(qty)
        for price, qty in sorted(asks.items())[:10]
    )
    bid_text = "".join(
        _kraken_checksum_text(price) + _kraken_checksum_text(qty)
        for price, qty in sorted(bids.items(), reverse=True)[:10]
    )
    return zlib.crc32((ask_text + bid_text).encode("ascii")) & 0xFFFFFFFF


class KrakenSpotV2L2Book:
    """Kraken Spot v2 book channel; validates the exchange CRC32 on snapshots/updates."""

    def __init__(self, symbol: str, *, max_levels: int = 1000) -> None:
        if not isinstance(symbol, str) or not symbol or max_levels < 10:
            raise ValueError("invalid symbol or max_levels")
        self.symbol = symbol
        self.max_levels = max_levels
        self.bids: dict[Decimal, Decimal] = {}
        self.asks: dict[Decimal, Decimal] = {}
        self.event_time: datetime | None = None
        self.ready = False
        self.last_checksum: int | None = None

    def reset(self) -> None:
        self.bids.clear()
        self.asks.clear()
        self.event_time = None
        self.ready = False
        self.last_checksum = None

    def apply(self, message: dict[str, Any]) -> ParsedBook | None:
        if not isinstance(message, dict) or message.get("channel") != "book":
            return None
        kind = message.get("type")
        data = message.get("data")
        if not isinstance(data, list) or len(data) != 1 or not isinstance(data[0], dict):
            raise ValueError("Kraken book message must contain exactly one data object")
        item = data[0]
        if item.get("symbol") != self.symbol:
            return None
        if kind == "snapshot":
            bids = self._parse_levels(item.get("bids"), descending=True)
            asks = self._parse_levels(item.get("asks"), descending=False)
        elif kind == "update":
            if not self.ready:
                raise RuntimeError("Kraken delta received before snapshot")
            bids, asks = dict(self.bids), dict(self.asks)
            self._apply_side(bids, item.get("bids"), descending=True)
            self._apply_side(asks, item.get("asks"), descending=False)
        else:
            return None
        if not bids or not asks or max(bids) >= min(asks):
            raise ValueError("Kraken book is empty or crossed")
        checksum = item.get("checksum")
        if type(checksum) is not int or not 0 <= checksum <= 0xFFFFFFFF:
            raise ValueError("Kraken checksum is missing or invalid")
        calculated = kraken_v2_book_checksum(bids, asks)
        if calculated != checksum:
            self.reset()
            raise ValueError("Kraken book checksum mismatch")
        self.bids, self.asks = bids, asks
        self._trim()
        self.event_time = _timestamp(item.get("timestamp"))
        self.last_checksum = checksum
        self.ready = True
        return self.snapshot()

    @staticmethod
    def _parse_levels(rows: Any, *, descending: bool) -> dict[Decimal, Decimal]:
        if not isinstance(rows, list) or not rows:
            raise ValueError("Kraken snapshot side must be a non-empty list")
        result: dict[Decimal, Decimal] = {}
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Kraken level must be an object")
            price, qty = _decimal(row.get("price"), "price"), _decimal(row.get("qty"), "qty")
            if price <= 0 or qty <= 0 or price in result:
                raise ValueError("invalid Kraken snapshot level")
            result[price] = qty
        if list(result) != sorted(result, reverse=descending):
            raise ValueError("Kraken snapshot levels are not price sorted")
        return result

    @staticmethod
    def _apply_side(
        book: dict[Decimal, Decimal], rows: Any, *, descending: bool
    ) -> None:
        if not isinstance(rows, list):
            raise ValueError("Kraken update side must be a list")
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError("Kraken update level must be an object")
            price, qty = _decimal(row.get("price"), "price"), _decimal(row.get("qty"), "qty")
            if price <= 0 or qty < 0:
                raise ValueError("invalid Kraken update level")
            if qty == 0:
                book.pop(price, None)
            else:
                book[price] = qty

    def _trim(self) -> None:
        self.bids = dict(sorted(self.bids.items(), reverse=True)[:self.max_levels])
        self.asks = dict(sorted(self.asks.items())[:self.max_levels])

    def snapshot(self) -> ParsedBook:
        if not self.ready or self.event_time is None:
            raise RuntimeError("Kraken book is not synchronized")
        return ParsedBook(
            "kraken_spot", self.symbol, self.event_time,
            tuple(sorted(self.bids.items(), reverse=True)),
            tuple(sorted(self.asks.items())), self.last_checksum,
        )
