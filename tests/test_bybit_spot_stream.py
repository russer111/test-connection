from decimal import Decimal

import pytest

from bot.bybit_spot_stream import BybitSpotOrderBook, BybitSpotTradeParser


def snapshot():
    return {
        "topic": "orderbook.50.BTCUSDT",
        "type": "snapshot",
        "ts": 1766491200000,
        "data": {
            "s": "BTCUSDT", "u": 100, "seq": 900,
            "b": [["100", "2"], ["99", "3"]],
            "a": [["101", "4"], ["102", "5"]],
        },
    }


def test_bybit_snapshot_then_delta_and_zero_size_deletion():
    book = BybitSpotOrderBook("BTCUSDT")
    first = book.apply(snapshot())
    assert first is not None
    assert first.update_id == 100
    assert first.cross_sequence == 900
    second = book.apply({
        "topic": "orderbook.50.BTCUSDT", "type": "delta", "ts": 1766491200100,
        "data": {
            "s": "BTCUSDT", "u": 101, "seq": 904,
            "b": [["100", "0"], ["100.5", "1"]],
            "a": [["101", "6"]],
        },
    })
    assert second is not None
    assert second.bids[0] == (Decimal("100.5"), Decimal("1"))
    assert second.asks[0] == (Decimal("101"), Decimal("6"))
    assert second.update_id == 101
    assert second.cross_sequence == 904


def test_bybit_delta_before_snapshot_is_rejected():
    with pytest.raises(RuntimeError, match="before snapshot"):
        BybitSpotOrderBook("BTCUSDT").apply({
            "topic": "orderbook.50.BTCUSDT", "type": "delta", "ts": 1766491200100,
            "data": {"s": "BTCUSDT", "u": 101, "seq": 904, "b": [], "a": []},
        })


def test_bybit_u_one_reinitializes_book_even_if_message_type_is_delta():
    book = BybitSpotOrderBook("BTCUSDT")
    book.apply(snapshot())
    reset = book.apply({
        "topic": "orderbook.50.BTCUSDT", "type": "delta", "ts": 1766491200200,
        "data": {
            "s": "BTCUSDT", "u": 1, "seq": 1,
            "b": [["200", "1"]], "a": [["201", "1"]],
        },
    })
    assert reset is not None
    assert reset.update_id == 1
    assert reset.bids[0][0] == Decimal("200")


def test_bybit_rejects_non_advancing_update_id_and_crossed_book():
    book = BybitSpotOrderBook("BTCUSDT")
    book.apply(snapshot())
    with pytest.raises(ValueError, match="did not advance"):
        book.apply({
            "topic": "orderbook.50.BTCUSDT", "type": "delta", "ts": 1766491200100,
            "data": {"s": "BTCUSDT", "u": 100, "seq": 901, "b": [], "a": []},
        })
    with pytest.raises(ValueError, match="crossed"):
        book.apply({
            "topic": "orderbook.50.BTCUSDT", "type": "delta", "ts": 1766491200100,
            "data": {"s": "BTCUSDT", "u": 101, "seq": 901, "b": [["102", "1"]], "a": []},
        })
    assert book.update_id == 100


def test_bybit_rejects_wrong_category_topic_and_invalid_snapshot():
    book = BybitSpotOrderBook("BTCUSDT")
    assert book.apply({"topic": "orderbook.50.BTCUSDT", "type": "snapshot", "data": {}}) is None
    bad = snapshot()
    bad["data"]["s"] = "ETHUSDT"
    with pytest.raises(ValueError, match="symbol mismatch"):
        book.apply(bad)
    bad = snapshot()
    bad["data"]["b"] = [["101", "1"]]
    with pytest.raises(ValueError, match="crossed"):
        book.apply(bad)


def test_bybit_trade_parser_deduplicates_trade_ids_and_preserves_fields():
    parser = BybitSpotTradeParser("BTCUSDT")
    msg = {
        "topic": "publicTrade.BTCUSDT",
        "data": [
            {"T": 1766491200000, "s": "BTCUSDT", "S": "Buy", "v": "0.01", "p": "100", "i": "t-1"},
            {"T": 1766491200001, "s": "BTCUSDT", "S": "Sell", "v": "0.02", "p": "101", "i": "t-2"},
        ],
    }
    trades = parser.parse(msg)
    assert len(trades) == 2
    assert trades[0].side == "buy"
    assert trades[0].price == Decimal("100")
    assert trades[1].quantity == Decimal("0.02")
    assert parser.parse(msg) == ()


def test_bybit_trade_parser_rejects_malformed_rows_and_wrong_symbol():
    parser = BybitSpotTradeParser("BTCUSDT")
    with pytest.raises(ValueError, match="trade symbol mismatch"):
        parser.parse({
            "topic": "publicTrade.BTCUSDT",
            "data": [{"T": 1766491200000, "s": "ETHUSDT", "S": "Buy", "v": "1", "p": "100", "i": "x"}],
        })
    with pytest.raises(ValueError, match="trade side"):
        parser.parse({
            "topic": "publicTrade.BTCUSDT",
            "data": [{"T": 1766491200000, "s": "BTCUSDT", "S": "Hold", "v": "1", "p": "100", "i": "x"}],
        })
