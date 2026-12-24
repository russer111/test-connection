"""Independent integrity checks for persisted Kraken Spot v2 evidence."""
from __future__ import annotations

import hashlib
import json
import zlib
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any


def _digits(value: Decimal) -> str:
    return format(value, "f").replace(".", "").lstrip("0")


def _checksum(bids: list[Any], asks: list[Any]) -> int:
    def parse(level: Any) -> tuple[Decimal, Decimal]:
        if not isinstance(level, (list, tuple)) or len(level) != 2:
            raise ValueError("invalid level")
        price, qty = Decimal(str(level[0])), Decimal(str(level[1]))
        if not price.is_finite() or not qty.is_finite() or price <= 0 or qty <= 0:
            raise ValueError("invalid level values")
        return price, qty

    parsed_bids = [parse(level) for level in bids]
    parsed_asks = [parse(level) for level in asks]
    if not parsed_bids or not parsed_asks:
        raise ValueError("empty book")
    if parsed_bids != sorted(parsed_bids, reverse=True):
        raise ValueError("bids are not sorted")
    if parsed_asks != sorted(parsed_asks):
        raise ValueError("asks are not sorted")
    if parsed_bids[0][0] >= parsed_asks[0][0]:
        raise ValueError("crossed book")
    payload = "".join(_digits(p) + _digits(q) for p, q in parsed_asks[:10])
    payload += "".join(_digits(p) + _digits(q) for p, q in parsed_bids[:10])
    return zlib.crc32(payload.encode("ascii")) & 0xFFFFFFFF


def kraken_spot_l2_integrity(book: Any, instrument: str, base: str, quote: str) -> bool:
    """Recompute the Kraken v2 CRC32 from the persisted normalized book."""
    try:
        metadata = book.sequence_metadata
        payload = book.observation_payload
        return bool(
            book.provider_id == "kraken_spot"
            and book.source_id == "kraken_spot_l2"
            and book.instrument == instrument
            and book.base_asset == base
            and book.quote_asset == quote
            and book.market_type == "spot"
            and book.endpoint_id == "kraken_spot_v2_public_ws"
            and tuple(book.upstream_ids or ()) == ("exchange:kraken",)
            and book.sequence_semantics == "kraken_v2_crc32_checksum"
            and book.sequence_id is None
            and book.evidence_hash_semantics == "kraken_spot_l2_checksum_chain_v1"
            and isinstance(metadata, dict)
            and metadata.get("checksum_valid") is True
            and type(metadata.get("checksum")) is int
            and isinstance(payload, dict)
            and _checksum(payload["bids"], payload["asks"]) == metadata["checksum"]
            and (
                book.applied_event_count == 0
                and book.previous_evidence_sha256 is None
                and book.raw_payload_sha256 == book.snapshot_payload_sha256
                and book.evidence_sha256 == hashlib.sha256(
                    b"kraken_spot-spot-l2-snapshot-v1:"
                    + bytes.fromhex(book.snapshot_payload_sha256)
                ).hexdigest()
                or type(book.applied_event_count) is int
                and book.applied_event_count > 0
                and isinstance(book.previous_evidence_sha256, str)
                and book.evidence_sha256 == hashlib.sha256(
                    b"kraken_spot-spot-l2-update-v1:"
                    + bytes.fromhex(book.previous_evidence_sha256)
                    + bytes.fromhex(book.raw_payload_sha256)
                ).hexdigest()
            )
        )
    except (AttributeError, KeyError, TypeError, ValueError, InvalidOperation, OverflowError):
        return False



