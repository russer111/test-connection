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


def test_local_book_removes_zero_levels_and_exports_sorted_payload():
    book = LocalOrderBook(make_snapshot())
    book.apply_event({"U": 101, "u": 101, "b": [["100", "0"]], "a": []})
    payload = book.as_payload(123456)
    assert payload["sequence_status"] == "synchronised"
    assert payload["bids"][0][0] == "99"
    assert all(Decimal(payload["bids"][i][0]) >= Decimal(payload["bids"][i + 1][0]) for i in range(len(payload["bids"]) - 1))


from decimal import Decimal
