"""Read-only bounded audit of persisted Binance aggregate-trade ID coverage."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Protocol


class AggregateTradeIdStore(Protocol):
    async def get_aggregate_trade_id_bounds(self, symbol: str) -> tuple[int, int] | None: ...

    async def get_aggregate_trade_ids(
        self,
        symbol: str,
        *,
        after_id: int | None = None,
        through_id: int | None = None,
        limit: int = 5000,
    ) -> list[int]: ...


@dataclass(frozen=True, slots=True)
class AggregateTradeGap:
    first_missing_id: int
    last_missing_id: int


@dataclass(frozen=True, slots=True)
class AggregateTradeHistoryAudit:
    symbol: str
    status: str
    first_id: int | None
    last_id: int | None
    observed_count: int
    expected_count: int
    missing_count: int
    pages_scanned: int
    scan_complete: bool
    gap_ranges: tuple[AggregateTradeGap, ...] = ()
    gap_ranges_truncated: bool = False

    def to_payload(self) -> dict[str, object]:
        return {
            "symbol": self.symbol,
            "status": self.status,
            "scope": "persisted_minimum_id_through_maximum_id",
            "first_id": self.first_id,
            "last_id": self.last_id,
            "observed_count": self.observed_count,
            "expected_count": self.expected_count,
            "missing_count": self.missing_count,
            "pages_scanned": self.pages_scanned,
            "scan_complete": self.scan_complete,
            "gap_ranges": [
                {"first_missing_id": gap.first_missing_id, "last_missing_id": gap.last_missing_id}
                for gap in self.gap_ranges
            ],
            "gap_ranges_truncated": self.gap_ranges_truncated,
            "read_only": True,
            "execution_authorized": False,
        }


async def _audit_aggregate_trade_history_with_reader(
    store: AggregateTradeIdStore,
    *,
    symbol: str = "BTCUSDT",
    page_size: int = 5000,
    max_pages: int = 20,
    max_gap_ranges: int = 100,
) -> AggregateTradeHistoryAudit:
    """Scan persisted IDs from min to max with a strict page and output bound.

    The audit never changes storage. A truncated scan is never reported as complete
    or gap-free. Concurrent historical backfills should be paused during the scan.
    """
    normalized = str(symbol).strip().upper()
    if re.fullmatch(r"[A-Z0-9]{5,20}", normalized) is None:
        raise ValueError("symbol must be a normalized market symbol")
    if type(page_size) is not int or not 1 <= page_size <= 20_000:
        raise ValueError("page_size must be between 1 and 20000")
    if type(max_pages) is not int or not 1 <= max_pages <= 100:
        raise ValueError("max_pages must be between 1 and 100")
    if type(max_gap_ranges) is not int or not 0 <= max_gap_ranges <= 1000:
        raise ValueError("max_gap_ranges must be between 0 and 1000")

    bounds = await store.get_aggregate_trade_id_bounds(normalized)
    if bounds is None:
        return AggregateTradeHistoryAudit(
            symbol=normalized, status="no_data", first_id=None, last_id=None,
            observed_count=0, expected_count=0, missing_count=0, pages_scanned=0,
            scan_complete=True,
        )

    first_id, last_id = bounds
    if type(first_id) is not int or type(last_id) is not int or first_id < 0 or last_id < first_id:
        raise ValueError("store returned invalid aggregate-trade ID bounds")

    cursor = first_id - 1
    observed_count = 0
    missing_count = 0
    pages_scanned = 0
    gaps: list[AggregateTradeGap] = []
    gaps_truncated = False
    scan_complete = False
    inconsistent = False

    def record_gap(start: int, end: int) -> None:
        nonlocal missing_count, gaps_truncated
        if end < start:
            return
        missing_count += end - start + 1
        if len(gaps) < max_gap_ranges:
            gaps.append(AggregateTradeGap(start, end))
        else:
            gaps_truncated = True

    while pages_scanned < max_pages and cursor < last_id:
        ids = await store.get_aggregate_trade_ids(
            normalized, after_id=cursor if cursor >= 0 else None,
            through_id=last_id, limit=page_size
        )
        pages_scanned += 1
        if not ids:
            inconsistent = True
            break
        # A store must honor the requested page bound. Reject an oversized page
        # before consuming any IDs so the scan's work bound remains enforceable.
        if len(ids) > page_size:
            inconsistent = True
            break
        for trade_id in ids:
            if type(trade_id) is not int or trade_id <= cursor or trade_id > last_id:
                inconsistent = True
                break
            if trade_id > cursor + 1:
                record_gap(cursor + 1, trade_id - 1)
            cursor = trade_id
            observed_count += 1
        if inconsistent:
            break
        if cursor == last_id:
            scan_complete = True
            break
        if len(ids) < page_size:
            inconsistent = True
            break

    expected_count = last_id - first_id + 1
    status = (
        "inconsistent" if inconsistent
        else "truncated" if not scan_complete
        else "gaps_detected" if missing_count
        else "complete"
    )
    return AggregateTradeHistoryAudit(
        symbol=normalized, status=status, first_id=first_id, last_id=last_id,
        observed_count=observed_count, expected_count=expected_count,
        missing_count=missing_count, pages_scanned=pages_scanned,
        scan_complete=scan_complete, gap_ranges=tuple(gaps),
        gap_ranges_truncated=gaps_truncated,
    )



async def audit_aggregate_trade_history(
    store: AggregateTradeIdStore,
    *,
    symbol: str = "BTCUSDT",
    page_size: int = 5000,
    max_pages: int = 20,
    max_gap_ranges: int = 100,
) -> AggregateTradeHistoryAudit:
    """Audit through a single database snapshot when the store supports it."""
    snapshot_factory = getattr(store, "aggregate_trade_id_snapshot", None)
    if callable(snapshot_factory):
        async with snapshot_factory() as snapshot:
            return await _audit_aggregate_trade_history_with_reader(
                snapshot,
                symbol=symbol,
                page_size=page_size,
                max_pages=max_pages,
                max_gap_ranges=max_gap_ranges,
            )
    # Lightweight protocol fakes remain useful for isolated algorithm tests.
    return await _audit_aggregate_trade_history_with_reader(
        store,
        symbol=symbol,
        page_size=page_size,
        max_pages=max_pages,
        max_gap_ranges=max_gap_ranges,
    )
