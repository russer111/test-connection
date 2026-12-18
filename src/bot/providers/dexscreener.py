"""Read-only DEX Screener pair search adapter for long-tail on-chain tokens."""
from __future__ import annotations

import asyncio
import re
import time
from urllib.parse import urlsplit
from datetime import UTC, datetime
from typing import Any

import httpx


class DexScreenerSearchClient:
    """Search public DEX pair data; no API key or trading permission is required."""

    BASE_URL = "https://api.dexscreener.com"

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

    async def search_pairs(self, query: str, *, limit: int = 20) -> dict[str, Any]:
        term = query.strip()
        if not term or len(term) > 80:
            raise ValueError("Search query must contain 1..80 characters")
        if not 1 <= limit <= 30:
            raise ValueError("limit must be 1..30")
        direct_match = re.fullmatch(r"([a-zA-Z0-9_-]{2,32})[:/]([A-Za-z0-9]{8,128})", term)
        key = (
            f"dex-token:{direct_match.group(1).casefold()}:{direct_match.group(2).casefold()}:{limit}"
            if direct_match else f"dex-search:{term.casefold()}:{limit}"
        )
        async with self._lock:
            now = time.monotonic()
            cached = self._cache.get(key)
            if cached and cached[1] > now:
                return {
                    "data": cached[2], "status": "cached", "stale": False,
                    "age_seconds": max(0, int(now - cached[0])),
                    "observed_at": cached[3], "source": "DEX Screener",
                }
            try:
                if direct_match:
                    chain_id, token_address = direct_match.groups()
                    raw = await self._get_json(
                        f"/token-pairs/v1/{chain_id}/{token_address}", {}
                    )
                    if not isinstance(raw, list):
                        raise ValueError("Unexpected DEX Screener token-pairs response shape")
                    rows = self._normalise_pairs(raw, token_address, limit, include_quote_token=True)
                else:
                    raw = await self._get_json("/latest/dex/search", {"q": term})
                    if not isinstance(raw, dict) or not isinstance(raw.get("pairs", []), list):
                        raise ValueError("Unexpected DEX Screener search response shape")
                    rows = self._normalise_pairs(raw.get("pairs", []), term, limit)
                fetched_at = time.monotonic()
                observed_at = datetime.now(UTC).isoformat()
                self._cache[key] = (fetched_at, fetched_at + self.cache_ttl_seconds, rows, observed_at)
                return {
                    "data": rows, "status": "fresh", "stale": False,
                    "age_seconds": 0, "observed_at": observed_at, "source": "DEX Screener",
                }
            except (httpx.HTTPError, ValueError, TypeError):
                if cached is None:
                    raise
                return {
                    "data": cached[2], "status": "stale", "stale": True,
                    "age_seconds": max(0, int(now - cached[0])),
                    "observed_at": cached[3], "source": "DEX Screener",
                }

    @staticmethod
    def _normalise_pairs(
        raw_pairs: list[Any], query: str, limit: int, *, include_quote_token: bool = False
    ) -> list[dict[str, Any]]:
        term = query.casefold()
        rows: list[dict[str, Any]] = []
        seen: set[tuple[str, str, str]] = set()
        for pair in raw_pairs:
            if not isinstance(pair, dict):
                continue
            token = pair.get("baseToken") or {}
            if not isinstance(token, dict):
                continue
            symbol = str(token.get("symbol") or "")
            name = str(token.get("name") or "")
            address = str(token.get("address") or "")
            quote = pair.get("quoteToken") if isinstance(pair.get("quoteToken"), dict) else {}
            quote_address = str(quote.get("address") or "")
            base_matches = (
                term in symbol.casefold() or term in name.casefold() or term == address.casefold()
            )
            # A bare contract address may identify either side of a pair. Include exact
            # quote-token matches too, but never infer its USD price from the base token.
            looks_like_contract = bool(
                re.fullmatch(r"0x[a-fA-F0-9]{40}", query)
                or re.fullmatch(r"[1-9A-HJ-NP-Za-km-z]{32,64}", query)
            )
            quote_matches = (include_quote_token or looks_like_contract) and term == quote_address.casefold()
            if not (base_matches or quote_matches):
                continue
            if quote_matches and not base_matches:
                token = quote
                symbol = str(token.get("symbol") or "")
                name = str(token.get("name") or "")
                address = quote_address
            chain = str(pair.get("chainId") or "")
            pair_address = str(pair.get("pairAddress") or "")
            identity = (chain.casefold(), address.casefold(), pair_address.casefold())
            if not address or identity in seen:
                continue
            seen.add(identity)
            def number(value: Any) -> float | None:
                try:
                    parsed = float(value)
                    return parsed if parsed >= 0 and parsed < float("inf") else None
                except (TypeError, ValueError):
                    return None

            volume = pair.get("volume") if isinstance(pair.get("volume"), dict) else {}
            change = pair.get("priceChange") if isinstance(pair.get("priceChange"), dict) else {}
            liquidity = pair.get("liquidity") if isinstance(pair.get("liquidity"), dict) else {}
            txns = pair.get("txns") if isinstance(pair.get("txns"), dict) else {}
            h24 = txns.get("h24") if isinstance(txns.get("h24"), dict) else {}
            raw_pair_url = pair.get("url")
            safe_pair_url = None
            if isinstance(raw_pair_url, str):
                try:
                    parsed_url = urlsplit(raw_pair_url)
                    if (
                        parsed_url.scheme == "https"
                        and parsed_url.hostname == "dexscreener.com"
                        and parsed_url.username is None
                        and parsed_url.password is None
                    ):
                        safe_pair_url = raw_pair_url
                except ValueError:
                    safe_pair_url = None
            liquidity_usd = number(liquidity.get("usd"))
            liquidity_status = (
                "unknown" if liquidity_usd is None
                else "very_thin" if liquidity_usd < 10_000
                else "thin" if liquidity_usd < 50_000
                else "reported"
            )
            warnings = []
            if liquidity_status == "unknown":
                warnings.append("DEX provider did not report pair liquidity.")
            elif liquidity_status == "very_thin":
                warnings.append("Very thin reported liquidity; displayed price may be unreliable.")
            elif liquidity_status == "thin":
                warnings.append("Thin reported liquidity; check price impact and depth.")
            rows.append({
                "id": f"dex:{chain}:{address}",
                "symbol": symbol.upper(),
                "name": name or symbol,
                "current_price": number(pair.get("priceUsd")) if base_matches else None,
                "market_cap": number(pair.get("marketCap")) if base_matches else None,
                "market_cap_rank": None,
                "total_volume": number(volume.get("h24")),
                "price_change_percentage_1h": number(change.get("h1")) if base_matches else None,
                "price_change_percentage_24h": number(change.get("h24")) if base_matches else None,
                "price_change_percentage_7d": None,
                "chain_id": chain,
                "dex_id": str(pair.get("dexId") or ""),
                "token_address": address,
                "pair_address": pair_address,
                "pair_url": safe_pair_url,
                "liquidity_usd": liquidity_usd,
                "liquidity_status": liquidity_status,
                "market_data_warnings": warnings,
                "buys_24h": number(h24.get("buys")),
                "sells_24h": number(h24.get("sells")),
                "fdv": number(pair.get("fdv")) if base_matches else None,
                "matched_token_role": "base" if base_matches else "quote",
                "source": "DEX Screener",
            })
        rows.sort(key=lambda row: row["liquidity_usd"] or 0, reverse=True)
        return rows[:limit]
