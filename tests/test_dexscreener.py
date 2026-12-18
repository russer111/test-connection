from __future__ import annotations

import httpx
import pytest

from bot.providers.dexscreener import DexScreenerSearchClient


@pytest.mark.asyncio
async def test_search_returns_matching_base_tokens_with_chain_and_liquidity():
    async def handler(request):
        assert request.url.path == "/latest/dex/search"
        assert request.url.params["q"] == "PEPE"
        return httpx.Response(200, json={"pairs": [
            {
                "chainId": "ethereum", "dexId": "uniswap", "pairAddress": "pair-1",
                "url": "https://dexscreener.com/ethereum/pair-1",
                "baseToken": {"address": "token-1", "name": "Pepe", "symbol": "PEPE"},
                "quoteToken": {"address": "weth", "name": "Wrapped Ether", "symbol": "WETH"},
                "priceUsd": "0.00001", "marketCap": 1000000, "fdv": 1200000,
                "volume": {"h24": 50000}, "priceChange": {"h1": 1.2, "h24": 8.5},
                "liquidity": {"usd": 250000}, "txns": {"h24": {"buys": 100, "sells": 80}},
            },
            {
                "chainId": "solana", "dexId": "raydium", "pairAddress": "pair-2",
                "baseToken": {"address": "other", "name": "Other", "symbol": "OTHER"},
                "quoteToken": {"address": "pepe", "name": "Pepe", "symbol": "PEPE"},
                "priceUsd": "1", "liquidity": {"usd": 900000},
            },
        ]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await DexScreenerSearchClient(client=http).search_pairs("PEPE")

    assert result["data"][0]["symbol"] == "PEPE"
    assert result["data"][0]["chain_id"] == "ethereum"
    assert result["data"][0]["liquidity_usd"] == 250000
    assert len(result["data"]) == 1


@pytest.mark.asyncio
async def test_search_uses_stale_cache_when_provider_fails():
    calls = 0

    async def handler(request):
        nonlocal calls
        calls += 1
        if calls > 1:
            return httpx.Response(503)
        return httpx.Response(200, json={"pairs": [{
            "chainId": "solana", "pairAddress": "pair-1",
            "baseToken": {"address": "mint-1", "name": "Example", "symbol": "EX"},
            "priceUsd": "2", "liquidity": {"usd": 100},
        }]})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = DexScreenerSearchClient(client=http)
        fresh = await client.search_pairs("EX")
        client._cache["dex-search:ex:20"] = (
            client._cache["dex-search:ex:20"][0], 0,
            client._cache["dex-search:ex:20"][2], client._cache["dex-search:ex:20"][3],
        )
        stale = await client.search_pairs("EX")

    assert fresh["stale"] is False
    assert stale["stale"] is True
    assert stale["observed_at"] == fresh["observed_at"]


@pytest.mark.asyncio
async def test_search_rejects_blank_query_and_limits():
    client = DexScreenerSearchClient()
    with pytest.raises(ValueError):
        await client.search_pairs(" ")
    with pytest.raises(ValueError):
        await client.search_pairs("PEPE", limit=31)


@pytest.mark.asyncio
async def test_contract_lookup_fetches_all_token_pairs_for_explicit_chain():
    async def handler(request):
        assert request.url.path == "/token-pairs/v1/solana/TokenMint123456789"
        return httpx.Response(200, json=[
            {
                "chainId": "solana", "dexId": "raydium", "pairAddress": "pool-a",
                "url": "https://dexscreener.com/solana/pool-a",
                "baseToken": {"address": "TokenMint123456789", "name": "Example", "symbol": "EX"},
                "priceUsd": "2", "liquidity": {"usd": 50000},
            },
            {
                "chainId": "solana", "dexId": "orca", "pairAddress": "pool-b",
                "url": "https://dexscreener.com/solana/pool-b",
                "baseToken": {"address": "TokenMint123456789", "name": "Example", "symbol": "EX"},
                "priceUsd": "2.01", "liquidity": {"usd": 30000},
            },
        ])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await DexScreenerSearchClient(client=http).search_pairs(
            "solana:TokenMint123456789"
        )

    assert len(result["data"]) == 2
    assert {row["dex_id"] for row in result["data"]} == {"raydium", "orca"}
