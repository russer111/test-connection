"""Read-only Bybit V5 public Spot WebSocket transport.

One connection subscribes to one Spot instrument's L2 book and public trades.
Any disconnect/protocol fault terminates the run; the caller must discard both
venue-local states and reconnect to obtain a new authoritative book snapshot.
"""
from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime
from typing import Any, Awaitable, Callable

import websockets

from bot.bybit_spot_adapter import (
    BybitSpotBookAdapter,
    BybitSpotTradeAdapter,
)
from bot.independent_orderbook_transports import (
    BookTransportSample,
    _advance_evidence_chain,
    _raw_digest,
    _seed_evidence_chain,
    _validate_freshness,
)

BYBIT_SPOT_WS = "wss://stream.bybit.com/v5/public/spot"

BookCallback = Callable[[BookTransportSample], Awaitable[None]]
TradeCallback = Callable[[tuple[Any, ...], datetime, str], Awaitable[None]]


def _decode_message(raw: str | bytes) -> dict[str, Any]:
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError) as exc:
        raise ValueError("invalid Bybit WebSocket JSON message") from exc
    if not isinstance(payload, dict):
        raise ValueError("Bybit WebSocket message must be a JSON object")
    return payload


class BybitSpotWebSocketTransport:
    """Collect validated Bybit Spot L2 and trades; never authenticates or trades."""

    def __init__(
        self,
        *,
        endpoint: str = BYBIT_SPOT_WS,
        depth: int = 50,
        max_event_age_seconds: float = 5.0,
        max_future_skew_seconds: float = 2.0,
        callback_timeout_seconds: float = 5.0,
        open_timeout_seconds: float = 10.0,
        subscription_timeout_seconds: float = 10.0,
        ping_interval_seconds: float = 20.0,
        pong_timeout_seconds: float = 10.0,
    ) -> None:
        if depth != 50:
            raise ValueError("this adapter currently supports Bybit Spot depth 50 only")
        values = (
            max_event_age_seconds,
            max_future_skew_seconds,
            callback_timeout_seconds,
            open_timeout_seconds,
            subscription_timeout_seconds,
            ping_interval_seconds,
            pong_timeout_seconds,
        )
        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or value <= 0
            or value == float("inf")
            for value in values
        ):
            raise ValueError("transport timeouts must be finite positive numbers")
        self.endpoint = endpoint
        self.depth = depth
        self.max_event_age_seconds = max_event_age_seconds
        self.max_future_skew_seconds = max_future_skew_seconds
        self.callback_timeout_seconds = callback_timeout_seconds
        self.open_timeout_seconds = open_timeout_seconds
        self.subscription_timeout_seconds = subscription_timeout_seconds
        self.ping_interval_seconds = ping_interval_seconds
        self.pong_timeout_seconds = pong_timeout_seconds

    async def run_once(
        self,
        symbol: str,
        on_book: BookCallback,
        on_trades: TradeCallback,
    ) -> None:
        if not isinstance(symbol, str) or not symbol or symbol != symbol.upper():
            raise ValueError("symbol must be a non-empty uppercase Spot symbol")
        if not callable(on_book) or not callable(on_trades):
            raise ValueError("async book and trade callbacks are required")

        book = BybitSpotBookAdapter(symbol)
        trades = BybitSpotTradeAdapter(symbol)
        book_topic = f"orderbook.{self.depth}.{symbol}"
        trade_topic = f"publicTrade.{symbol}"
        request_id = f"marketdata-{symbol}"
        snapshot_received_at: datetime | None = None
        snapshot_payload_sha256: str | None = None
        evidence_chain_sha256: str | None = None
        previous_evidence_sha256: str | None = None
        update_event_count = 0

        async with websockets.connect(
            self.endpoint,
            open_timeout=self.open_timeout_seconds,
            close_timeout=5,
            ping_interval=None,
            max_queue=256,
            max_size=2**20,
        ) as websocket:
            await websocket.send(json.dumps({
                "req_id": request_id,
                "op": "subscribe",
                "args": [book_topic, trade_topic],
            }, separators=(",", ":")))

            deadline = asyncio.get_running_loop().time() + self.subscription_timeout_seconds
            subscribed = False
            while not subscribed:
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    raise TimeoutError("Bybit Spot subscription acknowledgement timed out")
                raw = await asyncio.wait_for(websocket.recv(), timeout=remaining)
                message = _decode_message(raw)
                if message.get("op") == "subscribe":
                    if message.get("success") is not True:
                        raise ConnectionError("Bybit rejected Spot market-data subscription")
                    if message.get("req_id") not in (None, "", request_id):
                        raise ConnectionError("Bybit acknowledged a different subscription request")
                    subscribed = True
                elif message.get("success") is False or (
                    isinstance(message.get("retCode"), int) and message["retCode"] != 0
                ):
                    raise ConnectionError("Bybit returned a subscription error")

            loop = asyncio.get_running_loop()
            next_ping_at = loop.time() + self.ping_interval_seconds
            pong_deadline: float | None = None

            while True:
                now = loop.time()
                if pong_deadline is not None and now >= pong_deadline:
                    raise TimeoutError("Bybit application-level heartbeat pong timed out")
                timeout = max(0.001, next_ping_at - now)
                if pong_deadline is not None:
                    timeout = min(timeout, max(0.001, pong_deadline - now))
                try:
                    raw = await asyncio.wait_for(websocket.recv(), timeout=timeout)
                except asyncio.TimeoutError:
                    now = loop.time()
                    if pong_deadline is not None and now >= pong_deadline:
                        raise TimeoutError("Bybit application-level heartbeat pong timed out")
                    if now >= next_ping_at:
                        await websocket.send(json.dumps({"op": "ping"}, separators=(",", ":")))
                        pong_deadline = now + self.pong_timeout_seconds
                        next_ping_at = now + self.ping_interval_seconds
                    continue

                received_at = datetime.now(UTC)
                message = _decode_message(raw)
                if message.get("op") == "ping" and message.get("ret_msg") == "pong":
                    pong_deadline = None
                    continue
                if message.get("op") == "pong" or message.get("ret_msg") == "pong":
                    pong_deadline = None
                    continue
                if message.get("success") is False or (
                    isinstance(message.get("retCode"), int) and message["retCode"] != 0
                ):
                    raise ConnectionError("Bybit public WebSocket returned an error")

                topic = message.get("topic")
                if topic == book_topic:
                    if message.get("type") == "snapshot":
                        snapshot_received_at = received_at
                        snapshot_payload_sha256 = _raw_digest(raw)
                        evidence_chain_sha256 = _seed_evidence_chain(
                            "bybit_spot", snapshot_payload_sha256
                        )
                        previous_evidence_sha256 = None
                        update_event_count = 0
                    parsed = book.apply(message)
                    if parsed is None:
                        continue
                    if (
                        snapshot_received_at is None
                        or snapshot_payload_sha256 is None
                        or evidence_chain_sha256 is None
                    ):
                        raise RuntimeError("Bybit book update arrived without a tracked snapshot")
                    _validate_freshness(
                        parsed.event_time,
                        max_event_age_seconds=self.max_event_age_seconds,
                        max_future_skew_seconds=self.max_future_skew_seconds,
                    )
                    if update_event_count >= 5000:
                        raise ConnectionError("Bybit evidence segment reached 5000 updates; resnapshot required")
                    event_digest = _raw_digest(raw)
                    if message.get("type") == "snapshot":
                        # Persist the authoritative snapshot as a checkpoint.
                        # Do not count the snapshot itself as a delta update.
                        previous_evidence_sha256 = None
                        evidence_chain_sha256 = _seed_evidence_chain(
                            "bybit_spot", event_digest
                        )
                        snapshot_payload_sha256 = event_digest
                        update_event_count = 0
                    else:
                        previous_evidence_sha256 = evidence_chain_sha256
                        evidence_chain_sha256 = _advance_evidence_chain(
                            "bybit_spot", previous_evidence_sha256, event_digest
                        )
                        update_event_count += 1
                    sample = BookTransportSample(
                        book=parsed,
                        received_at=received_at,
                        snapshot_received_at=snapshot_received_at,
                        raw_payload_sha256=event_digest,
                        snapshot_payload_sha256=snapshot_payload_sha256,
                        previous_evidence_sha256=previous_evidence_sha256,
                        evidence_chain_sha256=evidence_chain_sha256,
                        update_event_count=update_event_count,
                    )
                    await asyncio.wait_for(
                        on_book(sample), timeout=self.callback_timeout_seconds
                    )
                elif topic == trade_topic:
                    parsed_trades = trades.apply(message)
                    if not parsed_trades:
                        continue
                    for trade in parsed_trades:
                        _validate_freshness(
                            trade.event_time,
                            max_event_age_seconds=self.max_event_age_seconds,
                            max_future_skew_seconds=self.max_future_skew_seconds,
                        )
                    await asyncio.wait_for(
                        on_trades(parsed_trades, received_at, _raw_digest(raw)),
                        timeout=self.callback_timeout_seconds,
                    )
                # Ignore unrelated system/ack topics; never treat them as market data.

        raise ConnectionError("Bybit WebSocket closed; local book and trade state must be discarded")
