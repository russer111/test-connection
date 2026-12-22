from decimal import Decimal

import pytest

from bot.independent_orderbook_streams import (
    CoinbaseExchangeL2Book,
    KrakenSpotV2L2Book,
    kraken_v2_book_checksum,
)


def test_coinbase_snapshot_is_not_published_with_a_fabricated_event_time():
    book = CoinbaseExchangeL2Book("BTC-USD")
    snapshot = {
        "type": "snapshot",
        "product_id": "BTC-USD",
        "bids": [["100", "2"]],
        "asks": [["101", "3"]],
    }
    assert book.apply(snapshot) is None
    assert book.ready
    with pytest.raises(RuntimeError, match="timestamped delta"):
        book.snapshot()


def test_coinbase_l2_update_builds_timestamped_book_and_deletes_zero_size():
    book = CoinbaseExchangeL2Book("BTC-USD")
    book.apply({
        "type": "snapshot", "product_id": "BTC-USD",
        "bids": [["100", "2"], ["99", "4"]],
        "asks": [["101", "3"], ["102", "5"]],
    })
    parsed = book.apply({
        "type": "l2update", "product_id": "BTC-USD",
        "time": "2026-12-23T12:00:00.123Z",
        "changes": [["buy", "100", "0"], ["sell", "101", "2"], ["buy", "100.5", "1"]],
    })
    assert parsed is not None
    assert parsed.provider == "coinbase_exchange"
    assert parsed.event_time.isoformat() == "2026-12-23T12:00:00.123000+00:00"
    assert parsed.bids[0] == (Decimal("100.5"), Decimal("1"))
    assert parsed.asks[0] == (Decimal("101"), Decimal("2"))


def test_coinbase_delta_before_snapshot_is_rejected():
    with pytest.raises(RuntimeError, match="before snapshot"):
        CoinbaseExchangeL2Book("BTC-USD").apply({
            "type": "l2update", "product_id": "BTC-USD",
            "time": "2026-12-23T12:00:00Z", "changes": [],
        })


def test_coinbase_crossed_update_does_not_mutate_existing_book():
    book = CoinbaseExchangeL2Book("BTC-USD")
    book.apply({
        "type": "snapshot", "product_id": "BTC-USD",
        "bids": [["100", "2"]], "asks": [["101", "3"]],
    })
    with pytest.raises(ValueError, match="crossed"):
        book.apply({
            "type": "l2update", "product_id": "BTC-USD",
            "time": "2026-12-23T12:00:00Z",
            "changes": [["buy", "102", "1"]],
        })
    assert book.bids == {Decimal("100"): Decimal("2")}


def test_kraken_checksum_matches_official_documented_vector():
    asks = {
        Decimal(price): Decimal(qty)
        for price, qty in [
            ("0.05005", "0.00000500"), ("0.05010", "0.00000500"),
            ("0.05015", "0.00000500"), ("0.05020", "0.00000500"),
            ("0.05025", "0.00000500"), ("0.05030", "0.00000500"),
            ("0.05035", "0.00000500"), ("0.05040", "0.00000500"),
            ("0.05045", "0.00000500"), ("0.05050", "0.00000500"),
        ]
    }
    bids = {
        Decimal(price): Decimal(qty)
        for price, qty in [
            ("0.05000", "0.00000500"), ("0.04995", "0.00000500"),
            ("0.04990", "0.00000500"), ("0.04980", "0.00000500"),
            ("0.04975", "0.00000500"), ("0.04970", "0.00000500"),
            ("0.04965", "0.00000500"), ("0.04960", "0.00000500"),
            ("0.04955", "0.00000500"), ("0.04950", "0.00000500"),
        ]
    }
    assert kraken_v2_book_checksum(bids, asks) == 974947235


def test_kraken_snapshot_and_update_require_valid_crc32():
    book = KrakenSpotV2L2Book("BTC/USD")
    bids = [{"price": Decimal("100"), "qty": Decimal("2")}]
    asks = [{"price": Decimal("101"), "qty": Decimal("3")}]
    bid_map = {Decimal("100"): Decimal("2")}
    ask_map = {Decimal("101"): Decimal("3")}
    checksum = kraken_v2_book_checksum(bid_map, ask_map)
    parsed = book.apply({
        "channel": "book", "type": "snapshot",
        "data": [{
            "symbol": "BTC/USD", "timestamp": "2026-12-23T12:00:00Z",
            "bids": bids, "asks": asks, "checksum": checksum,
        }],
    })
    assert parsed is not None
    assert parsed.provider == "kraken_spot"
    with pytest.raises(ValueError, match="checksum mismatch"):
        book.apply({
            "channel": "book", "type": "update",
            "data": [{
                "symbol": "BTC/USD", "timestamp": "2026-12-23T12:00:01Z",
                "bids": [{"price": Decimal("100"), "qty": Decimal("4")}],
                "asks": [], "checksum": checksum,
            }],
        })
    assert not book.ready


def test_kraken_delta_before_snapshot_is_rejected():
    with pytest.raises(RuntimeError, match="before snapshot"):
        KrakenSpotV2L2Book("BTC/USD").apply({
            "channel": "book", "type": "update",
            "data": [{
                "symbol": "BTC/USD", "timestamp": "2026-12-23T12:00:00Z",
                "bids": [], "asks": [], "checksum": 0,
            }],
        })


def test_kraken_checksum_rejects_non_integer_bool():
    book = KrakenSpotV2L2Book("BTC/USD")
    with pytest.raises(ValueError, match="checksum"):
        book.apply({
            "channel": "book", "type": "snapshot",
            "data": [{
                "symbol": "BTC/USD", "timestamp": "2026-12-23T12:00:00Z",
                "bids": [{"price": Decimal("100"), "qty": Decimal("2")}],
                "asks": [{"price": Decimal("101"), "qty": Decimal("3")}],
                "checksum": True,
            }],
        })


def test_coinbase_snapshot_is_bounded_before_first_delta():
    book = CoinbaseExchangeL2Book("BTC-USD", max_levels=10)
    bids = [[str(100 - index), "1"] for index in range(20)]
    asks = [[str(101 + index), "1"] for index in range(20)]
    assert book.apply({
        "type": "snapshot", "product_id": "BTC-USD",
        "bids": bids, "asks": asks,
    }) is None
    assert len(book.bids) == 10
    assert len(book.asks) == 10
    assert max(book.bids) == Decimal("100")
    assert min(book.asks) == Decimal("101")
