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



@pytest.mark.asyncio
async def test_hyperliquid_funding_history_is_bounded_and_normalized():
    async def handler(request):
        payload = json.loads(request.content)
        assert payload["type"] == "userFunding"
        assert payload["startTime"] == 1000
        assert payload["endTime"] == 3000
        return httpx.Response(200, json=[
            {"time": 2000, "hash": "0xfund2", "delta": {
                "type": "funding", "coin": "BTC", "usdc": "-1.25",
                "szi": "0.1", "fundingRate": "0.0001",
            }},
            {"time": 1500, "hash": "0xfund1", "delta": {
                "type": "funding", "coin": "ETH", "usdc": "0.25",
                "szi": "1", "fundingRate": "-0.0001",
            }},
        ])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        page = await HyperliquidPublicDataClient(client=client).get_user_funding_history(
            ADDRESS, start_time_ms=1000, end_time_ms=3000
        )
    assert len({event.event_id for event in page.events}) == 2
    assert all(len(event.event_id) == 64 for event in page.events)
    assert page.events[0].transaction_hash == "0xfund1"
    assert page.events[1].transaction_hash == "0xfund2"
    assert page.events[1].delta["usdc"] == "-1.25"
    assert page.events[1].trust_tier == "A"
    assert page.events[1].ranking_eligible is False
    assert page.possible_truncation is False


@pytest.mark.asyncio
async def test_hyperliquid_non_funding_ledger_preserves_cash_flow_event_payload():
    async def handler(request):
        payload = json.loads(request.content)
        assert payload["type"] == "userNonFundingLedgerUpdates"
        return httpx.Response(200, json=[{
            "time": 2500,
            "delta": {"type": "deposit", "usdc": "1000", "source": "0xabc"},
        }])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        page = await HyperliquidPublicDataClient(client=client).get_user_non_funding_ledger_updates(
            ADDRESS, start_time_ms=1000, end_time_ms=3000
        )
    event = page.events[0]
    assert event.event_type == "deposit"
    assert event.delta["usdc"] == "1000"
    assert event.transaction_hash is None
    assert len(event.event_id) == 64
    assert event.source == "hyperliquid_info_user_non_funding_ledger_updates"


@pytest.mark.asyncio
async def test_hyperliquid_ledger_marks_full_page_as_possibly_truncated():
    async def handler(request):
        return httpx.Response(200, json=[
            {"time": 1000 + index, "hash": f"0x{index}", "delta": {
                "type": "funding", "usdc": "0.01",
            }}
            for index in range(500)
        ])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        page = await HyperliquidPublicDataClient(client=client).get_user_funding_history(
            ADDRESS, start_time_ms=1000, end_time_ms=3000
        )
    assert len(page.events) == 500
    assert page.possible_truncation is True


@pytest.mark.asyncio
async def test_hyperliquid_ledger_rejects_out_of_range_and_malformed_funding():
    async def out_of_range(request):
        return httpx.Response(200, json=[{
            "time": 4000, "hash": "0x1",
            "delta": {"type": "funding", "usdc": "1"},
        }])

    async with httpx.AsyncClient(transport=httpx.MockTransport(out_of_range)) as client:
        with pytest.raises(ValueError, match="outside requested"):
            await HyperliquidPublicDataClient(client=client).get_user_funding_history(
                ADDRESS, start_time_ms=1000, end_time_ms=3000
            )

    async def bad_amount(request):
        return httpx.Response(200, json=[{
            "time": 2000, "hash": "0x1",
            "delta": {"type": "funding", "usdc": "NaN"},
        }])

    async with httpx.AsyncClient(transport=httpx.MockTransport(bad_amount)) as client:
        with pytest.raises(ValueError, match="Non-finite"):
            await HyperliquidPublicDataClient(client=client).get_user_funding_history(
                ADDRESS, start_time_ms=1000, end_time_ms=3000
            )


def test_hyperliquid_ledger_rejects_invalid_time_range():
    client = HyperliquidPublicDataClient()
    with pytest.raises(ValueError):
        client._validate_time_range(0, 1000)
    with pytest.raises(ValueError):
        client._validate_time_range(2000, 1000)



def test_hyperliquid_ledger_time_range_rejects_boolean_and_non_integer_values():
    client = HyperliquidPublicDataClient()
    with pytest.raises(ValueError):
        client._validate_time_range(True, 1000)
    with pytest.raises(ValueError):
        client._validate_time_range(1000, True)
    with pytest.raises(ValueError):
        client._validate_time_range("1000", 2000)


@pytest.mark.asyncio
async def test_hyperliquid_ledger_events_in_one_transaction_get_distinct_ids():
    async def handler(request):
        return httpx.Response(200, json=[
            {"time": 2000, "hash": "0xshared", "delta": {
                "type": "funding", "coin": "BTC", "usdc": "1",
            }},
            {"time": 2000, "hash": "0xshared", "delta": {
                "type": "funding", "coin": "ETH", "usdc": "-1",
            }},
        ])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:

@pytest.mark.asyncio
async def test_hyperliquid_ledger_page_exposes_full_raw_payload():
    async def handler(request):
        return httpx.Response(200, json=[{
            "time": 2500, "hash": "0xabc", "extra": "preserve-me",
            "delta": {"type": "deposit", "usdc": "10"},
        }])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        page = await HyperliquidPublicDataClient(client=client).get_user_non_funding_ledger_updates(
            ADDRESS, start_time_ms=1000, end_time_ms=3000
        )
    assert page.events[0].raw_payload["extra"] == "preserve-me"
    assert page.events[0].raw_payload["delta"] == page.events[0].delta


    async def handler(request):
        return httpx.Response(200, json=[
            {"time": 2000, "hash": "0xshared", "delta": {
                "type": "funding", "coin": "BTC", "usdc": "1",
            }},
            {"time": 2000, "hash": "0xshared", "delta": {
                "type": "funding", "coin": "ETH", "usdc": "-1",
            }},
        ])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        page = await HyperliquidPublicDataClient(client=client).get_user_funding_history(
            ADDRESS, start_time_ms=1000, end_time_ms=3000
        )
    assert len(page.events) == 2
    assert page.events[0].transaction_hash == page.events[1].transaction_hash == "0xshared"
    assert page.events[0].event_id != page.events[1].event_id


@pytest.mark.asyncio
async def test_hyperliquid_ledger_rejects_boolean_timestamp():
    async def handler(request):
        return httpx.Response(200, json=[{
            "time": True, "hash": "0x1",
            "delta": {"type": "funding", "usdc": "1"},
        }])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError, match="invalid timestamp"):
            await HyperliquidPublicDataClient(client=client).get_user_funding_history(
                ADDRESS, start_time_ms=1, end_time_ms=3000
            )