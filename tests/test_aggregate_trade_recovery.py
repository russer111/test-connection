from __future__ import annotations
from datetime import UTC, datetime
import httpx
import pytest
from bot.aggregate_trade_audit import audit_aggregate_trade_history
from bot.aggregate_trade_recovery import recover_aggregate_trade_gap
from bot.providers.binance import BinanceMarketDataClient
from bot.storage import MarketStore


def rest_rows(ids: list[int]) -> list[dict]:
    return [{"a": trade_id, "p": "100", "q": "0.01",
             "T": 1797700000000 + trade_id, "m": False} for trade_id in ids]


async def make_store(ids: list[int]) -> MarketStore:
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    now = datetime(2026, 12, 19, tzinfo=UTC)
    await store.save_aggregate_trades([{
        "symbol": "BTCUSDT", "aggregate_trade_id": trade_id,
        "price": "100", "quantity": "0.01", "quote_quantity": "1",
        "trade_time": now, "event_time": now, "aggressor_side": "buy", "source": "test",
    } for trade_id in ids])
    return store


@pytest.mark.asyncio
async def test_gap_recovery_dry_run_validates_without_writing():
    store = await make_store([100, 103])
    async def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/aggTrades")
        assert request.url.params["fromId"] == "101"
        assert request.url.params["limit"] == "2"
        return httpx.Response(200, json=rest_rows([101, 102]))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await recover_aggregate_trade_gap(
            store, BinanceMarketDataClient(client=http), symbol="BTCUSDT",
            first_missing_id=101, last_missing_id=102,
        )
    assert result.status == "validated_not_applied"
    assert result.fetched_count == 2
    assert result.inserted_count == 0
    assert result.applied is False
    assert await store.get_aggregate_trade_ids("BTCUSDT", after_id=100, through_id=102) == []
    await store.close()


@pytest.mark.asyncio
async def test_gap_recovery_apply_fills_gap_and_audit_becomes_contiguous():
    store = await make_store([100, 103])
    async def handler(request: httpx.Request) -> httpx.Response:
        start = int(request.url.params["fromId"])
        limit = int(request.url.params["limit"])
        return httpx.Response(200, json=rest_rows(list(range(start, start + limit))))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await recover_aggregate_trade_gap(
            store, BinanceMarketDataClient(client=http), symbol="BTCUSDT",
            first_missing_id=101, last_missing_id=102, apply=True,
        )
    assert result.status == "applied"
    assert result.inserted_count == 2
    persisted = await store.get_aggregate_trades("BTCUSDT")
    recovered = [row for row in persisted if row.aggregate_trade_id in {101, 102}]
    assert len(recovered) == 2
    assert all(row.source_id == "binance_spot_aggtrade" for row in recovered)
    assert all(row.provider == "binance" and row.market_type == "spot" for row in recovered)
    assert all(row.endpoint_id == "binance_spot_rest_aggtrades" for row in recovered)
    assert all(row.upstream_roots == ["binance.com"] for row in recovered)
    assert all(row.ingested_at is not None for row in recovered)
    assert all(row.provenance_hash and len(row.provenance_hash) == 64 for row in recovered)
    audit = await audit_aggregate_trade_history(store)
    assert audit.status == "complete"
    assert audit.missing_count == 0
    await store.close()


@pytest.mark.asyncio
async def test_gap_recovery_refuses_short_source_page_without_partial_write():
    store = await make_store([100, 104])
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=rest_rows([101]))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await recover_aggregate_trade_gap(
            store, BinanceMarketDataClient(client=http), symbol="BTCUSDT",
            first_missing_id=101, last_missing_id=103, apply=True,
        )
    assert result.status == "incomplete_source"
    assert result.inserted_count == 0
    assert await store.get_aggregate_trade_ids("BTCUSDT", after_id=100, through_id=103) == []
    await store.close()


@pytest.mark.asyncio
async def test_gap_recovery_refuses_existing_ids_before_calling_provider():
    store = await make_store([100, 101, 103])
    async def handler(request: httpx.Request) -> httpx.Response:
        pytest.fail("provider must not be called for a non-gap range")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await recover_aggregate_trade_gap(
            store, BinanceMarketDataClient(client=http), symbol="BTCUSDT",
            first_missing_id=101, last_missing_id=102, apply=True,
        )
    assert result.status == "conflict"
    assert result.applied is False
    await store.close()


