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

def _ledger_row(timestamp_ms: int, marker: int) -> dict:
    return {
        "time": timestamp_ms,
        "hash": f"0x{marker:064x}",
        "delta": {"type": "deposit", "usdc": str(marker + 1), "marker": marker},
    }


@pytest.mark.asyncio
async def test_hyperliquid_ledger_pagination_reuses_inclusive_cursor_and_deduplicates():
    first = [_ledger_row(1000 + index, index) for index in range(500)]
    second = [first[-1], _ledger_row(1500, 500)]
    starts = []

    async def handler(request):
        payload = json.loads(request.content)
        starts.append(payload["startTime"])
        if len(starts) == 1:
            return httpx.Response(200, json=first)
        return httpx.Response(200, json=second)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        history = await HyperliquidPublicDataClient(client=client).get_user_non_funding_ledger_updates_paginated(
            ADDRESS, start_time_ms=1000, end_time_ms=3000
        )
    assert starts == [1000, 1499]
    assert history.pages_fetched == 2
    assert history.complete is True
    assert history.possible_truncation is False
    assert history.stop_reason is None
    assert len(history.events) == 501
    assert len({event.event_id for event in history.events}) == 501


@pytest.mark.asyncio
async def test_hyperliquid_ledger_pagination_stops_on_repeated_full_page():
    same_page = [_ledger_row(1000, index) for index in range(500)]
    requests = 0

    async def handler(request):
        nonlocal requests
        requests += 1
        return httpx.Response(200, json=same_page)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        history = await HyperliquidPublicDataClient(client=client).get_user_non_funding_ledger_updates_paginated(
            ADDRESS, start_time_ms=1000, end_time_ms=3000
        )
    assert requests == 2
    assert history.pages_fetched == 2
    assert len(history.events) == 500
    assert history.complete is False
    assert history.possible_truncation is True
    assert history.stop_reason == "cursor_no_progress"


@pytest.mark.asyncio
async def test_hyperliquid_ledger_pagination_marks_page_limit_incomplete():
    rows = [_ledger_row(1000 + index, index) for index in range(500)]

    async def handler(request):
        return httpx.Response(200, json=rows)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        history = await HyperliquidPublicDataClient(client=client).get_user_non_funding_ledger_updates_paginated(
            ADDRESS, start_time_ms=1000, end_time_ms=3000, max_pages=1
        )
    assert history.pages_fetched == 1
    assert history.complete is False
    assert history.stop_reason == "max_pages"


