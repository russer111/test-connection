"""Read-only OKX Spot WebSocket protocol adapter for one explicit instrument.

No socket lifecycle, credentials, order placement, or execution authorization lives here.
OKX's seqId/prevSeqId rules are intentionally implemented independently of Binance.
"""
from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

from bot.market_data_evidence import (
    AggregateTradeObservation,
    L2BookObservation,
    canonical_payload_sha256,
)
from bot.market_data_sources import SourceLineage


class OKXProtocolError(ValueError):
    """Malformed or unsupported OKX market-data message."""


class OKXSequenceError(ConnectionError):
    """Sequence discontinuity; the caller must discard state and await a new snapshot."""


def okx_l2_observation_to_storage_payload(observation: L2BookObservation) -> dict[str, Any]:
    """Convert a validated OKX L2 envelope to the storage v1 contract.

    Keep this adapter explicit: no provider, upstream root, instrument, or
    endpoint is inferred from caller input or rewritten during conversion.
    MarketStore independently validates the resulting payload at persistence.
    """
    if not isinstance(observation, L2BookObservation):
        raise ValueError("observation must be an L2BookObservation")
    lineage = observation.lineage
    if (
        observation.source_id != OKXSpotBTCUSDTAdapter.BOOK_SOURCE_ID
        or lineage.provider_id != "okx_spot"
        or lineage.upstream_ids != ("exchange:okx",)
        or lineage.instrument != observation.instrument
        or lineage.market_type != "spot"
        or lineage.endpoint != OKXSpotBTCUSDTAdapter.BOOK_ENDPOINT
        or observation.instrument != f"{observation.base_asset}-{observation.quote_asset}"
        or observation.base_asset != "BTC"
        or observation.quote_asset != "USDT"
    ):
        raise ValueError("L2 observation does not match the declared OKX Spot instrument lineage")
    return {
        "schema_version": 1,
        "source_id": observation.source_id,
        "provider_id": lineage.provider_id,
        "upstream_ids": list(lineage.upstream_ids),
        "instrument": observation.instrument,
        "market_type": lineage.market_type,
        "endpoint": lineage.endpoint,
        "base_asset": observation.base_asset,
        "quote_asset": observation.quote_asset,
        "event_time": observation.event_time.isoformat(),
        "received_at": observation.received_at.isoformat(),
        "sequence_id": observation.sequence_id,
        "bids": [[format(price, "f"), format(quantity, "f")] for price, quantity in observation.bids],
        "asks": [[format(price, "f"), format(quantity, "f")] for price, quantity in observation.asks],
        "raw_payload_sha256": observation.raw_payload_sha256,
    }


