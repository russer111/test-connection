from datetime import UTC, datetime
from decimal import Decimal

import pytest

from bot.trade_flow import (
    TradeFlowWindow,
    normalize_aggregate_trade,
)


def payload(trade_id=1, *, maker=False, price="100", quantity="2", time_ms=1000):
    return {
        "e": "aggTrade",
        "E": time_ms,
        "s": "BTCUSDT",
        "a": trade_id,
        "p": price,
        "q": quantity,
        "T": time_ms,
        "m": maker,
    }


def test_normalize_aggtrade_maps_maker_flag_to_aggressor_side():
    buyer_aggressor = normalize_aggregate_trade(payload(maker=False))
    seller_aggressor = normalize_aggregate_trade(payload(trade_id=2, maker=True))
    assert buyer_aggressor.aggressor_side == "buy"
    assert buyer_aggressor.signed_quote_quantity == Decimal("200")
    assert seller_aggressor.aggressor_side == "sell"
    assert seller_aggressor.signed_quote_quantity == Decimal("-200")
    assert buyer_aggressor.trade_time == datetime.fromtimestamp(1, tz=UTC)


@pytest.mark.parametrize("changes", [
    {"e": "depthUpdate"},
    {"s": "BTC/USDT"},
    {"p": "NaN"},
    {"q": "0"},
    {"p": "-1"},
    {"m": "false"},
    {"a": -1},
    {"a": 1.5},
    {"a": 1.0},
    {"a": True},
    {"a": "1"},
    {"a": "1.5"},
    {"T": -1},
    {"T": 1000.5},
    {"E": 1000.5},
    {"T": "1000"},
    {"E": "1000"},
    {"E": True},
])
def test_normalizer_rejects_malformed_or_unsafe_payload(changes):
    raw = payload()
    raw.update(changes)
    with pytest.raises(ValueError):
        normalize_aggregate_trade(raw, expected_symbol="BTCUSDT")


def test_normalizer_rejects_wrong_symbol():
    with pytest.raises(ValueError, match="symbol mismatch"):
        normalize_aggregate_trade(payload(), expected_symbol="ETHUSDT")


def test_trade_flow_calculates_quote_cvd_and_marks_sequence_gaps():
    flow = TradeFlowWindow(window_seconds=300)
    assert flow.add(normalize_aggregate_trade(payload(10, maker=False))) == "accepted"
    assert flow.add(normalize_aggregate_trade(payload(11, maker=True, price="50", quantity="2"))) == "accepted"
    assert flow.add(normalize_aggregate_trade(payload(13, maker=False, price="10", quantity="1"))) == "accepted"
    snapshot = flow.snapshot()
    assert snapshot["buy_quote_volume"] == "210"
    assert snapshot["sell_quote_volume"] == "100"
    assert snapshot["cvd_quote"] == "110"
    assert snapshot["gap_count"] == 1
    assert snapshot["coverage"] == "incomplete"


def test_trade_flow_deduplicates_old_ids_and_bounds_memory():
    flow = TradeFlowWindow(max_events=2)
    flow.add(normalize_aggregate_trade(payload(1)))
    assert flow.add(normalize_aggregate_trade(payload(1))) == "duplicate"
    flow.add(normalize_aggregate_trade(payload(2)))
    flow.add(normalize_aggregate_trade(payload(3)))
    snapshot = flow.snapshot()
    assert snapshot["trade_count"] == 2
    assert snapshot["duplicate_count"] == 1
    assert snapshot["dropped_count"] == 1
    assert snapshot["coverage"] == "incomplete"


def test_trade_flow_empty_snapshot_is_explicitly_unknown():
    snapshot = TradeFlowWindow().snapshot()
    assert snapshot["coverage"] == "unknown"
    assert snapshot["cvd_quote"] == "0"
