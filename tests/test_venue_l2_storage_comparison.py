"""Synthetic, disposable SQLite comparison for legacy full-book rows vs compact L2 deltas.

This is a deterministic storage experiment, not a live-feed or production benchmark.
Both tables share the same identity/timestamp/hash columns; only the book payload differs.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3

from bot.venue_l2_event_codec import (
    event_to_json,
    make_snapshot_event,
    make_update_event,
    replay_events,
)


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def test_compact_l2_sqlite_storage_comparison(tmp_path, capsys):
    db_path = tmp_path / "l2-storage-comparison.sqlite3"
    connection = sqlite3.connect(db_path)
    connection.execute(
        """CREATE TABLE legacy_full_book (
            event_index INTEGER PRIMARY KEY,
            provider_id TEXT NOT NULL, instrument TEXT NOT NULL,
            market_type TEXT NOT NULL, base_asset TEXT NOT NULL,
            quote_asset TEXT NOT NULL, connection_epoch TEXT NOT NULL,
            event_time TEXT NOT NULL, received_at TEXT NOT NULL,
            raw_payload_sha256 TEXT NOT NULL, previous_hash TEXT,
            event_hash TEXT NOT NULL, payload TEXT NOT NULL
        )"""
    )
    connection.execute(
        """CREATE TABLE compact_delta (
            event_index INTEGER PRIMARY KEY,
            provider_id TEXT NOT NULL, instrument TEXT NOT NULL,
            market_type TEXT NOT NULL, base_asset TEXT NOT NULL,
            quote_asset TEXT NOT NULL, connection_epoch TEXT NOT NULL,
            event_time TEXT NOT NULL, received_at TEXT NOT NULL,
            raw_payload_sha256 TEXT NOT NULL, previous_hash TEXT,
            event_hash TEXT NOT NULL, payload TEXT NOT NULL
        )"""
    )

    bids = [[f"{100 - i}.00", "1.0000"] for i in range(10)]
    asks = [[f"{101 + i}.00", "1.0000"] for i in range(10)]
    epoch = "synthetic-epoch-1"
    snapshot = make_snapshot_event(
        provider_id="coinbase_exchange",
        instrument="BTC-USD",
        base_asset="BTC",
        quote_asset="USD",
        connection_epoch=epoch,
        event_time="2026-12-24T00:00:00.000Z",
        received_at="2026-12-24T00:00:00.001Z",
        raw_payload_sha256=_sha("snapshot"),
        bids=bids,
        asks=asks,
    )
    events = [snapshot]
    previous_hash = None

    def persist_pair(event, book):
        nonlocal previous_hash
        index = event.event_index
        identity = (
            index, event.provider_id, event.instrument, event.market_type,
            event.base_asset, event.quote_asset, event.connection_epoch,
            event.event_time, event.received_at, event.raw_payload_sha256,
            event.previous_event_sha256, event.event_sha256,
        )
        full_payload = json.dumps(
            {"bids": book["bids"], "asks": book["asks"]},
            separators=(",", ":"), sort_keys=True,
        )
        # In a normalized table, identity/hash fields are columns shared by both
        # representations. Store only the compact payload, not repeated metadata.
        compact_body = event.body()
        compact_payload = json.dumps(
            {
                "event_type": event.event_type,
                "snapshot": compact_body["snapshot"],
                "delta": compact_body["delta"],
                "checksum": compact_body["checksum"],
            },
            separators=(",", ":"), sort_keys=True,
        )
        connection.execute(
            "INSERT INTO legacy_full_book VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (*identity, full_payload),
        )
        connection.execute(
            "INSERT INTO compact_delta VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (*identity, compact_payload),
        )
        previous_hash = event.event_sha256

    book = {"bids": [row[:] for row in bids], "asks": [row[:] for row in asks]}
    persist_pair(snapshot, book)

    # Repeatedly alter quantities at existing levels, avoiding depth-boundary
    # effects so the comparison isolates payload encoding rather than policy.
    for i in range(1, 2001):
        side = "bid" if i % 2 else "ask"
        level = (i * 7) % 10
        price = book["bids" if side == "bid" else "asks"][level][0]
        quantity = f"{1 + (i % 97) / 100:.2f}"
        event = make_update_event(
            events[-1],
            event_time=f"2026-12-24T00:{i // 60:02d}:{i % 60:02d}.000Z",
            received_at=f"2026-12-24T00:{i // 60:02d}:{i % 60:02d}.001Z",
            raw_payload_sha256=_sha(f"update-{i}"),
            changes=[(side, price, quantity)],
        )
        levels = book["bids" if side == "bid" else "asks"]
        levels[level][1] = quantity
        events.append(event)
        persist_pair(event, book)

    connection.commit()
    replayed = replay_events(
        events,
        expected_provider="coinbase_exchange",
        expected_instrument="BTC-USD",
        expected_base_asset="BTC",
        expected_quote_asset="USD",
        max_events=2500,
        max_levels=10,
    )
    assert list(replayed.bids) == [tuple(row) for row in book["bids"]]
    assert list(replayed.asks) == [tuple(row) for row in book["asks"]]

    legacy_rows = connection.execute(
        "SELECT COUNT(*) FROM legacy_full_book"
    ).fetchone()[0]
    compact_rows = connection.execute(
        "SELECT COUNT(*) FROM compact_delta"
    ).fetchone()[0]
    assert legacy_rows == compact_rows == 2001

    def table_bytes(table):
        return connection.execute(
            "SELECT COALESCE(SUM(pgsize), 0) FROM dbstat WHERE name = ?",
            (table,),
        ).fetchone()[0]

    legacy_bytes = table_bytes("legacy_full_book")
    compact_bytes = table_bytes("compact_delta")
    reduction = 100.0 * (legacy_bytes - compact_bytes) / legacy_bytes
    print(
        "L2_STORAGE_COMPARISON "
        + json.dumps(
            {
                "workload": "synthetic Coinbase Spot, 1 snapshot + 2000 single-level updates",
                "rows_each": legacy_rows,
                "legacy_full_book_table_bytes": legacy_bytes,
                "compact_delta_table_bytes": compact_bytes,
                "reduction_percent": round(reduction, 2),
                "book_parity": True,
                "replay_events": replayed.last_event_index + 1,
            },
            sort_keys=True,
        )
    )
    assert compact_bytes < legacy_bytes
    assert reduction >= 50.0, (
        f"compact payload reduction unexpectedly low: {reduction:.2f}%"
    )
    connection.close()
