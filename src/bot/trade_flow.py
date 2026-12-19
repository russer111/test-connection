"""Read-only Binance Spot aggregate-trade stream normalization and flow metrics."""
from __future__ import annotations

import json
import logging
import time
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import websockets

logger = logging.getLogger(__name__)


class TradeStreamError(RuntimeError):
    """Raised when the public aggregate-trade stream cannot be consumed safely."""


@dataclass(frozen=True, slots=True)
class AggregateTrade:
    symbol: str
    aggregate_trade_id: int
    price: Decimal
    quantity: Decimal
    quote_quantity: Decimal
    trade_time: datetime
    event_time: datetime
    buyer_is_maker: bool
    source: str = "binance_spot_aggtrade"

    @property
    def aggressor_side(self) -> str:
        # Binance m=true means buyer was maker, so seller was the aggressor.
        return "sell" if self.buyer_is_maker else "buy"

    @property
    def signed_quote_quantity(self) -> Decimal:
        return -self.quote_quantity if self.buyer_is_maker else self.quote_quantity


def _positive_decimal(value: Any, field: str) -> Decimal:
    try:
        parsed = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"Invalid aggregate-trade {field}") from exc
    if not parsed.is_finite() or parsed <= 0:
        raise ValueError(f"Invalid aggregate-trade {field}")
    return parsed


def _event_datetime(value: Any, field: str) -> datetime:
    # Binance JSON encodes event/trade timestamps as integer milliseconds.
    # Reject strings and floats rather than silently coercing/truncating them.
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"Invalid aggregate-trade {field}")
    try:
        return datetime.fromtimestamp(value / 1000, tz=UTC)
    except (OverflowError, OSError, ValueError) as exc:
        raise ValueError(f"Invalid aggregate-trade {field}") from exc


def normalize_aggregate_trade(payload: dict[str, Any], expected_symbol: str | None = None) -> AggregateTrade:
    """Validate Binance aggTrade payload; never infer aggressor side from price movement."""
    if not isinstance(payload, dict) or payload.get("e") != "aggTrade":
        raise ValueError("Unexpected Binance aggregate-trade event")
    symbol = str(payload.get("s", "")).upper()
    if not symbol.isalnum() or len(symbol) > 20:
        raise ValueError("Invalid aggregate-trade symbol")
    if expected_symbol and symbol != expected_symbol.upper():
        raise ValueError("Aggregate-trade symbol mismatch")
    trade_id = payload.get("a")
    # Binance JSON encodes aggregate IDs as integers. Never coerce floats or
    # strings: int(1.5) would silently truncate and corrupt deduplication.
    if isinstance(trade_id, bool) or not isinstance(trade_id, int) or trade_id < 0:
        raise ValueError("Invalid aggregate-trade ID")
    buyer_is_maker = payload.get("m")
    if not isinstance(buyer_is_maker, bool):
        raise ValueError("Invalid aggregate-trade maker flag")
    price = _positive_decimal(payload.get("p"), "price")
    quantity = _positive_decimal(payload.get("q"), "quantity")
    return AggregateTrade(
        symbol=symbol,
        aggregate_trade_id=trade_id,
        price=price,
        quantity=quantity,
        quote_quantity=price * quantity,
        trade_time=_event_datetime(payload.get("T"), "trade time"),
        event_time=_event_datetime(payload.get("E"), "event time"),
        buyer_is_maker=buyer_is_maker,
    )


