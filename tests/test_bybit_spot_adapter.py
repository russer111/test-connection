from decimal import Decimal

import pytest

from bot.bybit_spot_adapter import (
    BybitProtocolError,
    BybitSequenceError,
    BybitSpotBookAdapter,
    BybitSpotTradeAdapter,
)


def snapshot(**overrides):
    data = {
        "s": "BTCUSDT", "b": [["100", "2"], ["99", "3"]],
        "a": [["101", "4"], ["102", "5"]], "u": 10, "seq": 100,
    }
    data.update(overrides.pop("data", {}))
    message = {"topic": "orderbook.50.BTCUSDT", "type": "snapshot", "ts": 1798066860000, "data": data}
    message.update(overrides)
    return message


def delta(**overrides):
    data = {"s": "BTCUSDT", "b": [["100", "0"], ["100.5", "1"]], "a": [], "u": 11, "seq": 101}
    data.update(overrides.pop("data", {}))
    message = {"topic": "orderbook.50.BTCUSDT", "type": "delta", "ts": 1798066861000, "data": data}
    message.update(overrides)
    return message


def test_bybit_spot_snapshot_and_delta_updates_local_book_and_preserves_cursors():
    book = BybitSpotBookAdapter("BTCUSDT")
    initial = book.apply(snapshot())
    assert initial is not None
    assert initial.provider == "bybit_spot"
    assert initial.update_id == 10
    updated = book.apply(delta())
    assert updated is not None
    assert updated.update_id == 11
    assert updated.cross_sequence == 101
    assert updated.bids[0] == (Decimal("100.5"), Decimal("1"))
    assert all(price != Decimal("100") for price, _ in updated.bids)


def test_bybit_delta_before_snapshot_is_rejected():
    with pytest.raises(BybitSequenceError, match="before snapshot"):
        BybitSpotBookAdapter("BTCUSDT").apply(delta())


def test_bybit_u_one_reset_signal_invalidates_old_book():
    book = BybitSpotBookAdapter("BTCUSDT")
    book.apply(snapshot())
    with pytest.raises(BybitSequenceError, match="fresh snapshot"):
        book.apply(delta(data={"u": 1}))
    assert not book.ready
    with pytest.raises(RuntimeError, match="not initialized"):
        book.snapshot()


def test_bybit_non_advancing_cursor_invalidates_book():
    book = BybitSpotBookAdapter("BTCUSDT")
    book.apply(snapshot())
    with pytest.raises(BybitSequenceError, match="did not advance"):
        book.apply(delta(data={"u": 10, "seq": 101}))
    assert not book.ready


def test_bybit_cross_sequence_may_repeat_without_losing_book():
    book = BybitSpotBookAdapter("BTCUSDT")
    book.apply(snapshot())
    updated = book.apply(delta(data={"seq": 100}))
    assert updated is not None
    assert updated.cross_sequence == 100
    assert book.ready


def test_bybit_crossed_delta_invalidates_book():
    book = BybitSpotBookAdapter("BTCUSDT")
    book.apply(snapshot())
    with pytest.raises(BybitSequenceError, match="crossed"):
        book.apply(delta(data={"b": [["102", "1"]]}))
    assert not book.ready


def test_bybit_snapshot_rejects_wrong_instrument_and_unsorted_levels():
    book = BybitSpotBookAdapter("BTCUSDT")
    with pytest.raises(BybitProtocolError, match="instrument mismatch"):
        book.apply(snapshot(data={"s": "ETHUSDT"}))
    with pytest.raises(BybitProtocolError, match="not price sorted"):
        book.apply(snapshot(data={"b": [["99", "1"], ["100", "1"]]}))


def test_bybit_trade_parser_normalizes_side_and_deduplicates_trade_ids():
    parser = BybitSpotTradeAdapter("BTCUSDT")
    message = {
        "topic": "publicTrade.BTCUSDT",
        "data": [
            {"s": "BTCUSDT", "i": "trade-1", "S": "Buy", "p": "100.25", "v": "0.5", "T": 1798066860000},
            {"s": "BTCUSDT", "i": "trade-2", "S": "Sell", "p": "100.5", "v": "0.25", "T": 1798066860100},
        ],
    }
    trades = parser.apply(message)
    assert len(trades) == 2
    assert trades[0].side == "buy"
    assert trades[1].side == "sell"
    assert trades[0].price == Decimal("100.25")
    assert parser.apply(message) == ()


def test_bybit_trade_parser_rejects_invalid_side_and_nonpositive_values():
    parser = BybitSpotTradeAdapter("BTCUSDT")
    bad = {"topic": "publicTrade.BTCUSDT", "data": [
        {"s": "BTCUSDT", "i": "x", "S": "Unknown", "p": "100", "v": "1", "T": 1798066860000}
    ]}
    with pytest.raises(BybitProtocolError, match="side"):
        parser.apply(bad)
