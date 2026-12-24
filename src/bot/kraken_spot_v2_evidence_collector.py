"""Persist-before-healthy Kraken Spot v2 public market-data collector."""
from __future__ import annotations

import asyncio
import json
import logging
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Awaitable, Callable

from bot.kraken_spot_v2_adapter import (
    KrakenSpotV2Adapter,
)
from bot.market_data_evidence import canonical_payload_sha256
from bot.storage import MarketStore

logger = logging.getLogger(__name__)

PROVIDER_ID = "kraken_spot"
BOOK_SOURCE_ID = "kraken_spot_l2"
TRADE_SOURCE_ID = "kraken_spot_trades"
ENDPOINT_ID = "kraken_spot_v2_public_ws"
UPSTREAM_IDS = ["exchange:kraken"]

HealthCallback = Callable[[str, str, str, str | None, int | None], Awaitable[None]]


def build_kraken_l2_evidence(observation: Any) -> dict[str, Any]:
    """Convert a checksum-validated L2 observation to the append-only evidence schema."""
    if observation.source_id != BOOK_SOURCE_ID or observation.lineage.provider_id != PROVIDER_ID:
        raise ValueError("Kraken L2 observation has incorrect provider lineage")
    metadata = dict(observation.provider_metadata)
    if metadata.get("kraken.checksum_valid") != "true":
        raise ValueError("Kraken L2 observation lacks a verified native checksum")
    return {
        "provider_id": PROVIDER_ID,
        "source_id": BOOK_SOURCE_ID,
        "instrument": observation.instrument,
        "base_asset": observation.base_asset,
        "quote_asset": observation.quote_asset,
        "market_type": "spot",
        "endpoint_id": ENDPOINT_ID,
        "upstream_ids": list(UPSTREAM_IDS),
        "sequence_semantics": observation.sequence_semantics,
        "sequence_id": None,
        "sequence_metadata": {
            "checksum_valid": True,
            "checksum": int(metadata["kraken.checksum"]),
            "message_type": metadata["kraken.message_type"],
        },
        "event_time": observation.event_time,
        "received_at": observation.received_at,
        "snapshot_received_at": observation.snapshot_received_at,
        "persisted_at": datetime.now(UTC),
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


def build_kraken_trade_evidence(
    observation: Any, *, base_asset: str, quote_asset: str,
) -> dict[str, Any]:
    """Convert a Kraken v2 trade to provider-scoped immutable evidence."""
    if observation.source_id != TRADE_SOURCE_ID or observation.lineage.provider_id != PROVIDER_ID:
        raise ValueError("Kraken trade observation has incorrect provider lineage")
    price, quantity = Decimal(str(observation.price)), Decimal(str(observation.quantity))
    quote_quantity = price * quantity
    canonical = {
        "provider_id": PROVIDER_ID,
        "instrument": observation.instrument,
        "market_type": "spot",
        "venue_trade_id": observation.trade_id,
        "side": observation.taker_side,
        "price": format(price, "f"),
        "base_quantity": format(quantity, "f"),
        "quote_quantity": format(quote_quantity, "f"),
        "event_time": observation.event_time.astimezone(UTC).isoformat(),
    }
    return {
        "provider_id": PROVIDER_ID,
        "source_id": TRADE_SOURCE_ID,
        "instrument": observation.instrument,
        "base_asset": base_asset,
        "quote_asset": quote_asset,
        "market_type": "spot",
        "endpoint_id": ENDPOINT_ID,
        "upstream_ids": list(UPSTREAM_IDS),
        "venue_trade_id": observation.trade_id,
        "event_time": observation.event_time,
        "received_at": observation.received_at,
        "persisted_at": datetime.now(UTC),
        "side": observation.taker_side,
        "price": format(price, "f"),
        "base_quantity": format(quantity, "f"),
        "quote_quantity": format(quote_quantity, "f"),
        "raw_payload_sha256": observation.raw_payload_sha256,
        "normalized_payload_sha256": canonical_payload_sha256(canonical),
        "trade_payload": dict(observation.raw_payload or {}),
    }


class KrakenSpotV2Stream:
    """One public Kraken Spot v2 WebSocket session with fail-closed reconnects."""

    def __init__(
        self,
        adapter: KrakenSpotV2Adapter,
        *,
        connector: Any = None,
        on_book: Any = None,
        on_native_book: Any = None,
        on_trade: Any = None,
        on_session_start: Any = None,
        on_error: Any = None,
        ack_timeout: float = 10.0,
        heartbeat_interval: float = 20.0,
        pong_timeout: float = 10.0,
        book_idle_timeout: float = 60.0,
        trade_idle_timeout: float = 60.0,
    ) -> None:
        self.adapter = adapter
        self.connector = connector
        self.on_book = on_book
        self.on_native_book = on_native_book
        self.on_trade = on_trade
        self.on_session_start = on_session_start
        self.on_error = on_error
        self.ack_timeout = ack_timeout
        self.heartbeat_interval = heartbeat_interval
        self.pong_timeout = pong_timeout
        self.book_idle_timeout = book_idle_timeout
        self.trade_idle_timeout = trade_idle_timeout
        self.book_healthy = False
        self.trade_healthy = False
        self.system_status: dict[str, Any] | None = None

    @staticmethod
    def _record_status_message(message: dict[str, Any]) -> dict[str, Any]:
        """Validate and retain Kraken's unsolicited system status update."""
        data = message.get("data")
        if message.get("channel") != "status" or message.get("type") != "update":
            raise ConnectionError("Malformed Kraken system status frame")
        if not isinstance(data, list) or len(data) != 1 or not isinstance(data[0], dict):
            raise ConnectionError("Kraken system status payload is malformed")
        status = data[0]
        if status.get("system") not in {"online", "cancel_only", "maintenance", "post_only"}:
            raise ConnectionError("Kraken system status value is invalid")
        return dict(status)

    async def run_forever(self) -> None:
        backoff = 1.0
        while True:
            try:
                connector = self.connector
                if connector is None:
                    import websockets
                    connector = websockets.connect
                async with connector(self.adapter.WS_URL, ping_interval=None, close_timeout=5) as ws:
                    await self.run_session(ws)
                raise ConnectionError("Kraken Spot v2 WebSocket session ended unexpectedly")
            except asyncio.CancelledError:
                raise
            except Exception as exc:
                self._invalidate()
                detail = f"{type(exc).__name__}: {exc}"
                logger.warning("Kraken Spot v2 stream degraded; reconnecting: %s", detail)
                if self.on_error is not None:
                    try:
                        await self.on_error(detail)
                    except Exception:
                        logger.exception("Kraken Spot v2 error callback failed")
                await asyncio.sleep(backoff)
                backoff = min(30.0, backoff * 2.0)

    async def run_session(self, websocket: Any) -> None:
        self._invalidate()
        if self.on_session_start is not None:
            await self.on_session_start()
        await websocket.send(json.dumps(
            self.adapter.subscription_message(self.adapter.symbol, self.adapter.depth),
            separators=(",", ":"),
        ))
        await websocket.send(json.dumps(
            self.adapter.trade_subscription_message(self.adapter.symbol),
            separators=(",", ":"),
        ))
        expected = {"book", "trade"}
        acknowledged: set[str] = set()
        buffered: list[dict[str, Any]] = []
        deadline = asyncio.get_running_loop().time() + self.ack_timeout
        while acknowledged != expected:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                raise ConnectionError("Kraken Spot v2 subscription acknowledgement timeout")
            raw = await asyncio.wait_for(websocket.recv(), timeout=remaining)
            message = self._decode(raw)
            if message.get("method") == "subscribe":
                success = message.get("success")
                result = message.get("result")
                if type(success) is not bool:
                    raise ConnectionError("Kraken subscription acknowledgement success flag is malformed")
                if success is not True:
                    channel = (
                        result.get("channel") if isinstance(result, dict)
                        else message.get("channel", "unknown")
                    )
                    reason = message.get("error") or "unspecified rejection"
                    raise ConnectionError(
                        f"Kraken rejected {channel} subscription: {str(reason)[:180]}"
                    )
                if not isinstance(result, dict):
                    raise ConnectionError("Kraken subscription acknowledgement result is malformed")
                channel = result.get("channel")
                symbol = result.get("symbol")
                if channel not in expected or symbol != self.adapter.symbol or channel in acknowledged:
                    raise ConnectionError("Unexpected or duplicate Kraken subscription acknowledgement")
                acknowledged.add(channel)
            elif message.get("method") == "pong":
                continue
            elif message.get("channel") == "status" and message.get("type") == "update":
                self.system_status = self._record_status_message(message)
                continue
            elif message.get("channel") in expected or message.get("channel") == "heartbeat":
                # Kraken may publish the first channel snapshot before the
                # acknowledgement for the second subscription arrives.
                if message.get("channel") != "heartbeat":
                    buffered.append(message)
                    if len(buffered) > 1000:
                        raise ConnectionError("Kraken pre-ack market-data buffer overflow")
            else:
                raise ConnectionError(
                    "Unexpected Kraken frame during subscription: "
                    f"method={message.get('method')!r}, channel={message.get('channel')!r}, "
                    f"type={message.get('type')!r}"
                )

        loop = asyncio.get_running_loop()
        last_frame = last_book = last_trade = loop.time()
        awaiting_pong = False
        pong_deadline = 0.0
        while True:
            now = loop.time()
            if now - last_book >= self.book_idle_timeout:
                raise ConnectionError("Kraken book stream exceeded idle deadline")
            if now - last_trade >= self.trade_idle_timeout:
                raise ConnectionError("Kraken trade stream exceeded idle deadline")
            if awaiting_pong and now >= pong_deadline:
                raise ConnectionError("Kraken application pong timed out")
            wait_for = min(
                self.book_idle_timeout - (now - last_book),
                self.trade_idle_timeout - (now - last_trade),
                (pong_deadline - now) if awaiting_pong else (self.heartbeat_interval - (now - last_frame)),
            )
            try:
                if buffered:
                    message = buffered.pop(0)
                else:
                    raw = await asyncio.wait_for(websocket.recv(), timeout=max(0.001, wait_for))
                    message = self._decode(raw)
            except TimeoutError:
                if awaiting_pong:
                    raise ConnectionError("Kraken application pong timed out")
                await websocket.send(json.dumps({"method": "ping", "req_id": 8675309}))
                awaiting_pong = True
                pong_deadline = loop.time() + self.pong_timeout
                continue
            last_frame = loop.time()
            if message.get("method") == "pong":
                if not awaiting_pong or message.get("req_id") != 8675309:
                    raise ConnectionError("Unexpected Kraken application pong")
                awaiting_pong = False
                continue
            if message.get("channel") == "heartbeat":
                continue
            if message.get("channel") == "status" and message.get("type") == "update":
                self.system_status = self._record_status_message(message)
                continue
            received_at = datetime.now(UTC)
            if message.get("channel") == "book":
                observation = self.adapter.apply_book_message(message, received_at=received_at)
                last_book = loop.time()
                if self.on_native_book is not None:
                    await asyncio.wait_for(
                        self.on_native_book(dict(message), observation), timeout=5.0,
                    )
                if self.on_book is not None:
                    await asyncio.wait_for(self.on_book(observation), timeout=5.0)
                self.book_healthy = True
            elif message.get("channel") == "trade":
                observations = self.adapter.parse_trade_message(message, received_at=received_at)
                last_trade = loop.time()
                if self.on_trade is not None:
                    for observation in observations:
                        await asyncio.wait_for(self.on_trade(observation), timeout=5.0)
                self.trade_healthy = True
            else:
                raise ConnectionError("Unexpected Kraken Spot v2 channel")

    @staticmethod
    def _decode(raw: str | bytes) -> dict[str, Any]:
        try:
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            value = json.loads(raw, parse_float=Decimal)
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError) as exc:
            raise ConnectionError("Malformed Kraken Spot v2 JSON frame") from exc
        if not isinstance(value, dict):
            raise ConnectionError("Kraken Spot v2 frame must be a JSON object")
        return value

    def _invalidate(self) -> None:
        self.adapter.reset()
        self.book_healthy = False
        self.trade_healthy = False
        self.system_status = None