class TradeFlowWindow:
    """Bounded event-time window for observed aggressor flow; gaps remain explicit."""

    def __init__(
        self,
        window_seconds: int = 300,
        max_events: int = 100_000,
    ) -> None:
        if isinstance(window_seconds, bool) or not isinstance(window_seconds, int) or window_seconds < 1:
            raise ValueError("window_seconds must be a positive integer")
        if isinstance(max_events, bool) or not isinstance(max_events, int) or max_events < 1:
            raise ValueError("max_events must be a positive integer")
        self.window_seconds = window_seconds
        self.max_events = max_events
        self._events: deque[AggregateTrade] = deque()
        self._last_id: int | None = None
        # Anomalies are retained only while they overlap the rolling event-time
        # window. A historical gap must not poison collector health forever.
        self._gap_times: deque[datetime] = deque()
        self._dropped_times: deque[datetime] = deque()
        self._out_of_order_times: deque[datetime] = deque()
        self._duplicate_count = 0

    def add(self, trade: AggregateTrade) -> str:
        if self._events and trade.trade_time < self._events[-1].trade_time:
            self._out_of_order_times.append(self._events[-1].trade_time)
            self._prune(self._events[-1].trade_time)
            return "out_of_order"

        # Expire old samples and anomalies before comparing IDs. If the
        # previous sample is outside the window, this event starts a new
        # in-window baseline rather than creating a permanent false gap.
        self._prune(trade.trade_time)
        if self._events:
            last_id = self._events[-1].aggregate_trade_id
            if trade.aggregate_trade_id <= last_id:
                self._duplicate_count += 1
                return "duplicate"
            if trade.aggregate_trade_id != last_id + 1:
                self._gap_times.append(trade.trade_time)

        self._events.append(trade)
        if len(self._events) > self.max_events:
            dropped = self._events.popleft()
            self._dropped_times.append(dropped.trade_time)
        self._prune(trade.trade_time)
        return "accepted"

    def _prune(self, latest: datetime) -> None:
        cutoff = latest.timestamp() - self.window_seconds
        while self._events and self._events[0].trade_time.timestamp() < cutoff:
            self._events.popleft()
        for anomalies in (self._gap_times, self._dropped_times, self._out_of_order_times):
            while anomalies and anomalies[0].timestamp() < cutoff:
                anomalies.popleft()
        self._last_id = self._events[-1].aggregate_trade_id if self._events else None

    def snapshot(self) -> dict[str, Any]:
        if not self._events:
            return {
                "window_seconds": self.window_seconds,
                "trade_count": 0,
                "buy_quote_volume": "0",
                "sell_quote_volume": "0",
                "cvd_quote": "0",
                "coverage": "unknown",
                "gap_count": len(self._gap_times),
                "duplicate_count": self._duplicate_count,
                "dropped_count": len(self._dropped_times),
                "out_of_order_count": len(self._out_of_order_times),
                "last_aggregate_trade_id": None,
            }
        buy = sum((item.quote_quantity for item in self._events if not item.buyer_is_maker), Decimal("0"))
        sell = sum((item.quote_quantity for item in self._events if item.buyer_is_maker), Decimal("0"))
        if self._gap_times or self._dropped_times or self._out_of_order_times:
            coverage = "incomplete"
        elif len(self._events) < 2:
            coverage = "warming_up"
        else:
            coverage = "observed_contiguous"
        return {
            "window_seconds": self.window_seconds,
            "trade_count": len(self._events),
            "buy_quote_volume": str(buy),
            "sell_quote_volume": str(sell),
            "cvd_quote": str(buy - sell),
            "coverage": coverage,
            "gap_count": len(self._gap_times),
            "duplicate_count": self._duplicate_count,
            "dropped_count": len(self._dropped_times),
            "out_of_order_count": len(self._out_of_order_times),
            "last_aggregate_trade_id": self._last_id,
            "oldest_trade_time": self._events[0].trade_time.isoformat(),
            "newest_trade_time": self._events[-1].trade_time.isoformat(),
        }

class BinanceAggregateTradeStream:
    """Consume public Spot aggTrade events; this class cannot place orders."""

    WS_BASE = "wss://stream.binance.com:9443/ws"

    def __init__(
        self,
        *,
        ws_base: str = WS_BASE,
        max_event_age_seconds: float = 5.0,
        max_future_skew_seconds: float = 2.0,
        max_trade_event_delay_seconds: float = 10.0,
    ) -> None:
        if max_event_age_seconds <= 0 or max_future_skew_seconds < 0 or max_trade_event_delay_seconds < 0:
            raise ValueError("Invalid aggregate-trade freshness limits")
        self.ws_base = ws_base.rstrip("/")
        self.max_event_age_seconds = max_event_age_seconds
        self.max_future_skew_seconds = max_future_skew_seconds
        self.max_trade_event_delay_seconds = max_trade_event_delay_seconds

    def _validate_freshness(self, trade: AggregateTrade, *, now: float | None = None) -> None:
        current = time.time() if now is None else now
        event_ts = trade.event_time.timestamp()
        trade_ts = trade.trade_time.timestamp()
        event_age = current - event_ts
        if event_age > self.max_event_age_seconds:
            raise TradeStreamError("Stale Binance aggregate-trade event")
        if event_age < -self.max_future_skew_seconds:
            raise TradeStreamError("Future-dated Binance aggregate-trade event")
        if trade_ts - event_ts > self.max_future_skew_seconds:
            raise TradeStreamError("Trade timestamp is ahead of its event timestamp")
        if event_ts - trade_ts > self.max_trade_event_delay_seconds:
            raise TradeStreamError("Aggregate-trade event delay exceeds limit")

    async def run_once(
        self,
        symbol: str,
        on_trade: Callable[[AggregateTrade], Awaitable[None]],
    ) -> None:
        market = symbol.upper()
        if not market.isalnum() or not 5 <= len(market) <= 20:
            raise ValueError("Invalid Binance Spot symbol")
        uri = f"{self.ws_base}/{market.lower()}@aggTrade"
        logger.info("Aggregate-trade WebSocket connecting symbol=%s stream=aggTrade", market)
        async with websockets.connect(
            uri, ping_interval=20, ping_timeout=60, close_timeout=5, max_queue=10000
        ) as websocket:
            received = 0
            logger.info("Aggregate-trade WebSocket connected symbol=%s", market)
            async for raw in websocket:
                try:
                    payload = json.loads(raw)
                    trade = normalize_aggregate_trade(payload, expected_symbol=market)
                    self._validate_freshness(trade)
                except (json.JSONDecodeError, ValueError, TradeStreamError) as exc:
                    raise TradeStreamError("Invalid Binance aggregate-trade payload") from exc
                await on_trade(trade)
                received += 1
                if received == 1 or received % 1000 == 0:
                    logger.info(
                        "Aggregate-trade events delivered symbol=%s received=%d last_aggregate_trade_id=%d",
                        market, received, trade.aggregate_trade_id,
                    )
            logger.warning(
                "Aggregate-trade WebSocket ended symbol=%s delivered_events=%d", market, received
            )
