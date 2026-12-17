from datetime import UTC, datetime
import json
from decimal import Decimal

import httpx
import pytest

from bot.providers.hyperliquid import HyperliquidPublicDataClient


ADDRESS = "0x" + "1" * 40


@pytest.mark.asyncio
async def test_hyperliquid_fills_are_normalized_and_sorted():
    async def handler(request):
        assert request.url.path == "/info"
        assert json.loads(request.content)["type"] == "userFills"
        return httpx.Response(200, json=[
            {"coin": "BTC", "side": "A", "dir": "Close Long", "sz": "0.2",
             "px": "60000", "time": 2000, "closedPnl": "12.5", "fee": "0.4",
             "feeToken": "USDC", "hash": "0xabc", "oid": 2, "tid": 22},
            {"coin": "BTC", "side": "B", "dir": "Open Long", "sz": "0.1",
             "px": "59000", "time": 1000, "closedPnl": "0", "hash": "0xdef",
             "oid": 1, "tid": 11},
        ])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        fills = await HyperliquidPublicDataClient(client=client).get_user_fills(ADDRESS)
    assert [fill.event_id for fill in fills] == ["11", "22"]
    assert fills[0].side == "buy"
    assert fills[1].closed_pnl == Decimal("12.5")
    assert fills[1].fee == Decimal("0.4")
    assert fills[0].timestamp == datetime.fromtimestamp(1, tz=UTC)
    assert all(not fill.ranking_eligible for fill in fills)


@pytest.mark.asyncio
async def test_hyperliquid_portfolio_marks_completeness_as_partial():
    async def handler(request):
        return httpx.Response(200, json=[
            ["allTime", {"accountValueHistory": [[1000, "100"]], "pnlHistory": []}]
        ])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await HyperliquidPublicDataClient(client=client).get_user_portfolio(ADDRESS)
    assert "allTime" in result["windows"]
    assert result["ranking_eligible"] is False
    assert result["completeness"].startswith("partial")


@pytest.mark.asyncio
async def test_hyperliquid_rejects_invalid_address_before_network():
    client = HyperliquidPublicDataClient()
    with pytest.raises(ValueError):
        await client.get_user_fills("not-an-address")


@pytest.mark.asyncio
async def test_hyperliquid_rejects_malformed_fill():
    async def handler(request):
        return httpx.Response(200, json=[{"coin": "BTC", "side": "B"}])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError, match="Malformed numeric"):
            await HyperliquidPublicDataClient(client=client).get_user_fills(ADDRESS)
