from decimal import Decimal

import httpx
import pytest

from bot.providers.binance import BinanceMarketDataClient


@pytest.mark.asyncio
async def test_binance_kline_parser_uses_decimal_and_utc():
    payload = [[
        1797379200000, "64000.00", "66000.00", "63500.00", "65000.00",
        "123.45", 1797465599999, "8000000.00", 1234, "60.0", "3900000.0", "0",
    ]]

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v3/klines"
        assert request.url.params["symbol"] == "BTCUSDT"
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = BinanceMarketDataClient(client=http)
        candles = await client.get_klines(interval="1d", limit=1)
    assert len(candles) == 1
    assert candles[0]["close"] == Decimal("65000.00")
    assert candles[0]["open_time"].tzinfo is not None


@pytest.mark.asyncio
async def test_binance_rejects_unsupported_interval():
    client = BinanceMarketDataClient()
    with pytest.raises(ValueError):
        await client.get_klines(interval="2d")
