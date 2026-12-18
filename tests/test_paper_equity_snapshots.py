from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.storage import MarketStore


NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)


def valuation(equity, cash, market, *, observed_at=NOW):
    return {
        "status": "complete",
        "observed_at": observed_at.isoformat(),
        "base_currency": "USD",
        "cash_balance_usd": str(cash),
        "market_value_usd": str(market),
        "unrealized_pnl_usd": "10",
        "equity_usd": str(equity),
        "live_execution_enabled": False,
        "valued_positions": [],
        "unvalued_assets": [],
    }


@pytest.mark.asyncio
async def test_equity_snapshots_are_append_only_idempotent_and_track_drawdown():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id="snapshot-strategy", initial_cash="1000", event_key="snapshot-deposit"
    )
    first = await store.record_paper_equity_snapshot(
        strategy_id="snapshot-strategy", snapshot_key="equity-001",
        valuation=valuation("1000", "500", "500"),
    )
    replay = await store.record_paper_equity_snapshot(
        strategy_id="snapshot-strategy", snapshot_key="equity-001",
        valuation=valuation("1000", "500", "500"),
    )
    assert first["replayed"] is False
    assert replay["replayed"] is True
    await store.record_paper_equity_snapshot(
        strategy_id="snapshot-strategy", snapshot_key="equity-002",
        valuation=valuation("1100", "500", "600", observed_at=NOW + timedelta(minutes=1)),
    )
    await store.record_paper_equity_snapshot(
        strategy_id="snapshot-strategy", snapshot_key="equity-003",
        valuation=valuation("990", "500", "490", observed_at=NOW + timedelta(minutes=2)),
    )
    history = await store.get_paper_equity_history("snapshot-strategy")
    assert history["snapshot_count"] == 3
    assert Decimal(history["max_drawdown_pct"]) == Decimal("10")
    assert [point["equity_usd"] for point in history["points"]] == ["1000.0000000000", "1100.0000000000", "990.0000000000"]
    await store.close()


@pytest.mark.asyncio
async def test_equity_snapshot_rejects_partial_or_inconsistent_valuation():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id="snapshot-strategy", initial_cash="1000", event_key="snapshot-deposit-2"
    )
    with pytest.raises(ValueError, match="only complete"):
        await store.record_paper_equity_snapshot(
            strategy_id="snapshot-strategy", snapshot_key="partial",
            valuation={**valuation("1000", "500", "500"), "status": "partial"},
        )
    with pytest.raises(ValueError, match="equity must equal"):
        await store.record_paper_equity_snapshot(
            strategy_id="snapshot-strategy", snapshot_key="bad-math",
            valuation=valuation("1001", "500", "500"),
        )
    await store.close()


@pytest.mark.asyncio
async def test_equity_snapshot_rejects_changed_payload_for_existing_key():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id="snapshot-strategy", initial_cash="1000", event_key="snapshot-deposit-3"
    )
    await store.record_paper_equity_snapshot(
        strategy_id="snapshot-strategy", snapshot_key="same-key",
        valuation=valuation("1000", "500", "500"),
    )
    with pytest.raises(ValueError, match="different content"):
        await store.record_paper_equity_snapshot(
            strategy_id="snapshot-strategy", snapshot_key="same-key",
            valuation=valuation("999", "499", "500"),
        )
    await store.close()


@pytest.mark.asyncio
async def test_equity_history_limit_keeps_newest_points_in_chronological_order():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    await store.open_paper_portfolio(
        strategy_id="history-window", initial_cash="1000", event_key="history-window-deposit"
    )
    values = [("1000", "1000", "0"), ("1200", "1000", "200"),
              ("1100", "1000", "100"), ("900", "900", "0"),
              ("950", "900", "50")]
    for index, (equity, cash, market) in enumerate(values):
        await store.record_paper_equity_snapshot(
            strategy_id="history-window",
            snapshot_key=f"window-{index}",
            valuation=valuation(
                equity, cash, market, observed_at=NOW + timedelta(minutes=index)
            ),
        )

    history = await store.get_paper_equity_history("history-window", limit=3)
    assert history["snapshot_count"] == 3
    assert [point["snapshot_key"] for point in history["points"]] == [
        "window-2", "window-3", "window-4"
    ]
    assert [point["equity_usd"] for point in history["points"]] == [
        "1100.0000000000", "900.0000000000", "950.0000000000"
    ]
    # Drawdown is computed within the returned chronological window.
    assert Decimal(history["max_drawdown_pct"]) == (
        Decimal("200") / Decimal("1100") * Decimal("100")
    )
    await store.close()
