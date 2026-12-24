"""Fail-closed, public read-only OKX Spot WebSocket session supervisor.

This module owns transport lifecycle only. It never authenticates, signs, or places orders.
"""
from __future__ import annotations

import asyncio
import json
import logging
import random
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Protocol

from bot.okx_spot_adapter import (
    OKXProtocolError,
    OKXSequenceError,
    OKXSpotBTCUSDTAdapter,
)

logger = logging.getLogger(__name__)


class OKXStreamState(StrEnum):
    DISCONNECTED = "disconnected"
    CONNECTING = "connecting"
    SUBSCRIBING = "subscribing"
    AWAITING_ACK = "awaiting_ack"
    AWAITING_BOOK_SNAPSHOT = "awaiting_book_snapshot"
    LIVE = "live"
    DEGRADED = "degraded"
    STOPPING = "stopping"
    STOPPED = "stopped"


class OKXStreamError(ConnectionError):
    """Transport, subscription, or liveness failure requiring a clean new session."""


class WebSocketLike(Protocol):
    async def send(self, data: str) -> None: ...
    async def recv(self) -> str | bytes: ...
    async def close(self) -> None: ...


Connector = Callable[..., Any]
BookCallback = Callable[[Any], Awaitable[None]]
TradeCallback = Callable[[Any], Awaitable[None]]
SessionStartCallback = Callable[[], Awaitable[None]]


