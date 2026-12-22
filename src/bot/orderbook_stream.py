"""Sequence-synchronised Binance Spot local order book built from diff-depth updates."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import re
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any

import websockets

logger = logging.getLogger(__name__)


_DECIMAL_TEXT = re.compile(r"^[0-9]+(?:\.[0-9]+)?$")


def _parse_exchange_decimal(value: Any, field: str) -> Decimal:
    """Parse Binance's documented non-negative decimal-string wire format strictly."""
    if not isinstance(value, str) or _DECIMAL_TEXT.fullmatch(value) is None:
        raise ValueError(f"Invalid {field} decimal string")
    try:
        parsed = Decimal(value)
    except ArithmeticError as exc:
        raise ValueError(f"Invalid {field} decimal string") from exc
    if not parsed.is_finite():
        raise ValueError(f"Invalid {field} decimal string")
    return parsed


_MAX_EVIDENCE_EVENTS_PER_SAMPLE = 5000


class OrderBookSequenceError(RuntimeError):
    """Raised when a diff-depth update cannot be applied without a sequence gap."""


@dataclass(frozen=True, slots=True)
class _ReceivedDepthEvent:
    payload: dict[str, Any]
    received_at: datetime
    raw_payload_sha256: str


def _canonical_payload_sha256(payload: object) -> str:
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _advance_evidence_chain(previous_digest: str, event_digest: str) -> str:
    """Extend a bounded-memory digest over the snapshot and applied WS events."""
    return hashlib.sha256(
        b"binance-spot-l2-bridge-v1:"
        + bytes.fromhex(previous_digest)
        + bytes.fromhex(event_digest)
    ).hexdigest()


