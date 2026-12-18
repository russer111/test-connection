import asyncio
import json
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
    with pytest.raises(ValueError, match="Invalid diff-depth level"):
        book.apply_event({
            "U": 101, "u": 101,
            "b": [["100", "0"]],
            "a": [["101", "-1"]],
        })
    assert book.last_update_id == 100
    assert book.bids == before_bids
    assert book.asks == before_asks


def test_local_book_rejects_invalid_sequence_range_without_mutation():
    book = LocalOrderBook(make_snapshot())
    with pytest.raises(ValueError, match="Invalid depth update ID range"):
        book.apply_event({"U": 102, "u": 101, "b": [["100", "0"]], "a": []})
    assert book.last_update_id == 100
    assert Decimal("100") in book.bids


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
                yield json.dumps({"e": "depthUpdate", "U": 102, "u": 102, "b": [], "a": []})
        return generate()


class StopAfterSample(Exception):
    pass


@pytest.mark.asyncio
async def test_websocket_stream_bridges_snapshot_then_samples_synchronised_book(monkeypatch):
    from bot import orderbook_stream

    events = [
        {"e": "depthUpdate", "U": 99, "u": 100, "b": [], "a": []},
        {"e": "depthUpdate", "U": 101, "u": 101, "E": 123, "b": [["100", "1.5"]], "a": []},
        {"e": "depthUpdate", "U": 102, "u": 102, "E": 124, "b": [], "a": [["101", "4"]]},
    ]
    monkeypatch.setattr(orderbook_stream.websockets, "connect", lambda *args, **kwargs: FakeWebSocket(events))
    received = []

    async def on_sample(payload):
        received.append(payload)
        raise StopAfterSample

    stream = orderbook_stream.BinanceOrderBookStream(FakeSnapshotClient())
    with pytest.raises(StopAfterSample):
        await stream.run_once("BTCUSDT", on_sample, sample_interval_seconds=0.01)
    assert received
    assert received[0]["sequence_status"] == "synchronised"
    assert received[0]["lastUpdateId"] >= 102
    assert ["100", "1.5"] in received[0]["bids"]
    assert ["101", "4"] in received[0]["asks"]
