"""Versioned compact L2 event encoding and deterministic replay.

This module is deliberately pure: it performs no I/O and is not wired into collectors
or persistence. A connection epoch begins with a full snapshot at event_index=0.
Subsequent events contain ordered price/quantity changes, never a repeated book image.
"""
from __future__ import annotations

import hashlib
import json
import zlib
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable, Mapping

SCHEMA_VERSION = 1
SUPPORTED_PROVIDERS = frozenset({"coinbase_exchange", "kraken_spot"})
SIDES = frozenset({"bid", "ask"})


class VenueL2ReplayError(ValueError):
    """Compact L2 event history is invalid or cannot be replayed safely."""


def _digest(value: str, field: str) -> str:
    if (not isinstance(value, str) or len(value) != 64
            or any(c not in "0123456789abcdef" for c in value)):
        raise VenueL2ReplayError(f"{field} must be a lowercase SHA-256 digest")
    return value


def _decimal_text(value: Any, field: str, *, allow_zero: bool) -> str:
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise VenueL2ReplayError(f"{field} must be an exact decimal string")
    raw = str(value)
    try:
        number = Decimal(raw)
    except (InvalidOperation, ValueError) as exc:
        raise VenueL2ReplayError(f"{field} is not a decimal") from exc
    if not number.is_finite() or number < 0 or (number == 0 and not allow_zero):
        raise VenueL2ReplayError(f"{field} must be finite and positive")
    return format(number, "f")


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def _book_levels(value: Any, side: str) -> list[list[str]]:
    if not isinstance(value, (list, tuple)) or not value:
        raise VenueL2ReplayError(f"{side} snapshot must be non-empty")
    result: list[list[str]] = []
    previous: Decimal | None = None
    for level in value:
        if not isinstance(level, (list, tuple)) or len(level) != 2:
            raise VenueL2ReplayError("snapshot level must contain price and quantity")
        price = _decimal_text(level[0], "price", allow_zero=False)
        qty = _decimal_text(level[1], "quantity", allow_zero=False)
        p = Decimal(price)
        if previous is not None and ((side == "bid" and p >= previous)
                                     or (side == "ask" and p <= previous)):
            raise VenueL2ReplayError("snapshot levels must be strictly sorted")
        result.append([price, qty])
        previous = p
    return result


def _book_digest(book: Mapping[str, list[list[str]]]) -> str:
    return hashlib.sha256(_canonical({
        "bids": book["bids"], "asks": book["asks"]
    })).hexdigest()


def _kraken_checksum(book: Mapping[str, list[list[str]]]) -> int:
    def digits(value: str) -> str:
        return value.replace(".", "").lstrip("0")
    asks = sorted(book["asks"], key=lambda row: Decimal(row[0]))[:10]
    bids = sorted(book["bids"], key=lambda row: Decimal(row[0]), reverse=True)[:10]
    if not asks or not bids:
        raise VenueL2ReplayError("Kraken checksum requires both book sides")
    payload = "".join(digits(p) + digits(q) for p, q in asks + bids)
    return zlib.crc32(payload.encode("ascii")) & 0xFFFFFFFF


