from __future__ import annotations

import pytest
from datetime import UTC, datetime

from bot.aggregate_trade_audit import audit_aggregate_trade_history


class FakeAggregateTradeIdStore:
    def __init__(self, ids):
        self.ids = list(ids)
        self.calls = []

    async def get_aggregate_trade_id_bounds(self, symbol):
        assert symbol == "BTCUSDT"
        if not self.ids:
            return None
        return min(self.ids), max(self.ids)

    async def get_aggregate_trade_ids(self, symbol, *, after_id=None, through_id=None, limit=5000):
        self.calls.append((symbol, after_id, through_id, limit))
        rows = [value for value in self.ids if (after_id is None or value > after_id)
                and (through_id is None or value <= through_id)]
        return sorted(rows)[:limit]


@pytest.mark.asyncio
async def test_history_audit_reports_complete_contiguous_id_range_across_pages():
    store = FakeAggregateTradeIdStore([10, 11, 12, 13])
    report = await audit_aggregate_trade_history(store, page_size=2, max_pages=5)

    assert report.status == "complete"
    assert report.scan_complete is True
    assert report.first_id == 10
    assert report.last_id == 13
    assert report.expected_count == report.observed_count == 4
    assert report.missing_count == 0
    assert report.pages_scanned == 2
    assert report.gap_ranges == ()
    assert report.to_payload()["read_only"] is True
    assert report.to_payload()["execution_authorized"] is False


@pytest.mark.asyncio
async def test_history_audit_reports_exact_missing_ranges_and_counts():
    store = FakeAggregateTradeIdStore([10, 11, 14, 18])
    report = await audit_aggregate_trade_history(store, page_size=2, max_pages=5)

    assert report.status == "gaps_detected"
    assert report.scan_complete is True
    assert report.expected_count == 9
    assert report.observed_count == 4
    assert report.missing_count == 5
    assert [(gap.first_missing_id, gap.last_missing_id) for gap in report.gap_ranges] == [
        (12, 13), (15, 17)
    ]


@pytest.mark.asyncio
async def test_history_audit_never_calls_a_truncated_scan_complete():
    store = FakeAggregateTradeIdStore([1, 2, 3, 4, 5])
    report = await audit_aggregate_trade_history(store, page_size=2, max_pages=1)

    assert report.status == "truncated"
    assert report.scan_complete is False
    assert report.observed_count == 2
    assert report.expected_count == 5
    assert report.missing_count == 0


@pytest.mark.asyncio
async def test_history_audit_bounds_reported_gap_ranges_without_losing_total_count():
    store = FakeAggregateTradeIdStore([1, 3, 5, 7])
    report = await audit_aggregate_trade_history(
        store, page_size=2, max_pages=5, max_gap_ranges=1
    )

    assert report.status == "gaps_detected"
    assert report.missing_count == 3
    assert len(report.gap_ranges) == 1
    assert report.gap_ranges_truncated is True


@pytest.mark.asyncio
async def test_history_audit_reports_empty_store_without_claiming_market_history():
    report = await audit_aggregate_trade_history(FakeAggregateTradeIdStore([]))
    assert report.status == "no_data"
    assert report.scan_complete is True
    assert report.first_id is None
    assert report.last_id is None
    assert report.expected_count == 0


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"symbol": "BTC/USDT"}, "normalized market symbol"),
        ({"page_size": 0}, "page_size"),
        ({"page_size": True}, "page_size"),
        ({"max_pages": 0}, "max_pages"),
        ({"max_gap_ranges": -1}, "max_gap_ranges"),
    ],
)
@pytest.mark.asyncio
async def test_history_audit_rejects_unbounded_or_invalid_configuration(kwargs, message):
    with pytest.raises(ValueError, match=message):
        await audit_aggregate_trade_history(FakeAggregateTradeIdStore([1, 2]), **kwargs)


@pytest.mark.asyncio
async def test_history_audit_handles_zero_as_first_persisted_id():
    store = FakeAggregateTradeIdStore([0, 1, 2])
    report = await audit_aggregate_trade_history(store, page_size=2, max_pages=3)

    assert report.status == "complete"
    assert report.scan_complete is True
    assert report.first_id == 0
    assert report.last_id == 2
    assert report.expected_count == report.observed_count == 3
    assert report.missing_count == 0
    assert store.calls[0][1] is None


