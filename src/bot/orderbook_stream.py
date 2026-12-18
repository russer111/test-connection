"""Sequence-synchronised Binance Spot local order book built from diff-depth updates."""
from __future__ import annotations

import asyncio
import json
import time
from datetime import UTC, datetime
from collections.abc import Awaitable, Callable
from decimal import Decimal
from typing import Any

import websockets


class OrderBookSequenceError(RuntimeError):
    """Raised when a diff-depth update cannot be applied without a sequence gap."""


class LocalOrderBook:
    """Bounded local book; quantities in depth events are absolute, not deltas."""

    def __init__(self, snapshot: dict[str, Any], max_levels: int = 5000) -> None:
        if isinstance(max_levels, bool) or not isinstance(max_levels, int) or max_levels < 1:
            raise ValueError("max_levels must be a positive integer")
        self.max_levels = max_levels
        self.last_update_id = int(snapshot["lastUpdateId"])
        self.bids = self._parse_side(snapshot.get("bids", []))
        self.asks = self._parse_side(snapshot.get("asks", []))
        if not self.bids or not self.asks:
            raise ValueError("REST snapshot has an empty side")
        self._trim()

    @staticmethod
    def _parse_side(rows: list[list[Any]]) -> dict[Decimal, Decimal]:
        result: dict[Decimal, Decimal] = {}
        for row in rows:
            if len(row) < 2:
                raise ValueError("Malformed order-book snapshot level")
            price, quantity = Decimal(str(row[0])), Decimal(str(row[1]))
            if not price.is_finite() or not quantity.is_finite() or price <= 0 or quantity <= 0:
                raise ValueError("Invalid order-book snapshot level")
            result[price] = quantity
        return result

    @staticmethod
    def _parse_updates(rows: list[list[Any]]) -> list[tuple[Decimal, Decimal]]:
        """Validate an entire side before mutating either side of the local book."""
        parsed: list[tuple[Decimal, Decimal]] = []
        for row in rows:
            if len(row) < 2:
                raise ValueError("Malformed diff-depth level")
            price, quantity = Decimal(str(row[0])), Decimal(str(row[1]))
            if not price.is_finite() or not quantity.is_finite() or price <= 0 or quantity < 0:
                raise ValueError("Invalid diff-depth level")
            parsed.append((price, quantity))
        return parsed

    def apply_event(self, event: dict[str, Any]) -> str:
        first_id, final_id = int(event["U"]), int(event["u"])
        if first_id > final_id:
            raise ValueError("Invalid depth update ID range")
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
        self._apply_updates(self.bids, bid_updates)
        self._apply_updates(self.asks, ask_updates)
        self.last_update_id = final_id
        self._trim()
        return "applied"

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

    def __init__(self, snapshot_client: Any, *, ws_base: str = WS_BASE, snapshot_limit: int = 5000) -> None:
        self.snapshot_client = snapshot_client
        self.ws_base = ws_base.rstrip("/")
        self.snapshot_limit = snapshot_limit

    async def run_once(
        self,
        symbol: str,
        on_sample: Callable[[dict[str, Any]], Awaitable[None]],
        *,
        sample_interval_seconds: float = 15.0,
    ) -> None:
        market = symbol.lower()
        if not market.isalnum():
            raise ValueError("Invalid Binance symbol")
        uri = f"{self.ws_base}/{market}@depth@100ms"
        queue: asyncio.Queue[Any] = asyncio.Queue(maxsize=10000)

        async with websockets.connect(
            uri, ping_interval=20, ping_timeout=60, close_timeout=5, max_queue=10000
        ) as websocket:
            async def receive() -> None:
                try:
                    async for raw in websocket:
                        payload = json.loads(raw)
                        if not isinstance(payload, dict) or payload.get("e") != "depthUpdate":
                            continue
                        await queue.put(payload)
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
                snapshot = await self.snapshot_client.get_order_book(
                    symbol=symbol, limit=self.snapshot_limit
                )
                book = LocalOrderBook(snapshot)
                pending = [first]
                synced = False
                last_event_time: int | None = None
                while not synced:
                    event = pending.pop(0) if pending else await self._next_event(queue, timeout=10)
                    if int(event["u"]) <= book.last_update_id:
                        continue
                    if int(event["U"]) > book.last_update_id + 1:
                        raise OrderBookSequenceError("Snapshot is older than buffered stream window")
                    if int(event["U"]) <= book.last_update_id + 1 <= int(event["u"]):
                        book.apply_event(event)
                        last_event_time = int(event.get("E", 0)) or None
                        synced = True
                    else:
                        raise OrderBookSequenceError("Could not bridge REST snapshot to diff stream")

                last_sample = time.monotonic()
                while True:
                    try:
                        event = await asyncio.wait_for(queue.get(), timeout=1.0)
                    except asyncio.TimeoutError:
                        event = ...
                    if event is None:
                        raise ConnectionError("Binance depth stream closed")
                    if isinstance(event, Exception):
                        raise ConnectionError("Binance depth stream receiver failed") from event
                    if event is not ...:
                        book.apply_event(event)
                        last_event_time = int(event.get("E", 0)) or last_event_time
                    now = time.monotonic()
                    if now - last_sample >= sample_interval_seconds:
                        payload = book.as_payload(last_event_time)
                        payload["symbol"] = symbol.upper()
                        payload["sampled_at"] = datetime.now(UTC).isoformat()
                        await on_sample(payload)
                        last_sample = now
            finally:
                receiver.cancel()
                await asyncio.gather(receiver, return_exceptions=True)

    @staticmethod
    async def _next_event(queue: asyncio.Queue[Any], timeout: float) -> dict[str, Any]:
        try:
            item = await asyncio.wait_for(queue.get(), timeout=timeout)
        except asyncio.TimeoutError as exc:
            raise ConnectionError("Timed out waiting for Binance depth updates") from exc
        if item is None:
            raise ConnectionError("Binance depth stream closed before snapshot bridge")
        if isinstance(item, Exception):
            raise ConnectionError("Binance depth stream receiver failed") from item
        return item
