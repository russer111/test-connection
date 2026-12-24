from __future__ import annotations

import sqlite3
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from bot.kraken_spot_v2_adapter import kraken_v2_book_checksum
from bot.market_data_evidence import canonical_payload_sha256
from bot.venue_l2_event_codec import (
    VenueL2ReplayError,
    event_from_json,
    event_to_json,
    make_snapshot_event,
    make_update_event,
    replay_events,
)


def _stamp() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _persist_and_reload(path, events):
    with sqlite3.connect(path) as db:
        db.execute("""
            CREATE TABLE compact_l2_events (
                provider_id TEXT NOT NULL,
                instrument TEXT NOT NULL,
                connection_epoch TEXT NOT NULL,
                event_index INTEGER NOT NULL,
                event_json TEXT NOT NULL,
                PRIMARY KEY (provider_id, instrument, connection_epoch, event_index)
            )
        """)
        db.executemany(
            """INSERT INTO compact_l2_events
               (provider_id, instrument, connection_epoch, event_index, event_json)
               VALUES (?, ?, ?, ?, ?)""",
            [
                (event.provider_id, event.instrument, event.connection_epoch,
                 event.event_index, event_to_json(event))
                for event in events
            ],
        )
        rows = db.execute(
            """SELECT event_json FROM compact_l2_events
               ORDER BY event_index"""
        ).fetchall()
    return [event_from_json(row[0]) for row in rows]


def test_coinbase_compact_events_survive_disposable_sqlite_roundtrip(tmp_path):
    received = _stamp()
    raw_snapshot = {"kind": "snapshot", "market": "BTC-USD"}
    first = make_snapshot_event(
        provider_id="coinbase_exchange", instrument="BTCUSD",
        base_asset="BTC", quote_asset="USD", connection_epoch="sqlite-coinbase-1",
        event_time=received, received_at=received,
        raw_payload_sha256=canonical_payload_sha256(raw_snapshot),
        bids=[["60000.00", "1.2000"], ["59999.00", "2.000"]],
        asks=[["60001.00", "1.1000"], ["60002.00", "3.000"]],
    )
    raw_update = {"kind": "update", "change": ["buy", "59998.50", "4.2500"]}
    second = make_update_event(
        first, event_time=received, received_at=received,
        raw_payload_sha256=canonical_payload_sha256(raw_update),
        changes=[("bid", "59998.50", "4.2500")],
    )
    restored = _persist_and_reload(tmp_path / "coinbase-shadow.sqlite3", [first, second])
    assert restored == [first, second]
    book = replay_events(
        restored, expected_provider="coinbase_exchange", expected_instrument="BTCUSD",
        expected_base_asset="BTC", expected_quote_asset="USD", max_levels=10,
    )
    assert book.bids[0] == ("60000.00", "1.2000")
    assert ("59998.50", "4.2500") in book.bids


def test_kraken_compact_events_survive_sqlite_roundtrip_and_checksum_replay(tmp_path):
    received = _stamp()
    bids = {Decimal("60000.00"): Decimal("1.25000000")}
    asks = {Decimal("60001.00"): Decimal("2.50000000")}
    snapshot_checksum = kraken_v2_book_checksum(bids, asks)
    first = make_snapshot_event(
        provider_id="kraken_spot", instrument="BTCUSD",
        base_asset="BTC", quote_asset="USD", connection_epoch="sqlite-kraken-1",
        event_time=received, received_at=received,
        raw_payload_sha256=canonical_payload_sha256({"kind": "snapshot"}),
        bids=[["60000.00", "1.25000000"]],
        asks=[["60001.00", "2.50000000"]],
        checksum=snapshot_checksum,
    )
    next_asks = {Decimal("60001.00"): Decimal("2.75000000")}
    update_checksum = kraken_v2_book_checksum(bids, next_asks)
    second = make_update_event(
        first, event_time=received, received_at=received,
        raw_payload_sha256=canonical_payload_sha256({"kind": "update"}),
        changes=[("ask", "60001.00", "2.75000000")],
        checksum=update_checksum,
    )
    restored = _persist_and_reload(tmp_path / "kraken-shadow.sqlite3", [first, second])
    assert restored == [first, second]
    book = replay_events(
        restored, expected_provider="kraken_spot", expected_instrument="BTCUSD",
        expected_base_asset="BTC", expected_quote_asset="USD", max_levels=10,
    )
    assert book.asks == (("60001.00", "2.75000000"),)


def test_persisted_compact_event_tampering_is_rejected():
    received = _stamp()
    event = make_snapshot_event(
        provider_id="coinbase_exchange", instrument="BTCUSD",
        base_asset="BTC", quote_asset="USD", connection_epoch="tamper-1",
        event_time=received, received_at=received,
        raw_payload_sha256=canonical_payload_sha256({"snapshot": 1}),
        bids=[["60000", "1"]], asks=[["60001", "1"]],
    )
    import json
    payload = json.loads(event_to_json(event))
    payload["snapshot"]["bids"][0][1] = "99"
    with pytest.raises(VenueL2ReplayError, match="hash mismatch"):
        event_from_json(json.dumps(payload))