def _required_text(value: Any, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise VenueL2ReplayError(f"{field} must be a non-empty string")
    return value


def _positive_limit(value: Any, field: str) -> int:
    if type(value) is not int or value <= 0:
        raise VenueL2ReplayError(f"{field} must be a positive integer")
    return value


def _snapshot_book(event: "VenueL2Event") -> dict[str, list[list[str]]]:
    if not isinstance(event.snapshot, (tuple, list)):
        raise VenueL2ReplayError("snapshot must contain bids and asks")
    try:
        pairs = list(event.snapshot)
        if len(pairs) != 2 or {item[0] for item in pairs} != {"bids", "asks"}:
            raise VenueL2ReplayError("snapshot must contain exactly bids and asks")
        data = dict(pairs)
        return {"bids": _book_levels(data["bids"], "bid"),
                "asks": _book_levels(data["asks"], "ask")}
    except (TypeError, ValueError, IndexError, KeyError) as exc:
        if isinstance(exc, VenueL2ReplayError):
            raise
        raise VenueL2ReplayError("malformed snapshot structure") from exc


def _validate_event_metadata(event: "VenueL2Event") -> None:
    if type(event.schema_version) is not int or event.schema_version != SCHEMA_VERSION:
        raise VenueL2ReplayError("unsupported event schema version")
    if event.provider_id not in SUPPORTED_PROVIDERS:
        raise VenueL2ReplayError("unsupported provider")
    for field in ("instrument", "market_type", "base_asset", "quote_asset",
                  "connection_epoch", "event_time", "received_at"):
        _required_text(getattr(event, field), field)
    if event.market_type != "spot":
        raise VenueL2ReplayError("only Spot events are supported")
    if type(event.event_index) is not int or event.event_index < 0:
        raise VenueL2ReplayError("event_index must be a non-negative integer")
    _digest(event.raw_payload_sha256, "raw_payload_sha256")
    _digest(event.event_sha256, "event_sha256")


def _event_body(*, provider_id: str, instrument: str, market_type: str,
                base_asset: str, quote_asset: str, connection_epoch: str,
                event_index: int, event_type: str, event_time: str,
                received_at: str, raw_payload_sha256: str,
                delta: list[dict[str, str]] | None,
                snapshot: dict[str, list[list[str]]] | None,
                checksum: int | None, previous_event_sha256: str | None) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "provider_id": provider_id,
        "instrument": instrument,
        "market_type": market_type,
        "base_asset": base_asset,
        "quote_asset": quote_asset,
        "connection_epoch": connection_epoch,
        "event_index": event_index,
        "event_type": event_type,
        "event_time": event_time,
        "received_at": received_at,
        "raw_payload_sha256": raw_payload_sha256,
        "delta": delta,
        "snapshot": snapshot,
        "checksum": checksum,
        "previous_event_sha256": previous_event_sha256,
    }


@dataclass(frozen=True, slots=True)
class VenueL2Event:
    schema_version: int
    provider_id: str
    instrument: str
    market_type: str
    base_asset: str
    quote_asset: str
    connection_epoch: str
    event_index: int
    event_type: str
    event_time: str
    received_at: str
    raw_payload_sha256: str
    delta: tuple[tuple[str, str, str], ...] = ()
    snapshot: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = ()
    checksum: int | None = None
    previous_event_sha256: str | None = None
    event_sha256: str = ""

    def body(self) -> dict[str, Any]:
        snapshot = None
        if self.snapshot:
            data = dict(self.snapshot)
            snapshot = {"bids": [list(x) for x in data["bids"]],
                        "asks": [list(x) for x in data["asks"]]}
        delta = ([{"side": side, "price": price, "quantity": qty}
                  for side, price, qty in self.delta] if self.event_type == "update" else None)
        return _event_body(
            provider_id=self.provider_id, instrument=self.instrument,
            market_type=self.market_type, base_asset=self.base_asset,
            quote_asset=self.quote_asset, connection_epoch=self.connection_epoch,
            event_index=self.event_index, event_type=self.event_type,
            event_time=self.event_time, received_at=self.received_at,
            raw_payload_sha256=self.raw_payload_sha256, delta=delta,
            snapshot=snapshot, checksum=self.checksum,
            previous_event_sha256=self.previous_event_sha256,
        )


def _seal(body: dict[str, Any]) -> str:
    previous = body["previous_event_sha256"]
    prefix = b"venue-l2-event-v1:"
    return hashlib.sha256(prefix + (bytes.fromhex(previous) if previous else b"\x00" * 32)
                          + _canonical(body)).hexdigest()


