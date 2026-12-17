"""Read-only DeFiLlama stablecoin price client."""
from __future__ import annotations

import asyncio
import random
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx


class DefiLlamaStablecoinClient:
    """Fetch current USD-pegged stablecoin quotes; never treats missing quotes as zero."""

    BASE_URL = "https://stablecoins.llama.fi"

    def __init__(
        self,
        base_url: str = BASE_URL,
        timeout_seconds: float = 12.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._client = client

    @staticmethod
    def parse_prices(
        payload: Any,
        symbols: list[str],
        observed_at: datetime | None = None,
    ) -> list[dict[str, Any]]:
        if not isinstance(payload, dict) or not isinstance(payload.get("peggedAssets"), list):
            raise ValueError("Unexpected DeFiLlama stablecoins response")
        requested = {symbol.strip().upper() for symbol in symbols if symbol.strip()}
        if not requested:
            raise ValueError("At least one monitored stablecoin symbol is required")
        found: dict[str, dict[str, Any]] = {}
        for item in payload["peggedAssets"]:
            if not isinstance(item, dict):
                continue
            symbol = str(item.get("symbol", "")).upper()
            peg_type = str(item.get("pegType", "")).upper()
            if symbol not in requested or peg_type != "USD":
                continue
            if symbol in found:
                raise ValueError(f"Ambiguous duplicate DeFiLlama symbol: {symbol}")
            raw_price = item.get("price")
            if raw_price is None:
                continue
            try:
                price = Decimal(str(raw_price))
            except (InvalidOperation, ValueError) as exc:
                raise ValueError(f"Invalid stablecoin price for {symbol}") from exc
            if not price.is_finite() or price <= 0:
                raise ValueError(f"Non-positive stablecoin price for {symbol}")
            found[symbol] = {
                "symbol": symbol,
                "name": str(item.get("name") or symbol)[:120],
                "price_usd": price,
                "observed_at": observed_at or datetime.now(UTC),
                "source": "defillama_stablecoins",
            }
        return [found[symbol] for symbol in sorted(found)]

    async def get_prices(self, symbols: list[str]) -> list[dict[str, Any]]:
        params = {"includePrices": "true"}

        async def fetch(client: httpx.AsyncClient) -> Any:
            for attempt in range(3):
                try:
                    response = await client.get(
                        f"{self.base_url}/stablecoins",
                        params=params,
                    )
                except httpx.TransportError:
                    if attempt == 2:
                        raise
                    await asyncio.sleep(0.25 * (2**attempt) + random.uniform(0, 0.1))
                    continue
                if response.status_code == 429 or response.status_code >= 500:
                    if attempt == 2:
                        response.raise_for_status()
                    retry_after = response.headers.get("Retry-After")
                    try:
                        delay = min(5.0, float(retry_after)) if retry_after else 0.25 * (2**attempt)
                    except ValueError:
                        delay = 0.25 * (2**attempt)
                    await asyncio.sleep(delay + random.uniform(0, 0.1))
                    continue
                response.raise_for_status()
                return response.json()
            raise RuntimeError("DeFiLlama retry loop exhausted")

        if self._client is not None:
            payload = await fetch(self._client)
        else:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                payload = await fetch(client)
        return self.parse_prices(payload, symbols)
