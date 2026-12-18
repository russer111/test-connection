from __future__ import annotations

import httpx
import pytest

from bot.providers.coingecko import CoinGeckoMarketDataClient


@pytest.mark.asyncio
async def test_top_assets_normalises_market_data_and_requests_top_100():
    requests = []

    async def handler(request):
        requests.append(request)
        return httpx.Response(200, json=[{
            "id": "bitcoin", "symbol": "btc", "name": "Bitcoin",
            "current_price": 65000, "market_cap": 1_000_000,
            "market_cap_rank": 1, "total_volume": 1000,
            "price_change_percentage_24h": 2.5,
            "price_change_percentage_1h_in_currency": 0.1,
            "price_change_percentage_7d_in_currency": 3.0,
            "price_change_percentage_30d_in_currency": 5.0,
            "last_updated": "2026-12-18T10:00:00Z",
        }])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = CoinGeckoMarketDataClient(client=http)
        result = await client.get_top_assets()

    assert result["status"] == "fresh"
    assert result["data"][0]["symbol"] == "BTC"
    assert result["data"][0]["price_change_percentage_24h"] == 2.5
    assert requests[0].url.params["per_page"] == "100"
    assert requests[0].url.params["order"] == "market_cap_desc"


@pytest.mark.asyncio
async def test_search_resolves_coin_ids_then_returns_quotes():
    calls = []

    async def handler(request):
        calls.append(request.url.path)
        if request.url.path.endswith("/search"):
            return httpx.Response(200, json={"coins": [
                {"id": "ethereum", "symbol": "eth", "name": "Ethereum"}
            ]})
        return httpx.Response(200, json=[{
            "id": "ethereum", "symbol": "eth", "name": "Ethereum",
            "current_price": 3000, "market_cap_rank": 2,
        }])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await CoinGeckoMarketDataClient(client=http).search_assets("ETH")

    assert [path.rsplit("/", 1)[-1] for path in calls] == ["search", "markets"]
    assert result["data"][0]["id"] == "ethereum"
    assert result["data"][0]["current_price"] == 3000


@pytest.mark.asyncio
async def test_cached_top_assets_are_marked_stale_after_provider_failure():
    calls = 0

    async def handler(request):
        nonlocal calls
        calls += 1
        if calls > 1:
            return httpx.Response(503)
        return httpx.Response(200, json=[{
            "id": "bitcoin", "symbol": "btc", "name": "Bitcoin",
            "current_price": 65000,
        }])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = CoinGeckoMarketDataClient(client=http, cache_ttl_seconds=5)
        fresh = await client.get_top_assets(per_page=1)
        client._cache["markets:usd:1:1"] = (client._cache["markets:usd:1:1"][0], 0, client._cache["markets:usd:1:1"][2], client._cache["markets:usd:1:1"][3])
        stale = await client.get_top_assets(per_page=1)

    assert fresh["stale"] is False
    assert stale["stale"] is True
    assert stale["status"] == "stale"
    assert stale["data"][0]["id"] == "bitcoin"
    assert stale["observed_at"] == fresh["observed_at"]


@pytest.mark.asyncio
async def test_invalid_queries_and_pagination_are_rejected():
    client = CoinGeckoMarketDataClient()
    with pytest.raises(ValueError):
        await client.get_top_assets(per_page=101)
    with pytest.raises(ValueError):
        await client.search_assets("  ")


@pytest.mark.asyncio
async def test_get_assets_by_ids_requests_only_explicit_pinned_ids():
    requests = []

    async def handler(request):
        requests.append(request)
        return httpx.Response(200, json=[{
            "id": "bitcoin", "symbol": "btc", "name": "Bitcoin",
            "current_price": 65000,
            "last_updated": "2026-12-18T10:00:00Z",
        }])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await CoinGeckoMarketDataClient(client=http).get_assets_by_ids(
            ["bitcoin", "bitcoin"]
        )

    assert result["status"] == "fresh"
    assert result["source"] == "CoinGecko public API pinned asset IDs"
    assert result["data"][0]["id"] == "bitcoin"
    assert requests[0].url.params["ids"] == "bitcoin"
    assert requests[0].url.params["vs_currency"] == "usd"


@pytest.mark.asyncio
async def test_get_assets_by_ids_rejects_empty_or_oversized_input():
    client = CoinGeckoMarketDataClient()
    with pytest.raises(ValueError):
        await client.get_assets_by_ids([])
    with pytest.raises(ValueError):
        await client.get_assets_by_ids([f"asset-{i}" for i in range(101)])
    with pytest.raises(ValueError):
        await client.get_assets_by_ids(["bitcoin,ethereum"])