def make_snapshot_event(*, provider_id: str, instrument: str, base_asset: str,
                        quote_asset: str, connection_epoch: str, event_time: str,
                        received_at: str, raw_payload_sha256: str,
                        bids: Iterable[Iterable[Any]], asks: Iterable[Iterable[Any]],
                        checksum: int | None = None) -> VenueL2Event:
    if provider_id not in SUPPORTED_PROVIDERS:
        raise VenueL2ReplayError("unsupported provider")
    _required_text(event_time, "event_time")
    _required_text(received_at, "received_at")
    _digest(raw_payload_sha256, "raw_payload_sha256")
    if not all(isinstance(x, str) and x for x in
               (instrument, base_asset, quote_asset, connection_epoch, event_time, received_at)):
        raise VenueL2ReplayError("market identity, epoch and timestamps are required")
    book = {"bids": _book_levels(list(bids), "bid"),
            "asks": _book_levels(list(asks), "ask")}
    if Decimal(book["bids"][0][0]) >= Decimal(book["asks"][0][0]):
        raise VenueL2ReplayError("snapshot book is crossed")
    if provider_id == "kraken_spot":
        if type(checksum) is not int or checksum != _kraken_checksum(book):
            raise VenueL2ReplayError("Kraken snapshot checksum mismatch")
    elif checksum is not None:
        raise VenueL2ReplayError("Coinbase events do not carry a native book checksum")
    provisional = VenueL2Event(
        SCHEMA_VERSION, provider_id, instrument, "spot", base_asset, quote_asset,
        connection_epoch, 0, "snapshot", event_time, received_at,
        raw_payload_sha256, snapshot=tuple(
            (side, tuple((p, q) for p, q in book[side])) for side in ("bids", "asks")
        ), checksum=checksum,
    )
    return VenueL2Event(**{**{f: getattr(provisional, f) for f in provisional.__dataclass_fields__},
                           "event_sha256": _seal(provisional.body())})


def make_update_event(previous: VenueL2Event, *, event_time: str, received_at: str,
                      raw_payload_sha256: str,
                      changes: Iterable[tuple[str, Any, Any]],
                      checksum: int | None = None) -> VenueL2Event:
    if not isinstance(previous, VenueL2Event) or not previous.event_sha256:
        raise VenueL2ReplayError("a sealed preceding event is required")
    _validate_event_metadata(previous)
    if _seal(previous.body()) != previous.event_sha256:
        raise VenueL2ReplayError("preceding event hash is invalid")
    _required_text(event_time, "event_time")
    _required_text(received_at, "received_at")
    _digest(raw_payload_sha256, "raw_payload_sha256")
    normalized: list[tuple[str, str, str]] = []
    for change in changes:
        if not isinstance(change, (tuple, list)) or len(change) != 3:
            raise VenueL2ReplayError("change must be (side, price, quantity)")
        side, raw_price, raw_qty = change
        if side not in SIDES:
            raise VenueL2ReplayError("change side must be bid or ask")
        price = _decimal_text(raw_price, "price", allow_zero=False)
        qty = _decimal_text(raw_qty, "quantity", allow_zero=True)
        normalized.append((side, price, qty))
    if not normalized:
        raise VenueL2ReplayError("update must contain at least one change")
    if previous.provider_id == "kraken_spot":
        if type(checksum) is not int or not 0 <= checksum <= 0xFFFFFFFF:
            raise VenueL2ReplayError("Kraken update requires an unsigned checksum")
    elif checksum is not None:
        raise VenueL2ReplayError("Coinbase events do not carry a native book checksum")
    provisional = VenueL2Event(
        SCHEMA_VERSION, previous.provider_id, previous.instrument, "spot",
        previous.base_asset, previous.quote_asset, previous.connection_epoch,
        previous.event_index + 1, "update", event_time, received_at,
        raw_payload_sha256, delta=tuple(normalized), checksum=checksum,
        previous_event_sha256=previous.event_sha256,
    )
    return VenueL2Event(**{**{f: getattr(provisional, f) for f in provisional.__dataclass_fields__},
                           "event_sha256": _seal(provisional.body())})


@dataclass(frozen=True, slots=True)
class ReplayedVenueBook:
    provider_id: str
    instrument: str
    connection_epoch: str
    last_event_index: int
    last_event_sha256: str
    bids: tuple[tuple[str, str], ...]
    asks: tuple[tuple[str, str], ...]
    normalized_book_sha256: str


