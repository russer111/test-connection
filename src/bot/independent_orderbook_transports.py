"""Read-only public WebSocket transports for independent venue L2 books.

Each run_once owns a fresh parser and one connection. A disconnect or malformed
message ends the run; callers must discard this instance's book and reconnect
through a supervisor, which starts from a fresh venue snapshot.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import random
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Awaitable, Callable

import websockets

from bot.independent_orderbook_streams import (
    CoinbaseExchangeL2Book,
    KrakenSpotV2L2Book,
    ParsedBook,
)

COINBASE_EXCHANGE_WS = "wss://ws-feed.exchange.coinbase.com"
KRAKEN_SPOT_V2_WS = "wss://ws.kraken.com/v2"


@dataclass(frozen=True, slots=True)
class BookTransportSample:
    """One validated venue-local book plus receive-time and raw-message evidence."""

    book: ParsedBook
    received_at: datetime
    snapshot_received_at: datetime
    raw_payload_sha256: str
    snapshot_payload_sha256: str
    previous_evidence_sha256: str | None
    evidence_chain_sha256: str
    update_event_count: int

    def __post_init__(self) -> None:
        for value in (self.received_at, self.snapshot_received_at):
            if value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("transport timestamps must be timezone-aware")
        for digest in (
            self.raw_payload_sha256,
            self.snapshot_payload_sha256,
            self.evidence_chain_sha256,
        ):
            if len(digest) != 64 or any(char not in "0123456789abcdef" for char in digest):
                raise ValueError("payload digests must be lowercase SHA-256 hex")
        if self.previous_evidence_sha256 is not None and (
            len(self.previous_evidence_sha256) != 64
            or any(char not in "0123456789abcdef" for char in self.previous_evidence_sha256)
        ):
            raise ValueError("previous_evidence_sha256 must be lowercase SHA-256 hex")
        if type(self.update_event_count) is not int or not 0 <= self.update_event_count <= 5000:
            raise ValueError("update_event_count must be between zero and 5000")
        seed = _seed_evidence_chain(self.book.provider, self.snapshot_payload_sha256)
        if self.update_event_count == 0:
            if self.previous_evidence_sha256 is not None:
                raise ValueError("snapshot checkpoint cannot have a previous evidence hash")
            if self.raw_payload_sha256 != self.snapshot_payload_sha256:
                raise ValueError("snapshot checkpoint raw digest must match snapshot digest")
            expected_chain = seed
        else:
            if self.previous_evidence_sha256 is None:
                raise ValueError("update checkpoint requires previous evidence hash")
            if self.update_event_count == 1 and self.previous_evidence_sha256 != seed:
                raise ValueError("first update checkpoint must link to snapshot seed")
            expected_chain = _advance_evidence_chain(
                self.book.provider,
                self.previous_evidence_sha256,
                self.raw_payload_sha256,
            )
        if expected_chain != self.evidence_chain_sha256:
            raise ValueError("evidence chain does not match previous checkpoint and raw event")


BookCallback = Callable[[BookTransportSample], Awaitable[None]]


def _decode_json(raw: str | bytes, *, preserve_decimal_scale: bool = False) -> dict[str, Any]:
    try:
        if preserve_decimal_scale:
            payload = json.loads(raw, parse_float=Decimal)
        else:
            payload = json.loads(raw)
    except (UnicodeDecodeError, json.JSONDecodeError, TypeError) as exc:
        raise ValueError("invalid WebSocket JSON message") from exc
    if not isinstance(payload, dict):
        raise ValueError("WebSocket message must be a JSON object")
    return payload


def _raw_digest(raw: str | bytes) -> str:
    payload = raw if isinstance(raw, bytes) else raw.encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _seed_evidence_chain(provider: str, snapshot_digest: str) -> str:
    return hashlib.sha256(
        f"{provider}-spot-l2-snapshot-v1:".encode("ascii")
        + bytes.fromhex(snapshot_digest)
    ).hexdigest()


def _advance_evidence_chain(provider: str, previous_digest: str, event_digest: str) -> str:
    return hashlib.sha256(
        f"{provider}-spot-l2-update-v1:".encode("ascii")
        + bytes.fromhex(previous_digest)
        + bytes.fromhex(event_digest)
    ).hexdigest()


def _validate_freshness(
    event_time: datetime,
    *,
    max_event_age_seconds: float,
    max_future_skew_seconds: float,
) -> None:
    now = datetime.now(UTC)
    age = (now - event_time.astimezone(UTC)).total_seconds()
    if age > max_event_age_seconds:
        raise ConnectionError("venue L2 event is stale")
    if age < -max_future_skew_seconds:
        raise ConnectionError("venue L2 event is future-dated")


def _validate_limits(
    max_event_age_seconds: float,
    max_future_skew_seconds: float,
    callback_timeout_seconds: float,
) -> None:
    values = (max_event_age_seconds, max_future_skew_seconds, callback_timeout_seconds)
    if any(
        isinstance(value, bool) or not isinstance(value, (int, float))
        or not 0 <= value < float("inf")
        for value in values
    ):
        raise ValueError("freshness and callback limits must be finite non-negative numbers")
    if max_event_age_seconds <= 0 or callback_timeout_seconds <= 0:
        raise ValueError("event age and callback timeout must be positive")


class CoinbaseExchangeL2BatchTransport:
    """Public Coinbase Exchange L2 batch feed; no API key or private channel."""

    def __init__(
        self,
        *,
        endpoint: str = COINBASE_EXCHANGE_WS,
        max_event_age_seconds: float = 5.0,
        max_future_skew_seconds: float = 2.0,
        callback_timeout_seconds: float = 5.0,
        open_timeout_seconds: float = 10.0,
        subscription_timeout_seconds: float = 10.0,
    ) -> None:
        _validate_limits(max_event_age_seconds, max_future_skew_seconds, callback_timeout_seconds)
        self.endpoint = endpoint
        self.max_event_age_seconds = max_event_age_seconds
        self.max_future_skew_seconds = max_future_skew_seconds
        self.callback_timeout_seconds = callback_timeout_seconds
        self.open_timeout_seconds = open_timeout_seconds
        self.subscription_timeout_seconds = subscription_timeout_seconds

    async def run_once(self, product_id: str, on_sample: BookCallback) -> None:
        if not isinstance(product_id, str) or not product_id or not callable(on_sample):
            raise ValueError("product_id and async callback are required")
        book = CoinbaseExchangeL2Book(product_id)
        snapshot_received_at: datetime | None = None
        snapshot_payload_sha256: str | None = None
        evidence_chain_sha256: str | None = None
        previous_evidence_sha256: str | None = None
        update_event_count = 0

        async with websockets.connect(
            self.endpoint,
            open_timeout=self.open_timeout_seconds,
            close_timeout=5,
            ping_interval=20,
            ping_timeout=20,
            max_queue=128,
            max_size=2**20,
        ) as websocket:
            await websocket.send(json.dumps({
                "type": "subscribe",
                "channels": [{"name": "level2_batch", "product_ids": [product_id]}],
            }, separators=(",", ":")))

            subscribed = False
            deadline = asyncio.get_running_loop().time() + self.subscription_timeout_seconds
            while not subscribed:
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    raise TimeoutError("Coinbase level2_batch subscription acknowledgement timed out")
                raw = await asyncio.wait_for(websocket.recv(), timeout=remaining)
                message = _decode_json(raw)
                kind = message.get("type")
                if kind == "error":
                    raise ConnectionError("Coinbase rejected level2_batch subscription")
                if kind != "subscriptions":
                    # Never publish data before the server confirms the exact channel.
                    continue
                channels = message.get("channels")
                if not isinstance(channels, list):
                    raise ValueError("malformed Coinbase subscriptions acknowledgement")
                subscribed = any(
                    isinstance(channel, dict)
                    and channel.get("name") == "level2_batch"
                    and isinstance(channel.get("product_ids"), list)
                    and product_id in channel["product_ids"]
                    for channel in channels
                )
                if not subscribed:
                    raise ConnectionError("Coinbase did not confirm requested level2_batch product")

            async for raw in websocket:
                received_at = datetime.now(UTC)
                message = _decode_json(raw)
                if message.get("type") == "error":
                    raise ConnectionError("Coinbase WebSocket returned an error")
                if message.get("product_id") != product_id:
                    continue
                if message.get("type") == "snapshot":
                    snapshot_received_at = received_at
                    snapshot_payload_sha256 = _raw_digest(raw)
                    evidence_chain_sha256 = _seed_evidence_chain(
                        "coinbase_exchange", snapshot_payload_sha256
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
                    raise RuntimeError("Coinbase book update arrived without a tracked snapshot")
                if parsed.event_time is None:
                    raise RuntimeError("Coinbase parser emitted a book without event time")
                _validate_freshness(
                    parsed.event_time,
                    max_event_age_seconds=self.max_event_age_seconds,
                    max_future_skew_seconds=self.max_future_skew_seconds,
                )
                if update_event_count >= 5000:
                    raise ConnectionError("Coinbase evidence segment reached 5000 updates; resnapshot required")
                event_digest = _raw_digest(raw)
                previous_evidence_sha256 = evidence_chain_sha256
                evidence_chain_sha256 = _advance_evidence_chain(
                    "coinbase_exchange", previous_evidence_sha256, event_digest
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
                await asyncio.wait_for(on_sample(sample), timeout=self.callback_timeout_seconds)

        raise ConnectionError("Coinbase WebSocket closed; local book must be discarded")


class KrakenSpotV2BookTransport:
    """Public Kraken Spot v2 book feed with per-message checksum verification."""

    def __init__(
        self,
        *,
        endpoint: str = KRAKEN_SPOT_V2_WS,
        depth: int = 100,
        max_event_age_seconds: float = 5.0,
        max_future_skew_seconds: float = 2.0,
        callback_timeout_seconds: float = 5.0,
        open_timeout_seconds: float = 10.0,
        subscription_timeout_seconds: float = 10.0,
    ) -> None:
        _validate_limits(max_event_age_seconds, max_future_skew_seconds, callback_timeout_seconds)
        if depth not in (10, 25, 100, 500, 1000):
            raise ValueError("Kraken book depth must be one of 10, 25, 100, 500, 1000")
        self.endpoint = endpoint
        self.depth = depth
        self.max_event_age_seconds = max_event_age_seconds
        self.max_future_skew_seconds = max_future_skew_seconds
        self.callback_timeout_seconds = callback_timeout_seconds
        self.open_timeout_seconds = open_timeout_seconds
        self.subscription_timeout_seconds = subscription_timeout_seconds

    async def run_once(self, symbol: str, on_sample: BookCallback) -> None:
        if not isinstance(symbol, str) or not symbol or not callable(on_sample):
            raise ValueError("symbol and async callback are required")
        book = KrakenSpotV2L2Book(symbol, max_levels=max(10, self.depth))
        snapshot_received_at: datetime | None = None
        snapshot_payload_sha256: str | None = None
        evidence_chain_sha256: str | None = None
        previous_evidence_sha256: str | None = None
        update_event_count = 0

        async with websockets.connect(
            self.endpoint,
            open_timeout=self.open_timeout_seconds,
            close_timeout=5,
            ping_interval=20,
            ping_timeout=20,
            max_queue=128,
            max_size=2**20,
        ) as websocket:
            await websocket.send(json.dumps({
                "method": "subscribe",
                "params": {
                    "channel": "book",
                    "symbol": [symbol],
                    "depth": self.depth,
                    "snapshot": True,
                },
                "req_id": 1,
            }, separators=(",", ":")))

            subscribed = False
            deadline = asyncio.get_running_loop().time() + self.subscription_timeout_seconds
            while not subscribed:
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    raise TimeoutError("Kraken book subscription acknowledgement timed out")
                raw = await asyncio.wait_for(websocket.recv(), timeout=remaining)
                message = _decode_json(raw, preserve_decimal_scale=True)
                if message.get("method") == "subscribe":
                    if message.get("success") is not True:
                        raise ConnectionError("Kraken rejected book subscription")
                    result = message.get("result")
                    if not isinstance(result, dict) or result.get("channel") != "book":
                        raise ValueError("malformed Kraken book subscription acknowledgement")
                    if result.get("symbol") != symbol:
                        raise ConnectionError("Kraken acknowledged a different book symbol")
                    subscribed = True
                elif message.get("method") == "pong":
                    continue
                elif message.get("method") == "subscribe" and message.get("success") is False:
                    raise ConnectionError("Kraken book subscription failed")

            async for raw in websocket:
                received_at = datetime.now(UTC)
                message = _decode_json(raw, preserve_decimal_scale=True)
                if message.get("method") == "error":
                    raise ConnectionError("Kraken WebSocket returned an error")
                if message.get("channel") != "book":
                    continue
                if message.get("type") == "snapshot":
                    snapshot_received_at = received_at
                    snapshot_payload_sha256 = _raw_digest(raw)
                    evidence_chain_sha256 = _seed_evidence_chain(
                        "kraken_spot", snapshot_payload_sha256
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
                    raise RuntimeError("Kraken update arrived without a tracked snapshot")
                if parsed.event_time is None:
                    raise RuntimeError("Kraken parser emitted a book without event time")
                _validate_freshness(
                    parsed.event_time,
                    max_event_age_seconds=self.max_event_age_seconds,
                    max_future_skew_seconds=self.max_future_skew_seconds,
                )
                event_digest = _raw_digest(raw)
                if message.get("type") == "update":
                    if update_event_count >= 5000:
                        raise ConnectionError("Kraken evidence segment reached 5000 updates; resnapshot required")
                    previous_evidence_sha256 = evidence_chain_sha256
                    evidence_chain_sha256 = _advance_evidence_chain(
                        "kraken_spot", previous_evidence_sha256, event_digest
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
                await asyncio.wait_for(on_sample(sample), timeout=self.callback_timeout_seconds)

        raise ConnectionError("Kraken WebSocket closed; local book must be discarded")



async def supervise_public_transport(
    run_once: Callable[[], Awaitable[None]],
    on_state: Callable[[str, str | None], Awaitable[None]],
    *,
    initial_backoff_seconds: float = 1.0,
    max_backoff_seconds: float = 30.0,
    jitter_ratio: float = 0.2,
    stable_session_seconds: float = 60.0,
    clock: Callable[[], float] = time.monotonic,
    stop_event: asyncio.Event | None = None,
) -> None:
    """Retry a public read-only transport with bounded jittered backoff.

    The run_once callable must construct a fresh provider parser on every call.
    A normally returned session is treated as an unexpected disconnect. The
    on_sample callback should promote health only after a validated fresh book
    has been persisted; this supervisor only reports connecting/degraded states.
    """
    limits = (
        initial_backoff_seconds,
        max_backoff_seconds,
        jitter_ratio,
        stable_session_seconds,
    )
    if any(
        isinstance(value, bool) or not isinstance(value, (int, float))
        or not 0 <= value < float("inf")
        for value in limits
    ):
        raise ValueError("supervisor limits must be finite non-negative numbers")
    if (
        initial_backoff_seconds <= 0
        or max_backoff_seconds < initial_backoff_seconds
        or not 0 <= jitter_ratio < 1
        or stable_session_seconds <= 0
        or not callable(run_once)
        or not callable(on_state)
        or not callable(clock)
    ):
        raise ValueError("invalid public transport supervisor policy")

    backoff = initial_backoff_seconds
    while True:
        await on_state("starting", "connecting")
        started_at = clock()
        try:
            await run_once()
            if stop_event is not None and stop_event.is_set():
                return
            raise ConnectionError("public market-data WebSocket ended unexpectedly")
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            elapsed = max(0.0, clock() - started_at)
            error = f"{type(exc).__name__}: {exc}"
            await on_state("degraded", error)
            if elapsed >= stable_session_seconds:
                backoff = initial_backoff_seconds
            delay = random.uniform(
                backoff * (1.0 - jitter_ratio),
                backoff * (1.0 + jitter_ratio),
            )
            await asyncio.sleep(delay)
            if elapsed < stable_session_seconds:
                backoff = min(max_backoff_seconds, backoff * 2.0)