class LocalOrderBook:
    """Bounded local book; quantities in depth events are absolute, not deltas."""

    def __init__(self, snapshot: dict[str, Any], max_levels: int = 5000) -> None:
        if isinstance(max_levels, bool) or not isinstance(max_levels, int) or max_levels < 1:
            raise ValueError("max_levels must be a positive integer")
        self.max_levels = max_levels
        raw_update_id = snapshot["lastUpdateId"]
        if isinstance(raw_update_id, bool) or not isinstance(raw_update_id, int) or raw_update_id < 0:
            raise ValueError("Invalid REST snapshot update ID")
        self.last_update_id = raw_update_id
        self.bids = self._parse_side(snapshot.get("bids", []))
        self.asks = self._parse_side(snapshot.get("asks", []))
        if not self.bids or not self.asks:
            raise ValueError("REST snapshot has an empty side")
        self._trim()
        self._validate_uncrossed(self.bids, self.asks)

    @staticmethod
    def _parse_side(rows: list[list[Any]]) -> dict[Decimal, Decimal]:
        result: dict[Decimal, Decimal] = {}
        if not isinstance(rows, list):
            raise ValueError("Malformed order-book snapshot side")
        for row in rows:
            if not isinstance(row, (list, tuple)) or len(row) != 2:
                raise ValueError("Malformed order-book snapshot level")
            price = _parse_exchange_decimal(row[0], "snapshot price")
            quantity = _parse_exchange_decimal(row[1], "snapshot quantity")
            if price <= 0 or quantity <= 0:
                raise ValueError("Invalid order-book snapshot level")
            result[price] = quantity
        return result

    @staticmethod
    def _parse_updates(rows: list[list[Any]]) -> list[tuple[Decimal, Decimal]]:
        """Validate an entire side before mutating either side of the local book."""
        parsed: list[tuple[Decimal, Decimal]] = []
        if not isinstance(rows, list):
            raise ValueError("Malformed diff-depth side")
        for row in rows:
            if not isinstance(row, (list, tuple)) or len(row) != 2:
                raise ValueError("Malformed diff-depth level")
            price = _parse_exchange_decimal(row[0], "diff-depth price")
            quantity = _parse_exchange_decimal(row[1], "diff-depth quantity")
            if price <= 0 or quantity < 0:
                raise ValueError("Invalid diff-depth level")
            parsed.append((price, quantity))
        return parsed

    @staticmethod
    def _depth_update_ids(event: dict[str, Any]) -> tuple[int, int]:
        raw_first_id, raw_final_id = event.get("U"), event.get("u")
        if (
            type(raw_first_id) is not int
            or type(raw_final_id) is not int
            or raw_first_id < 0
            or raw_final_id < 0
            or raw_first_id > raw_final_id
        ):
            raise ValueError("Invalid depth update ID range")
        return raw_first_id, raw_final_id

    def apply_event(self, event: dict[str, Any]) -> str:
        first_id, final_id = self._depth_update_ids(event)
        if final_id <= self.last_update_id:
            return "duplicate"
        if first_id > self.last_update_id + 1:
            raise OrderBookSequenceError(
                f"Depth sequence gap: expected <= {self.last_update_id + 1}, got {first_id}"
            )

        # Parse both sides first: a malformed ask must not leave valid bid changes
        # partially applied while the sequence cursor still points to the old event.
        bid_updates = self._parse_updates(event.get("b", []))
        ask_updates = self._parse_updates(event.get("a", []))
        # Apply to copies and validate the resulting top of book before commit.
        # A malformed/crossed update must never poison the sequence cursor.
        next_bids, next_asks = dict(self.bids), dict(self.asks)
        self._apply_updates(next_bids, bid_updates)
        self._apply_updates(next_asks, ask_updates)
        self._trim_side(next_bids, reverse=True)
        self._trim_side(next_asks, reverse=False)
        self._validate_uncrossed(next_bids, next_asks)
        self.bids, self.asks = next_bids, next_asks
        self.last_update_id = final_id
        return "applied"

    @staticmethod
    def _validate_uncrossed(
        bids: dict[Decimal, Decimal], asks: dict[Decimal, Decimal]
    ) -> None:
        if not bids or not asks or max(bids) >= min(asks):
            raise ValueError("Order book is empty or crossed")

    def _trim_side(self, book: dict[Decimal, Decimal], *, reverse: bool) -> None:
        if len(book) > self.max_levels:
            keep = sorted(book, reverse=reverse)[:self.max_levels]
            trimmed = {price: book[price] for price in keep}
            book.clear()
            book.update(trimmed)

    @staticmethod
    def _apply_updates(
        book: dict[Decimal, Decimal], updates: list[tuple[Decimal, Decimal]]
    ) -> None:
        for price, quantity in updates:
            if quantity == 0:
                book.pop(price, None)
            else:
                book[price] = quantity

    def _trim(self) -> None:
        if len(self.bids) > self.max_levels:
            keep = sorted(self.bids, reverse=True)[:self.max_levels]
            self.bids = {price: self.bids[price] for price in keep}
        if len(self.asks) > self.max_levels:
            keep = sorted(self.asks)[:self.max_levels]
            self.asks = {price: self.asks[price] for price in keep}

    def as_payload(self, event_time_ms: int | None = None) -> dict[str, Any]:
        return {
            "lastUpdateId": self.last_update_id,
            "bids": [[str(p), str(self.bids[p])] for p in sorted(self.bids, reverse=True)],
            "asks": [[str(p), str(self.asks[p])] for p in sorted(self.asks)],
            "event_time_ms": event_time_ms,
            "sequence_status": "synchronised",
        }