def replay_events(events: Iterable[VenueL2Event], *,
                  expected_provider: str, expected_instrument: str,
                  expected_base_asset: str, expected_quote_asset: str,
                  max_events: int = 5000,
                  max_levels: int = 1000) -> ReplayedVenueBook:
    max_events = _positive_limit(max_events, "max_events")
    max_levels = _positive_limit(max_levels, "max_levels")
    rows = list(events)
    if not rows or len(rows) > max_events:
        raise VenueL2ReplayError("event history is empty or exceeds replay limit")
    first = rows[0]
    _validate_event_metadata(first)
    if (first.event_type != "snapshot" or first.event_index != 0
            or first.previous_event_sha256 is not None or first.delta
            or (first.checksum is not None and first.provider_id != "kraken_spot")):
        raise VenueL2ReplayError("history must begin with a valid snapshot at index zero")
    identity = (first.provider_id, first.instrument, first.market_type,
                first.base_asset, first.quote_asset, first.connection_epoch)
    expected = (expected_provider, expected_instrument, "spot",
                expected_base_asset, expected_quote_asset, first.connection_epoch)
    if identity != expected:
        raise VenueL2ReplayError("provider/instrument/market/asset identity mismatch")
    book = _snapshot_book(first)
    if len(book["bids"]) > max_levels or len(book["asks"]) > max_levels:
        raise VenueL2ReplayError("snapshot exceeds configured book depth")
    if Decimal(book["bids"][0][0]) >= Decimal(book["asks"][0][0]):
        raise VenueL2ReplayError("snapshot book is crossed")
    previous_hash: str | None = None
    for index, event in enumerate(rows):
        _validate_event_metadata(event)
        if (event.provider_id, event.instrument, event.market_type, event.base_asset,
                event.quote_asset, event.connection_epoch) != identity:
            raise VenueL2ReplayError("event lineage or connection epoch changed")
        if event.event_index != index:
            raise VenueL2ReplayError("event index gap or reordering detected")
        _digest(event.raw_payload_sha256, "raw_payload_sha256")
        if event.previous_event_sha256 != previous_hash:
            raise VenueL2ReplayError("previous-event hash link mismatch")
        if _seal(event.body()) != event.event_sha256:
            raise VenueL2ReplayError("event hash mismatch")
        if event.event_type == "snapshot":
            if index != 0 or event.delta:
                raise VenueL2ReplayError("unexpected or malformed snapshot inside an epoch")
            if event.provider_id == "kraken_spot":
                if type(event.checksum) is not int or _kraken_checksum(book) != event.checksum:
                    raise VenueL2ReplayError("Kraken snapshot checksum mismatch")
        elif event.event_type == "update":
            if event.snapshot:
                raise VenueL2ReplayError("update event must not contain a full snapshot")
            if not event.delta:
                raise VenueL2ReplayError("update event must contain at least one delta")
            for side, price, qty in event.delta:
                if side not in SIDES:
                    raise VenueL2ReplayError("unknown delta side")
                p = Decimal(_decimal_text(price, "price", allow_zero=False))
                q = Decimal(_decimal_text(qty, "quantity", allow_zero=True))
                levels = book["bids" if side == "bid" else "asks"]
                mapping = {Decimal(x): y for x, y in levels}
                if q == 0:
                    mapping.pop(p, None)
                else:
                    mapping[p] = qty
                if len(mapping) > max_levels:
                    raise VenueL2ReplayError("replay exceeds configured book depth")
                ordered = sorted(mapping.items(), reverse=(side == "bid"))
                book["bids" if side == "bid" else "asks"] = [
                    [format(px, "f"), value] for px, value in ordered
                ]
            if not book["bids"] or not book["asks"]:
                raise VenueL2ReplayError("replay produced an empty book side")
            if Decimal(book["bids"][0][0]) >= Decimal(book["asks"][0][0]):
                raise VenueL2ReplayError("replay produced a crossed book")
            if event.provider_id == "kraken_spot":
                if type(event.checksum) is not int or not 0 <= event.checksum <= 0xFFFFFFFF:
                    raise VenueL2ReplayError("Kraken replay checksum is invalid")
                if _kraken_checksum(book) != event.checksum:
                    raise VenueL2ReplayError("Kraken replay checksum mismatch")
            elif event.checksum is not None:
                raise VenueL2ReplayError("Coinbase event must not contain a checksum")
        else:
            raise VenueL2ReplayError("unknown event type")
        previous_hash = event.event_sha256
    return ReplayedVenueBook(
        first.provider_id, first.instrument, first.connection_epoch,
        rows[-1].event_index, rows[-1].event_sha256,
        tuple((p, q) for p, q in book["bids"]),
        tuple((p, q) for p, q in book["asks"]),
        _book_digest(book),
    )

