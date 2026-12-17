from decimal import Decimal
import httpx
import pytest

from bot.providers.okx_copytrading import OKXCopyTradingPublicClient


CODE = "ABCDEF0123456789"


@pytest.mark.asyncio
async def test_okx_profile_collects_public_metrics_positions_and_history():
    calls = []

    async def handler(request):
        calls.append(request.url.path)
        endpoint = request.url.path.rsplit("/", 1)[-1]
        payloads = {
            "public-stats": [{"winRatio": "0.66", "profitDays": "20", "lossDays": "10",
                              "curCopyTraderPnl": "123.4", "avgSubPosNotional": "500",
                              "investAmt": "1000", "ccy": "USDT"}],
            "public-pnl": [{"beginTs": "1701100800000", "pnl": "97.33", "pnlRatio": "0.3672"}],
            "public-current-subpositions": [{"instId": "BTC-USDT-SWAP", "lever": "3", "upl": "2"}],
            "public-subpositions-history": [{"instId": "BTC-USDT-SWAP", "pnl": "10", "lever": "3"}],
            "public-preference-currency": [{"ccy": "BTC", "ratio": "0.8"}],
        }
        return httpx.Response(200, json={"code": "0", "data": payloads[endpoint], "msg": ""})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        profile = await OKXCopyTradingPublicClient(client=client).get_trader_profile(
            CODE, last_days="3"
        )

    assert len(calls) == 5
    assert profile["stats"]["win_ratio"] == "0.66"
    assert profile["stats"]["profit_days"] == 20
    assert profile["daily_pnl_observations"][0]["cumulative_pnl_ratio"] == "0.3672"
    assert profile["current_positions"][0]["lever"] == "3"
    assert profile["closed_positions_last_three_months"][0]["pnl"] == "10"
    assert profile["currency_preferences"][0]["ccy"] == "BTC"
    assert profile["ranking_eligible"] is False
    assert profile["coverage"]["complete_lifetime_equity_curve"] is False


@pytest.mark.asyncio
async def test_okx_profile_rejects_bad_code_and_malformed_pnl():
    client = OKXCopyTradingPublicClient()
    with pytest.raises(ValueError):
        await client.get_trader_profile("bad")

    async def handler(request):
        endpoint = request.url.path.rsplit("/", 1)[-1]
        if endpoint == "public-pnl":
            return httpx.Response(200, json={"code": "0", "data": [{"beginTs": "bad"}]})
        return httpx.Response(200, json={"code": "0", "data": []})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(ValueError, match="Malformed OKX public PnL"):
            await OKXCopyTradingPublicClient(client=http).get_trader_profile(CODE)
