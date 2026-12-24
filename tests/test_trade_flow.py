import asyncio
import json
import logging
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from bot.trade_flow import (
    TradeFlowWindow,
    normalize_aggregate_trade,
    normalize_rest_aggregate_trade,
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
    assert buyer_aggressor.raw_payload == payload(maker=False)
    assert len(buyer_aggressor.raw_payload_sha256) == 64
    assert buyer_aggressor.received_at.tzinfo is not None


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



def test_trade_flow_rejects_out_of_order_trade_time_and_marks_coverage_incomplete():
    flow = TradeFlowWindow()
    first = normalize_aggregate_trade(payload(10, time_ms=2000))
    earlier = normalize_aggregate_trade(payload(11, time_ms=1000))
    assert flow.add(first) == "accepted"
    assert flow.add(earlier) == "out_of_order"
    snapshot = flow.snapshot()
    assert snapshot["trade_count"] == 1
    assert snapshot["out_of_order_count"] == 1
    assert snapshot["coverage"] == "incomplete"


def test_trade_flow_empty_snapshot_reports_out_of_order_counter():
    assert TradeFlowWindow().snapshot()["out_of_order_count"] == 0


def test_aggregate_trade_stream_rejects_stale_and_future_events():
    import time
    from bot.trade_flow import BinanceAggregateTradeStream, TradeStreamError

    stream = BinanceAggregateTradeStream(max_event_age_seconds=1)
    stale = normalize_aggregate_trade(payload(time_ms=1000))
    with pytest.raises(TradeStreamError, match="Stale"):
        stream._validate_freshness(stale, now=10_000)

    now_ms = int(time.time() * 1000)
    future = normalize_aggregate_trade(payload(time_ms=now_ms + 10_000))
    with pytest.raises(TradeStreamError, match="Future-dated"):
        stream._validate_freshness(future, now=now_ms / 1000)


def test_aggregate_trade_stream_rejects_large_trade_event_delay():
    import time
    from bot.trade_flow import BinanceAggregateTradeStream, TradeStreamError

    now_ms = int(time.time() * 1000)
    raw = payload(time_ms=now_ms - 20_000)
    raw["E"] = now_ms
    trade = normalize_aggregate_trade(raw)
    stream = BinanceAggregateTradeStream(max_trade_event_delay_seconds=5)
    with pytest.raises(TradeStreamError, match="delay"):
        stream._validate_freshness(trade, now=now_ms / 1000)



def test_trade_flow_requires_sequence_confirmation_before_contiguous_coverage():
    flow = TradeFlowWindow()
    first = normalize_aggregate_trade(payload(10))
    second = normalize_aggregate_trade(payload(11, time_ms=2000))
    assert flow.add(first) == "accepted"
    assert flow.snapshot()["coverage"] == "warming_up"
    assert flow.add(second) == "accepted"
    assert flow.snapshot()["coverage"] == "observed_contiguous"


def test_trade_flow_reestablishes_contiguous_coverage_after_window_expires():
    flow = TradeFlowWindow(window_seconds=5)
    assert flow.add(normalize_aggregate_trade(payload(100, time_ms=1000))) == "accepted"
    assert flow.add(normalize_aggregate_trade(payload(102, time_ms=2000))) == "accepted"
    assert flow.snapshot()["coverage"] == "incomplete"
    assert flow.snapshot()["gap_count"] == 1

    # Once the old gap and trades leave the five-second event-time window,
    # the next two sequential live events establish a clean new baseline.
    assert flow.add(normalize_aggregate_trade(payload(500, time_ms=8000))) == "accepted"
    assert flow.snapshot()["coverage"] == "warming_up"
    assert flow.add(normalize_aggregate_trade(payload(501, time_ms=9000))) == "accepted"
    snapshot = flow.snapshot()
    assert snapshot["coverage"] == "observed_contiguous"
    assert snapshot["gap_count"] == 0


@pytest.mark.asyncio
async def test_aggregate_trade_stream_logs_connection_and_first_delivered_event(monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    import time
    from bot import trade_flow

    now_ms = int(time.time() * 1000)
    event = payload(trade_id=42, time_ms=now_ms)

    class OneEventWebSocket:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        def __aiter__(self):
            async def generate():
                yield json.dumps(event)
            return generate()

    monkeypatch.setattr(
        trade_flow.websockets, "connect", lambda *args, **kwargs: OneEventWebSocket()
    )
    received = []

    async def on_trade(trade):
        received.append(trade)

    await trade_flow.BinanceAggregateTradeStream().run_once("BTCUSDT", on_trade)

    assert [trade.aggregate_trade_id for trade in received] == [42]
    assert "Aggregate-trade WebSocket connected symbol=BTCUSDT" in caplog.text
    assert "Aggregate-trade events delivered symbol=BTCUSDT received=1 delivered=1 last_aggregate_trade_id=42" in caplog.text
    assert "Aggregate-trade WebSocket ended symbol=BTCUSDT received_events=1 delivered_events=1" in caplog.text


def test_trade_flow_classifies_replayed_older_id_as_duplicate():
    flow = TradeFlowWindow()
    assert flow.add(normalize_aggregate_trade(payload(10, time_ms=2000))) == "accepted"
    replay = normalize_aggregate_trade(payload(10, time_ms=1000))
    assert flow.add(replay) == "duplicate"
    snapshot = flow.snapshot()
    assert snapshot["duplicate_count"] == 1
    assert snapshot["out_of_order_count"] == 0
    assert snapshot["trade_count"] == 1


def test_rest_aggregate_trade_marks_trade_time_fallback_and_source():
    trade = normalize_rest_aggregate_trade(
        {"a": 77, "p": "10", "q": "2", "T": 5000, "m": True},
        expected_symbol="BTCUSDT",
    )
    assert trade.aggregate_trade_id == 77
    assert trade.trade_time == datetime.fromtimestamp(5, tz=UTC)
    assert trade.event_time == trade.trade_time
    assert trade.source == "binance_spot_aggtrade_rest"
    assert trade.aggressor_side == "sell"


@pytest.mark.asyncio
async def test_aggregate_trade_stream_buffers_websocket_until_recovery_finishes(monkeypatch):
    import time
    from bot import trade_flow

    now_ms = int(time.time() * 1000)
    events = [payload(trade_id=101, time_ms=now_ms), payload(trade_id=102, time_ms=now_ms + 1)]

    class TwoEventWebSocket:
        async def __aenter__(self):
            return self
        async def __aexit__(self, exc_type, exc, tb):
            return None
        def __aiter__(self):
            async def generate():
                for event in events:
                    yield json.dumps(event)
            return generate()

    monkeypatch.setattr(
        trade_flow.websockets, "connect", lambda *args, **kwargs: TwoEventWebSocket()
    )
    order = []
    async def on_connected():
        await asyncio.sleep(0)
        order.append("recovery")
        return 100
    async def on_trade(trade):
        order.append(trade.aggregate_trade_id)

    await trade_flow.BinanceAggregateTradeStream().run_once(
        "BTCUSDT", on_trade, on_connected=on_connected
    )
    assert order == ["recovery", 101, 102]



@pytest.mark.asyncio
async def test_aggregate_trade_stream_fails_closed_when_empty_recovery_leaves_live_id_gap(monkeypatch):
    import time
    from bot import trade_flow
    from bot.trade_flow import BinanceAggregateTradeStream, TradeStreamError

    now_ms = int(time.time() * 1000)
    event = payload(trade_id=12, time_ms=now_ms)

    class OneEventWebSocket:
        async def __aenter__(self):
            return self
        async def __aexit__(self, exc_type, exc, tb):
            return None
        def __aiter__(self):
            async def generate():
                yield json.dumps(event)
            return generate()

    monkeypatch.setattr(
        trade_flow.websockets, "connect", lambda *args, **kwargs: OneEventWebSocket()
    )

    async def empty_recovery():
        # REST returned no rows; the persisted high-water mark was 10.
        return 10

    async def on_trade(trade):
        pytest.fail("A non-contiguous buffered live event must never be delivered")

    with pytest.raises(TradeStreamError, match="expected 11, received 12"):
        await BinanceAggregateTradeStream().run_once(
            "BTCUSDT", on_trade, on_connected=empty_recovery
        )
