from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

from bot.kraken_spot_v2_adapter import KrakenSpotV2Adapter, kraken_v2_book_checksum
from bot.kraken_spot_v2_evidence_collector import (
    build_kraken_l2_evidence,
    build_kraken_trade_evidence,
)
from bot.kraken_spot_v2_integrity import (
    kraken_spot_l2_history_integrity,
    kraken_spot_l2_integrity,
    kraken_spot_trade_integrity,
)



def test_kraken_v2_checksum_matches_official_documentation_fixture():
    # Kraken's published BTC/USD v2 checksum fixture (checksum 3310070434).
    bids = {
        Decimal("45283.5"): Decimal("0.10000000"),
        Decimal("45283.4"): Decimal("1.54582015"),
        Decimal("45282.1"): Decimal("0.10000000"),
        Decimal("45281.0"): Decimal("0.10000000"),
        Decimal("45280.3"): Decimal("1.54592586"),
        Decimal("45279.0"): Decimal("0.07990000"),
        Decimal("45277.6"): Decimal("0.03310103"),
        Decimal("45277.5"): Decimal("0.30000000"),
        Decimal("45277.3"): Decimal("1.54602737"),
        Decimal("45276.6"): Decimal("0.15445238"),
    }
    asks = {
        Decimal("45285.2"): Decimal("0.00100000"),
        Decimal("45286.4"): Decimal("1.54571953"),
        Decimal("45286.6"): Decimal("1.54571109"),
        Decimal("45289.6"): Decimal("1.54560911"),
        Decimal("45290.2"): Decimal("0.15890660"),
        Decimal("45291.8"): Decimal("1.54553491"),
        Decimal("45294.7"): Decimal("0.04454749"),
        Decimal("45296.1"): Decimal("0.35380000"),
        Decimal("45297.5"): Decimal("0.09945542"),
        Decimal("45299.5"): Decimal("0.18772827"),
    }
    assert kraken_v2_book_checksum(bids, asks) == 3310070434
def test_persisted_kraken_book_integrity_recomputes_checksum_and_chain():
    adapter = KrakenSpotV2Adapter()
    now = datetime.now(UTC)
    bids = {Decimal("60000.00"): Decimal("1.25000000")}
    asks = {Decimal("60001.00"): Decimal("2.50000000")}
    message = {
        "channel": "book", "type": "snapshot", "data": [{
            "symbol": "BTC/USD",
            "bids": [{"price": "60000.00", "qty": "1.25000000"}],
            "asks": [{"price": "60001.00", "qty": "2.50000000"}],
            "checksum": kraken_v2_book_checksum(bids, asks),
            "timestamp": (now - timedelta(milliseconds=10)).isoformat(),
        }],
    }
    observation = adapter.apply_book_message(message, received_at=now)
    payload = build_kraken_l2_evidence(observation)
    row = SimpleNamespace(**payload)
    assert payload["sequence_semantics"] == "kraken_v2_crc32_checksum"
    assert kraken_spot_l2_integrity(row, "BTCUSD", "BTC", "USD")
    row.sequence_metadata = {**payload["sequence_metadata"], "checksum": 123}
    assert not kraken_spot_l2_integrity(row, "BTCUSD", "BTC", "USD")


def test_persisted_kraken_trade_integrity_recomputes_raw_and_normalized_digests():
    adapter = KrakenSpotV2Adapter(symbol="ETH/USDC")
    now = datetime.now(UTC)
    message = {
        "channel": "trade", "type": "update", "data": [{
            "symbol": "ETH/USDC", "trade_id": 321, "side": "buy",
            "price": "2000.1250", "qty": "0.5",
            "timestamp": (now - timedelta(milliseconds=10)).isoformat(),
            "ord_type": "market",
        }],
    }
    observation = adapter.parse_trade_message(message, received_at=now)[0]
    payload = build_kraken_trade_evidence(
        observation, base_asset="ETH", quote_asset="USDC",
    )
    row = SimpleNamespace(**payload)
    assert kraken_spot_trade_integrity(row, "ETHUSDC", "ETH", "USDC")
    row.trade_payload = {**payload["trade_payload"], "qty": "0.75"}
    assert not kraken_spot_trade_integrity(row, "ETHUSDC", "ETH", "USDC")