def okx_l2_observation_to_venue_evidence_payload(
    observation: L2BookObservation,
) -> dict[str, Any]:
    """Build the provider-neutral persisted L2 evidence contract for OKX."""
    if not isinstance(observation, L2BookObservation):
        raise ValueError("observation must be an L2BookObservation")
    if (
        observation.source_id != OKXSpotBTCUSDTAdapter.BOOK_SOURCE_ID
        or observation.lineage.provider_id != "okx_spot"
        or observation.lineage.upstream_ids != ("exchange:okx",)
        or observation.lineage.instrument != observation.instrument
        or observation.lineage.market_type != "spot"
        or observation.sequence_semantics != "okx_seq_id_prev_seq_id"
        or observation.sequence_id is None
        or observation.snapshot_payload_sha256 is None
        or observation.snapshot_received_at is None
        or observation.applied_event_count is None
        or observation.evidence_sha256 is None
        or observation.evidence_hash_semantics != "okx_spot_l2_seqid_chain_v1"
        or observation.normalized_book_sha256 is None
    ):
        raise ValueError("L2 observation is missing the required OKX evidence chain")
    return {
        "provider_id": "okx_spot",
        "source_id": "okx_spot_l2",
        "instrument": observation.instrument,
        "base_asset": observation.base_asset,
        "quote_asset": observation.quote_asset,
        "market_type": "spot",
        "endpoint_id": "okx_spot_public_ws",
        "upstream_ids": ["exchange:okx"],
        "sequence_semantics": observation.sequence_semantics,
        "sequence_id": observation.sequence_id,
        "sequence_metadata": {
            "seq_id": int(observation.sequence_id),
            "prev_seq_id": int(dict(observation.provider_metadata)["okx.prev_seq_id"]),
            "action": dict(observation.provider_metadata)["okx.action"],
        },
        "event_time": observation.event_time.isoformat(),
        "received_at": observation.received_at.isoformat(),
        "snapshot_received_at": observation.snapshot_received_at.isoformat(),
        "persisted_at": datetime.now(UTC).isoformat(),
        "snapshot_payload_sha256": observation.snapshot_payload_sha256,
        "raw_payload_sha256": observation.raw_payload_sha256,
        "normalized_book_sha256": observation.normalized_book_sha256,
        "previous_evidence_sha256": observation.previous_evidence_sha256,
        "evidence_sha256": observation.evidence_sha256,
        "evidence_hash_semantics": observation.evidence_hash_semantics,
        "applied_event_count": observation.applied_event_count,
        "observation_payload": {
            "bids": [[format(price, "f"), format(quantity, "f")]
                     for price, quantity in observation.bids],
            "asks": [[format(price, "f"), format(quantity, "f")]
                     for price, quantity in observation.asks],
        },
    }


def okx_trade_observation_to_storage_payload(observation: AggregateTradeObservation) -> dict[str, Any]:
    """Convert one validated OKX trade message to provider-scoped Spot evidence."""
    if not isinstance(observation, AggregateTradeObservation):
        raise ValueError("observation must be an AggregateTradeObservation")
    lineage = observation.lineage
    if (
        observation.source_id != OKXSpotBTCUSDTAdapter.TRADE_SOURCE_ID
        or lineage.provider_id != "okx_spot"
        or lineage.upstream_ids != ("exchange:okx",)
        or lineage.instrument != observation.instrument
        or lineage.market_type != "spot"
        or lineage.endpoint != OKXSpotBTCUSDTAdapter.TRADE_ENDPOINT
        or not isinstance(observation.raw_payload, dict)
    ):
        raise ValueError("Trade observation does not match declared OKX Spot lineage")
    price = observation.price
    quantity = observation.quantity
    quote_quantity = price * quantity
    canonical = {
        "provider_id": "okx_spot",
        "instrument": observation.instrument,
        "market_type": "spot",
        "venue_trade_id": observation.trade_id,
        "side": observation.taker_side,
        "price": format(price, "f"),
        "base_quantity": format(quantity, "f"),
        "quote_quantity": format(quote_quantity, "f"),
        "event_time": observation.event_time.astimezone(UTC).isoformat(),
    }
    normalized_digest = canonical_payload_sha256(canonical)
    return {
        "provider_id": "okx_spot",
        "source_id": observation.source_id,
        "instrument": observation.instrument,
        "base_asset": observation.instrument.split("-", 1)[0],
        "quote_asset": observation.instrument.split("-", 1)[1],
        "market_type": "spot",
        "endpoint_id": "okx_spot_public_ws",
        "upstream_ids": ["exchange:okx"],
        "venue_trade_id": observation.trade_id,
        "event_time": observation.event_time.isoformat(),
        "received_at": observation.received_at.isoformat(),
        "persisted_at": datetime.now(UTC).isoformat(),
        "side": observation.taker_side,
        "price": format(price, "f"),
        "base_quantity": format(quantity, "f"),
        "quote_quantity": format(quote_quantity, "f"),
        "raw_payload_sha256": observation.raw_payload_sha256,
        "normalized_payload_sha256": normalized_digest,
        "trade_payload": dict(observation.raw_payload),
    }


