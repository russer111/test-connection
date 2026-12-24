"""Deterministic disposable-SQLite benchmark: repeated books vs compact L2 deltas.

This is a synthetic workload, not a live-feed or production benchmark. It uses
multi-change messages and a deeper book than the minimal codec unit tests.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timedelta, timezone

from bot.venue_l2_event_codec import (
    make_snapshot_event,
    make_update_event,
    replay_events,
)


def _sha(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def test_compact_l2_sqlite_storage_comparison(tmp_path):
    db_path = tmp_path / "l2-storage-comparison.sqlite3"
    connection = sqlite3.connect(db_path)
    for table in ("legacy_full_book", "compact_delta"):
        connection.execute(
            f"""CREATE TABLE {table} (
                event_index INTEGER PRIMARY KEY,
                provider_id TEXT NOT NULL, instrument TEXT NOT NULL,
                market_type TEXT NOT NULL, base_asset TEXT NOT NULL,
                quote_asset TEXT NOT NULL, connection_epoch TEXT NOT NULL,
                event_time TEXT NOT NULL, received_at TEXT NOT NULL,
                raw_payload_sha256 TEXT NOT NULL, previous_hash TEXT,
                event_hash TEXT NOT NULL, payload TEXT NOT NULL
            )"""
        )

    depth = 100
    bids = [[f"{10000 - i}.00", "1.00000000"] for i in range(depth)]
    asks = [[f"{10001 + i}.00", "1.00000000"] for i in range(depth)]
    epoch = "synthetic-epoch-deep-book"
    start = datetime(2026, 12, 24, tzinfo=timezone.utc)
    snapshot = make_snapshot_event(
        provider_id="coinbase_exchange",
        instrument="BTC-USD",
        base_asset="BTC",
        quote_asset="USD",
        connection_epoch=epoch,
        event_time=start.isoformat(),
        received_at=(start + timedelta(milliseconds=1)).isoformat(),
        raw_payload_sha256=_sha("snapshot"),
        bids=bids,
        asks=asks,
    )
    events = [snapshot]
    book = {"bids": [row[:] for row in bids], "asks": [row[:] for row in asks]}

    def persist_pair(event, current_book):
        index = event.event_index
        identity = (
            index, event.provider_id, event.instrument, event.market_type,
            event.base_asset, event.quote_asset, event.connection_epoch,
            event.event_time, event.received_at, event.raw_payload_sha256,
            event.previous_event_sha256, event.event_sha256,
        )
        full_payload = json.dumps(
            {"bids": current_book["bids"], "asks": current_book["asks"]},
            separators=(",", ":"), sort_keys=True,
        )
        body = event.body()
        compact_payload = json.dumps(
            {
                "event_type": event.event_type,
                "snapshot": body["snapshot"],
                "delta": body["delta"],
                "checksum": body["checksum"],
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

    persist_pair(snapshot, book)

    # 3,000 source messages, each with 3-5 ordered level changes. Changes target
    # existing levels so this measures representation size without depth policy
    # or price-level truncation affecting the result.
    update_count = 3000
    for i in range(1, update_count + 1):
        changes = []
        for j in range(3 + (i % 3)):
            side = "bid" if (i + j) % 2 else "ask"
            side_key = "bids" if side == "bid" else "asks"
            level = (i * 13 + j * 17) % depth
            price = book[side_key][level][0]
            quantity = f"{1 + ((i * 7 + j * 11) % 9000) / 10000:.4f}"
            changes.append((side, price, quantity))

        event_time = start + timedelta(milliseconds=i * 50)
        event = make_update_event(
            events[-1],
            event_time=event_time.isoformat(),
            received_at=(event_time + timedelta(milliseconds=2)).isoformat(),
            raw_payload_sha256=_sha(f"market-message-{i}"),
            changes=changes,
        )
        # Apply in original message order, including repeated updates to a level.
        for side, price, quantity in changes:
            side_key = "bids" if side == "bid" else "asks"
            level_row = next(row for row in book[side_key] if row[0] == price)
            level_row[1] = quantity
        events.append(event)
        persist_pair(event, book)

    connection.commit()
    replayed = replay_events(
        events,
        expected_provider="coinbase_exchange",
        expected_instrument="BTC-USD",
        expected_base_asset="BTC",
        expected_quote_asset="USD",
        max_events=update_count + 1,
        max_levels=depth,
    )
    assert list(replayed.bids) == [tuple(row) for row in book["bids"]]
    assert list(replayed.asks) == [tuple(row) for row in book["asks"]]

    legacy_rows = connection.execute(
        "SELECT COUNT(*) FROM legacy_full_book"
    ).fetchone()[0]
    compact_rows = connection.execute(
        "SELECT COUNT(*) FROM compact_delta"
    ).fetchone()[0]
    assert legacy_rows == compact_rows == update_count + 1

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
                "workload": (
                    "synthetic Coinbase Spot, 100 levels per side, 1 snapshot + "
                    f"{update_count} messages with 3-5 ordered changes each"
                ),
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
    assert reduction >= 10.0, (
        f"compact payload reduction unexpectedly low: {reduction:.2f}%"
    )
    connection.close()