def _kraken_book_row(adapter, now, *, kind, bid_qty="1.25", row_id=1):
    bids = {Decimal("60000.00"): Decimal(bid_qty)}
    asks = {Decimal("60001.00"): Decimal("2.5")}
    message = {
        "channel": "book", "type": kind, "data": [{
            "symbol": "BTC/USD",
            "bids": [{"price": "60000.00", "qty": bid_qty}],
            "asks": [{"price": "60001.00", "qty": "2.5"}],
            "checksum": kraken_v2_book_checksum(bids, asks),
            "timestamp": now.isoformat(),
        }],
    }
    observation = adapter.apply_book_message(message, received_at=now)
    payload = build_kraken_l2_evidence(observation)
    payload["id"] = row_id
    payload["persisted_at"] = now
    return SimpleNamespace(**payload)


def test_kraken_l2_history_accepts_reconnect_snapshot_segments():
    adapter = KrakenSpotV2Adapter()
    start = datetime.now(UTC)
    first_snapshot = _kraken_book_row(adapter, start, kind="snapshot", row_id=1)
    first_update = _kraken_book_row(
        adapter, start + timedelta(seconds=1), kind="update",
        bid_qty="1.3", row_id=2,
    )
    reconnect_snapshot = _kraken_book_row(
        adapter, start + timedelta(seconds=2), kind="snapshot",
        bid_qty="1.4", row_id=3,
    )
    reconnect_update = _kraken_book_row(
        adapter, start + timedelta(seconds=3), kind="update",
        bid_qty="1.5", row_id=4,
    )
    rows = [first_snapshot, first_update, reconnect_snapshot, reconnect_update]
    assert kraken_spot_l2_history_integrity(
        rows, reconnect_update, "BTCUSD", "BTC", "USD",
    )


def test_kraken_l2_history_rejects_missing_or_tampered_link():
    adapter = KrakenSpotV2Adapter()
    start = datetime.now(UTC)
    snapshot = _kraken_book_row(adapter, start, kind="snapshot", row_id=1)
    update_one = _kraken_book_row(
        adapter, start + timedelta(seconds=1), kind="update",
        bid_qty="1.3", row_id=2,
    )
    update_two = _kraken_book_row(
        adapter, start + timedelta(seconds=2), kind="update",
        bid_qty="1.4", row_id=3,
    )
    assert not kraken_spot_l2_history_integrity(
        [snapshot, update_two], update_two, "BTCUSD", "BTC", "USD",
    )
    update_two.previous_evidence_sha256 = "f" * 64
    assert not kraken_spot_l2_history_integrity(
        [snapshot, update_one, update_two], update_two, "BTCUSD", "BTC", "USD",
    )


def test_kraken_l2_history_rejects_truncated_history_and_wrong_latest_row():
    adapter = KrakenSpotV2Adapter()
    now = datetime.now(UTC)
    snapshot = _kraken_book_row(adapter, now, kind="snapshot", row_id=1)
    wrong_latest = SimpleNamespace(**{
        **snapshot.__dict__, "id": 2,
    })
    assert not kraken_spot_l2_history_integrity(
        [snapshot], wrong_latest, "BTCUSD", "BTC", "USD",
    )
    assert not kraken_spot_l2_history_integrity(
        [snapshot, snapshot], snapshot, "BTCUSD", "BTC", "USD",
        history_limit=2,
    )


def test_kraken_l2_history_rejects_bad_event_count_and_missing_root():
    adapter = KrakenSpotV2Adapter()
    start = datetime.now(UTC)
    snapshot = _kraken_book_row(adapter, start, kind="snapshot", row_id=1)
    update = _kraken_book_row(
        adapter, start + timedelta(seconds=1), kind="update",
        bid_qty="1.3", row_id=2,
    )
    update.applied_event_count = 7
    assert not kraken_spot_l2_history_integrity(
        [snapshot, update], update, "BTCUSD", "BTC", "USD",
    )
    update.applied_event_count = 1
    assert not kraken_spot_l2_history_integrity(
        [update], update, "BTCUSD", "BTC", "USD",
    )


def test_kraken_l2_history_rejects_non_monotonic_persistence_order():
    adapter = KrakenSpotV2Adapter()
    start = datetime.now(UTC)
    snapshot = _kraken_book_row(adapter, start, kind="snapshot", row_id=1)
    update = _kraken_book_row(
        adapter, start + timedelta(seconds=1), kind="update",
        bid_qty="1.3", row_id=2,
    )
    update.persisted_at = start - timedelta(seconds=1)
    assert not kraken_spot_l2_history_integrity(
        [snapshot, update], update, "BTCUSD", "BTC", "USD",
    )
