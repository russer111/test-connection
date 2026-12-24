"""Strict read-only Kraken Spot WebSocket v2 book and trade adapter."""
from __future__ import annotations

import hashlib
import zlib
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

from bot.market_data_evidence import (
    AggregateTradeObservation,
    L2BookObservation,
    canonical_payload_sha256,
)
from bot.market_data_sources import SourceLineage


class KrakenProtocolError(ValueError):
    """Malformed or unsupported Kraken Spot v2 public market-data message."""


def _decimal(value: Any, field: str) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (str, int, Decimal)):
        raise KrakenProtocolError(f"{field} must preserve its decimal representation")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise KrakenProtocolError(f"invalid {field}") from exc
    if not result.is_finite():
        raise KrakenProtocolError(f"non-finite {field}")
    return result


def _stamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value or not value.isascii():
        raise KrakenProtocolError("Kraken timestamp must be RFC3339 text")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise KrakenProtocolError("invalid Kraken RFC3339 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise KrakenProtocolError("Kraken timestamp must include a timezone")
    return parsed.astimezone(UTC)


def _json_safe(value: Any) -> Any:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, dict):
        return {str(k): _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    return value


def _digits(value: Decimal) -> str:
    return format(value, "f").replace(".", "").lstrip("0")


def kraken_v2_book_checksum(
    bids: Mapping[Decimal, Decimal], asks: Mapping[Decimal, Decimal]
) -> int:
    """Kraken v2 CRC32: top 10 asks ascending, then top 10 bids descending."""
    ask_levels = sorted(asks.items())[:10]
    bid_levels = sorted(bids.items(), reverse=True)[:10]
    if not ask_levels or not bid_levels:
        raise KrakenProtocolError("cannot checksum an empty book side")
    payload = "".join(_digits(p) + _digits(q) for p, q in ask_levels)
    payload += "".join(_digits(p) + _digits(q) for p, q in bid_levels)
    return zlib.crc32(payload.encode("ascii")) & 0xFFFFFFFF


class KrakenSpotV2Adapter:
    WS_URL = "wss://ws.kraken.com/v2"
    CHANNEL_BOOK = "book"
    CHANNEL_TRADE = "trade"
    BOOK_SOURCE_ID = "kraken_spot_l2"
    TRADE_SOURCE_ID = "kraken_spot_trades"
    ENDPOINT_ID = "kraken_spot_v2_public_ws"
    BOOK_ENDPOINT = "wss://ws.kraken.com/v2#book"
    TRADE_ENDPOINT = "wss://ws.kraken.com/v2#trade"

    def __init__(
        self,
        *,
        symbol: str = "BTC/USD",
        depth: int = 100,
        max_event_age: timedelta = timedelta(seconds=5),
        max_future_skew: timedelta = timedelta(seconds=1),
    ) -> None:
        if (
            not isinstance(symbol, str) or not symbol.isascii()
            or symbol.count("/") != 1 or symbol != symbol.upper()
        ):
            raise ValueError("symbol must be an explicit uppercase BASE/QUOTE Spot pair")
        base, quote = symbol.split("/", 1)
        if not base or not quote or not base.isalnum() or not quote.isalnum() or base == quote:
            raise ValueError("symbol must be an explicit uppercase BASE/QUOTE Spot pair")
        if type(depth) is not int or depth not in {10, 25, 100, 500, 1000}:
            raise ValueError("depth must be one of Kraken v2 supported depths")
        if not isinstance(max_event_age, timedelta) or max_event_age <= timedelta(0):
            raise ValueError("max_event_age must be positive")
        if not isinstance(max_future_skew, timedelta) or max_future_skew < timedelta(0):
            raise ValueError("max_future_skew must be non-negative")
        self.symbol = symbol
        self.base_asset, self.quote_asset = base, quote
        self.instrument = base + quote
        self.depth = depth
        self.max_event_age = max_event_age
        self.max_future_skew = max_future_skew
        self.bids: dict[Decimal, Decimal] = {}
        self.asks: dict[Decimal, Decimal] = {}
        self.event_time: datetime | None = None
        self.snapshot_received_at: datetime | None = None
        self.snapshot_digest: str | None = None
        self.evidence_digest: str | None = None
        self.applied_event_count = 0

    @staticmethod
    def subscription_message(symbol: str, depth: int = 100) -> dict[str, Any]:
        return {
            "method": "subscribe",
            "params": {"channel": "book", "symbol": [symbol], "depth": depth, "snapshot": True},
        }

    @staticmethod
    def trade_subscription_message(symbol: str) -> dict[str, Any]:
        return {
            "method": "subscribe",
            "params": {"channel": "trade", "symbol": [symbol], "snapshot": False},
        }

    def reset(self) -> None:
        self.bids.clear()
        self.asks.clear()
        self.event_time = None
        self.snapshot_received_at = None
        self.snapshot_digest = None
        self.evidence_digest = None
        self.applied_event_count = 0

    def _fresh(self, event_time: datetime, received_at: datetime) -> None:
        if received_at.tzinfo is None or received_at.utcoffset() is None:
            raise KrakenProtocolError("received_at must be timezone-aware")
        age = received_at.astimezone(UTC) - event_time
        if age > self.max_event_age:
            raise KrakenProtocolError("Kraken event timestamp is stale")
        if age < -self.max_future_skew:
            raise KrakenProtocolError("Kraken event timestamp is in the future")

    def _book_item(self, message: Any) -> tuple[str, Mapping[str, Any]]:
        if not isinstance(message, Mapping) or message.get("channel") != self.CHANNEL_BOOK:
            raise KrakenProtocolError("unexpected Kraken v2 book envelope")
        kind = message.get("type")
        if kind not in {"snapshot", "update"}:
            raise KrakenProtocolError("Kraken book type must be snapshot or update")
        data = message.get("data")
        if not isinstance(data, list) or len(data) != 1 or not isinstance(data[0], Mapping):
            raise KrakenProtocolError("Kraken book message must contain exactly one data item")
        item = data[0]
        if item.get("symbol") != self.symbol:
            raise KrakenProtocolError("Kraken book symbol mismatch")
        return kind, item

    def apply_book_message(
        self, message: Any, *, received_at: datetime
    ) -> L2BookObservation:
        try:
            return self._apply_book_message(message, received_at=received_at)
        except KrakenProtocolError:
            if isinstance(message, Mapping) and message.get("channel") == self.CHANNEL_BOOK:
                self.reset()
            raise

    def _apply_book_message(self, message: Any, *, received_at: datetime) -> L2BookObservation:
        kind, item = self._book_item(message)
        event_time = _stamp(item.get("timestamp"))
        self._fresh(event_time, received_at)
        if kind == "snapshot":
            next_bids: dict[Decimal, Decimal] = {}
            next_asks: dict[Decimal, Decimal] = {}
        else:
            if self.snapshot_digest is None:
                raise KrakenProtocolError("Kraken update received before snapshot")
            next_bids, next_asks = dict(self.bids), dict(self.asks)

        def apply(rows: Any, side: dict[Decimal, Decimal]) -> None:
            if not isinstance(rows, list):
                raise KrakenProtocolError("Kraken book side must be a list")
            for row in rows:
                if not isinstance(row, Mapping) or set(row) != {"price", "qty"}:
                    raise KrakenProtocolError("malformed Kraken v2 book level")
                price, qty = _decimal(row["price"], "price"), _decimal(row["qty"], "qty")
                if price <= 0 or qty < 0:
                    raise KrakenProtocolError("Kraken book price/quantity is invalid")
                if qty == 0:
                    side.pop(price, None)
                else:
                    side[price] = qty

        apply(item.get("bids"), next_bids)
        apply(item.get("asks"), next_asks)
        next_bids = dict(sorted(next_bids.items(), reverse=True)[:self.depth])
        next_asks = dict(sorted(next_asks.items())[:self.depth])
        if not next_bids or not next_asks or max(next_bids) >= min(next_asks):
            raise KrakenProtocolError("Kraken book is empty or crossed")
        checksum = item.get("checksum")
        if type(checksum) is not int or not 0 <= checksum <= 0xFFFFFFFF:
            raise KrakenProtocolError("Kraken checksum must be an unsigned 32-bit integer")
        calculated = kraken_v2_book_checksum(next_bids, next_asks)
        if calculated != checksum:
            raise KrakenProtocolError("Kraken v2 book checksum mismatch")

        safe_item = _json_safe(dict(item))
        raw_digest = canonical_payload_sha256(safe_item)
        if kind == "snapshot":
            self.snapshot_digest = raw_digest
            self.snapshot_received_at = received_at.astimezone(UTC)
            self.applied_event_count = 0
            previous = None
            self.evidence_digest = hashlib.sha256(
                b"kraken_spot-spot-l2-snapshot-v1:" + bytes.fromhex(raw_digest)
            ).hexdigest()
        else:
            if self.evidence_digest is None:
                raise KrakenProtocolError("Kraken update has no snapshot evidence checkpoint")
            previous = self.evidence_digest
            self.applied_event_count += 1
            self.evidence_digest = hashlib.sha256(
                b"kraken_spot-spot-l2-update-v1:"
                + bytes.fromhex(previous) + bytes.fromhex(raw_digest)
            ).hexdigest()

        self.bids, self.asks = next_bids, next_asks
        self.event_time = event_time
        bids = tuple(sorted(self.bids.items(), reverse=True))
        asks = tuple(sorted(self.asks.items()))
        normalized = {
            "instrument": self.instrument,
            "sequence_id": None,
            "bids": [[format(p, "f"), format(q, "f")] for p, q in bids],
            "asks": [[format(p, "f"), format(q, "f")] for p, q in asks],
        }
        lineage = SourceLineage(
            provider_id="kraken_spot",
            upstream_ids=("exchange:kraken",),
            instrument=self.instrument,
            market_type="spot",
            endpoint=self.BOOK_ENDPOINT,
        )
        return L2BookObservation(
            source_id=self.BOOK_SOURCE_ID,
            lineage=lineage,
            instrument=self.instrument,
            base_asset=self.base_asset,
            quote_asset=self.quote_asset,
            event_time=event_time,
            received_at=received_at.astimezone(UTC),
            sequence_id=None,
            bids=bids,
            asks=asks,
            raw_payload_sha256=raw_digest,
            sequence_semantics="kraken_v2_crc32_checksum",
            snapshot_payload_sha256=self.snapshot_digest,
            snapshot_received_at=self.snapshot_received_at,
            applied_event_count=self.applied_event_count,
            previous_evidence_sha256=previous,
            evidence_sha256=self.evidence_digest,
            evidence_hash_semantics="kraken_spot_l2_checksum_chain_v1",
            normalized_book_sha256=canonical_payload_sha256(normalized),
            provider_metadata=(
                ("kraken.checksum", str(checksum)),
                ("kraken.checksum_valid", "true"),
                ("kraken.message_type", kind),
            ),
        )

    def parse_trade_message(
        self, message: Any, *, received_at: datetime
    ) -> list[AggregateTradeObservation]:
        if not isinstance(message, Mapping) or message.get("channel") != self.CHANNEL_TRADE:
            raise KrakenProtocolError("unexpected Kraken v2 trade envelope")
        if message.get("type") != "update":
            raise KrakenProtocolError("Kraken trade stream must contain live update messages")
        data = message.get("data")
        if not isinstance(data, list) or not data:
            raise KrakenProtocolError("Kraken trade message must contain trade data")
        observations = []
        seen_trade_ids: set[int] = set()
        for item in data:
            if not isinstance(item, Mapping) or item.get("symbol") != self.symbol:
                raise KrakenProtocolError("Kraken trade symbol mismatch")
            trade_id = item.get("trade_id")
            if type(trade_id) is not int or trade_id <= 0 or trade_id in seen_trade_ids:
                raise KrakenProtocolError("Kraken trade_id must be a unique positive integer per message")
            seen_trade_ids.add(trade_id)
            side = item.get("side")
            if side not in {"buy", "sell"}:
                raise KrakenProtocolError("Kraken taker side is invalid")
            price, qty = _decimal(item.get("price"), "price"), _decimal(item.get("qty"), "qty")
            if price <= 0 or qty <= 0:
                raise KrakenProtocolError("Kraken trade amounts must be positive")
            event_time = _stamp(item.get("timestamp"))
            self._fresh(event_time, received_at)
            safe_item = _json_safe(dict(item))
            lineage = SourceLineage(
                provider_id="kraken_spot",
                upstream_ids=("exchange:kraken",),
                instrument=self.instrument,
                market_type="spot",
                endpoint=self.TRADE_ENDPOINT,
            )
            observations.append(AggregateTradeObservation(
                source_id=self.TRADE_SOURCE_ID,
                lineage=lineage,
                instrument=self.instrument,
                trade_id=str(trade_id),
                event_time=event_time,
                received_at=received_at.astimezone(UTC),
                price=price,
                quantity=qty,
                taker_side=side,
                aggregation_count=1,
                aggregation_semantics="one_kraken_v2_trade_row",
                raw_payload_sha256=canonical_payload_sha256(safe_item),
                raw_payload=safe_item,
            ))
        return observations
