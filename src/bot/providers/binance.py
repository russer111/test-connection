"""Public BTC market-data client using Binance's unauthenticated market-data API."""
from __future__ import annotations

import asyncio
import random
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

import httpx


_FIXED_INTERVALS = {
    "1m": timedelta(minutes=1),
    "5m": timedelta(minutes=5),
    "15m": timedelta(minutes=15),
    "30m": timedelta(minutes=30),
    "1h": timedelta(hours=1),
    "4h": timedelta(hours=4),
    "1d": timedelta(days=1),
    "1w": timedelta(weeks=1),
}


def _next_kline_open(open_time: datetime, interval: str) -> datetime:
    if interval == "1M":
        year = open_time.year + (1 if open_time.month == 12 else 0)
        month = 1 if open_time.month == 12 else open_time.month + 1
        return open_time.replace(year=year, month=month, day=1)
    return open_time + _FIXED_INTERVALS[interval]


def _parse_nonnegative_decimal(value: Any, field: str) -> Decimal:
    try:
        parsed = Decimal(str(value))
    except Exception as exc:
        raise ValueError(f"Invalid Binance kline {field}") from exc
    if not parsed.is_finite() or parsed < 0:
        raise ValueError(f"Invalid Binance kline {field}")
    return parsed


def analyze_kline_continuity(
    candles: list[dict[str, Any]], previous_candle: Any | None = None
) -> dict[str, int | str]:
    """Describe gaps within a batch and across its persisted-candle boundary."""
    gaps = 0
    for previous, current in zip(candles, candles[1:]):
        if previous["interval"] != current["interval"]:
            raise ValueError("Binance kline intervals are inconsistent")
        expected = _next_kline_open(previous["open_time"], previous["interval"])
        if current["open_time"] < expected:
            raise ValueError("Binance klines overlap or are out of order")
        if current["open_time"] > expected:
            gaps += 1

    if candles and previous_candle is not None:
        previous_open = (
            previous_candle["open_time"]
            if isinstance(previous_candle, dict)
            else previous_candle.open_time
        )
        previous_interval = (
            previous_candle["interval"]
            if isinstance(previous_candle, dict)
            else previous_candle.interval
        )
        first = candles[0]
        if previous_interval != first["interval"]:
            raise ValueError("Persisted Binance kline interval does not match fetched data")
        if previous_open.tzinfo is None:
            # SQLite may return timezone-naive values for a UTC DateTime column.
            previous_open = previous_open.replace(tzinfo=UTC)
        else:
            previous_open = previous_open.astimezone(UTC)
        latest_fetched_open = candles[-1]["open_time"]
        if previous_open > latest_fetched_open:
            raise ValueError("Fetched Binance klines are older than persisted data")
        first_open = first["open_time"]
        if previous_open < first_open:
            expected = _next_kline_open(previous_open, previous_interval)
            if first_open < expected:
                raise ValueError("Fetched Binance klines overlap persisted candle interval")
            if first_open > expected:
                gaps += 1

    return {"coverage": "incomplete" if gaps else "contiguous", "gap_count": gaps}