@pytest.mark.asyncio
async def test_history_audit_marks_missing_page_as_inconsistent_not_complete():
    class VanishingRowsStore(FakeAggregateTradeIdStore):
        async def get_aggregate_trade_ids(self, symbol, *, after_id=None, through_id=None, limit=5000):
            self.calls.append((symbol, after_id, through_id, limit))
            return []

    report = await audit_aggregate_trade_history(VanishingRowsStore([10, 12]))

    assert report.status == "inconsistent"
    assert report.scan_complete is False
    assert report.observed_count == 0
    assert report.missing_count == 0


@pytest.mark.asyncio
async def test_history_audit_marks_out_of_order_or_duplicate_ids_inconsistent():
    class UnorderedRowsStore(FakeAggregateTradeIdStore):
        async def get_aggregate_trade_ids(self, symbol, *, after_id=None, through_id=None, limit=5000):
            self.calls.append((symbol, after_id, through_id, limit))
            return [10, 10]

    report = await audit_aggregate_trade_history(UnorderedRowsStore([10, 11]))

    assert report.status == "inconsistent"
    assert report.scan_complete is False
    assert report.observed_count == 1



@pytest.mark.asyncio
async def test_history_audit_rejects_oversized_page_before_counting_any_ids():
    class OversizedPageStore(FakeAggregateTradeIdStore):
        async def get_aggregate_trade_ids(self, symbol, *, after_id=None, through_id=None, limit=5000):
            self.calls.append((symbol, after_id, through_id, limit))
            return [10, 11, 12]

    report = await audit_aggregate_trade_history(
        OversizedPageStore([10, 11, 12]), page_size=2, max_pages=2
    )

    assert report.status == "inconsistent"
    assert report.scan_complete is False
    assert report.pages_scanned == 1
    assert report.observed_count == 0
    assert report.missing_count == 0


@pytest.mark.asyncio
async def test_storage_audit_uses_one_sqlite_snapshot_during_concurrent_delete(tmp_path):
    from sqlalchemy import text
    from bot.storage import MarketStore

    database = tmp_path / "aggregate-audit-snapshot.db"
    store = MarketStore(f"sqlite+aiosqlite:///{database}")
    try:
        async with store.engine.connect() as connection:
            await connection.exec_driver_sql("PRAGMA journal_mode=WAL")
        await store.initialize()
        base = {
            "symbol": "BTCUSDT",
            "price": "65000",
            "quantity": "0.01",
            "quote_quantity": "650",
            "trade_time": datetime(2026, 12, 19, tzinfo=UTC),
            "event_time": __import__("datetime").datetime(2026, 12, 19, tzinfo=__import__("datetime").UTC),
            "aggressor_side": "buy",
            "source": "snapshot_test",
        }
        await store.save_aggregate_trades([
            {**base, "aggregate_trade_id": trade_id} for trade_id in (10, 11, 12, 13)
        ])

        async with store.aggregate_trade_id_snapshot() as snapshot:
            assert await snapshot.get_aggregate_trade_id_bounds("BTCUSDT") == (10, 13)
            assert await snapshot.get_aggregate_trade_ids(
                "BTCUSDT", after_id=9, through_id=13, limit=2
            ) == [10, 11]

            async with store.engine.begin() as writer:
                await writer.execute(text(
                    "DELETE FROM aggregate_trade_records "
                    "WHERE symbol = 'BTCUSDT' AND aggregate_trade_id = 12"
                ))

            # The audit keeps seeing the pre-delete snapshot, despite a committed writer.
            assert await snapshot.get_aggregate_trade_ids(
                "BTCUSDT", after_id=11, through_id=13, limit=2
            ) == [12, 13]

        # A fresh transaction sees the deletion, proving the concurrent write committed.
        assert await store.get_aggregate_trade_ids(
            "BTCUSDT", after_id=11, through_id=13, limit=2
        ) == [13]
    finally:
        await store.close()