class OKXSpotStreamSupervisor:
    """Reconnect supervisor for one public BTC-USDT Spot session.

    The default connector is imported lazily so parser-only installations do not
    require the optional API/WebSocket dependency. Tests inject a fake connector.
    """

    def __init__(
        self,
        adapter: OKXSpotBTCUSDTAdapter | None = None,
        *,
        connector: Connector | None = None,
        on_book: BookCallback | None = None,
        on_trade: TradeCallback | None = None,
        on_session_start: SessionStartCallback | None = None,
        ack_timeout: float = 10.0,
        heartbeat_interval: float = 20.0,
        pong_timeout: float = 10.0,
        initial_backoff: float = 1.0,
        max_backoff: float = 30.0,
        stable_session_seconds: float = 60.0,
        book_idle_timeout: float = 60.0,
        trade_idle_timeout: float = 60.0,
        callback_timeout: float = 5.0,
        random_source: Callable[[], float] = random.random,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        limits = (ack_timeout, heartbeat_interval, pong_timeout, initial_backoff,
                  max_backoff, stable_session_seconds, book_idle_timeout, trade_idle_timeout,
                  callback_timeout)
        if any(value <= 0 for value in limits) or max_backoff < initial_backoff:
            raise ValueError("Invalid OKX stream timeout or backoff configuration")
        self.adapter = adapter or OKXSpotBTCUSDTAdapter()
        self.connector = connector
        self.on_book = on_book
        self.on_trade = on_trade
        self.on_session_start = on_session_start
        self.ack_timeout = ack_timeout
        self.heartbeat_interval = heartbeat_interval
        self.pong_timeout = pong_timeout
        self.initial_backoff = initial_backoff
        self.max_backoff = max_backoff
        self.stable_session_seconds = stable_session_seconds
        self.book_idle_timeout = book_idle_timeout
        self.trade_idle_timeout = trade_idle_timeout
        self.callback_timeout = callback_timeout
        self.random_source = random_source
        self.sleep = sleep
        self.state = OKXStreamState.DISCONNECTED
        self.book_healthy = False
        self.trade_healthy = False
        self.trade_channel_acknowledged = False
        self.book_channel_acknowledged = False
        self.reconnect_count = 0
        self._healthy_since: float | None = None
        self._last_healthy_duration = 0.0

    async def run_forever(self) -> None:
        """Run until cancelled. Cancellation is propagated and prevents reconnect."""
        backoff = self.initial_backoff
        try:
            while True:
                # A previous session's health may reset backoff only for the
                # failure that ended that session, never for a later connect failure.
                self._last_healthy_duration = 0.0
                self.state = OKXStreamState.CONNECTING
                try:
                    connector = self.connector
                    if connector is None:
                        import websockets
                        connector = websockets.connect
                    async with connector(
                        self.adapter.WS_URL, ping_interval=None, close_timeout=5
                    ) as websocket:
                        await self.run_session(websocket)
                    raise OKXStreamError("OKX WebSocket session ended unexpectedly")
                except asyncio.CancelledError:
                    self.state = OKXStreamState.STOPPING
                    raise
                except Exception as exc:
                    self.state = OKXStreamState.DEGRADED
                    self._invalidate_session()
                    self.reconnect_count += 1
                    logger.warning(
                        "OKX public stream failed; reconnecting attempt=%d error=%s",
                        self.reconnect_count, type(exc).__name__,
                    )
                    if self._last_healthy_duration >= self.stable_session_seconds:
                        backoff = self.initial_backoff
                    jitter = 0.8 + min(1.0, max(0.0, self.random_source())) * 0.4
                    await self.sleep(min(self.max_backoff, min(self.max_backoff, backoff) * jitter))
                    backoff = min(self.max_backoff, backoff * 2)
        finally:
            self._invalidate_session()
            self.state = OKXStreamState.STOPPED

    async def run_session(self, websocket: WebSocketLike) -> None:
        """Run one socket session and invalidate all session state on every exit."""
        self._last_healthy_duration = 0.0
        try:
            await self._run_session(websocket)
        except asyncio.CancelledError:
            self._invalidate_session()
            self.state = OKXStreamState.STOPPING
            raise
        except (OKXStreamError, OKXProtocolError, OKXSequenceError):
            # Protocol/liveness faults are not evidence of a stable healthy
            # session, even if both channels were healthy earlier.
            self._invalidate_health_duration()
            self._invalidate_session()
            self.state = OKXStreamState.DEGRADED
            raise
        except BaseException:
            self._invalidate_session()
            self.state = OKXStreamState.DEGRADED
            raise

    async def _run_session(self, websocket: WebSocketLike) -> None:
        """Run one socket session; any protocol fault exits for a clean reconnect."""
        self._invalidate_session()
        if self.on_session_start is not None:
            await self.on_session_start()
        self.state = OKXStreamState.SUBSCRIBING
        await websocket.send(json.dumps(self.adapter.subscription_message(self.adapter.INSTRUMENT), separators=(",", ":")))
        self.state = OKXStreamState.AWAITING_ACK
        expected = {("books", self.adapter.INSTRUMENT), ("trades", self.adapter.INSTRUMENT)}
        acknowledged: set[tuple[str, str]] = set()
        deadline = asyncio.get_running_loop().time() + self.ack_timeout
        while acknowledged != expected:
            remaining = deadline - asyncio.get_running_loop().time()
            if remaining <= 0:
                raise OKXStreamError("Timed out waiting for OKX subscription acknowledgements")
            try:
                raw = await asyncio.wait_for(websocket.recv(), timeout=remaining)
            except TimeoutError as exc:
                raise OKXStreamError(
                    "Timed out waiting for OKX subscription acknowledgements"
                ) from exc
            message = self._decode(raw)
            if message.get("event") == "error":
                raise OKXStreamError("OKX rejected a public market-data subscription")
            if message.get("event") == "subscribe":
                arg = message.get("arg")
                if not isinstance(arg, dict):
                    raise OKXStreamError("Malformed OKX subscription acknowledgement")
                key = (arg.get("channel"), arg.get("instId"))
                if key not in expected or key in acknowledged:
                    raise OKXStreamError("Unexpected or duplicate OKX subscription acknowledgement")
                acknowledged.add(key)
            elif message.get("event") in {"unsubscribe", "login"}:
                raise OKXStreamError("Unexpected OKX control event during subscription")
            else:
                raise OKXStreamError("Market data arrived before subscription acknowledgements")

        self.book_channel_acknowledged = True
        self.trade_channel_acknowledged = True
        self.state = OKXStreamState.AWAITING_BOOK_SNAPSHOT
        loop = asyncio.get_running_loop()
        last_frame = loop.time()
        last_book_event = last_frame
        last_trade_event = last_frame
        awaiting_pong = False
        pong_deadline: float | None = None
        while True:
            now = loop.time()
            book_idle_remaining = self.book_idle_timeout - (now - last_book_event)
            trade_idle_remaining = self.trade_idle_timeout - (now - last_trade_event)
            if book_idle_remaining <= 0:
                self._invalidate_health_duration()
                raise OKXStreamError("OKX books channel exceeded its market-data idle deadline")
            if trade_idle_remaining <= 0:
                self._invalidate_health_duration()
                raise OKXStreamError("OKX trades channel exceeded its market-data idle deadline")
            idle_remaining = min(book_idle_remaining, trade_idle_remaining)
            if awaiting_pong:
                assert pong_deadline is not None
                heartbeat_remaining = pong_deadline - now
                if heartbeat_remaining <= 0:
                    raise OKXStreamError("OKX application heartbeat pong timed out")
            else:
                heartbeat_remaining = max(
                    0.001, self.heartbeat_interval - (now - last_frame)
                )
            timeout = min(heartbeat_remaining, idle_remaining)
            try:
                raw = await asyncio.wait_for(websocket.recv(), timeout=timeout)
            except TimeoutError:
                timed_out_at = loop.time()
                if timed_out_at - last_book_event >= self.book_idle_timeout:
                    self._invalidate_health_duration()
                    raise OKXStreamError("OKX books channel exceeded its market-data idle deadline")
                if timed_out_at - last_trade_event >= self.trade_idle_timeout:
                    self._invalidate_health_duration()
                    raise OKXStreamError("OKX trades channel exceeded its market-data idle deadline")
                if awaiting_pong:
                    raise OKXStreamError("OKX application heartbeat pong timed out")
                await websocket.send("ping")
                awaiting_pong = True
                pong_deadline = loop.time() + self.pong_timeout
                continue
            last_frame = loop.time()
            if isinstance(raw, str) and raw.strip().lower() == "pong":
                if not awaiting_pong:
                    raise OKXStreamError("Unexpected OKX application heartbeat pong")
                awaiting_pong = False
                pong_deadline = None
                continue
            message = self._decode(raw)
            if message.get("event") == "error":
                raise OKXStreamError("OKX reported a WebSocket protocol error")
            if "event" in message:
                raise OKXStreamError("Unexpected OKX control event after subscription")
            arg = message.get("arg")
            if not isinstance(arg, dict):
                raise OKXStreamError("Market-data message is missing channel identity")
            channel = arg.get("channel")
            received_at = datetime.now(UTC)
            if channel == self.adapter.BOOK_CHANNEL:
                try:
                    observation = self.adapter.apply_book_message(message, received_at=received_at)
                except (OKXProtocolError, OKXSequenceError):
                    self._invalidate_health_duration()
                    raise
                if observation is not None:
                    last_book_event = loop.time()
                    self.book_healthy = True
                    if self.trade_healthy and self._healthy_since is None:
                        self._healthy_since = loop.time()
                    self.state = OKXStreamState.LIVE
                    if self.on_book is not None:
                        await self._dispatch_callback(self.on_book, observation, "books")
            elif channel == self.adapter.TRADE_CHANNEL:
                try:
                    observation = self.adapter.parse_trade_message(message, received_at=received_at)
                except OKXProtocolError:
                    self._invalidate_health_duration()
                    raise
                last_trade_event = loop.time()
                self.trade_healthy = True
                if self.book_healthy and self._healthy_since is None:
                    self._healthy_since = loop.time()
                if self.on_trade is not None:
                    await self._dispatch_callback(self.on_trade, observation, "trades")
            else:
                raise OKXStreamError("Unexpected OKX market-data channel")

    async def _dispatch_callback(
        self,
        callback: Callable[[Any], Awaitable[None]],
        observation: Any,
        channel: str,
    ) -> None:
        """Bound downstream processing so a stalled consumer cannot freeze socket liveness."""
        try:
            await asyncio.wait_for(callback(observation), timeout=self.callback_timeout)
        except TimeoutError as exc:
            raise OKXStreamError(
                f"OKX {channel} callback exceeded its processing deadline"
            ) from exc
        except Exception as exc:
            raise OKXStreamError(
                f"OKX {channel} callback failed"
            ) from exc

    @staticmethod
    def _decode(raw: str | bytes) -> dict[str, Any]:
        try:
            if isinstance(raw, bytes):
                raw = raw.decode("utf-8")
            value = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError, TypeError) as exc:
            raise OKXStreamError("Malformed OKX WebSocket JSON frame") from exc
        if not isinstance(value, dict):
            raise OKXStreamError("OKX WebSocket frame must contain a JSON object")
        return value

    def _invalidate_health_duration(self) -> None:
        """A channel liveness breach disqualifies this session from resetting backoff."""
        self._healthy_since = None
        self._last_healthy_duration = 0.0

    def _invalidate_session(self) -> None:
        if self._healthy_since is not None:
            try:
                self._last_healthy_duration = max(
                    0.0, asyncio.get_running_loop().time() - self._healthy_since
                )
            except RuntimeError:
                self._last_healthy_duration = 0.0
            self._healthy_since = None
        self.adapter.reset_book_state()
        self.book_healthy = False
        self.trade_healthy = False
        self.book_channel_acknowledged = False
        self.trade_channel_acknowledged = False
