import asyncio
import json
import logging
from decimal import Decimal

import pytest

from bot.orderbook_stream import LocalOrderBook, OrderBookSequenceError


def make_snapshot():
    return {
        "lastUpdateId": 100,
        "bids": [["100", "2"], ["99", "4"]],
        "asks": [["101", "3"], ["102", "5"]],
    }


def test_local_book_bridges_overlapping_update_and_applies_absolute_quantities():
    book = LocalOrderBook(make_snapshot())
    result = book.apply_event({
        "U": 100, "u": 102,
        "b": [["100", "0"], ["99", "7"], ["98", "1"]],
        "a": [["101", "6"]],
    })
    assert result == "applied"
    assert book.last_update_id == 102
    assert Decimal("100") not in book.bids
    assert book.bids[Decimal("99")] == Decimal("7")
    assert book.asks[Decimal("101")] == Decimal("6")


def test_local_book_ignores_duplicate_updates():
    book = LocalOrderBook(make_snapshot())
    result = book.apply_event({"U": 99, "u": 100, "b": [], "a": []})
    assert result == "duplicate"
    assert book.last_update_id == 100


def test_local_book_rejects_sequence_gap_and_does_not_apply_event():
    book = LocalOrderBook(make_snapshot())
    with pytest.raises(OrderBookSequenceError):
        book.apply_event({"U": 102, "u": 103, "b": [["100", "0"]], "a": []})
    assert book.last_update_id == 100
    assert Decimal("100") in book.bids


def test_local_book_rejects_malformed_event_atomically():
    book = LocalOrderBook(make_snapshot())
    before_bids = dict(book.bids)
    before_asks = dict(book.asks)
    with pytest.raises(ValueError, match="diff-depth quantity"):
        book.apply_event({
            "U": 101, "u": 101,
            "b": [["100", "0"]],
            "a": [["101", "-1"]],
        })
    assert book.last_update_id == 100
    assert book.bids == before_bids
    assert book.asks == before_asks


def test_local_book_rejects_crossed_update_atomically():
    book = LocalOrderBook(make_snapshot())
    before_bids, before_asks = dict(book.bids), dict(book.asks)
    with pytest.raises(ValueError, match="crossed"):
        book.apply_event({
            "U": 101, "u": 101,
            "b": [["102", "1"]],
            "a": [],
        })
    assert book.last_update_id == 100
    assert book.bids == before_bids
    assert book.asks == before_asks


def test_local_book_rejects_crossed_rest_snapshot():
    snapshot = make_snapshot()
    snapshot["bids"] = [["101", "2"]]
    with pytest.raises(ValueError, match="crossed"):
        LocalOrderBook(snapshot)


def test_local_book_rejects_invalid_sequence_range_without_mutation():
    book = LocalOrderBook(make_snapshot())
    with pytest.raises(ValueError, match="Invalid depth update ID range"):
        book.apply_event({"U": 102, "u": 101, "b": [["100", "0"]], "a": []})
    assert book.last_update_id == 100
    assert Decimal("100") in book.bids


@pytest.mark.parametrize(
    ("first_id", "final_id"),
    [
        (True, 101),
        (101, False),
        (101.5, 102),
        (101, 102.5),
        ("101", 102),
        (101, "102"),
        (-1, 101),
        (101, -1),
    ],
)
def test_local_book_rejects_non_integer_or_negative_update_identity_atomically(first_id, final_id):
    book = LocalOrderBook(make_snapshot())
    before_bids, before_asks = dict(book.bids), dict(book.asks)
    with pytest.raises(ValueError, match="Invalid depth update ID range"):
        book.apply_event({"U": first_id, "u": final_id, "b": [["100", "0"]], "a": []})
    assert book.last_update_id == 100
    assert book.bids == before_bids
    assert book.asks == before_asks


def test_local_book_rejects_boolean_snapshot_update_identity():
    snapshot = make_snapshot()
    snapshot["lastUpdateId"] = True
    with pytest.raises(ValueError, match="Invalid REST snapshot update ID"):
        LocalOrderBook(snapshot)


def test_local_book_bounds_levels_and_validates_limit():
    book = LocalOrderBook(make_snapshot(), max_levels=1)
    assert list(book.bids) == [Decimal("100")]
    assert list(book.asks) == [Decimal("101")]
    with pytest.raises(ValueError, match="max_levels"):
        LocalOrderBook(make_snapshot(), max_levels=0)


