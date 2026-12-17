"""Public BTC market-data client using Binance's unauthenticated market-data API."""
from __future__ import annotations

import asyncio
import random
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx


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
        self, symbol: str = "BTCUSDT", interval: str = "1d", limit: int = 365
    ) -> list[dict[str, Any]]:
        if interval not in self.INTERVALS:
            raise ValueError(f"Unsupported Binance kline interval: {interval}")
        if not symbol or len(symbol) > 20:
            raise ValueError("Invalid market symbol")
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        params = {"symbol": symbol.upper(), "interval": interval, "limit": limit}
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
        if not isinstance(raw, list):
            raise ValueError("Unexpected Binance klines response")
        candles = []
        for item in raw:
            if not isinstance(item, list) or len(item) < 7:
                raise ValueError("Malformed Binance kline row")
            candles.append({
                "symbol": symbol.upper(),
                "interval": interval,
                "open_time": datetime.fromtimestamp(int(item[0]) / 1000, tz=UTC),
                "close_time": datetime.fromtimestamp(int(item[6]) / 1000, tz=UTC),
                "open": Decimal(str(item[1])),
                "high": Decimal(str(item[2])),
                "low": Decimal(str(item[3])),
                "close": Decimal(str(item[4])),
                "volume": Decimal(str(item[5])),
                "quote_volume": Decimal(str(item[7])) if len(item) > 7 else None,
                "trades": int(item[8]) if len(item) > 8 else None,
                "source": "binance_spot_public",
            })
        return candles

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
        return {
            "lastUpdateId": int(raw.get("lastUpdateId", 0)),
            "bids": raw["bids"],
            "asks": raw["asks"],
        }