class BinanceMarketDataClient:
    """Read-only public klines client; no API key or trading permission is used."""

    BASE_URL = "https://data-api.binance.vision/api/v3"
    INTERVALS = {"1m", "5m", "15m", "30m", "1h", "4h", "1d", "1w", "1M"}

    def __init__(
        self,
        base_url: str = BASE_URL,
        timeout_seconds: float = 12.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._client = client

    async def get_klines(
        self,
        symbol: str = "BTCUSDT",
        interval: str = "1d",
        limit: int = 365,
        *,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
    ) -> list[dict[str, Any]]:
        if interval not in self.INTERVALS:
            raise ValueError(f"Unsupported Binance kline interval: {interval}")
        if not symbol or len(symbol) > 20:
            raise ValueError("Invalid market symbol")
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        if (start_time is None) != (end_time is None):
            raise ValueError("start_time and end_time must be provided together")
        params = {"symbol": symbol.upper(), "interval": interval, "limit": limit}
        if start_time is not None and end_time is not None:
            if (
                start_time.tzinfo is None or start_time.utcoffset() is None
                or end_time.tzinfo is None or end_time.utcoffset() is None
            ):
                raise ValueError("kline range timestamps must be timezone-aware")
            start_utc = start_time.astimezone(UTC)
            end_utc = end_time.astimezone(UTC)
            if start_utc > end_utc:
                raise ValueError("start_time must not be after end_time")
            params["startTime"] = int(start_utc.timestamp() * 1000)
            params["endTime"] = int(end_utc.timestamp() * 1000)
        async def fetch(client: httpx.AsyncClient) -> Any:
            for attempt in range(3):
                try:
                    response = await client.get(f"{self.base_url}/klines", params=params)
                    if response.status_code == 429 or response.status_code >= 500:
                        if attempt == 2:
                            response.raise_for_status()
                        retry_after = response.headers.get("Retry-After")
                        try:
                            delay = min(5.0, float(retry_after)) if retry_after else 0.25 * (2 ** attempt)
                        except ValueError:
                            delay = 0.25 * (2 ** attempt)
                        await asyncio.sleep(delay + random.uniform(0, 0.1))
                        continue
                    response.raise_for_status()
                    return response.json()
                except httpx.TransportError:
                    if attempt == 2:
                        raise
                    await asyncio.sleep(0.25 * (2 ** attempt) + random.uniform(0, 0.1))
            raise RuntimeError("Binance retry loop exhausted")

        if self._client is not None:
            raw = await fetch(self._client)
        else:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                raw = await fetch(client)
        if not isinstance(raw, list) or len(raw) > limit:
            raise ValueError("Unexpected Binance klines response")
        candles = []
        previous_open: datetime | None = None
        for item in raw:
            if not isinstance(item, list) or len(item) < 7:
                raise ValueError("Malformed Binance kline row")
            try:
                open_ms, close_ms = item[0], item[6]
                if (
                    isinstance(open_ms, bool) or isinstance(close_ms, bool)
                    or int(open_ms) != float(open_ms)
                    or int(close_ms) != float(close_ms)
                    or int(open_ms) < 0 or int(close_ms) < 0
                ):
                    raise ValueError
                open_time = datetime.fromtimestamp(int(open_ms) / 1000, tz=UTC)
                close_time = datetime.fromtimestamp(int(close_ms) / 1000, tz=UTC)
            except (TypeError, ValueError, OverflowError, OSError) as exc:
                raise ValueError("Invalid Binance kline timestamps") from exc
            if open_time != open_time.replace(second=0, microsecond=0):
                raise ValueError("Binance kline open time is not minute-aligned")
            if interval == "1M":
                aligned = open_time.day == 1 and open_time.hour == 0 and open_time.minute == 0
            elif interval == "1w":
                aligned = open_time.weekday() == 0 and open_time.hour == 0 and open_time.minute == 0
            else:
                duration_ms = int(_FIXED_INTERVALS[interval].total_seconds() * 1000)
                aligned = int(open_ms) % duration_ms == 0
            if not aligned:
                raise ValueError("Binance kline open time is not interval-aligned")
            expected_close = _next_kline_open(open_time, interval) - timedelta(milliseconds=1)
            if close_time != expected_close:
                raise ValueError("Binance kline close time does not match interval")
            if previous_open is not None and open_time <= previous_open:
                raise ValueError("Binance klines are duplicated or out of order")
            previous_open = open_time
            open_price = _parse_nonnegative_decimal(item[1], "open")
            high = _parse_nonnegative_decimal(item[2], "high")
            low = _parse_nonnegative_decimal(item[3], "low")
            close = _parse_nonnegative_decimal(item[4], "close")
            volume = _parse_nonnegative_decimal(item[5], "volume")
            if min(open_price, high, low, close) <= 0 or high < max(open_price, close) or low > min(open_price, close) or high < low:
                raise ValueError("Binance kline OHLC values are inconsistent")
            quote_volume = _parse_nonnegative_decimal(item[7], "quote volume") if len(item) > 7 else None
            trades = None
            if len(item) > 8:
                raw_trades = item[8]
                try:
                    trades = int(raw_trades)
                except (TypeError, ValueError, OverflowError) as exc:
                    raise ValueError("Invalid Binance kline trade count") from exc
                if isinstance(raw_trades, bool) or trades < 0 or trades != float(raw_trades):
                    raise ValueError("Invalid Binance kline trade count")
            candles.append({
                "symbol": symbol.upper(),
                "interval": interval,
                "open_time": open_time,
                "close_time": close_time,
                "open": open_price,
                "high": high,
                "low": low,
                "close": close,
                "volume": volume,
                "quote_volume": quote_volume,
                "trades": trades,
                "source": "binance_spot_public",
            })
        return candles


    async def get_aggregate_trades(
        self, symbol: str = "BTCUSDT", from_id: int = 0, limit: int = 1000
    ) -> list[dict[str, Any]]:
        """Fetch a bounded page of public Spot aggregate trades from an inclusive ID."""
        if not symbol or len(symbol) > 20 or not symbol.isalnum():
            raise ValueError("Invalid market symbol")
        if type(from_id) is not int or from_id < 0:
            raise ValueError("from_id must be a non-negative integer")
        if type(limit) is not int or not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        params = {"symbol": symbol.upper(), "fromId": from_id, "limit": limit}

        async def fetch(client: httpx.AsyncClient) -> Any:
            for attempt in range(3):
                try:
                    response = await client.get(f"{self.base_url}/aggTrades", params=params)
                    if response.status_code == 429 or response.status_code >= 500:
                        if attempt == 2:
                            response.raise_for_status()
                        retry_after = response.headers.get("Retry-After")
                        try:
                            delay = min(5.0, float(retry_after)) if retry_after else 0.25 * (2 ** attempt)
                        except ValueError:
                            delay = 0.25 * (2 ** attempt)
                        await asyncio.sleep(delay + random.uniform(0, 0.1))
                        continue
                    response.raise_for_status()
                    return response.json()
                except httpx.TransportError:
                    if attempt == 2:
                        raise
                    await asyncio.sleep(0.25 * (2 ** attempt) + random.uniform(0, 0.1))
            raise RuntimeError("Binance aggregate-trade retry loop exhausted")

        if self._client is not None:
            raw = await fetch(self._client)
        else:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                raw = await fetch(client)
        if not isinstance(raw, list) or len(raw) > limit:
            raise ValueError("Unexpected Binance aggregate-trade response")
        previous_id: int | None = None
        for item in raw:
            if not isinstance(item, dict):
                raise ValueError("Malformed Binance aggregate-trade row")
            trade_id = item.get("a")
            trade_time = item.get("T")
            if type(trade_id) is not int or trade_id < 0:
                raise ValueError("Invalid Binance aggregate-trade ID")
            if type(trade_time) is not int or trade_time < 0:
                raise ValueError("Invalid Binance aggregate-trade timestamp")
            if not isinstance(item.get("m"), bool):
                raise ValueError("Invalid Binance aggregate-trade maker flag")
            if previous_id is not None and trade_id != previous_id + 1:
                raise ValueError("Binance aggregate-trade page has an ID gap")
            previous_id = trade_id
        if raw and raw[0]["a"] != from_id:
            raise ValueError("Binance aggregate-trade page does not start at requested ID")
        return raw

    async def get_order_book(self, symbol: str = "BTCUSDT", limit: int = 1000) -> dict[str, Any]:
        """Fetch a public Spot order-book snapshot; this is not a synchronised live book."""
        if not symbol or len(symbol) > 20 or not symbol.isalnum():
            raise ValueError("Invalid market symbol")
        if limit not in {5, 10, 20, 50, 100, 500, 1000, 5000}:
            raise ValueError("Unsupported order-book depth limit")
        params = {"symbol": symbol.upper(), "limit": limit}

        async def fetch(client: httpx.AsyncClient) -> Any:
            for attempt in range(3):
                try:
                    response = await client.get(f"{self.base_url}/depth", params=params)
                    if response.status_code == 429 or response.status_code >= 500:
                        if attempt == 2:
                            response.raise_for_status()
                        retry_after = response.headers.get("Retry-After")
                        try:
                            delay = min(5.0, float(retry_after)) if retry_after else 0.25 * (2 ** attempt)
                        except ValueError:
                            delay = 0.25 * (2 ** attempt)
                        await asyncio.sleep(delay + random.uniform(0, 0.1))
                        continue
                    response.raise_for_status()
                    return response.json()
                except httpx.TransportError:
                    if attempt == 2:
                        raise
                    await asyncio.sleep(0.25 * (2 ** attempt) + random.uniform(0, 0.1))
            raise RuntimeError("Binance order-book retry loop exhausted")

        if self._client is not None:
            raw = await fetch(self._client)
        else:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                raw = await fetch(client)
        if not isinstance(raw, dict) or not isinstance(raw.get("bids"), list) or not isinstance(raw.get("asks"), list):
            raise ValueError("Unexpected Binance order-book response")
        raw_update_id = raw.get("lastUpdateId")
        if type(raw_update_id) is not int or raw_update_id < 0:
            raise ValueError("Invalid Binance order-book snapshot update ID")
        return {
            "lastUpdateId": raw_update_id,
            "bids": raw["bids"],
            "asks": raw["asks"],
        }