def test_local_book_removes_zero_levels_and_exports_sorted_payload():
    book = LocalOrderBook(make_snapshot())
    book.apply_event({"U": 101, "u": 101, "b": [["100", "0"]], "a": []})
    payload = book.as_payload(123456)
    assert payload["sequence_status"] == "synchronised"
    assert payload["bids"][0][0] == "99"
    assert all(Decimal(payload["bids"][i][0]) >= Decimal(payload["bids"][i + 1][0]) for i in range(len(payload["bids"]) - 1))


class FakeSnapshotClient:
    async def get_order_book(self, symbol="BTCUSDT", limit=5000):
        return make_snapshot()


class FakeWebSocket:
    def __init__(self, events):
        self.events = events

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    def __aiter__(self):
        async def generate():
            for event in self.events:
                await asyncio.sleep(0.002)
                yield json.dumps(event)
            while True:
                await asyncio.sleep(0.002)
                yield json.dumps({"e": "depthUpdate", "U": 102, "u": 102, "E": int(__import__("time").time() * 1000), "b": [], "a": []})
        return generate()


class StopAfterSample(Exception):
    pass


@pytest.mark.asyncio
async def test_websocket_stream_bridges_snapshot_then_samples_synchronised_book(monkeypatch, caplog):
    caplog.set_level(logging.INFO)
    from bot import orderbook_stream

    import time
    event_time = int(time.time() * 1000)
    events = [
        {"e": "depthUpdate", "U": 99, "u": 100, "E": event_time, "b": [], "a": []},
        {"e": "depthUpdate", "U": 101, "u": 101, "E": event_time, "b": [["100", "1.5"]], "a": []},
        {"e": "depthUpdate", "U": 102, "u": 102, "E": event_time, "b": [], "a": [["101", "4"]]},
    ]
    monkeypatch.setattr(orderbook_stream.websockets, "connect", lambda *args, **kwargs: FakeWebSocket(events))
    received = []

    async def on_sample(payload):
        received.append(payload)
        if len(received) == 2:
            raise StopAfterSample

    stream = orderbook_stream.BinanceOrderBookStream(FakeSnapshotClient())
    with pytest.raises(StopAfterSample):
        await stream.run_once("BTCUSDT", on_sample, sample_interval_seconds=0.01)
    assert received
    assert received[0]["sequence_status"] == "synchronised"
    assert received[0]["lastUpdateId"] >= 102
    assert ["100", "1.5"] in received[0]["bids"]
    assert ["101", "4"] in received[0]["asks"]
    from datetime import datetime
    received_at = datetime.fromisoformat(received[0]["latest_update_received_at"])
    snapshot_received_at = datetime.fromisoformat(received[0]["snapshot_received_at"])
    sampled_at = datetime.fromisoformat(received[0]["sampled_at"])
    assert received_at.tzinfo is not None
    assert snapshot_received_at.tzinfo is not None
    assert snapshot_received_at <= sampled_at
    assert received_at <= sampled_at
    for digest_field in (
        "snapshot_payload_sha256",
        "latest_update_payload_sha256",
        "bridge_evidence_sha256",
    ):
        assert len(received[0][digest_field]) == 64
        assert all(char in "0123456789abcdef" for char in received[0][digest_field])
    assert received[0]["bridge_snapshot_update_id"] == 100
    assert received[0]["bridge_first_update_id"] == 101
    assert received[0]["bridge_latest_update_id"] == received[0]["lastUpdateId"]
    assert received[0]["bridge_applied_event_count"] >= 2
    assert len(received[0]["bridge_event_payload_sha256"]) == (
        received[0]["bridge_applied_event_count"]
    )
    import hashlib
    seed = hashlib.sha256(
        b"binance-spot-l2-snapshot-v1:"
        + bytes.fromhex(received[0]["snapshot_payload_sha256"])
    ).hexdigest()
    assert received[0]["bridge_previous_evidence_sha256"] == seed
    recomputed = seed
    for event_digest in received[0]["bridge_event_payload_sha256"]:
        recomputed = hashlib.sha256(
            b"binance-spot-l2-bridge-v1:"
            + bytes.fromhex(recomputed) + bytes.fromhex(event_digest)
        ).hexdigest()
    normalized_book = {
        "symbol": "BTCUSDT",
        "last_update_id": received[0]["lastUpdateId"],
        "bids": received[0]["bids"],
        "asks": received[0]["asks"],
    }
    normalized_digest = hashlib.sha256(
        json.dumps(
            normalized_book, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
    ).hexdigest()
    assert normalized_digest == received[0]["normalized_book_sha256"]
    checkpoint = hashlib.sha256(
        b"binance-spot-l2-checkpoint-v1:"
        + bytes.fromhex(recomputed) + bytes.fromhex(normalized_digest)
    ).hexdigest()
    assert checkpoint == received[0]["bridge_evidence_sha256"]
    assert "Order-book WebSocket connected symbol=BTCUSDT" in caplog.text
    assert "Order-book snapshot bridge synchronized symbol=BTCUSDT" in caplog.text
    assert "Order-book sample callback completed symbol=BTCUSDT" in caplog.text



@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("first_id", "final_id"),
    [
        (True, 101),
        (101, False),
        (101.5, 102),
        (101, 102.5),
        ("101", 102),
        (101, "102"),
        (-1, 101),
        (101, -1),
    ],
)
async def test_websocket_snapshot_bridge_rejects_malformed_update_identity(
    monkeypatch, first_id, final_id
):
    from bot import orderbook_stream
    import time

    event = {
        "e": "depthUpdate",
        "U": first_id,
        "u": final_id,
        "E": int(time.time() * 1000),
        "b": [],
        "a": [],
    }
    monkeypatch.setattr(
        orderbook_stream.websockets,
        "connect",
        lambda *args, **kwargs: FakeWebSocket([event]),
    )
    received = []

    async def on_sample(payload):
        received.append(payload)

    stream = orderbook_stream.BinanceOrderBookStream(FakeSnapshotClient())
    with pytest.raises(ValueError, match="Invalid depth update ID range"):
        await stream.run_once("BTCUSDT", on_sample, sample_interval_seconds=0.01)
    assert received == []


