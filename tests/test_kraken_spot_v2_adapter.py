from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.kraken_spot_v2_adapter import (
    KrakenProtocolError,
    KrakenSpotV2Adapter,
    kraken_v2_book_checksum,
)


def now():
    return datetime.now(UTC)


def stamp(value):
    return value.isoformat().replace("+00:00", "Z")


def book_message(adapter, kind="snapshot", *, bids=None, asks=None, checksum=None, event_time=None):
    bid_map = bids or {Decimal("60000.00"): Decimal("1.25000000")}
    ask_map = asks or {Decimal("60001.00"): Decimal("2.50000000")}
    checksum = checksum if checksum is not None else kraken_v2_book_checksum(bid_map, ask_map)
    return {
        "channel": "book",
        "type": kind,
        "data": [{
            "symbol": adapter.symbol,
            "bids": [{"price": format(p, "f"), "qty": format(q, "f")} for p, q in bid_map.items()],
            "asks": [{"price": format(p, "f"), "qty": format(q, "f")} for p, q in ask_map.items()],
            "checksum": checksum,
            "timestamp": stamp(event_time or now() - timedelta(milliseconds=100)),
        }],
    }


def test_kraken_v2_subscription_is_public_spot_and_exact_symbol():
    adapter = KrakenSpotV2Adapter(symbol="ETH/USD")
    assert adapter.WS_URL == "wss://ws.kraken.com/v2"
    assert adapter.subscription_message("ETH/USD", 25)["params"]["channel"] == "book"
    assert adapter.trade_subscription_message("ETH/USD")["params"]["channel"] == "trade"


@pytest.mark.parametrize("symbol", ["btcusd", "BTCUSD", "BTC//USD", "BTC/BTC", "BTC/USD/PERP"])
def test_kraken_rejects_ambiguous_symbols(symbol):
    with pytest.raises(ValueError):
        KrakenSpotV2Adapter(symbol=symbol)


def test_kraken_v2_snapshot_and_update_validate_crc32_and_preserve_decimal_scale():
    adapter = KrakenSpotV2Adapter()
    received = now()
    bids = {Decimal("60000.00"): Decimal("1.25000000"), Decimal("59999.00"): Decimal("2.00000000")}
    asks = {Decimal("60001.00"): Decimal("2.50000000"), Decimal("60002.00"): Decimal("3.00000000")}
    snapshot = book_message(adapter, bids=bids, asks=asks, event_time=received - timedelta(milliseconds=100))
    evidence = adapter.apply_book_message(snapshot, received_at=received)
    assert evidence.lineage.provider_id == "kraken_spot"
    assert evidence.instrument == "BTCUSD"
    assert evidence.sequence_id is None
    assert evidence.applied_event_count == 0
    assert dict(evidence.provider_metadata)["kraken.checksum_valid"] == "true"

    next_bids = dict(bids)
    next_bids.pop(Decimal("59999.00"))
    next_bids[Decimal("59998.00")] = Decimal("4.00000000")
    update = {
        "channel": "book",
        "type": "update",
        "data": [{
            "symbol": adapter.symbol,
            "bids": [
                {"price": "59999.00", "qty": "0"},
                {"price": "59998.00", "qty": "4.00000000"},
            ],
            "asks": [],
            "checksum": kraken_v2_book_checksum(next_bids, asks),
            "timestamp": stamp(received - timedelta(milliseconds=50)),
        }],
    }
    updated = adapter.apply_book_message(update, received_at=received)
    assert updated.applied_event_count == 1
    assert updated.previous_evidence_sha256 == evidence.evidence_sha256
    assert Decimal("59999.00") not in adapter.bids
    assert adapter.bids[Decimal("59998.00")] == Decimal("4.00000000")


def test_kraken_v2_checksum_mismatch_discards_book_and_requires_snapshot():
    adapter = KrakenSpotV2Adapter()
    received = now()
    adapter.apply_book_message(book_message(adapter, event_time=received - timedelta(milliseconds=100)), received_at=received)
    bad = book_message(adapter, "update", checksum=1, event_time=received - timedelta(milliseconds=50))
    with pytest.raises(KrakenProtocolError, match="checksum mismatch"):
        adapter.apply_book_message(bad, received_at=received)
    assert adapter.snapshot_digest is None
    assert not adapter.bids and not adapter.asks


def test_kraken_update_before_snapshot_is_rejected():
    adapter = KrakenSpotV2Adapter()
    with pytest.raises(KrakenProtocolError, match="before snapshot"):
        adapter.apply_book_message(
            book_message(adapter, "update", event_time=now() - timedelta(milliseconds=100)),
            received_at=now(),
        )


def test_kraken_trade_batch_preserves_native_ids_and_taker_side():
    adapter = KrakenSpotV2Adapter()
    received = now()
    message = {
        "channel": "trade",
        "type": "update",
        "data": [{
            "symbol": "BTC/USD", "trade_id": 123456, "side": "buy",
            "price": "60001.2500", "qty": "0.12500000",
            "timestamp": stamp(received - timedelta(milliseconds=50)),
            "ord_type": "market",
        }, {
            "symbol": "BTC/USD", "trade_id": 123457, "side": "sell",
            "price": "60000.7500", "qty": "0.25000000",
            "timestamp": stamp(received - timedelta(milliseconds=40)),
            "ord_type": "limit",
        }],
    }
    trades = adapter.parse_trade_message(message, received_at=received)
    assert [trade.trade_id for trade in trades] == ["123456", "123457"]
    assert trades[0].taker_side == "buy"
    assert trades[0].price == Decimal("60001.2500")
    assert trades[0].quantity == Decimal("0.12500000")


def test_kraken_rejects_wrong_symbol_and_stale_trade():
    adapter = KrakenSpotV2Adapter(max_event_age=timedelta(seconds=1))
    received = now()
    bad = {
        "channel": "trade", "type": "update", "data": [{
            "symbol": "BTC/USDT", "trade_id": 1, "side": "buy",
            "price": "1", "qty": "1", "timestamp": stamp(received),
        }],
    }
    with pytest.raises(KrakenProtocolError, match="symbol mismatch"):
        adapter.parse_trade_message(bad, received_at=received)
    bad["data"][0]["symbol"] = "BTC/USD"
    bad["data"][0]["timestamp"] = stamp(received - timedelta(seconds=2))
    with pytest.raises(KrakenProtocolError, match="stale"):
        adapter.parse_trade_message(bad, received_at=received)
