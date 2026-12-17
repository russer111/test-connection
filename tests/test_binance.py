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


@pytest.mark.asyncio
async def test_binance_retries_transient_server_error():
    attempts = 0
    payload = [[1797379200000, "64000", "66000", "63500", "65000", "123", 1797465599999]]

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            return httpx.Response(503, headers={"Retry-After": "0"})
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = BinanceMarketDataClient(client=http)
        candles = await client.get_klines(interval="1d", limit=1)
    assert attempts == 2
    assert len(candles) == 1


@pytest.mark.asyncio
async def test_binance_order_book_snapshot_parser():
    payload = {"lastUpdateId": 123, "bids": [["65000.0", "1.5"]], "asks": [["65001.0", "2.0"]]}

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/v3/depth"
        assert request.url.params["symbol"] == "BTCUSDT"
        assert request.url.params["limit"] == "1000"
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await BinanceMarketDataClient(client=http).get_order_book()
    assert result["lastUpdateId"] == 123
    assert result["bids"] == payload["bids"]
