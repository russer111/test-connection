from decimal import Decimal

import httpx
import pytest

from bot.providers.binance import BinanceMarketDataClient, analyze_kline_continuity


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


def _valid_kline(open_ms: int, interval_ms: int = 60_000):
    return [
        open_ms, "100", "110", "90", "105", "2",
        open_ms + interval_ms - 1, "210", 5, "1", "105", "0",
    ]


@pytest.mark.asyncio
async def test_binance_rejects_inconsistent_ohlcv_values():
    payload = [_valid_kline(1797379200000)]
    payload[0][2] = "99"
    async def handler(request):
        return httpx.Response(200, json=payload)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(ValueError, match="OHLC"):
            await BinanceMarketDataClient(client=http).get_klines(interval="1m", limit=1)


@pytest.mark.asyncio
async def test_binance_rejects_wrong_close_time_and_duplicate_open_time():
    wrong_close = [_valid_kline(1797379200000)]
    wrong_close[0][6] -= 1
    async def handler(request):
        return httpx.Response(200, json=wrong_close)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(ValueError, match="close time"):
            await BinanceMarketDataClient(client=http).get_klines(interval="1m", limit=1)

    duplicate = [_valid_kline(1797379200000), _valid_kline(1797379200000)]
    async def duplicate_handler(request):
        return httpx.Response(200, json=duplicate)
    async with httpx.AsyncClient(transport=httpx.MockTransport(duplicate_handler)) as http:
        with pytest.raises(ValueError, match="duplicated"):
            await BinanceMarketDataClient(client=http).get_klines(interval="1m", limit=2)


def test_kline_continuity_reports_gaps_and_rejects_overlap():
    from datetime import UTC, datetime, timedelta
    start = datetime(2026, 1, 1, tzinfo=UTC)
    rows = [
        {"open_time": start, "interval": "1m"},
        {"open_time": start + timedelta(minutes=2), "interval": "1m"},
    ]
    assert analyze_kline_continuity(rows) == {"coverage": "incomplete", "gap_count": 1}
    rows[1]["open_time"] = start + timedelta(seconds=30)
    with pytest.raises(ValueError, match="overlap"):
        analyze_kline_continuity(rows)


@pytest.mark.asyncio
async def test_binance_rejects_non_finite_or_negative_volume():
    payload = [_valid_kline(1797379200000)]
    payload[0][5] = "-1"
    async def handler(request):
        return httpx.Response(200, json=payload)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(ValueError, match="volume"):
            await BinanceMarketDataClient(client=http).get_klines(interval="1m", limit=1)


@pytest.mark.asyncio
@pytest.mark.parametrize("update_id", [True, False, 123.5, "123", -1, None])
async def test_binance_rejects_malformed_order_book_snapshot_update_id(update_id):
    payload = {
        "lastUpdateId": update_id,
        "bids": [["65000.0", "1.5"]],
        "asks": [["65001.0", "2.0"]],
    }

    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(ValueError, match="Invalid Binance order-book snapshot update ID"):
            await BinanceMarketDataClient(client=http).get_order_book()



@pytest.mark.asyncio
async def test_binance_klines_support_exact_bounded_time_range():
    from datetime import UTC, datetime, timedelta

    open_ms = 1797379200000
    start = datetime.fromtimestamp(open_ms / 1000, tz=UTC)
    end = start + timedelta(minutes=1) - timedelta(milliseconds=1)
    payload = [_valid_kline(open_ms)]

    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.params["startTime"] == str(open_ms)
        assert request.url.params["endTime"] == str(open_ms + 59_999)
        assert request.url.params["limit"] == "1"
        return httpx.Response(200, json=payload)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        rows = await BinanceMarketDataClient(client=http).get_klines(
            interval="1m", limit=1, start_time=start, end_time=end
        )
    assert [row["open_time"] for row in rows] == [start]


@pytest.mark.asyncio
async def test_binance_klines_reject_incomplete_or_naive_time_range():
    from datetime import datetime, timezone

    client = BinanceMarketDataClient()
    with pytest.raises(ValueError, match="provided together"):
        await client.get_klines(interval="1m", start_time=datetime.now(timezone.utc))
    with pytest.raises(ValueError, match="timezone-aware"):
        await client.get_klines(
            interval="1m",
            start_time=datetime(2026, 1, 1),
            end_time=datetime(2026, 1, 1, 0, 0, 59),
        )