def kraken_spot_l2_history_integrity(
    rows: list[Any], latest_book: Any, instrument: str, base: str, quote: str,
    *, history_limit: int = 5001,
) -> bool:
    """Validate a complete bounded Kraken L2 chain, allowing reconnect snapshots.

    A fresh snapshot starts a new independent chain segment. If the bounded
    query reaches its cap, completeness cannot be established and we fail closed.
    """
    try:
        if (
            not isinstance(rows, list) or not rows
            or len(rows) >= history_limit
            or rows[-1].evidence_sha256 != latest_book.evidence_sha256
            or rows[-1].id != latest_book.id
        ):
            return False
        previous = None
        previous_persisted_at = None
        for row in rows:
            if not kraken_spot_l2_integrity(row, instrument, base, quote):
                return False
            persisted_at = row.persisted_at
            if persisted_at.tzinfo is None:
                persisted_at = persisted_at.replace(tzinfo=UTC)
            else:
                persisted_at = persisted_at.astimezone(UTC)
            if previous_persisted_at is not None and persisted_at < previous_persisted_at:
                return False
            previous_persisted_at = persisted_at
            if row.applied_event_count == 0:
                # A reconnect snapshot is a legitimate new chain root.
                previous = row
                continue
            if previous is None:
                return False
            if (
                row.previous_evidence_sha256 != previous.evidence_sha256
                or row.applied_event_count != previous.applied_event_count + 1
                or row.snapshot_payload_sha256 != previous.snapshot_payload_sha256
                or row.snapshot_received_at != previous.snapshot_received_at
            ):
                return False
            previous = row
        return bool(
            previous is not None
            and previous.evidence_sha256 == latest_book.evidence_sha256
        )
    except (AttributeError, TypeError, ValueError):
        return False


def kraken_spot_trade_integrity(row: Any, instrument: str, base: str, quote: str) -> bool:
    """Recompute raw and normalized trade digests and compare Kraken-native fields."""
    try:
        raw = row.trade_payload
        if not isinstance(raw, dict):
            return False
        price = Decimal(str(row.price))
        quantity = Decimal(str(row.base_quantity))
        quote_quantity = None if row.quote_quantity is None else Decimal(str(row.quote_quantity))
        raw_digest = hashlib.sha256(json.dumps(
            raw, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")).hexdigest()
        canonical = {
            "provider_id": "kraken_spot",
            "instrument": instrument,
            "market_type": "spot",
            "venue_trade_id": row.venue_trade_id,
            "side": row.side,
            "price": format(price, "f"),
            "base_quantity": format(quantity, "f"),
            "quote_quantity": None if quote_quantity is None else format(quote_quantity, "f"),
            "event_time": row.event_time.replace(tzinfo=UTC).astimezone(UTC).isoformat()
            if row.event_time.tzinfo is None else row.event_time.astimezone(UTC).isoformat(),
        }
        normalized_digest = hashlib.sha256(json.dumps(
            canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        ).encode("utf-8")).hexdigest()
        raw_id = raw.get("trade_id")
        raw_time = raw.get("timestamp")
        parsed_time = datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
        event_time = (
            row.event_time.replace(tzinfo=UTC)
            if row.event_time.tzinfo is None else row.event_time.astimezone(UTC)
        )
        return bool(
            row.provider_id == "kraken_spot"
            and row.source_id == "kraken_spot_trades"
            and row.instrument == instrument
            and row.base_asset == base
            and row.quote_asset == quote
            and row.market_type == "spot"
            and row.endpoint_id == "kraken_spot_v2_public_ws"
            and tuple(row.upstream_ids or ()) == ("exchange:kraken",)
            and raw.get("symbol") == f"{base}/{quote}"
            and type(raw_id) is int and raw_id > 0
            and str(raw_id) == row.venue_trade_id
            and raw.get("side") == row.side and row.side in {"buy", "sell"}
            and Decimal(str(raw.get("price"))) == price
            and Decimal(str(raw.get("qty"))) == quantity
            and parsed_time.tzinfo is not None
            and parsed_time.astimezone(UTC) == event_time
            and price.is_finite() and price > 0
            and quantity.is_finite() and quantity > 0
            and (
                quote_quantity is None
                or quote_quantity.is_finite() and quote_quantity > 0
            )
            and raw_digest == row.raw_payload_sha256
            and normalized_digest == row.normalized_payload_sha256
        )
    except (AttributeError, KeyError, TypeError, ValueError, InvalidOperation, OverflowError):
        return False
