"""Read-only THORChain Midgard and THORNode API client."""
from __future__ import annotations

import asyncio
import random
from typing import Any

import httpx


class ThorchainClient:
    """Small async client for public, read-only THORChain endpoints.

    Amounts passed to quote_swap are integer base units (1e8), not floats.
    This client never constructs, signs, or broadcasts transactions.
    """

    def __init__(
        self,
        midgard_base_url: str = "https://midgard.thorchain.network/v2",
        thornode_base_url: str = "https://thornode.ninerealms.com",
        timeout_seconds: float = 10.0,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.midgard_base_url = midgard_base_url.rstrip("/")
        self.thornode_base_url = thornode_base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self._client = client

    async def _get_json(self, url: str, params: dict[str, Any] | None = None) -> Any:
        async def request(client: httpx.AsyncClient) -> Any:
            for attempt in range(3):
                try:
                    response = await client.get(url, params=params)
                except httpx.TransportError:
                    if attempt == 2:
                        raise
                    await asyncio.sleep(0.25 * (2 ** attempt) + random.uniform(0, 0.1))
                    continue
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
            raise RuntimeError("THORChain retry loop exhausted")

        if self._client is not None:
            return await request(self._client)
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            return await request(client)

    async def get_pools(self, status: str = "available") -> list[dict[str, Any]]:
        """Return Midgard pool metadata for the requested status."""
        data = await self._get_json(f"{self.midgard_base_url}/pools", {"status": status})
        if not isinstance(data, list):
            raise ValueError("Unexpected Midgard pools response")
        return data

    async def get_pool_depth_history(
        self, pool: str, interval: str = "day", count: int = 90
    ) -> dict[str, Any]:
        """Return historical pool depth/price buckets from Midgard."""
        if not pool or len(pool) > 100:
            raise ValueError("Invalid THORChain pool identifier")
        if interval not in {"5min", "hour", "day", "week", "month", "quarter", "year"}:
            raise ValueError("Unsupported Midgard history interval")
        if not 1 <= count <= 400:
            raise ValueError("count must be between 1 and 400")
        data = await self._get_json(
            f"{self.midgard_base_url}/history/depths/{pool}",
            {"interval": interval, "count": count},
        )
        if not isinstance(data, dict) or not isinstance(data.get("intervals", []), list):
            raise ValueError("Unexpected Midgard pool history response")
        return data

    async def quote_swap(
        self,
        from_asset: str,
        to_asset: str,
        amount_base_units: int,
        destination: str | None = None,
        streaming_interval: int | None = None,
        streaming_quantity: int | None = None,
    ) -> dict[str, Any]:
        """Get a fresh THORNode swap quote; does not execute the swap."""
        if type(amount_base_units) is not int or amount_base_units <= 0:
            raise ValueError("amount_base_units must be a positive integer")
        if any(
            not isinstance(value, str) or not value.strip()
            for value in (from_asset, to_asset)
        ):
            raise ValueError("from_asset and to_asset are required")
        if destination is not None and (
            not isinstance(destination, str) or not destination.strip()
        ):
            raise ValueError("destination must be a non-empty string when provided")
        if streaming_interval is not None and (
            type(streaming_interval) is not int or streaming_interval <= 0
        ):
            raise ValueError("streaming_interval must be a positive integer")
        if streaming_quantity is not None and (
            type(streaming_quantity) is not int or streaming_quantity < 0
        ):
            raise ValueError("streaming_quantity must be a non-negative integer")
        params: dict[str, Any] = {
            "from_asset": from_asset,
            "to_asset": to_asset,
            "amount": amount_base_units,
        }
        # A destination is needed to construct a transaction memo, not to
        # obtain a read-only indicative quote for signal research.
        if destination is not None:
            params["destination"] = destination
        if streaming_interval is not None:
            params["streaming_interval"] = streaming_interval
        if streaming_quantity is not None:
            params["streaming_quantity"] = streaming_quantity
        data = await self._get_json(f"{self.thornode_base_url}/thorchain/quote/swap", params)
        if not isinstance(data, dict):
            raise ValueError("Unexpected THORNode quote response")
        return data