class BinanceOrderBookStream:
    """Maintain a Spot order book using Binance's documented snapshot-bridge procedure."""

    WS_BASE = "wss://stream.binance.com:9443/ws"

    def __init__(
        self,
        snapshot_client: Any,
        *,
        ws_base: str = WS_BASE,
        snapshot_limit: int = 5000,
        max_event_age_seconds: float = 5.0,
        max_future_skew_seconds: float = 2.0,
        max_idle_seconds: float = 25.0,
    ) -> None:
        if (
            isinstance(snapshot_limit, bool)
            or not isinstance(snapshot_limit, int)
            or not 1 <= snapshot_limit <= 5000
        ):
            raise ValueError("snapshot_limit must be an integer between 1 and 5000")
        freshness_limits = (
            max_event_age_seconds,
            max_future_skew_seconds,
            max_idle_seconds,
        )
        if (
            any(
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
                for value in freshness_limits
            )
            or max_event_age_seconds <= 0
            or max_future_skew_seconds < 0
            or max_idle_seconds < max_event_age_seconds
        ):
            raise ValueError("Invalid order-book event freshness limits")
        self.snapshot_client = snapshot_client
        self.ws_base = ws_base.rstrip("/")
        self.snapshot_limit = snapshot_limit
        self.max_event_age_seconds = max_event_age_seconds
        self.max_future_skew_seconds = max_future_skew_seconds
        # A quiet book is not necessarily stale: event age and transport silence
        # are separate signals. Keep sampling an unchanged book while connected.
        self.max_idle_seconds = max_idle_seconds

    def _validate_event_time(self, event: dict[str, Any]) -> int:
        event_time = event.get("E")
        if isinstance(event_time, bool) or not isinstance(event_time, int) or event_time <= 0:
            raise ValueError("Missing or invalid Binance depth event timestamp")
        age_seconds = time.time() - event_time / 1000
        if age_seconds > self.max_event_age_seconds:
            raise ConnectionError("Stale Binance depth event")
        if age_seconds < -self.max_future_skew_seconds:
            raise ConnectionError("Future-dated Binance depth event")
        return event_time

    async def run_once(
        self,
        symbol: str,
        on_sample: Callable[[dict[str, Any]], Awaitable[None]],
        *,
        sample_interval_seconds: float = 15.0,
    ) -> None:
        if (
            isinstance(sample_interval_seconds, bool)
            or not isinstance(sample_interval_seconds, (int, float))
            or not math.isfinite(sample_interval_seconds)
            or sample_interval_seconds <= 0
        ):
            raise ValueError("sample_interval_seconds must be finite and positive")
        market = symbol.lower()
        if not market.isalnum():
            raise ValueError("Invalid Binance symbol")
        uri = f"{self.ws_base}/{market}@depth@100ms"
        queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=10000)
        received_events = 0
        applied_events = 0
        persisted_samples = 0
        snapshot_update_id: int | None = None
        logger.info("Order-book WebSocket connecting symbol=%s stream=diff-depth", symbol.upper())

        async with websockets.connect(
            uri, ping_interval=20, ping_timeout=60, close_timeout=5, max_queue=10000
        ) as websocket:
            logger.info("Order-book WebSocket connected symbol=%s", symbol.upper())
            async def receive() -> None:
                nonlocal received_events
                try:
                    async for raw in websocket:
                        received_at = datetime.now(UTC)
                        raw_bytes = raw if isinstance(raw, bytes) else str(raw).encode("utf-8")
                        payload = json.loads(raw)
                        if not isinstance(payload, dict) or payload.get("e") != "depthUpdate":
                            continue
                        await queue.put(_ReceivedDepthEvent(
                            payload=payload,
                            received_at=received_at,
                            raw_payload_sha256=hashlib.sha256(raw_bytes).hexdigest(),
                        ))
                        received_events += 1
                except Exception as exc:
                    await queue.put(exc)
                finally:
                    try:
                        queue.put_nowait(None)
                    except asyncio.QueueFull:
                        pass

            receiver = asyncio.create_task(receive())
            try:
                first = await self._next_event(queue, timeout=10)
                # The stream is already buffering before this REST snapshot request.
                logger.info("Order-book first depth event received symbol=%s", symbol.upper())
                snapshot = await self.snapshot_client.get_order_book(
                    symbol=symbol, limit=self.snapshot_limit
                )
                snapshot_received_at = datetime.now(UTC)
                snapshot_payload_sha256 = _canonical_payload_sha256(snapshot)
                evidence_chain_sha256 = hashlib.sha256(
                    b"binance-spot-l2-snapshot-v1:" + bytes.fromhex(snapshot_payload_sha256)
                ).hexdigest()
                evidence_checkpoint_sha256 = evidence_chain_sha256
                sample_event_payload_sha256: list[str] = []
                book = LocalOrderBook(snapshot)
                snapshot_update_id = book.last_update_id
                logger.info(
                    "Order-book REST snapshot loaded symbol=%s update_id=%d",
                    symbol.upper(), snapshot_update_id,
                )
                pending = [first]
                synced = False
                last_event_time: int | None = None
                last_event_received_at: datetime | None = None
                latest_update_payload_sha256: str | None = None
                bridge_first_update_id: int | None = None
                bridge_applied_event_count = 0
                while not synced:
                    received = pending.pop(0) if pending else await self._next_event(queue, timeout=10)
                    event = received.payload
                    first_id, final_id = LocalOrderBook._depth_update_ids(event)
                    if final_id <= book.last_update_id:
                        continue
                    if first_id > book.last_update_id + 1:
                        raise OrderBookSequenceError("Snapshot is older than buffered stream window")
                    if first_id <= book.last_update_id + 1 <= final_id:
                        last_event_time = self._validate_event_time(event)
                        book.apply_event(event)
                        if len(sample_event_payload_sha256) >= _MAX_EVIDENCE_EVENTS_PER_SAMPLE:
                            raise RuntimeError("L2 evidence checkpoint segment exceeded its event bound")
                        evidence_chain_sha256 = _advance_evidence_chain(
                            evidence_chain_sha256, received.raw_payload_sha256
                        )
                        sample_event_payload_sha256.append(received.raw_payload_sha256)
                        latest_update_payload_sha256 = received.raw_payload_sha256
                        last_event_received_at = received.received_at
                        bridge_first_update_id = first_id
                        bridge_applied_event_count += 1
                        applied_events += 1
                        synced = True
                        logger.info(
                            "Order-book snapshot bridge synchronized symbol=%s snapshot_update_id=%d bridged_update_id=%d",
                            symbol.upper(), snapshot_update_id, book.last_update_id,
                        )
                    else:
                        raise OrderBookSequenceError("Could not bridge REST snapshot to diff stream")

                last_sample = time.monotonic()
                last_message_monotonic = last_sample
                while True:
                    try:
                        event = await asyncio.wait_for(
                            queue.get(), timeout=min(1.0, sample_interval_seconds)
                        )
                    except asyncio.TimeoutError:
                        event = ...
                    if time.monotonic() - last_message_monotonic > self.max_idle_seconds:
                        raise ConnectionError("Binance depth stream became idle")
                    if event is None:
                        raise ConnectionError("Binance depth stream closed")
                    if isinstance(event, Exception):
                        raise ConnectionError("Binance depth stream receiver failed") from event
                    if event is not ...:
                        received = event
                        event = received.payload
                        # Fully applied updates can be replayed by the transport.
                        # Ignore them by sequence identity before checking event
                        # age: an old duplicate must not force a needless reconnect.
                        _, final_id = LocalOrderBook._depth_update_ids(event)
                        # Transport liveness is based on receiving valid depth messages,
                        # including harmless sequence duplicates. Data freshness remains
                        # independently enforced for new updates below.
                        last_message_monotonic = time.monotonic()
                        if final_id > book.last_update_id:
                            event_time = self._validate_event_time(event)
                            outcome = book.apply_event(event)
                            if outcome == "applied":
                                applied_events += 1
                                last_event_time = event_time
                                last_event_received_at = received.received_at
                                latest_update_payload_sha256 = received.raw_payload_sha256
                                if len(sample_event_payload_sha256) >= _MAX_EVIDENCE_EVENTS_PER_SAMPLE:
                                    raise RuntimeError("L2 evidence checkpoint segment exceeded its event bound")
                                evidence_chain_sha256 = _advance_evidence_chain(
                                    evidence_chain_sha256, received.raw_payload_sha256
                                )
                                sample_event_payload_sha256.append(received.raw_payload_sha256)
                                bridge_applied_event_count += 1
                                last_message_monotonic = time.monotonic()
                    # Sampling must continue even when the stream only replays
                    # already-applied sequence updates. A duplicate is not a
                    # reason to skip the periodic sample callback.
                    now = time.monotonic()
                    if now - last_sample >= sample_interval_seconds:
                        payload = book.as_payload(last_event_time)
                        payload["symbol"] = symbol.upper()
                        normalized_book_sha256 = _canonical_payload_sha256({
                            "symbol": symbol.upper(),
                            "last_update_id": book.last_update_id,
                            "bids": payload["bids"],
                            "asks": payload["asks"],
                        })
                        segment_evidence_sha256 = evidence_chain_sha256
                        sample_checkpoint_sha256 = hashlib.sha256(
                            b"binance-spot-l2-checkpoint-v1:"
                            + bytes.fromhex(segment_evidence_sha256)
                            + bytes.fromhex(normalized_book_sha256)
                        ).hexdigest()
                        payload["sampled_at"] = datetime.now(UTC).isoformat()
                        payload["snapshot_received_at"] = snapshot_received_at.isoformat()
                        payload["snapshot_payload_sha256"] = snapshot_payload_sha256
                        payload["latest_update_received_at"] = (
                            last_event_received_at.isoformat() if last_event_received_at else None
                        )
                        payload["latest_update_payload_sha256"] = latest_update_payload_sha256
                        payload["bridge_evidence_sha256"] = sample_checkpoint_sha256
                        payload["bridge_previous_evidence_sha256"] = evidence_checkpoint_sha256
                        payload["bridge_event_payload_sha256"] = list(sample_event_payload_sha256)
                        payload["normalized_book_sha256"] = normalized_book_sha256
                        payload["bridge_snapshot_update_id"] = snapshot_update_id
                        payload["bridge_first_update_id"] = bridge_first_update_id
                        payload["bridge_latest_update_id"] = book.last_update_id
                        payload["bridge_applied_event_count"] = bridge_applied_event_count
                        await on_sample(payload)
                        # Advance the checkpoint only after durable callback success.
                        evidence_chain_sha256 = sample_checkpoint_sha256
                        evidence_checkpoint_sha256 = sample_checkpoint_sha256
                        sample_event_payload_sha256.clear()
                        persisted_samples += 1
                        if persisted_samples == 1 or persisted_samples % 10 == 0:
                            logger.info(
                                "Order-book sample callback completed symbol=%s samples=%d received_events=%d applied_events=%d update_id=%d",
                                symbol.upper(), persisted_samples, received_events, applied_events, book.last_update_id,
                            )
                        last_sample = now
            finally:
                logger.info(
                    "Order-book WebSocket session ending symbol=%s received_events=%d applied_events=%d sample_callbacks=%d last_update_id=%s",
                    symbol.upper(), received_events, applied_events, persisted_samples,
                    book.last_update_id if "book" in locals() else None,
                )
                receiver.cancel()
                await asyncio.gather(receiver, return_exceptions=True)

    @staticmethod
    async def _next_event(queue: asyncio.Queue[Any], timeout: float) -> _ReceivedDepthEvent:
        try:
            item = await asyncio.wait_for(queue.get(), timeout=timeout)
        except asyncio.TimeoutError as exc:
            raise ConnectionError("Timed out waiting for Binance depth updates") from exc
        if item is None:
            raise ConnectionError("Binance depth stream closed before snapshot bridge")
        if isinstance(item, Exception):
            raise ConnectionError("Binance depth stream receiver failed") from item
        if not isinstance(item, _ReceivedDepthEvent):
            raise ConnectionError("Binance depth receiver produced an invalid event envelope")
        return item