async def run_kraken_spot_v2_evidence_collector(
    *,
    store: MarketStore,
    symbol: str,
    on_health: HealthCallback,
    stream: KrakenSpotV2Stream | None = None,
    depth: int = 100,
    on_native_book: Any = None,
) -> None:
    adapter = KrakenSpotV2Adapter(symbol=symbol, depth=depth)
    ready = {"book": False, "trade": False}
    last_row_id: int | None = None

    async def report_if_ready() -> None:
        if ready["book"] and ready["trade"]:
            await on_health(PROVIDER_ID, adapter.instrument, "healthy", None, last_row_id)

    async def on_book(observation: Any) -> None:
        nonlocal last_row_id
        last_row_id = await store.save_venue_spot_l2_evidence(build_kraken_l2_evidence(observation))
        ready["book"] = True
        await report_if_ready()

    async def on_trade(observation: Any) -> None:
        nonlocal last_row_id
        payload = build_kraken_trade_evidence(
            observation, base_asset=adapter.base_asset, quote_asset=adapter.quote_asset,
        )
        last_row_id = await store.save_venue_spot_trade_evidence(payload)
        ready["trade"] = True
        await report_if_ready()

    async def on_session_start() -> None:
        nonlocal last_row_id
        ready["book"] = ready["trade"] = False
        last_row_id = None
        await on_health(
            PROVIDER_ID, adapter.instrument, "starting",
            "Waiting for a fresh checksum-valid book and persisted trade", None,
        )

    async def on_stream_error(detail: str) -> None:
        await on_health(PROVIDER_ID, adapter.instrument, "degraded", detail, None)

    client = stream or KrakenSpotV2Stream(
        adapter, on_book=on_book, on_native_book=on_native_book, on_trade=on_trade,
        on_session_start=on_session_start, on_error=on_stream_error,
    )
    if stream is not None:
        client.on_book = on_book
        client.on_native_book = on_native_book
        client.on_trade = on_trade
        client.on_session_start = on_session_start
        client.on_error = on_stream_error
    await client.run_forever()