@pytest.mark.asyncio
async def test_orderbook_stream_ignores_stale_duplicate_after_sequence_application(monkeypatch):
    from bot import orderbook_stream
    import time

    fresh_ms = int(time.time() * 1000)
    stale_duplicate = {
        "e": "depthUpdate", "U": 99, "u": 101, "E": 1, "b": [], "a": []
    }
    events = [
        {
            "e": "depthUpdate", "U": 101, "u": 101,
            "E": fresh_ms, "b": [], "a": [],
        },
        stale_duplicate,
        {
            "e": "depthUpdate", "U": 102, "u": 102,
            "E": fresh_ms, "b": [["100", "1.5"]], "a": [],
        },
    ]

    class ReplayWebSocket:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        def __aiter__(self):
            async def generate():
                for event in events:
                    yield json.dumps(event)
                    await asyncio.sleep(0.002)
                while True:
                    await asyncio.sleep(0.002)
                    yield json.dumps({
                        "e": "depthUpdate", "U": 102, "u": 102,
                        "E": int(time.time() * 1000), "b": [], "a": [],
                    })
            return generate()

    monkeypatch.setattr(
        orderbook_stream.websockets,
        "connect",
        lambda *args, **kwargs: ReplayWebSocket(),
    )
    received = []

    async def on_sample(payload):
        received.append(payload)
        raise StopAfterSample

    stream = orderbook_stream.BinanceOrderBookStream(
        FakeSnapshotClient(), max_event_age_seconds=0.05, max_idle_seconds=0.2
    )
    with pytest.raises(StopAfterSample):
        await stream.run_once("BTCUSDT", on_sample, sample_interval_seconds=0.02)

    assert len(received) == 1
    assert received[0]["lastUpdateId"] == 102
    assert received[0]["event_time_ms"] == fresh_ms


@pytest.mark.asyncio
async def test_orderbook_stream_rejects_stale_depth_events():
    from bot.orderbook_stream import BinanceOrderBookStream

    stream = BinanceOrderBookStream(FakeSnapshotClient(), max_event_age_seconds=1)
    with pytest.raises(ConnectionError, match="Stale"):
        stream._validate_event_time({"E": 1})


@pytest.mark.asyncio
async def test_orderbook_stream_rejects_future_depth_events():
    import time
    from bot.orderbook_stream import BinanceOrderBookStream

    stream = BinanceOrderBookStream(FakeSnapshotClient())
    future_ms = int((time.time() + 10) * 1000)
    with pytest.raises(ConnectionError, match="Future-dated"):
        stream._validate_event_time({"E": future_ms})