@pytest.mark.asyncio
async def test_hyperliquid_ledger_pagination_preserves_partial_data_on_upstream_error():
    rows = [_ledger_row(1000 + index, index) for index in range(500)]
    requests = 0

    async def handler(request):
        nonlocal requests
        requests += 1
        if requests == 1:
            return httpx.Response(200, json=rows)
        return httpx.Response(503, json={"error": "temporarily unavailable"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        history = await HyperliquidPublicDataClient(client=client).get_user_non_funding_ledger_updates_paginated(
            ADDRESS, start_time_ms=1000, end_time_ms=3000
        )
    assert history.pages_fetched == 1
    assert len(history.events) == 500
    assert history.complete is False
    assert history.stop_reason == "upstream_error"


@pytest.mark.asyncio
async def test_hyperliquid_ledger_pagination_rejects_unbounded_page_limits():
    async def handler(request):
        return httpx.Response(200, json=[])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = HyperliquidPublicDataClient(client=client)
        for invalid_limit in (True, 0, 21):
            with pytest.raises(ValueError, match="max_pages"):
                await provider.get_user_non_funding_ledger_updates_paginated(
                    ADDRESS, start_time_ms=1000, end_time_ms=2000, max_pages=invalid_limit
                )

@pytest.mark.asyncio
async def test_hyperliquid_ledger_pagination_retries_same_timestamp_when_new_events_arrive():
    first = [_ledger_row(1000, index) for index in range(500)]
    second = [first[-1]] + [_ledger_row(1000, index) for index in range(500, 999)]
    third = [second[-1], _ledger_row(1001, 999)]
    starts = []

    async def handler(request):
        payload = json.loads(request.content)
        starts.append(payload["startTime"])
        if len(starts) == 1:
            return httpx.Response(200, json=first)
        if len(starts) == 2:
            return httpx.Response(200, json=second)
        return httpx.Response(200, json=third)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        history = await HyperliquidPublicDataClient(client=client).get_user_non_funding_ledger_updates_paginated(
            ADDRESS, start_time_ms=1000, end_time_ms=3000
        )
    assert starts == [1000, 1000, 1000]
    assert history.pages_fetched == 3
    assert history.complete is True
    assert len(history.events) == 1000

def _fill_row(timestamp_ms: int, trade_id: int) -> dict:
    return {
        "coin": "BTC",
        "side": "B" if trade_id % 2 == 0 else "A",
        "dir": "Open Long" if trade_id % 2 == 0 else "Close Long",
        "sz": "0.01",
        "px": "60000",
        "time": timestamp_ms,
        "closedPnl": "0.5",
        "fee": "0.01",
        "feeToken": "USDC",
        "hash": f"0x{trade_id:064x}",
        "oid": trade_id + 1,
        "tid": trade_id + 1,
    }


@pytest.mark.asyncio
async def test_hyperliquid_fills_by_time_uses_inclusive_time_range_and_preserves_payload():
    row = _fill_row(2000, 7)

    async def handler(request):
        payload = json.loads(request.content)
        assert payload == {
            "type": "userFillsByTime",
            "user": ADDRESS.lower(),
            "startTime": 1000,
            "endTime": 3000,
            "aggregateByTime": False,
        }
        return httpx.Response(200, json=[row])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        page = await HyperliquidPublicDataClient(client=client).get_user_fills_by_time(
            ADDRESS, start_time_ms=1000, end_time_ms=3000
        )
    assert len(page.fills) == 1
    assert page.fills[0].event_id == "8"
    assert page.fills[0].raw_payload == row
    assert page.fills[0].fee == Decimal("0.01")
    assert page.possible_truncation is False


@pytest.mark.asyncio
async def test_hyperliquid_fills_pagination_reuses_inclusive_cursor_and_deduplicates():
    first = [_fill_row(1000 + index, index) for index in range(2000)]
    second = [first[-1], _fill_row(3000, 2000)]
    starts = []

    async def handler(request):
        payload = json.loads(request.content)
        starts.append(payload["startTime"])
        if len(starts) == 1:
            return httpx.Response(200, json=first)
        return httpx.Response(200, json=second)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        history = await HyperliquidPublicDataClient(client=client).get_user_fills_by_time_paginated(
            ADDRESS, start_time_ms=1000, end_time_ms=4000
        )
    assert starts == [1000, 2999]
    assert history.pages_fetched == 2
    assert history.pagination_complete is True
    assert history.possible_truncation is False
    assert history.history_cap_may_apply is True
    assert len(history.fills) == 2001
    assert len({fill.event_id for fill in history.fills}) == 2001


@pytest.mark.asyncio
async def test_hyperliquid_fills_pagination_stops_on_repeated_full_page():
    same_page = [_fill_row(1000, index) for index in range(2000)]
    requests = 0

    async def handler(request):
        nonlocal requests
        requests += 1
        return httpx.Response(200, json=same_page)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        history = await HyperliquidPublicDataClient(client=client).get_user_fills_by_time_paginated(
            ADDRESS, start_time_ms=1000, end_time_ms=5000
        )
    assert requests == 2
    assert history.pages_fetched == 2
    assert len(history.fills) == 2000
    assert history.pagination_complete is False
    assert history.stop_reason == "cursor_no_progress"


@pytest.mark.asyncio
async def test_hyperliquid_fills_pagination_marks_api_history_cap(monkeypatch):
    from bot.providers.hyperliquid import HyperliquidFill, HyperliquidFillPage

    provider = HyperliquidPublicDataClient()
    page_number = 0

    async def fake_page(address, *, start_time_ms, end_time_ms=None):
        nonlocal page_number
        base_id = page_number * 500
        page_number += 1
        fills = tuple(
            HyperliquidFill(
                venue="hyperliquid", account=ADDRESS.lower(), event_id=str(base_id + index),
                timestamp=datetime.fromtimestamp((1000 + base_id + index) / 1000, tz=UTC),
                symbol="BTC", side="buy", direction="Open Long",
                quantity=Decimal("1"), price=Decimal("10"), closed_pnl=Decimal("0"),
                fee=None, fee_token=None, transaction_hash=None,
                raw_payload={"tid": base_id + index},
            )
            for index in range(500)
        )
        return HyperliquidFillPage(
            fills=fills, start_time_ms=start_time_ms, end_time_ms=end_time_ms,
            possible_truncation=True, source="userFillsByTime",
        )

    monkeypatch.setattr(provider, "_get_user_fills_by_time", fake_page)
    history = await provider.get_user_fills_by_time_paginated(
        ADDRESS, start_time_ms=1000, end_time_ms=20000
    )
    assert page_number == 20
    assert history.pages_fetched == 20
    assert len(history.fills) == 10000
    assert history.pagination_complete is False
    assert history.history_cap_reached is True
    assert history.stop_reason == "api_history_cap"

@pytest.mark.asyncio
async def test_hyperliquid_fills_by_time_rejects_non_finite_values_and_boolean_timestamp():
    async def bad_numeric(request):
        row = _fill_row(2000, 1)
        row["closedPnl"] = "NaN"
        return httpx.Response(200, json=[row])

    async with httpx.AsyncClient(transport=httpx.MockTransport(bad_numeric)) as client:
        with pytest.raises(ValueError, match="non-finite"):
            await HyperliquidPublicDataClient(client=client).get_user_fills_by_time(
                ADDRESS, start_time_ms=1000, end_time_ms=3000
            )

    async def bad_timestamp(request):
        row = _fill_row(2000, 1)
        row["time"] = True
        return httpx.Response(200, json=[row])

    async with httpx.AsyncClient(transport=httpx.MockTransport(bad_timestamp)) as client:
        with pytest.raises(ValueError, match="Malformed numeric"):
            await HyperliquidPublicDataClient(client=client).get_user_fills_by_time(
                ADDRESS, start_time_ms=1000, end_time_ms=3000
            )


@pytest.mark.asyncio
async def test_hyperliquid_fills_pagination_preserves_partial_data_on_http_error():
    rows = [_fill_row(1000 + index, index) for index in range(2000)]
    requests = 0

    async def handler(request):
        nonlocal requests
        requests += 1
        if requests == 1:
            return httpx.Response(200, json=rows)
        return httpx.Response(503, json={"error": "temporarily unavailable"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        history = await HyperliquidPublicDataClient(client=client).get_user_fills_by_time_paginated(
            ADDRESS, start_time_ms=1000, end_time_ms=5000
        )
    assert history.pages_fetched == 1
    assert len(history.fills) == 2000
    assert history.pagination_complete is False
    assert history.stop_reason == "upstream_error"
    assert history.estimated_request_weight == 140


@pytest.mark.asyncio
async def test_hyperliquid_fills_pagination_rejects_page_limits():
    async def handler(request):
        return httpx.Response(200, json=[])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        provider = HyperliquidPublicDataClient(client=client)
        for limit in (True, 0, 21):
            with pytest.raises(ValueError, match="max_pages"):
                await provider.get_user_fills_by_time_paginated(
                    ADDRESS, start_time_ms=1000, end_time_ms=2000, max_pages=limit
                )

@pytest.mark.asyncio
async def test_hyperliquid_fills_by_time_rejects_unrepresentable_timestamp():
    async def handler(request):
        return httpx.Response(200, json=[_fill_row(10**30, 1)])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError, match="timestamp is out of range"):
            await HyperliquidPublicDataClient(client=client).get_user_fills_by_time(
                ADDRESS, start_time_ms=1, end_time_ms=10**30
            )

@pytest.mark.asyncio
async def test_hyperliquid_fill_without_trade_id_uses_canonical_payload_hash():
    row = _fill_row(2000, 3)
    row.pop("tid")

    async def handler(request):
        return httpx.Response(200, json=[row])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        page = await HyperliquidPublicDataClient(client=client).get_user_fills_by_time(
            ADDRESS, start_time_ms=1000, end_time_ms=3000
        )
    assert len(page.fills[0].event_id) == 64
    assert page.fills[0].event_id != ""

@pytest.mark.asyncio
async def test_hyperliquid_fills_by_time_marks_500_distinct_blocks_as_truncated():
    rows = [_fill_row(1000 + index, index) for index in range(500)]

    async def handler(request):
        return httpx.Response(200, json=rows)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        page = await HyperliquidPublicDataClient(client=client).get_user_fills_by_time(
            ADDRESS, start_time_ms=1000, end_time_ms=3000
        )
    assert len(page.fills) == 500
    assert page.possible_truncation is True

@pytest.mark.asyncio
async def test_hyperliquid_fills_by_time_marks_500_row_boundary_as_truncated():
    rows = [_fill_row(1000, index) for index in range(500)]

    async def handler(request):
        return httpx.Response(200, json=rows)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        page = await HyperliquidPublicDataClient(client=client).get_user_fills_by_time(
            ADDRESS, start_time_ms=1000, end_time_ms=3000
        )
    assert len(page.fills) == 500
    assert page.possible_truncation is True

@pytest.mark.asyncio
async def test_hyperliquid_fills_pagination_obeys_request_weight_budget(monkeypatch):
    from bot.providers.hyperliquid import HyperliquidFill, HyperliquidFillPage

    provider = HyperliquidPublicDataClient()
    base_fills = tuple(
        HyperliquidFill(
            venue="hyperliquid", account=ADDRESS.lower(), event_id=str(index),
            timestamp=datetime.fromtimestamp(1, tz=UTC), symbol="BTC", side="buy",
            direction="Open Long", quantity=Decimal("1"), price=Decimal("10"),
            closed_pnl=Decimal("0"), fee=None, fee_token=None,
            transaction_hash=None, raw_payload={"tid": index},
        )
        for index in range(2000)
    )
    calls = 0

    async def fake_page(address, *, start_time_ms, end_time_ms=None):
        nonlocal calls
        calls += 1
        new_fill = HyperliquidFill(
            venue="hyperliquid", account=ADDRESS.lower(), event_id=f"new-{calls}",
            timestamp=datetime.fromtimestamp(1, tz=UTC), symbol="BTC", side="buy",
            direction="Open Long", quantity=Decimal("1"), price=Decimal("10"),
            closed_pnl=Decimal("0"), fee=None, fee_token=None,
            transaction_hash=None, raw_payload={"tid": f"new-{calls}"},
        )
        fills = base_fills if calls == 1 else base_fills[:-1] + (new_fill,)
        return HyperliquidFillPage(
            fills=fills, start_time_ms=start_time_ms, end_time_ms=end_time_ms,
            possible_truncation=True, source="userFillsByTime",
        )

    monkeypatch.setattr(provider, "_get_user_fills_by_time", fake_page)
    history = await provider.get_user_fills_by_time_paginated(
        ADDRESS, start_time_ms=1000, end_time_ms=5000
    )
    assert calls == 8
    assert history.pages_fetched == 8
    assert history.pagination_complete is False
    assert history.stop_reason == "request_weight_budget"
    assert history.estimated_request_weight == 960
    assert history.request_weight_budget == 1000

@pytest.mark.asyncio
async def test_hyperliquid_portfolio_history_parses_account_value_and_pnl_windows():
    response = [
        ["day", {
            "accountValueHistory": [[1000, "100.25"], [2000, "101.50"]],
            "pnlHistory": [[1000, "0.0"], [2000, "1.25"]],
            "vlm": "2500.0",
        }],
        ["allTime", {
            "accountValueHistory": [[1000, "100.25"], [2000, "101.50"]],
            "pnlHistory": [[1000, "-0.5"], [2000, "1.0"]],
            "vlm": "9000.0",
        }],
        ["perpAllTime", {
            "accountValueHistory": [[2000, "80.0"]],
            "pnlHistory": [[2000, "-2.0"]],
            "vlm": "8000.0",
        }],
    ]

    async def handler(request):
        assert json.loads(request.content) == {"type": "portfolio", "user": ADDRESS.lower()}
        return httpx.Response(200, json=response)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        history = await HyperliquidPublicDataClient(client=client).get_user_portfolio_history(ADDRESS)
    assert history.account == ADDRESS.lower()
    assert history.ranking_eligible is False
    assert "partial_until" in history.completeness
    assert len(history.windows) == 3
    assert len(history.points) == 10
    account_values = [
        point for point in history.points
        if point.window == "allTime" and point.metric == "account_value"
    ]
    assert [point.value for point in account_values] == [Decimal("100.25"), Decimal("101.50")]
    pnl = [
        point for point in history.points
        if point.window == "allTime" and point.metric == "pnl"
    ]
    assert pnl[0].value == Decimal("-0.5")
    assert next(window for window in history.windows if window.name == "allTime").raw_payload["vlm"] == "9000.0"


def test_hyperliquid_portfolio_parser_rejects_boolean_timestamp_and_non_finite_values():
    provider = HyperliquidPublicDataClient()
    base = {
        "venue": "hyperliquid",
        "account": ADDRESS,
        "observed_at": datetime.now(UTC),
        "source": "hyperliquid_info_portfolio",
        "windows": {
            "allTime": {
                "accountValueHistory": [[True, "100"]],
                "pnlHistory": [],
                "vlm": "10",
            }
        },
    }
    with pytest.raises(ValueError, match="cannot be boolean"):
        provider.parse_user_portfolio_history(base)

    base["windows"]["allTime"]["accountValueHistory"] = [[1000, "NaN"]]
    with pytest.raises(ValueError, match="non-finite"):
        provider.parse_user_portfolio_history(base)


def test_hyperliquid_portfolio_parser_rejects_duplicate_timestamps_and_negative_equity():
    provider = HyperliquidPublicDataClient()
    base = {
        "venue": "hyperliquid",
        "account": ADDRESS,
        "observed_at": datetime.now(UTC),
        "source": "hyperliquid_info_portfolio",
        "windows": {
            "allTime": {
                "accountValueHistory": [[1000, "100"], [1000, "101"]],
                "pnlHistory": [],
                "vlm": "10",
            }
        },
    }
    with pytest.raises(ValueError, match="duplicated"):
        provider.parse_user_portfolio_history(base)

    base["windows"]["allTime"]["accountValueHistory"] = [[1000, "-1"]]
    with pytest.raises(ValueError, match="out of range"):
        provider.parse_user_portfolio_history(base)

@pytest.mark.asyncio
async def test_hyperliquid_portfolio_endpoint_rejects_malformed_window_rows():
    async def handler(request):
        return httpx.Response(200, json=[["allTime", {}], ["bad-row"]])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError, match="Malformed Hyperliquid portfolio window"):
            await HyperliquidPublicDataClient(client=client).get_user_portfolio_history(ADDRESS)

@pytest.mark.asyncio
async def test_hyperliquid_account_family_discovers_master_and_subaccounts():
    subaccount = "0x" + "2" * 40
    calls = []

    async def handler(request):
        body = json.loads(request.content)
        calls.append(body["type"])
        if body["type"] == "userRole":
            return httpx.Response(200, json={"role": "user"})
        if body["type"] == "subAccounts":
            return httpx.Response(200, json=[{
                "name": "Research subaccount",
                "subAccountUser": subaccount,
                "master": ADDRESS.lower(),
                "clearinghouseState": {"marginSummary": {"accountValue": "10"}},
                "spotState": {"balances": []},
            }])
        raise AssertionError("unexpected Hyperliquid info request")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        family = await HyperliquidPublicDataClient(client=client).get_user_account_family(ADDRESS)
    assert calls == ["userRole", "subAccounts"]
    assert family.role == "user"
    assert family.master_account == ADDRESS.lower()
    assert family.members == (ADDRESS.lower(), subaccount)
    assert family.scope_verified is True
    assert family.subaccounts[0].name == "Research subaccount"
    assert family.subaccounts[0].master == ADDRESS.lower()
    assert family.completeness == "master_and_all_reported_subaccounts_observed"


@pytest.mark.asyncio
async def test_hyperliquid_subaccount_role_does_not_claim_master_scope():
    async def handler(request):
        body = json.loads(request.content)
        assert body["type"] == "userRole"
        return httpx.Response(200, json={"role": "subAccount"})

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        family = await HyperliquidPublicDataClient(client=client).get_user_account_family(ADDRESS)
    assert family.role == "subAccount"
    assert family.master_account is None
    assert family.members == (ADDRESS.lower(),)
    assert family.scope_verified is False


@pytest.mark.asyncio
async def test_hyperliquid_subaccounts_reject_wrong_master_and_duplicate_addresses():
    subaccount = "0x" + "2" * 40

    async def wrong_master_handler(request):
        return httpx.Response(200, json=[{
            "name": "Wrong master", "subAccountUser": subaccount,
            "master": "0x" + "3" * 40, "clearinghouseState": {}, "spotState": {},
        }])

    async with httpx.AsyncClient(transport=httpx.MockTransport(wrong_master_handler)) as client:
        with pytest.raises(ValueError, match="master or identity mismatch"):
            await HyperliquidPublicDataClient(client=client).get_user_subaccounts(ADDRESS)

    row = {
        "name": "Duplicate", "subAccountUser": subaccount,
        "master": ADDRESS.lower(), "clearinghouseState": {}, "spotState": {},
    }

    async def duplicate_handler(request):
        return httpx.Response(200, json=[row, row])

    async with httpx.AsyncClient(transport=httpx.MockTransport(duplicate_handler)) as client:
        with pytest.raises(ValueError, match="master or identity mismatch"):
            await HyperliquidPublicDataClient(client=client).get_user_subaccounts(ADDRESS)

@pytest.mark.asyncio
async def test_hyperliquid_vault_discovery_parses_user_equity_and_vault_details():
    vault = "0x" + "3" * 40
    leader = "0x" + "4" * 40
    calls = []

    async def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        if body["type"] == "userVaultEquities":
            assert body["user"] == ADDRESS.lower()
            return httpx.Response(200, json=[{
                "vaultAddress": vault, "equity": "123.4567890123456789",
            }])
        if body["type"] == "vaultDetails":
            assert body["vaultAddress"] == vault
            assert body["user"] == ADDRESS.lower()
            return httpx.Response(200, json={
                "name": "Strategy Vault",
                "vaultAddress": vault,
                "leader": leader,
                "description": "Public vault description",
                "portfolio": [["allTime", {
                    "accountValueHistory": [[1000, "1000"]],
                    "pnlHistory": [[1000, "10"]],
                    "vlm": "5000",
                }]],
                "apr": 0.12,
                "leaderFraction": 0.05,
                "leaderCommission": 0.1,
                "followers": [{
                    "user": ADDRESS.lower(),
                    "vaultEquity": "123.456",
                    "pnl": "3.25",
                    "allTimePnl": "23.5",
                    "daysFollowing": 30,
                    "vaultEntryTime": 1000,
                    "lockupUntil": 2000,
                }],
                "maxDistributable": 100,
                "maxWithdrawable": 90,
                "isClosed": False,
                "relationship": {"type": "parent", "data": {"childAddresses": []}},
                "allowDeposits": True,
                "alwaysCloseOnWithdraw": False,
                "followerState": {"vaultEquity": "123.456"},
            })
        raise AssertionError("unexpected vault info request")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        discovery = await HyperliquidPublicDataClient(client=client).get_user_vault_discovery(ADDRESS)
    assert [call["type"] for call in calls] == ["userVaultEquities", "vaultDetails"]
    assert discovery.account == ADDRESS.lower()
    assert discovery.details_complete is True
    assert discovery.equities.positions[0].equity == Decimal("123.4567890123456789")
    details = discovery.details[0]
    assert details.vault_address == vault
    assert details.leader == leader
    assert details.apr == Decimal("0.12")
    assert details.followers[0].vault_equity == Decimal("123.456")
    assert details.followers[0].all_time_pnl == Decimal("23.5")
    assert details.portfolio[0]["window"] == "allTime"
    assert details.follower_state == {"vaultEquity": "123.456"}


@pytest.mark.asyncio
async def test_hyperliquid_user_vault_equities_reject_invalid_and_duplicate_positions():
    vault = "0x" + "3" * 40

    async def invalid_handler(request):
        return httpx.Response(200, json=[{"vaultAddress": vault, "equity": "NaN"}])

    async with httpx.AsyncClient(transport=httpx.MockTransport(invalid_handler)) as client:
        with pytest.raises(ValueError, match="non-finite or out of range"):
            await HyperliquidPublicDataClient(client=client).get_user_vault_equities(ADDRESS)

    row = {"vaultAddress": vault, "equity": "1"}

    async def duplicate_handler(request):
        return httpx.Response(200, json=[row, row])

    async with httpx.AsyncClient(transport=httpx.MockTransport(duplicate_handler)) as client:
        with pytest.raises(ValueError, match="Duplicate Hyperliquid user vault"):
            await HyperliquidPublicDataClient(client=client).get_user_vault_equities(ADDRESS)


@pytest.mark.asyncio
async def test_hyperliquid_vault_discovery_is_bounded_and_reports_truncation():
    vaults = [
        {"vaultAddress": "0x" + "3" * 40, "equity": "1"},
        {"vaultAddress": "0x" + "4" * 40, "equity": "2"},
    ]

    async def handler(request):
        body = json.loads(request.content)
        if body["type"] == "userVaultEquities":
            return httpx.Response(200, json=vaults)
        if body["type"] == "vaultDetails":
            assert body["vaultAddress"] == vaults[0]["vaultAddress"]
            return httpx.Response(200, json={
                "name": "Limited vault",
                "vaultAddress": vaults[0]["vaultAddress"],
                "leader": ADDRESS.lower(),
                "description": "",
                "portfolio": [],
                "followers": [],
            })
        raise AssertionError("unexpected vault info request")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        discovery = await HyperliquidPublicDataClient(client=client).get_user_vault_discovery(
            ADDRESS, max_vault_details=1
        )
    assert len(discovery.equities.positions) == 2
    assert len(discovery.details) == 1
    assert discovery.details_complete is False
    assert discovery.stop_reason == "max_vault_details"


@pytest.mark.asyncio
async def test_hyperliquid_vault_details_reject_non_finite_follower_fields():
    vault = "0x" + "3" * 40

    async def handler(request):
        return httpx.Response(200, json={
            "name": "Invalid vault",
            "vaultAddress": vault,
            "leader": ADDRESS.lower(),
            "description": "",
            "portfolio": [],
            "followers": [{
                "user": ADDRESS.lower(), "vaultEquity": "10", "pnl": "NaN",
                "allTimePnl": "1", "daysFollowing": 1,
                "vaultEntryTime": 1000, "lockupUntil": 2000,
            }],
        })

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError, match="non-finite or out of range"):
            await HyperliquidPublicDataClient(client=client).get_vault_details(vault)