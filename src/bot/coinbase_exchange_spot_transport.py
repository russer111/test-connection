"""Read-only Coinbase Exchange public Spot WebSocket transport.

Consumes level2_batch, matches and heartbeat for one explicit product. A
heartbeat/trade-ID gap aborts the connection so the caller discards local state
and reconnects from a new book snapshot. No authentication or order entry.
"""
from __future__ import annotations

import asyncio
import json
from datetime import UTC, datetime, timedelta
from typing import Any, Awaitable, Callable

import websockets

from bot.coinbase_exchange_spot_adapter import CoinbaseExchangeSpotAdapter
from bot.market_data_evidence import (
    AggregateTradeObservation,
    L2BookObservation,
    canonical_payload_sha256,
)

COINBASE_EXCHANGE_SPOT_WS = "wss://ws-feed.exchange.coinbase.com"

BookCallback = Callable[[L2BookObservation], Awaitable[None]]
NativeBookCallback = Callable[[dict[str, Any], L2BookObservation], Awaitable[None]]
TradeCallback = Callable[[tuple[AggregateTradeObservation, ...], datetime, str], Awaitable[None]]
HeartbeatCallback = Callable[[int, int, int | None, datetime, bool, dict[str, Any]], Awaitable[None]]


def _decode(raw: str | bytes) -> dict[str, Any]:
    try:
        payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError) as exc:
        raise ValueError("invalid Coinbase WebSocket JSON") from exc
    if not isinstance(payload, dict):
        raise ValueError("Coinbase WebSocket frame must be a JSON object")
    return payload



