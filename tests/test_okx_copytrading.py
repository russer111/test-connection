from decimal import Decimal
import json

import httpx
import pytest

from bot.providers.okx_copytrading import OKXCopyTradingPublicClient


@pytest.mark.asyncio
async def test_okx_public_leaderboard_normalizes_exchange_metrics():
    async def handler(request):
        assert request.url.host == "eea.okx.com"
        assert request.url.path == "/api/v5/copytrading/public-lead-traders"
        assert request.url.params["sortType"] == "pnl_ratio"
        return httpx.Response(200, json={
            "code": "0",
            "data": [{
                "dataVer": "20261217120000",
                "totalPage": "2",
                "ranks": [{
                    "uniqueCode": "ABCDEF0123456789",
                    "nickName": "Trader X",
                    "aum": "125000.5",
                    "pnl": "25000",
                    "pnlRatio": "0.25",
                    "winRatio": "0.62",
                    "leadDays": "240",
                    "copyTraderNum": "45",
                    "traderInsts": ["BTC-USDT-SWAP"],
                    "portLink": "https://example.test/avatar",
                }],
            }],
            "msg": "",
        })

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        page = await OKXCopyTradingPublicClient(client=client).get_leaderboard(
            sort_type="pnl_ratio", min_lead_days="3"
        )
    trader = page.traders[0]
    assert page.total_pages == 2
    assert page.data_version == "20261217120000"
    assert trader.unique_code == "ABCDEF0123456789"
    assert trader.aum == Decimal("125000.5")
    assert trader.pnl_ratio_90d == Decimal("0.25")
    assert trader.instruments == ("BTC-USDT-SWAP",)
    assert trader.trust_tier == "B"
    assert trader.ranking_eligible is False
    assert page.ranking_eligible is False


@pytest.mark.asyncio
async def test_okx_rejects_exchange_error_and_bad_metrics():
    async def error_handler(request):
        return httpx.Response(200, json={"code": "50000", "data": [], "msg": "error"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(error_handler)) as client:
        with pytest.raises(ValueError, match="unsuccessful"):
            await OKXCopyTradingPublicClient(client=client).get_leaderboard()

    async def bad_handler(request):
        return httpx.Response(200, json={
            "code": "0",
            "data": [{"ranks": [{"uniqueCode": "1234567890123456", "pnl": "NaN"}]}],
        })

    async with httpx.AsyncClient(transport=httpx.MockTransport(bad_handler)) as client:
        with pytest.raises(ValueError, match="Non-finite"):
            await OKXCopyTradingPublicClient(client=client).get_leaderboard()


@pytest.mark.asyncio
async def test_okx_validates_pagination_and_filters():
    client = OKXCopyTradingPublicClient()
    with pytest.raises(ValueError):
        await client.get_leaderboard(limit=21)
    with pytest.raises(ValueError):
        await client.get_leaderboard(sort_type="unknown")