def event_to_json(event: VenueL2Event) -> str:
    """Serialize one sealed event using its canonical, versioned JSON representation."""
    if not isinstance(event, VenueL2Event):
        raise VenueL2ReplayError("expected a VenueL2Event")
    _validate_event_metadata(event)
    if _seal(event.body()) != event.event_sha256:
        raise VenueL2ReplayError("cannot serialize an event with an invalid hash")
    return _canonical({**event.body(), "event_sha256": event.event_sha256}).decode("utf-8")


def event_from_json(payload: str) -> VenueL2Event:
    """Decode and authenticate one persisted compact event record."""
    if not isinstance(payload, str):
        raise VenueL2ReplayError("persisted event must be JSON text")
    try:
        data = json.loads(payload)
        if not isinstance(data, dict):
            raise VenueL2ReplayError("persisted event must be a JSON object")
        expected_keys = {
            "schema_version", "provider_id", "instrument", "market_type",
            "base_asset", "quote_asset", "connection_epoch", "event_index",
            "event_type", "event_time", "received_at", "raw_payload_sha256",
            "delta", "snapshot", "checksum", "previous_event_sha256", "event_sha256",
        }
        if set(data) != expected_keys:
            raise VenueL2ReplayError("persisted event fields do not match schema")
        delta_data = data["delta"]
        if delta_data is None:
            delta: tuple[tuple[str, str, str], ...] = ()
        else:
            if not isinstance(delta_data, list):
                raise VenueL2ReplayError("persisted delta must be a list")
            delta = tuple(
                (item["side"], item["price"], item["quantity"])
                for item in delta_data
                if isinstance(item, dict) and set(item) == {"side", "price", "quantity"}
            )
            if len(delta) != len(delta_data):
                raise VenueL2ReplayError("persisted delta entry is malformed")
        snapshot_data = data["snapshot"]
        if snapshot_data is None:
            snapshot: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = ()
        else:
            if not isinstance(snapshot_data, dict) or set(snapshot_data) != {"bids", "asks"}:
                raise VenueL2ReplayError("persisted snapshot is malformed")
            snapshot = tuple(
                (side, tuple((row[0], row[1]) for row in snapshot_data[side]))
                for side in ("bids", "asks")
            )
        event = VenueL2Event(
            schema_version=data["schema_version"],
            provider_id=data["provider_id"],
            instrument=data["instrument"],
            market_type=data["market_type"],
            base_asset=data["base_asset"],
            quote_asset=data["quote_asset"],
            connection_epoch=data["connection_epoch"],
            event_index=data["event_index"],
            event_type=data["event_type"],
            event_time=data["event_time"],
            received_at=data["received_at"],
            raw_payload_sha256=data["raw_payload_sha256"],
            delta=delta,
            snapshot=snapshot,
            checksum=data["checksum"],
            previous_event_sha256=data["previous_event_sha256"],
            event_sha256=data["event_sha256"],
        )
        _validate_event_metadata(event)
        if _seal(event.body()) != event.event_sha256:
            raise VenueL2ReplayError("persisted event hash mismatch")
        return event
    except VenueL2ReplayError:
        raise
    except (TypeError, ValueError, KeyError, IndexError) as exc:
        raise VenueL2ReplayError("persisted event JSON is malformed") from exc