@pytest.mark.asyncio
async def test_gap_recovery_rejects_provider_sequence_mismatch_without_writes():
    store = await make_store([100, 103])
    async def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=rest_rows([102, 103]))
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await recover_aggregate_trade_gap(
            store, BinanceMarketDataClient(client=http), symbol="BTCUSDT",
            first_missing_id=101, last_missing_id=102, apply=True,
        )
    assert result.status == "invalid_source"
    assert result.inserted_count == 0
    assert await store.get_aggregate_trade_ids("BTCUSDT", after_id=100, through_id=102) == []
    await store.close()


@pytest.mark.asyncio
async def test_gap_recovery_enforces_hard_maximum_range_before_network():
    store = await make_store([100, 20101])
    async def handler(request: httpx.Request) -> httpx.Response:
        pytest.fail("provider must not be called above the hard cap")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(ValueError, match="bounded recovery limit"):
            await recover_aggregate_trade_gap(
                store, BinanceMarketDataClient(client=http), symbol="BTCUSDT",
                first_missing_id=101, last_missing_id=20101, max_trade_ids=20000,
            )
    await store.close()


@pytest.mark.asyncio
async def test_gap_recovery_fetches_ranges_across_multiple_rest_pages():
    store = await make_store([100, 1201])
    calls = []

    async def handler(request: httpx.Request) -> httpx.Response:
        start = int(request.url.params["fromId"])
        limit = int(request.url.params["limit"])
        calls.append((start, limit))
        return httpx.Response(200, json=rest_rows(list(range(start, start + limit))))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await recover_aggregate_trade_gap(
            store, BinanceMarketDataClient(client=http), symbol="BTCUSDT",
            first_missing_id=101, last_missing_id=1200,
        )

    assert calls == [(101, 1000), (1101, 100)]
    assert result.status == "validated_not_applied"
    assert result.fetched_count == 1100
    assert result.inserted_count == 0
    assert await store.get_aggregate_trade_ids("BTCUSDT", after_id=100, through_id=1200) == []
    await store.close()


@pytest.mark.asyncio
async def test_gap_recovery_second_page_failure_never_persists_first_page():
    store = await make_store([100, 1103])
    calls = 0

    async def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        start = int(request.url.params["fromId"])
        limit = int(request.url.params["limit"])
        if calls == 1:
            return httpx.Response(200, json=rest_rows(list(range(start, start + limit))))
        return httpx.Response(200, json=rest_rows([1101]))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        result = await recover_aggregate_trade_gap(
            store, BinanceMarketDataClient(client=http), symbol="BTCUSDT",
            first_missing_id=101, last_missing_id=1102, apply=True,
        )

    assert calls == 2
    assert result.status == "incomplete_source"
    assert result.fetched_count == 1000
    assert result.inserted_count == 0
    assert result.applied is False
    assert await store.get_aggregate_trade_ids("BTCUSDT", after_id=100, through_id=1101) == []
    await store.close()


@pytest.mark.asyncio
async def test_gap_recovery_repeat_apply_fails_closed_without_duplicate_writes():
    store = await make_store([100, 103])

    async def handler(request: httpx.Request) -> httpx.Response:
        start = int(request.url.params["fromId"])
        limit = int(request.url.params["limit"])
        return httpx.Response(200, json=rest_rows(list(range(start, start + limit))))

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = BinanceMarketDataClient(client=http)
        first = await recover_aggregate_trade_gap(
            store, client, symbol="BTCUSDT",
            first_missing_id=101, last_missing_id=102, apply=True,
        )
        second = await recover_aggregate_trade_gap(
            store, client, symbol="BTCUSDT",
            first_missing_id=101, last_missing_id=102, apply=True,
        )

    assert first.status == "applied"
    assert first.inserted_count == 2
    assert second.status == "conflict"
    assert second.inserted_count == 0
    assert await store.get_aggregate_trade_ids("BTCUSDT", after_id=100, through_id=103) == [101, 102, 103]
    await store.close()