class CoinbaseExchangeSpotWebSocketTransport:
    """One-product public transport; no credentials, private channels or trading."""

    def __init__(
        self,
        *,
        endpoint: str = COINBASE_EXCHANGE_SPOT_WS,
        max_event_age_seconds: float = 5.0,
        max_future_skew_seconds: float = 2.0,
        callback_timeout_seconds: float = 5.0,
        open_timeout_seconds: float = 10.0,
        subscription_timeout_seconds: float = 10.0,
        heartbeat_timeout_seconds: float = 5.0,
        evidence_depth: int = 100,
    ) -> None:
        values = (
            max_event_age_seconds, max_future_skew_seconds,
            callback_timeout_seconds, open_timeout_seconds,
            subscription_timeout_seconds, heartbeat_timeout_seconds,
        )
        if any(
            isinstance(value, bool) or not isinstance(value, (int, float))
            or value <= 0 or value == float("inf")
            for value in values
        ):
            raise ValueError("Coinbase transport limits must be finite positive numbers")
        self.endpoint = endpoint
        self.max_event_age_seconds = max_event_age_seconds
        self.max_future_skew_seconds = max_future_skew_seconds
        self.callback_timeout_seconds = callback_timeout_seconds
        self.open_timeout_seconds = open_timeout_seconds
        self.subscription_timeout_seconds = subscription_timeout_seconds
        if type(evidence_depth) is not int or not 1 <= evidence_depth <= 5000:
            raise ValueError("evidence_depth must be between 1 and 5000")
        self.heartbeat_timeout_seconds = heartbeat_timeout_seconds
        self.evidence_depth = evidence_depth

    async def run_once(
        self,
        product_id: str,
        on_book: BookCallback,
        on_trades: TradeCallback,
        on_heartbeat: HeartbeatCallback | None = None,
        stop_event: asyncio.Event | None = None,
        on_native_book: NativeBookCallback | None = None,
    ) -> None:
        if not isinstance(product_id, str) or not product_id or not callable(on_book) or not callable(on_trades):
            raise ValueError("product_id and async book/trade callbacks are required")
        adapter = CoinbaseExchangeSpotAdapter(
            product_id,
            evidence_depth=self.evidence_depth,
            max_event_age=timedelta(seconds=self.max_event_age_seconds),
            max_future_skew=timedelta(seconds=self.max_future_skew_seconds),
        )
        subscription = adapter.subscription_message(product_id)
        # Heartbeat is essential: Coinbase documents it as the cursor used to
        # detect missed messages and reconcile dropped matches via REST.
        subscription["channels"].append("heartbeat")

        async with websockets.connect(
            self.endpoint,
            open_timeout=self.open_timeout_seconds,
            close_timeout=5,
            ping_interval=20,
            ping_timeout=10,
            max_queue=256,
            max_size=2**20,
        ) as websocket:
            await websocket.send(json.dumps(subscription, separators=(",", ":")))
            loop = asyncio.get_running_loop()
            deadline = loop.time() + self.subscription_timeout_seconds
            acknowledged = False
            while not acknowledged:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    raise TimeoutError("Coinbase Spot subscription acknowledgement timed out")
                raw = await asyncio.wait_for(websocket.recv(), timeout=remaining)
                message = _decode(raw)
                if message.get("type") == "error":
                    reason = message.get("message") or message.get("reason") or "unspecified rejection"
                    raise ConnectionError(
                        f"Coinbase rejected public Spot subscription: {str(reason)[:180]}"
                    )
                if message.get("type") == "subscriptions":
                    channels = message.get("channels")
                    if not isinstance(channels, list):
                        raise ConnectionError("Coinbase subscription acknowledgement is malformed")
                    acknowledged_products: dict[str, list[str]] = {}
                    for item in channels:
                        if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                            continue
                        products = item.get("product_ids")
                        # Coinbase documents level2_50 as a legacy alias
                        # for level2_batch. Both acknowledgements carry the
                        # same channel payload contract; normalize only the
                        # channel name, while retaining exact product checks.
                        channel_name = (
                            "level2_batch" if item["name"] == "level2_50"
                            else item["name"]
                        )
                        acknowledged_products[channel_name] = (
                            [value for value in products if isinstance(value, str)]
                            if isinstance(products, list) else []
                        )
                    required = {"level2_batch", "matches", "heartbeat"}
                    acknowledged = all(
                        product_id in acknowledged_products.get(name, [])
                        for name in required
                    )
                    if not acknowledged:
                        missing = sorted(
                            name for name in required
                            if product_id not in acknowledged_products.get(name, [])
                        )
                        details = {
                            name: acknowledged_products.get(name, [])
                            for name in sorted(acknowledged_products)
                        }
                        raise ConnectionError(
                            "Coinbase subscription acknowledgement incomplete; "
                            f"missing_for_{product_id}={missing}; acknowledged={details}"
                        )

            last_heartbeat_sequence: int | None = None
            heartbeat_last_trade_id: int | None = None
            last_match_id: int | None = None
            last_heartbeat_at = loop.time()
            pending_trade_gap_sequence: int | None = None
            saw_snapshot = False

            while True:
                timeout = max(
                    0.1,
                    self.heartbeat_timeout_seconds - (loop.time() - last_heartbeat_at),
                )
                try:
                    raw = await asyncio.wait_for(websocket.recv(), timeout=timeout)
                except asyncio.TimeoutError as exc:
                    raise TimeoutError("Coinbase heartbeat timed out; discard local state") from exc
                received_at = datetime.now(UTC)
                message = _decode(raw)
                kind = message.get("type")

                if kind == "error":
                    raise ConnectionError("Coinbase public WebSocket reported an error")

                if message.get("product_id") not in (None, product_id):
                    continue

                if kind == "heartbeat":
                    if message.get("product_id") != product_id:
                        raise ConnectionError("Coinbase heartbeat product_id does not match subscription")
                    sequence = message.get("sequence")
                    last_trade = message.get("last_trade_id")
                    if type(sequence) is not int or sequence < 0:
                        raise ConnectionError("Coinbase heartbeat sequence is invalid")
                    if type(last_trade) is not int or last_trade < 0:
                        raise ConnectionError("Coinbase heartbeat last_trade_id is invalid")
                    if last_heartbeat_sequence is not None and sequence <= last_heartbeat_sequence:
                        raise ConnectionError("Coinbase heartbeat sequence did not advance")
                    if heartbeat_last_trade_id is not None and last_trade < heartbeat_last_trade_id:
                        raise ConnectionError("Coinbase heartbeat trade cursor moved backwards")
                    last_heartbeat_sequence = sequence
                    heartbeat_last_trade_id = last_trade
                    last_heartbeat_at = loop.time()
                    confirmed_gap = (
                        last_match_id is not None and last_trade > last_match_id
                        and pending_trade_gap_sequence is not None
                    )
                    if last_match_id is not None and last_trade > last_match_id:
                        if pending_trade_gap_sequence is None:
                            pending_trade_gap_sequence = sequence
                    else:
                        pending_trade_gap_sequence = None
                    cursor_confirmed = (
                        last_match_id is not None
                        and last_trade == last_match_id
                        and pending_trade_gap_sequence is None
                    )
                    if on_heartbeat is not None:
                        await asyncio.wait_for(
                            on_heartbeat(
                                sequence, last_trade, last_match_id, received_at,
                                cursor_confirmed, message,
                            ),
                            timeout=self.callback_timeout_seconds,
                        )
                    if stop_event is not None and stop_event.is_set() and cursor_confirmed:
                        return
                    if confirmed_gap:
                        raise ConnectionError(
                            "Coinbase heartbeat confirms trades missing from matches; REST reconciliation required"
                        )
                    continue

                if kind in {"snapshot", "l2update"}:
                    observation = adapter.apply_book_message(message, received_at=received_at)
                    if observation is None:
                        continue
                    if kind == "snapshot":
                        saw_snapshot = True
                    elif not saw_snapshot:
                        raise ConnectionError("Coinbase L2 update arrived before initial snapshot")
                    if on_native_book is not None:
                        await asyncio.wait_for(
                            on_native_book(dict(message), observation),
                            timeout=self.callback_timeout_seconds,
                        )
                    await asyncio.wait_for(on_book(observation), timeout=self.callback_timeout_seconds)
                    continue

                if kind in {"match", "last_match"}:
                    if kind == "last_match":
                        cursor = message.get("trade_id")
                        if type(cursor) not in {int, str} or not str(cursor).isdigit():
                            raise ConnectionError("Coinbase last_match cursor is invalid")
                        last_match_id = int(cursor)
                        if heartbeat_last_trade_id is not None and heartbeat_last_trade_id > last_match_id:
                            pending_trade_gap_sequence = last_heartbeat_sequence
                        continue

                    trade = adapter.parse_match_message(message, received_at=received_at)
                    if trade is None:
                        continue
                    current_id = int(trade.trade_id)
                    if last_match_id is None:
                        raise ConnectionError("Coinbase match arrived before last_match cursor")
                    if current_id != last_match_id + 1:
                        raise ConnectionError("Coinbase matches trade-ID gap; REST reconciliation required")
                    last_match_id = current_id
                    if heartbeat_last_trade_id is not None and heartbeat_last_trade_id <= last_match_id:
                        pending_trade_gap_sequence = None
                    await asyncio.wait_for(
                        on_trades((trade,), received_at, canonical_payload_sha256(message)),
                        timeout=self.callback_timeout_seconds,
                    )
                    continue
                # Ignore welcome, status and future message types; never treat
                # them as market data or evidence of readiness.