@pytest.mark.asyncio
async def test_orderbook_stream_keeps_sampling_during_quiet_period_after_fresh_bridge(monkeypatch):
    from bot import orderbook_stream
    import time

    class QuietWebSocket:
        async def __aenter__(self):
            return self

        async def __aexit__(self, exc_type, exc, tb):
            return None

        def __aiter__(self):
            async def generate():
                yield json.dumps({
                    "e": "depthUpdate",
                    "U": 101,
                    "u": 101,
                    "E": int(time.time() * 1000),
                    "b": [],
                    "a": [],
                })
                while True:
                    await asyncio.sleep(10)
            return generate()

    monkeypatch.setattr(
        orderbook_stream.websockets,
        "connect",
        lambda *args, **kwargs: QuietWebSocket(),
    )
    received = []

    async def on_sample(payload):
        received.append(payload)
        raise StopAfterSample

    stream = orderbook_stream.BinanceOrderBookStream(
        FakeSnapshotClient(),
        max_event_age_seconds=0.05,
        max_idle_seconds=0.2,
    )
    with pytest.raises(StopAfterSample):
        await stream.run_once("BTCUSDT", on_sample, sample_interval_seconds=0.08)

    assert len(received) == 1
    assert received[0]["sequence_status"] == "synchronised"
    assert received[0]["event_time_ms"] is not None


def test_orderbook_stream_requires_idle_timeout_not_shorter_than_event_age():
    with pytest.raises(ValueError, match="event freshness limits"):
        from bot.orderbook_stream import BinanceOrderBookStream
        BinanceOrderBookStream(
            FakeSnapshotClient(),
            max_event_age_seconds=5,
            max_idle_seconds=4,
        )


@pytest.mark.parametrize(
    ("setting", "value"),
    [
        ("max_event_age_seconds", float("nan")),
        ("max_event_age_seconds", float("inf")),
        ("max_event_age_seconds", True),
        ("max_future_skew_seconds", float("nan")),
        ("max_future_skew_seconds", float("inf")),
        ("max_future_skew_seconds", True),
        ("max_idle_seconds", float("nan")),
        ("max_idle_seconds", float("inf")),
        ("max_idle_seconds", True),
    ],
)
def test_orderbook_stream_rejects_non_finite_or_non_numeric_freshness_limits(setting, value):
    from bot.orderbook_stream import BinanceOrderBookStream

    with pytest.raises(ValueError, match="event freshness limits"):
        BinanceOrderBookStream(FakeSnapshotClient(), **{setting: value})


@pytest.mark.parametrize("sample_interval", [float("nan"), float("inf"), True, 0, -1])
@pytest.mark.asyncio
async def test_orderbook_stream_rejects_invalid_sample_interval(sample_interval):
    from bot.orderbook_stream import BinanceOrderBookStream

    stream = BinanceOrderBookStream(FakeSnapshotClient())
    async def on_sample(_payload):
        return None

    with pytest.raises(ValueError, match="finite and positive"):
        await stream.run_once(
            "BTCUSDT", on_sample, sample_interval_seconds=sample_interval
        )


@pytest.mark.parametrize("snapshot_limit", [True, 1.5, 0, -1, 5001, "100"])
def test_orderbook_stream_rejects_invalid_snapshot_limit(snapshot_limit):
    from bot.orderbook_stream import BinanceOrderBookStream

    with pytest.raises(ValueError, match="snapshot_limit"):
        BinanceOrderBookStream(FakeSnapshotClient(), snapshot_limit=snapshot_limit)


@pytest.mark.parametrize("snapshot_limit", [1, 100, 5000])
def test_orderbook_stream_accepts_bounded_integer_snapshot_limit(snapshot_limit):
    from bot.orderbook_stream import BinanceOrderBookStream

    stream = BinanceOrderBookStream(FakeSnapshotClient(), snapshot_limit=snapshot_limit)
    assert stream.snapshot_limit == snapshot_limit


@pytest.mark.parametrize(
    "level",
    [
        [100, "2"],
        ["1e2", "2"],
        ["+100", "2"],
        ["١٠٠", "2"],
        ["100", "NaN"],
        ["100", "Infinity"],
    ],
)
def test_local_book_rejects_noncanonical_or_non_string_snapshot_decimals(level):
    snapshot = make_snapshot()
    snapshot["bids"] = [level]
    with pytest.raises(ValueError, match="decimal string"):
        LocalOrderBook(snapshot)


@pytest.mark.parametrize("level", [["100", "1", "extra"], ["100"]])
def test_local_book_rejects_snapshot_levels_with_wrong_arity(level):
    snapshot = make_snapshot()
    snapshot["bids"] = [level]
    with pytest.raises(ValueError, match="Malformed order-book snapshot level"):
        LocalOrderBook(snapshot)


def test_local_book_rejects_non_string_diff_decimal_atomically():
    book = LocalOrderBook(make_snapshot())
    original_bids = dict(book.bids)
    original_asks = dict(book.asks)
    with pytest.raises(ValueError, match="decimal string"):
        book.apply_event({
            "U": 101,
            "u": 101,
            "b": [["100", "3"]],
            "a": [[101, "4"]],
        })
    assert book.bids == original_bids
    assert book.asks == original_asks
    assert book.last_update_id == 100
