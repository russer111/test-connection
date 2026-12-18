"""Read-only CoinGecko market catalogue adapter with bounded caching and stale fallback."""
from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime
from typing import Any

import httpx


class CoinGeckoMarketDataClient:
    """Public CoinGecko API client. No key, wallet, or trading permission is used."""

    BASE_URL = "https://api.coingecko.com/api/v3"

    def __init__(
        self,
        base_url: str = BASE_URL,
        timeout_seconds: float = 12.0,
        cache_ttl_seconds: int = 30,
        client: httpx.AsyncClient | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_seconds = timeout_seconds
        self.cache_ttl_seconds = max(5, cache_ttl_seconds)
        self._client = client
        self._cache: dict[str, tuple[float, float, list[dict[str, Any]], str]] = {}
        self._lock = asyncio.Lock()

    async def _get_json(self, path: str, params: dict[str, Any]) -> Any:
        async def request(client: httpx.AsyncClient) -> Any:
            response = await client.get(f"{self.base_url}/{path.lstrip('/')}", params=params)
            response.raise_for_status()
            return response.json()

        if self._client is not None:
            return await request(self._client)
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            return await request(client)

    async def _cached(self, key: str, loader) -> dict[str, Any]:
        async with self._lock:
            now = time.monotonic()
            cached = self._cache.get(key)
            if cached and cached[1] > now:
                return {
                    "data": cached[2],
                    "status": "cached",
                    "stale": False,
                    "age_seconds": max(0, int(now - cached[0])),
                    "observed_at": cached[3],
                }
            try:
                data = await loader()
                if not isinstance(data, list):
                    raise ValueError("Unexpected CoinGecko response shape")
                fetched_at = time.monotonic()
                observed_at = datetime.now(UTC).isoformat()
                self._cache[key] = (fetched_at, fetched_at + self.cache_ttl_seconds, data, observed_at)
                return {"data": data, "status": "fresh", "stale": False, "age_seconds": 0, "observed_at": observed_at}
            except (httpx.HTTPError, ValueError, TypeError):
                if cached is None:
                    raise
                return {
                    "data": cached[2],
                    "status": "stale",
                    "stale": True,
                    "age_seconds": max(0, int(now - cached[0])),
                    "observed_at": cached[3],
                }

    async def get_top_assets(self, *, per_page: int = 100, page: int = 1) -> dict[str, Any]:
        if not 1 <= per_page <= 100 or not 1 <= page <= 10:
            raise ValueError("per_page must be 1..100 and page must be 1..10")
        key = f"markets:usd:{per_page}:{page}"

        async def load() -> list[dict[str, Any]]:
            raw = await self._get_json("coins/markets", {
                "vs_currency": "usd",
                "order": "market_cap_desc",
                "per_page": per_page,
                "page": page,
                "sparkline": "false",
                "price_change_percentage": "1h,24h,7d,30d",
            })
            return self._normalise_market_rows(raw)

        result = await self._cached(key, load)
        return {**result, "source": "CoinGecko public API"}

    async def get_assets_by_ids(self, asset_ids: list[str]) -> dict[str, Any]:
        """Fetch current USD quotes for explicitly pinned CoinGecko asset IDs."""
        ids = sorted({str(item).strip().lower() for item in asset_ids if str(item).strip()})
        if not ids or len(ids) > 100 or any("," in item for item in ids):
            raise ValueError("asset_ids must contain 1..100 explicit provider IDs")
        key = "markets:usd:ids:" + ",".join(ids)

        async def load() -> list[dict[str, Any]]:
            raw = await self._get_json("coins/markets", {
                "vs_currency": "usd",
                "ids": ",".join(ids),
                "order": "market_cap_desc",
                "per_page": len(ids),
                "page": 1,
                "sparkline": "false",
            })
            return self._normalise_market_rows(raw)

        result = await self._cached(key, load)
        return {**result, "source": "CoinGecko public API pinned asset IDs"}

    async def search_assets(self, query: str, *, limit: int = 10) -> dict[str, Any]:
        term = query.strip()
        if not term or len(term) > 80:
            raise ValueError("Search query must contain 1..80 characters")
        if not 1 <= limit <= 20:
            raise ValueError("limit must be 1..20")
        key = f"search:{term.casefold()}:{limit}"

        async def load() -> list[dict[str, Any]]:
            found = await self._get_json("search", {"query": term})
            coins = found.get("coins", []) if isinstance(found, dict) else []
            ids = [str(item.get("id", "")) for item in coins[:limit] if item.get("id")]
            if not ids:
                return []
            rows = await self._get_json("coins/markets", {
                "vs_currency": "usd",
                "ids": ",".join(ids),
                "order": "market_cap_desc",
                "per_page": limit,
                "page": 1,
                "sparkline": "false",
                "price_change_percentage": "1h,24h,7d,30d",
            })
            return self._normalise_market_rows(rows)

        result = await self._cached(key, load)
        return {**result, "source": "CoinGecko public API search"}

    @staticmethod
    def _normalise_market_rows(raw: Any) -> list[dict[str, Any]]:
        if not isinstance(raw, list):
            raise ValueError("Unexpected CoinGecko market response")
        rows: list[dict[str, Any]] = []
        for item in raw:
            if not isinstance(item, dict) or not item.get("id") or not item.get("symbol"):
                continue
            rows.append({
                "id": str(item["id"]),
                "symbol": str(item["symbol"]).upper(),
                "name": str(item.get("name") or item["id"]),
                "image": item.get("image"),
                "current_price": item.get("current_price"),
                "market_cap": item.get("market_cap"),
                "market_cap_rank": item.get("market_cap_rank"),
                "total_volume": item.get("total_volume"),
                "high_24h": item.get("high_24h"),
                "low_24h": item.get("low_24h"),
                "price_change_percentage_1h": item.get("price_change_percentage_1h_in_currency"),
                "price_change_percentage_24h": item.get("price_change_percentage_24h"),
                "price_change_percentage_7d": item.get("price_change_percentage_7d_in_currency"),
                "price_change_percentage_30d": item.get("price_change_percentage_30d_in_currency"),
                "last_updated": item.get("last_updated"),
            })
        return rows
