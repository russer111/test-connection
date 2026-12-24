"""Strict read-only Coinbase Exchange Spot WebSocket adapter.

Consumes the unauthenticated Exchange level2_batch/matches channels. Coinbase's
batch L2 feed has no provider sequence cursor in its documented payload, so the
local evidence hash chain proves only the received-message history, not upstream
completeness. Reconnects require a new snapshot; matches may be dropped upstream.
"""
from __future__ import annotations

import hashlib
from collections import deque
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

from bot.market_data_evidence import (
    AggregateTradeObservation,
    L2BookObservation,
    canonical_payload_sha256,
)
from bot.market_data_sources import SourceLineage


class CoinbaseProtocolError(ValueError):
    """Malformed or instrument-mismatched Coinbase Exchange message."""


class CoinbaseSequenceError(ConnectionError):
    """The local Coinbase book is no longer trustworthy and must be resnapshotted."""


def _decimal(value: Any, field: str) -> Decimal:
    if not isinstance(value, (str, int)) or isinstance(value, bool):
        raise CoinbaseProtocolError(f"{field} must be a decimal string/number")
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise CoinbaseProtocolError(f"invalid {field}") from exc
    if not result.is_finite():
        raise CoinbaseProtocolError(f"non-finite {field}")
    return result


def _timestamp(value: Any) -> datetime:
    if not isinstance(value, str) or not value or len(value) > 40:
        raise CoinbaseProtocolError("Coinbase timestamp must be a bounded RFC3339 string")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise CoinbaseProtocolError("invalid Coinbase RFC3339 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise CoinbaseProtocolError("Coinbase timestamp must include a timezone")
    return parsed.astimezone(UTC)


class CoinbaseExchangeSpotAdapter:
    """Parse one Coinbase Exchange product; no credentials or order-entry methods."""

    WS_URL = "wss://ws-feed.exchange.coinbase.com"
    BOOK_SOURCE_ID = "coinbase_exchange_spot_l2"
    TRADE_SOURCE_ID = "coinbase_exchange_spot_trades"
    ENDPOINT_ID = "coinbase_exchange_public_ws"
    BOOK_ENDPOINT = "/ws-feed.exchange.coinbase.com#level2_batch"
    TRADE_ENDPOINT = "/ws-feed.exchange.coinbase.com#matches"
    PROVIDER_ID = "coinbase_exchange"
    UPSTREAM_IDS = ("exchange:coinbase",)

    def __init__(
        self,
        product_id: str = "BTC-USD",
        *,
        max_levels: int = 5000,
        evidence_depth: int = 100,
        max_event_age: timedelta = timedelta(seconds=5),
        max_future_skew: timedelta = timedelta(seconds=1),
        dedupe_capacity: int = 10000,
    ) -> None:
        if (
            not isinstance(product_id, str)
            or not product_id.isascii()
            or product_id != product_id.upper()
            or product_id.count("-") != 1
        ):
            raise ValueError("product_id must be explicit uppercase BASE-QUOTE")
        base, quote = product_id.split("-", 1)
        if not base.isalnum() or not quote.isalnum() or base == quote:
            raise ValueError("product_id must be explicit uppercase BASE-QUOTE")
        if type(max_levels) is not int or not 1 <= max_levels <= 5000:
            raise ValueError("max_levels must be between 1 and 5000")
        if type(evidence_depth) is not int or not 1 <= evidence_depth <= 5000:
            raise ValueError("evidence_depth must be between 1 and 5000")
        if not isinstance(max_event_age, timedelta) or max_event_age <= timedelta(0):
            raise ValueError("max_event_age must be positive")
        if not isinstance(max_future_skew, timedelta) or max_future_skew < timedelta(0):
            raise ValueError("max_future_skew must be non-negative")
        if type(dedupe_capacity) is not int or not 100 <= dedupe_capacity <= 100000:
            raise ValueError("dedupe_capacity must be between 100 and 100000")
        self.product_id = product_id
        self.base_asset, self.quote_asset = base, quote
        self.instrument = base + quote
        self.max_levels = max_levels
        # Keep the full bounded book in memory so deletions can reveal deeper
        # levels, but persist only the top N levels needed for market analytics.
        self.evidence_depth = evidence_depth
        self.max_event_age = max_event_age
        self.max_future_skew = max_future_skew
        self.dedupe_capacity = dedupe_capacity
        self.bids: dict[Decimal, Decimal] = {}
        self.asks: dict[Decimal, Decimal] = {}
        self.event_time: datetime | None = None
        self.snapshot_received_at: datetime | None = None
        self.snapshot_payload_sha256: str | None = None
        self.evidence_sha256: str | None = None
        self.applied_event_count = 0
        self.ready = False
        self._seen_trades: set[str] = set()
        self._trade_order: deque[str] = deque()

    @staticmethod
    def subscription_message(product_id: str = "BTC-USD") -> dict[str, Any]:
        return {
            "type": "subscribe",
            "product_ids": [product_id],
            "channels": ["level2_batch", "matches"],
        }

    def reset_book(self) -> None:
        self.bids.clear()
        self.asks.clear()
        self.event_time = None
        self.snapshot_received_at = None
        self.snapshot_payload_sha256 = None
        self.evidence_sha256 = None
        self.applied_event_count = 0
        self.ready = False

    def _freshness(self, event_time: datetime, received_at: datetime) -> None:
        if received_at.tzinfo is None or received_at.utcoffset() is None:
            raise CoinbaseProtocolError("received_at must be timezone-aware")
        age = received_at.astimezone(UTC) - event_time
        if age > self.max_event_age:
            raise CoinbaseProtocolError("Coinbase event timestamp is stale")
        if age < -self.max_future_skew:
            raise CoinbaseProtocolError("Coinbase event timestamp is too far in the future")

    @staticmethod
    def _snapshot_side(rows: Any, *, bids: bool) -> dict[Decimal, Decimal]:
        if not isinstance(rows, list) or not rows:
            raise CoinbaseProtocolError("Coinbase snapshot side must be non-empty")
        result: dict[Decimal, Decimal] = {}
        for row in rows:
            if not isinstance(row, list) or len(row) != 2:
                raise CoinbaseProtocolError("Coinbase snapshot level must be [price, size]")
            price, size = _decimal(row[0], "price"), _decimal(row[1], "size")
            if price <= 0 or size <= 0 or price in result:
                raise CoinbaseProtocolError("Coinbase snapshot levels must be unique and positive")
            result[price] = size
        if list(result) != sorted(result, reverse=bids):
            raise CoinbaseProtocolError("Coinbase snapshot levels are not price sorted")
        return result

    def apply_book_message(
        self, message: Any, *, received_at: datetime
    ) -> L2BookObservation | None:
        try:
            return self._apply_book_message(message, received_at=received_at)
        except (CoinbaseProtocolError, CoinbaseSequenceError):
            if isinstance(message, Mapping) and message.get("product_id") == self.product_id:
                if message.get("type") in {"snapshot", "l2update"}:
                    self.reset_book()
            raise

    def _apply_book_message(
        self, message: Any, *, received_at: datetime
    ) -> L2BookObservation | None:
        if not isinstance(message, Mapping):
            raise CoinbaseProtocolError("Coinbase message must be an object")
        kind = message.get("type")
        if kind not in {"snapshot", "l2update"}:
            return None
        if message.get("product_id") != self.product_id:
            return None
        if kind == "snapshot":
            event_time = _timestamp(message.get("time")) if message.get("time") else received_at.astimezone(UTC)
        else:
            event_time = _timestamp(message.get("time"))
        self._freshness(event_time, received_at)

        raw_payload = dict(message)
        raw_digest = canonical_payload_sha256(raw_payload)
        if kind == "snapshot":
            next_bids = self._snapshot_side(message.get("bids"), bids=True)
            next_asks = self._snapshot_side(message.get("asks"), bids=False)
            snapshot_digest = raw_digest
            snapshot_received_at = received_at.astimezone(UTC)
            previous = None
            event_count = 0
            chain = hashlib.sha256(
                b"coinbase_exchange-spot-l2-snapshot-v1:" + bytes.fromhex(snapshot_digest)
            ).hexdigest()
        else:
            if not self.ready or self.evidence_sha256 is None:
                raise CoinbaseSequenceError("Coinbase l2update received before snapshot")
            changes = message.get("changes")
            if not isinstance(changes, list) or not changes:
                raise CoinbaseProtocolError("Coinbase l2update changes must be non-empty")
            next_bids, next_asks = dict(self.bids), dict(self.asks)
            for change in changes:
                if not isinstance(change, list) or len(change) != 3:
                    raise CoinbaseProtocolError("Coinbase change must be [side, price, size]")
                side, raw_price, raw_size = change
                if side not in {"buy", "sell"}:
                    raise CoinbaseProtocolError("Coinbase change side is invalid")
                price, size = _decimal(raw_price, "price"), _decimal(raw_size, "size")
                if price <= 0 or size < 0:
                    raise CoinbaseProtocolError("Coinbase change price/size is invalid")
                target = next_bids if side == "buy" else next_asks
                if size == 0:
                    target.pop(price, None)
                else:
                    target[price] = size
            snapshot_digest = self.snapshot_payload_sha256
            snapshot_received_at = self.snapshot_received_at
            previous = self.evidence_sha256
            event_count = self.applied_event_count + 1
            chain = hashlib.sha256(
                b"coinbase_exchange-spot-l2-update-v1:"
                + bytes.fromhex(previous)
                + bytes.fromhex(raw_digest)
            ).hexdigest()

        if not next_bids or not next_asks:
            raise CoinbaseProtocolError("Coinbase book side is empty")
        next_bids = dict(sorted(next_bids.items(), reverse=True)[:self.max_levels])
        next_asks = dict(sorted(next_asks.items())[:self.max_levels])
        if max(next_bids) >= min(next_asks):
            raise CoinbaseProtocolError("Coinbase order book is crossed")

        self.bids, self.asks = next_bids, next_asks
        self.event_time = event_time
        self.snapshot_payload_sha256 = snapshot_digest
        self.snapshot_received_at = snapshot_received_at
        self.applied_event_count = event_count
        self.evidence_sha256 = chain
        self.ready = True
        bids = tuple(sorted(self.bids.items(), reverse=True)[:self.evidence_depth])
        asks = tuple(sorted(self.asks.items())[:self.evidence_depth])
        normalized_digest = canonical_payload_sha256({
            "instrument": self.instrument,
            "bids": [[format(p, "f"), format(q, "f")] for p, q in bids],
            "asks": [[format(p, "f"), format(q, "f")] for p, q in asks],
        })
        return L2BookObservation(
            source_id=self.BOOK_SOURCE_ID,
            lineage=SourceLineage(
                provider_id=self.PROVIDER_ID,
                upstream_ids=self.UPSTREAM_IDS,
                instrument=self.instrument,
                market_type="spot",
                endpoint=self.BOOK_ENDPOINT,
            ),
            instrument=self.instrument,
            base_asset=self.base_asset,
            quote_asset=self.quote_asset,
            event_time=event_time,
            received_at=received_at,
            sequence_id=None,
            sequence_semantics="coinbase_exchange_level2_batch_no_sequence_v1",
            bids=bids,
            asks=asks,
            raw_payload_sha256=raw_digest,
            snapshot_payload_sha256=snapshot_digest,
            snapshot_received_at=snapshot_received_at,
            applied_event_count=event_count,
            previous_evidence_sha256=previous,
            evidence_sha256=chain,
            evidence_hash_semantics="coinbase_exchange_spot_l2_chain_v1",
            normalized_book_sha256=normalized_digest,
        )

    def parse_match_message(
        self, message: Any, *, received_at: datetime
    ) -> AggregateTradeObservation | None:
        if not isinstance(message, Mapping):
            raise CoinbaseProtocolError("Coinbase trade message must be an object")
        kind = message.get("type")
        if kind not in {"match", "last_match"}:
            return None
        if message.get("product_id") != self.product_id:
            return None
        # The initial last_match is a historical cursor, not a fresh trade.
        if kind == "last_match":
            return None
        trade_id = message.get("trade_id")
        if type(trade_id) not in {int, str} or str(trade_id) in {"", "0"}:
            raise CoinbaseProtocolError("Coinbase trade_id is invalid")
        trade_id = str(trade_id)
        side = message.get("side")
        if side not in {"buy", "sell"}:
            raise CoinbaseProtocolError("Coinbase match maker side is invalid")
        price, size = _decimal(message.get("price"), "price"), _decimal(message.get("size"), "size")
        if price <= 0 or size <= 0:
            raise CoinbaseProtocolError("Coinbase match price and size must be positive")
        event_time = _timestamp(message.get("time"))
        self._freshness(event_time, received_at)
        if trade_id in self._seen_trades:
            return None
        self._seen_trades.add(trade_id)
        self._trade_order.append(trade_id)
        if len(self._trade_order) > self.dedupe_capacity:
            self._seen_trades.discard(self._trade_order.popleft())
        raw = dict(message)
        return AggregateTradeObservation(
            source_id=self.TRADE_SOURCE_ID,
            lineage=SourceLineage(
                provider_id=self.PROVIDER_ID,
                upstream_ids=self.UPSTREAM_IDS,
                instrument=self.instrument,
                market_type="spot",
                endpoint=self.TRADE_ENDPOINT,
            ),
            instrument=self.instrument,
            trade_id=trade_id,
            event_time=event_time,
            received_at=received_at,
            price=price,
            quantity=size,
            # Coinbase's `side` is the resting maker side. The aggressor/taker
            # is the opposite side, which is what the normalized schema stores.
            taker_side="sell" if side == "buy" else "buy",
            aggregation_count=1,
            provider_metadata=(("maker_side", side),),
            aggregation_semantics="one_coinbase_exchange_match_per_trade_id",
            raw_payload_sha256=canonical_payload_sha256(raw),
            raw_payload=raw,
        )


def coinbase_l2_observation_to_venue_evidence_payload(
    observation: L2BookObservation,
) -> dict[str, Any]:
    """Build persisted Coinbase Spot L2 evidence without weakening its hash chain."""
    if (
        not isinstance(observation, L2BookObservation)
        or observation.source_id != CoinbaseExchangeSpotAdapter.BOOK_SOURCE_ID
        or observation.lineage.provider_id != CoinbaseExchangeSpotAdapter.PROVIDER_ID
        or observation.lineage.upstream_ids != CoinbaseExchangeSpotAdapter.UPSTREAM_IDS
        or observation.sequence_semantics != "coinbase_exchange_level2_batch_no_sequence_v1"
        or observation.sequence_id is not None
        or observation.evidence_hash_semantics != "coinbase_exchange_spot_l2_chain_v1"
    ):
        raise ValueError("observation is missing Coinbase Exchange Spot L2 provenance")
    return {
        "provider_id": CoinbaseExchangeSpotAdapter.PROVIDER_ID,
        "source_id": observation.source_id,
        "instrument": observation.instrument,
        "base_asset": observation.base_asset,
        "quote_asset": observation.quote_asset,
        "market_type": "spot",
        "endpoint_id": CoinbaseExchangeSpotAdapter.ENDPOINT_ID,
        "upstream_ids": list(CoinbaseExchangeSpotAdapter.UPSTREAM_IDS),
        "sequence_semantics": observation.sequence_semantics,
        "sequence_id": None,
        "sequence_metadata": {
            "channel": "level2_batch",
            "native_sequence_available": False,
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
            "bids": [[format(p, "f"), format(q, "f")] for p, q in observation.bids],
            "asks": [[format(p, "f"), format(q, "f")] for p, q in observation.asks],
        },
    }


def coinbase_trade_observation_to_storage_payload(
    observation: AggregateTradeObservation,
) -> dict[str, Any]:
    """Convert one Coinbase match into immutable venue-scoped Spot trade evidence."""
    if (
        not isinstance(observation, AggregateTradeObservation)
        or observation.source_id != CoinbaseExchangeSpotAdapter.TRADE_SOURCE_ID
        or observation.lineage.provider_id != CoinbaseExchangeSpotAdapter.PROVIDER_ID
        or observation.lineage.upstream_ids != CoinbaseExchangeSpotAdapter.UPSTREAM_IDS
        or observation.lineage.endpoint != CoinbaseExchangeSpotAdapter.TRADE_ENDPOINT
        or not isinstance(observation.raw_payload, dict)
        or not isinstance(observation.raw_payload.get("product_id"), str)
        or observation.raw_payload.get("product_id").count("-") != 1
        or observation.raw_payload.get("product_id").replace("-", "") != observation.instrument
    ):
        raise ValueError("trade observation does not match Coinbase Exchange Spot lineage")
    base_asset, quote_asset = observation.raw_payload["product_id"].split("-", 1)
    if base_asset + quote_asset != observation.instrument:
        raise ValueError("Coinbase trade canonical instrument does not match native product_id")
    price, quantity = observation.price, observation.quantity
    canonical = {
        "provider_id": CoinbaseExchangeSpotAdapter.PROVIDER_ID,
        "instrument": observation.instrument,
        "market_type": "spot",
        "venue_trade_id": observation.trade_id,
        "side": observation.taker_side,
        "price": format(price, "f"),
        "base_quantity": format(quantity, "f"),
        "quote_quantity": format(price * quantity, "f"),
        "event_time": observation.event_time.astimezone(UTC).isoformat(),
    }
    return {
        "provider_id": CoinbaseExchangeSpotAdapter.PROVIDER_ID,
        "source_id": observation.source_id,
        "instrument": observation.instrument,
        "base_asset": base_asset,
        "quote_asset": quote_asset,
        "market_type": "spot",
        "endpoint_id": CoinbaseExchangeSpotAdapter.ENDPOINT_ID,
        "upstream_ids": list(CoinbaseExchangeSpotAdapter.UPSTREAM_IDS),
        "venue_trade_id": observation.trade_id,
        "event_time": observation.event_time.isoformat(),
        "received_at": observation.received_at.isoformat(),
        "persisted_at": datetime.now(UTC).isoformat(),
        "side": observation.taker_side,
        "price": format(price, "f"),
        "base_quantity": format(quantity, "f"),
        "quote_quantity": format(price * quantity, "f"),
        "raw_payload_sha256": observation.raw_payload_sha256,
        "normalized_payload_sha256": canonical_payload_sha256(canonical),
        "trade_payload": dict(observation.raw_payload),
    }