class OKXSpotBTCUSDTAdapter:
    WS_URL = "wss://ws.okx.com/ws/v5/public"
    INSTRUMENT = "BTC-USDT"
    BOOK_CHANNEL = "books"
    TRADE_CHANNEL = "trades"
    BOOK_SOURCE_ID = "okx_spot_l2"
    TRADE_SOURCE_ID = "okx_spot_trades"
    BOOK_ENDPOINT = "/ws/v5/public#books"
    TRADE_ENDPOINT = "/ws/v5/public#trades"
    MAX_TRADE_ID_DIGITS = 40
    MAX_TIMESTAMP_DIGITS = 13

    def __init__(
        self,
        *,
        instrument: str = INSTRUMENT,
        max_levels: int = 400,
        max_event_age: timedelta = timedelta(seconds=5),
        max_future_skew: timedelta = timedelta(seconds=1),
    ) -> None:
        if (
            not isinstance(instrument, str)
            or not instrument.isascii()
            or instrument.count("-") != 1
            or any(not part or not part.isalnum() for part in instrument.split("-"))
            or instrument != instrument.upper()
            or instrument.split("-")[0] == instrument.split("-")[1]
        ):
            raise ValueError("instrument must be an explicit uppercase BASE-QUOTE Spot pair")
        if type(max_levels) is not int or not 1 <= max_levels <= 400:
            raise ValueError("max_levels must be an integer from 1 to 400")
        if not isinstance(max_event_age, timedelta) or max_event_age <= timedelta(0):
            raise ValueError("max_event_age must be a positive timedelta")
        if not isinstance(max_future_skew, timedelta) or max_future_skew < timedelta(0):
            raise ValueError("max_future_skew must be a non-negative timedelta")
        self.INSTRUMENT = instrument
        self.base_asset, self.quote_asset = instrument.split("-", 1)
        self.max_levels = max_levels
        self.max_event_age = max_event_age
        self.max_future_skew = max_future_skew
        self.sequence_id: int | None = None
        self.bids: dict[Decimal, Decimal] = {}
        self.asks: dict[Decimal, Decimal] = {}
        self.event_time: datetime | None = None
        self._last_payload: Mapping[str, Any] | None = None
        self._snapshot_payload_sha256: str | None = None
        self._snapshot_received_at: datetime | None = None
        self._evidence_sha256: str | None = None
        self._applied_event_count = 0

    @staticmethod
    def subscription_message(instrument: str = INSTRUMENT) -> dict[str, Any]:
        return {
            "op": "subscribe",
            "args": [
                {"channel": "books", "instId": instrument},
                {"channel": "trades", "instId": instrument},
            ],
        }

    @classmethod
    def _timestamp(cls, value: Any) -> datetime:
        if (
            not isinstance(value, str)
            or not value
            or not value.isascii()
            or not value.isdigit()
            or len(value) > cls.MAX_TIMESTAMP_DIGITS
        ):
            raise OKXProtocolError(
                "OKX timestamp must be an ASCII integer millisecond string of at most 13 digits"
            )
        milliseconds = int(value)
        if milliseconds <= 0:
            raise OKXProtocolError("OKX timestamp must be positive")
        try:
            return datetime.fromtimestamp(milliseconds / 1000, tz=UTC)
        except (OverflowError, OSError, ValueError) as exc:
            raise OKXProtocolError("OKX timestamp is out of range") from exc

    @staticmethod
    def _sequence(value: Any, field: str) -> int:
        if type(value) is not int or value < 0:
            raise OKXProtocolError(f"{field} must be a non-negative integer")
        return value

    @staticmethod
    def _parse_levels(rows: Any, *, allow_zero: bool) -> dict[Decimal, Decimal]:
        if not isinstance(rows, list):
            raise OKXProtocolError("book side must be a list")
        parsed: dict[Decimal, Decimal] = {}
        for row in rows:
            if not isinstance(row, list) or len(row) < 2:
                raise OKXProtocolError("malformed OKX book level")
            try:
                price, quantity = Decimal(str(row[0])), Decimal(str(row[1]))
            except (InvalidOperation, ValueError) as exc:
                raise OKXProtocolError("invalid OKX book decimal") from exc
            if (
                not price.is_finite()
                or not quantity.is_finite()
                or price <= 0
                or (quantity < 0 if allow_zero else quantity <= 0)
            ):
                raise OKXProtocolError("invalid OKX book price or quantity")
            if price in parsed:
                raise OKXProtocolError("duplicate price level in one OKX message")
            parsed[price] = quantity
        return parsed

    def _validate_envelope(self, message: Any, channel: str) -> Mapping[str, Any]:
        if not isinstance(message, Mapping):
            raise OKXProtocolError("OKX message must be an object")
        arg = message.get("arg")
        if not isinstance(arg, Mapping) or arg.get("channel") != channel or arg.get("instId") != self.INSTRUMENT:
            raise OKXProtocolError("unexpected OKX channel or instrument")
        data = message.get("data")
        if not isinstance(data, list) or len(data) != 1 or not isinstance(data[0], Mapping):
            raise OKXProtocolError("expected exactly one OKX data item")
        return data[0]

    def reset_book_state(self) -> None:
        """Discard all depth state; a new WebSocket snapshot is required."""
        self.sequence_id = None
        self.bids.clear()
        self.asks.clear()
        self.event_time = None
        self._last_payload = None
        self._snapshot_payload_sha256 = None
        self._snapshot_received_at = None
        self._evidence_sha256 = None
        self._applied_event_count = 0

    def _validate_event_freshness(self, event_time: datetime, received_at: datetime) -> None:
        if received_at.tzinfo is None or received_at.utcoffset() is None:
            raise OKXProtocolError("received_at must be timezone-aware")
        age = received_at.astimezone(UTC) - event_time
        if age > self.max_event_age:
            raise OKXProtocolError("OKX event timestamp is stale")
        if age < -self.max_future_skew:
            raise OKXProtocolError("OKX event timestamp is too far in the future")

    def apply_book_message(self, message: Any, *, received_at: datetime) -> L2BookObservation | None:
        """Apply one WS message; invalidate depth after any in-scope book error."""
        try:
            return self._apply_book_message(message, received_at=received_at)
        except (OKXProtocolError, OKXSequenceError):
            # Both snapshots and updates are authoritative messages for this
            # instrument. If either is malformed, the prior depth is no longer
            # safe to expose while the stream's state is uncertain.
            if isinstance(message, Mapping):
                arg = message.get("arg")
                if (
                    message.get("action") in {"snapshot", "update"}
                    and isinstance(arg, Mapping)
                    and arg.get("channel") == self.BOOK_CHANNEL
                    and arg.get("instId") == self.INSTRUMENT
                ):
                    self.reset_book_state()
            raise

    def _apply_book_message(self, message: Any, *, received_at: datetime) -> L2BookObservation | None:
        if received_at.tzinfo is None or received_at.utcoffset() is None:
            raise OKXProtocolError("received_at must be timezone-aware")
        item = self._validate_envelope(message, self.BOOK_CHANNEL)
        action = message.get("action")
        if action not in {"snapshot", "update"}:
            raise OKXProtocolError("OKX books action must be snapshot or update")
        seq_id = self._sequence(item.get("seqId"), "seqId")
        raw_prev_seq_id = item.get("prevSeqId")
        if action == "snapshot":
            if type(raw_prev_seq_id) is not int or raw_prev_seq_id != -1:
                raise OKXProtocolError("OKX snapshot prevSeqId must be -1")
            prev_seq_id = -1
        else:
            prev_seq_id = self._sequence(raw_prev_seq_id, "prevSeqId")
        event_time = self._timestamp(item.get("ts"))
        self._validate_event_freshness(event_time, received_at)

        if action == "snapshot":
            next_bids = self._parse_levels(item.get("bids"), allow_zero=False)
            next_asks = self._parse_levels(item.get("asks"), allow_zero=False)
        else:
            if self.sequence_id is None:
                raise OKXSequenceError("incremental update received before snapshot")
            if seq_id < prev_seq_id:
                raise OKXSequenceError("OKX sequence reset detected; new snapshot required")
            if prev_seq_id != self.sequence_id:
                raise OKXSequenceError(
                    f"OKX sequence gap: expected prevSeqId {self.sequence_id}, got {prev_seq_id}"
                )
            bid_updates = self._parse_levels(item.get("bids"), allow_zero=True)
            ask_updates = self._parse_levels(item.get("asks"), allow_zero=True)
            if seq_id == prev_seq_id and (bid_updates or ask_updates):
                raise OKXProtocolError("unchanged OKX sequence cannot carry depth changes")
            next_bids, next_asks = dict(self.bids), dict(self.asks)
            self._apply_side(next_bids, bid_updates)
            self._apply_side(next_asks, ask_updates)

        if not next_bids or not next_asks:
            raise OKXProtocolError("OKX book side is empty")
        next_bids = dict(sorted(next_bids.items(), reverse=True)[: self.max_levels])
        next_asks = dict(sorted(next_asks.items())[: self.max_levels])
        if max(next_bids) >= min(next_asks):
            raise OKXProtocolError("OKX order book is crossed")

        # Commit state only after the entire message has validated.
        self.bids, self.asks = next_bids, next_asks
        self.sequence_id = seq_id
        self.event_time = event_time
        self._last_payload = item
        payload_hash = canonical_payload_sha256(item)
        if action == "snapshot":
            self._snapshot_payload_sha256 = payload_hash
            self._snapshot_received_at = received_at.astimezone(UTC)
            self._applied_event_count = 0
            self._evidence_sha256 = hashlib.sha256(
                b"okx_spot-spot-l2-snapshot-v1:" + bytes.fromhex(payload_hash)
            ).hexdigest()
            previous_evidence = None
        else:
            if self._evidence_sha256 is None:
                raise OKXSequenceError("OKX update has no persisted evidence checkpoint")
            previous_evidence = self._evidence_sha256
            self._applied_event_count += 1
            self._evidence_sha256 = hashlib.sha256(
                b"okx_spot-spot-l2-update-v1:"
                + bytes.fromhex(previous_evidence)
                + bytes.fromhex(payload_hash)
            ).hexdigest()
        bids = tuple((price, qty) for price, qty in sorted(self.bids.items(), reverse=True))
        asks = tuple((price, qty) for price, qty in sorted(self.asks.items()))
        normalized = {
            "instrument": self.INSTRUMENT,
            "sequence_id": str(seq_id),
            "bids": [[format(price, "f"), format(qty, "f")] for price, qty in bids],
            "asks": [[format(price, "f"), format(qty, "f")] for price, qty in asks],
        }
        normalized_hash = canonical_payload_sha256(normalized)
        lineage = SourceLineage(
            provider_id="okx_spot",
            upstream_ids=("exchange:okx",),
            instrument=self.INSTRUMENT,
            market_type="spot",
            endpoint=self.BOOK_ENDPOINT,
        )
        return L2BookObservation(
            source_id=self.BOOK_SOURCE_ID,
            lineage=lineage,
            instrument=self.INSTRUMENT,
            base_asset=self.base_asset,
            quote_asset=self.quote_asset,
            event_time=event_time,
            received_at=received_at,
            sequence_id=str(seq_id),
            bids=bids,
            asks=asks,
            raw_payload_sha256=payload_hash,
            sequence_semantics="okx_seq_id_prev_seq_id",
            snapshot_payload_sha256=self._snapshot_payload_sha256,
            snapshot_received_at=self._snapshot_received_at,
            applied_event_count=self._applied_event_count,
            previous_evidence_sha256=previous_evidence,
            evidence_sha256=self._evidence_sha256,
            evidence_hash_semantics="okx_spot_l2_seqid_chain_v1",
            normalized_book_sha256=normalized_hash,
            provider_metadata=(
                ("okx.action", action),
                ("okx.prev_seq_id", str(prev_seq_id)),
            ),
        )

    @staticmethod
    def _apply_side(book: dict[Decimal, Decimal], updates: dict[Decimal, Decimal]) -> None:
        for price, quantity in updates.items():
            if quantity == 0:
                book.pop(price, None)
            else:
                book[price] = quantity

    def parse_trade_message(
        self, message: Any, *, received_at: datetime
    ) -> AggregateTradeObservation:
        if received_at.tzinfo is None or received_at.utcoffset() is None:
            raise OKXProtocolError("received_at must be timezone-aware")
        item = self._validate_envelope(message, self.TRADE_CHANNEL)
        if item.get("instId") != self.INSTRUMENT:
            raise OKXProtocolError("trade data instrument mismatch")
        try:
            price = Decimal(str(item.get("px")))
            quantity = Decimal(str(item.get("sz")))
        except (InvalidOperation, ValueError) as exc:
            raise OKXProtocolError("invalid OKX trade price or quantity") from exc
        if not price.is_finite() or not quantity.is_finite() or price <= 0 or quantity <= 0:
            raise OKXProtocolError("OKX trade price and quantity must be positive")
        side = item.get("side")
        if side not in {"buy", "sell"}:
            raise OKXProtocolError("OKX trade side must be buy or sell")
        trade_id = item.get("tradeId")
        if (
            not isinstance(trade_id, str)
            or not trade_id
            or not trade_id.isascii()
            or not trade_id.isdigit()
            or len(trade_id) > self.MAX_TRADE_ID_DIGITS
        ):
            raise OKXProtocolError("OKX tradeId must be a non-negative decimal integer string of at most 40 digits")
        trade_id_value = int(trade_id)
        order_source = item.get("source")
        if not isinstance(order_source, str) or order_source not in {"0", "1"}:
            raise OKXProtocolError("OKX trade source must be '0' (normal) or '1' (enhanced liquidity)")
        raw_count = item.get("count")
        if (
            not isinstance(raw_count, str)
            or not raw_count
            or not raw_count.isascii()
            or not raw_count.isdigit()
            or len(raw_count) > self.MAX_TRADE_ID_DIGITS
        ):
            raise OKXProtocolError("OKX trade count must be a positive decimal integer string of at most 40 digits")
        aggregation_count = int(raw_count)
        if aggregation_count < 1:
            raise OKXProtocolError("OKX trade count must be a positive decimal integer string")
        if aggregation_count > trade_id_value + 1:
            raise OKXProtocolError("OKX trade aggregation range cannot start below trade ID zero")
        event_time = self._timestamp(item.get("ts"))
        self._validate_event_freshness(event_time, received_at)
        lineage = SourceLineage(
            provider_id="okx_spot",
            upstream_ids=("exchange:okx",),
            instrument=self.INSTRUMENT,
            market_type="spot",
            endpoint=self.TRADE_ENDPOINT,
        )
        return AggregateTradeObservation(
            source_id=self.TRADE_SOURCE_ID,
            lineage=lineage,
            instrument=self.INSTRUMENT,
            trade_id=trade_id,
            event_time=event_time,
            received_at=received_at,
            price=price,
            quantity=quantity,
            taker_side=side,
            aggregation_count=aggregation_count,
            aggregation_semantics="one_taker_order_message_may_aggregate_multiple_matches",
            raw_payload_sha256=canonical_payload_sha256(item),
            provider_metadata=(("okx.source", order_source),),
            raw_payload=dict(item),
        )
