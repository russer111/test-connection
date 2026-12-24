"""Disposable native-frame compact-L2 shadow soak.

Runs the existing read-only Coinbase/Kraken collectors against a fresh SQLite
MarketStore and a separate compact-event journal. It never reads DATABASE_URL,
Railway credentials, private endpoints, or trading/execution settings.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sqlite3
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.engine import URL

from bot.coinbase_exchange_spot_evidence_collector import (
    run_coinbase_exchange_spot_evidence_collector,
)
from bot.coinbase_exchange_spot_transport import CoinbaseExchangeSpotWebSocketTransport
from bot.kraken_spot_v2_evidence_collector import (
    run_kraken_spot_v2_evidence_collector,
)
from bot.storage import MarketStore
from bot.venue_l2_event_codec import event_from_json, event_to_json, replay_events
from bot.venue_l2_native_frame import compact_event_from_native_frame


def _book(observation: Any) -> tuple[tuple[tuple[str, str], ...], tuple[tuple[str, str], ...]]:
    return (
        tuple((format(p, "f"), format(q, "f")) for p, q in observation.bids),
        tuple((format(p, "f"), format(q, "f")) for p, q in observation.asks),
    )


class CompactShadowJournal:
    """Append native compact events and verify final replay against live adapters."""

    def __init__(self, path: Path, *, base: str, quote: str) -> None:
        self.path = path
        self.base = base
        self.quote = quote
        self.instrument = base + quote
        self.connection = sqlite3.connect(path)
        self.connection.execute("""
            CREATE TABLE compact_l2_event (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                provider_id TEXT NOT NULL,
                instrument TEXT NOT NULL,
                connection_epoch TEXT NOT NULL,
                event_index INTEGER NOT NULL,
                event_json TEXT NOT NULL,
                observation_book_json TEXT NOT NULL,
                UNIQUE(provider_id, instrument, connection_epoch, event_index)
            )
        """)
        self.connection.commit()
        self.previous: dict[str, Any] = {}
        self.epochs: dict[str, str] = {}
        self.latest_observation: dict[str, Any] = {}
        self.counts = {"coinbase_exchange": 0, "kraken_spot": 0}

    def accept(self, provider_id: str, frame: dict[str, Any], observation: Any) -> None:
        kind = frame.get("type")
        if kind == "snapshot":
            self.epochs[provider_id] = uuid.uuid4().hex
            self.previous[provider_id] = None
        epoch = self.epochs.get(provider_id)
        if not epoch:
            raise RuntimeError(f"{provider_id} compact update arrived before a snapshot")
        event = compact_event_from_native_frame(
            provider_id=provider_id,
            frame=frame,
            observation=observation,
            connection_epoch=epoch,
            previous_event=self.previous[provider_id],
        )
        payload = event_to_json(event)
        expected_book = json.dumps(_book(observation), separators=(",", ":"))
        self.connection.execute(
            """INSERT INTO compact_l2_event
               (provider_id, instrument, connection_epoch, event_index, event_json, observation_book_json)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (provider_id, self.instrument, epoch, event.event_index, payload, expected_book),
        )
        self.connection.commit()
        self.previous[provider_id] = event
        self.latest_observation[provider_id] = observation
        self.counts[provider_id] += 1

    def verify(self) -> dict[str, Any]:
        results: dict[str, Any] = {}
        for provider_id in ("coinbase_exchange", "kraken_spot"):
            epoch = self.epochs.get(provider_id)
            if not epoch:
                raise RuntimeError(f"{provider_id} produced no native book snapshot")
            rows = self.connection.execute(
                """SELECT event_json, observation_book_json FROM compact_l2_event
                   WHERE provider_id = ? AND instrument = ? AND connection_epoch = ?
                   ORDER BY event_index""",
                (provider_id, self.instrument, epoch),
            ).fetchall()
            events = [event_from_json(row[0]) for row in rows]
            replayed = replay_events(
                events,
                expected_provider=provider_id,
                expected_instrument=self.instrument,
                expected_base_asset=self.base,
                expected_quote_asset=self.quote,
                max_events=max(5000, len(events)),
                max_levels=5000,
            )
            expected = _book(self.latest_observation[provider_id])
            actual = (replayed.bids, replayed.asks)
            if actual != expected:
                raise RuntimeError(f"{provider_id} final compact replay differs from live adapter book")
            results[provider_id] = {
                "event_count": len(events),
                "last_event_index": replayed.last_event_index,
                "final_book_parity": True,
                "connection_epoch": epoch,
            }
        self.connection.commit()
        page_count = self.connection.execute("PRAGMA page_count").fetchone()[0]
        page_size = self.connection.execute("PRAGMA page_size").fetchone()[0]
        results["journal_bytes"] = self.path.stat().st_size
        results["sqlite_page_bytes"] = page_count * page_size
        results["total_events"] = sum(self.counts.values())
        return results

    def close(self) -> None:
        self.connection.close()


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run an isolated native compact-L2 shadow soak.")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--market", default="BTC:USD")
    parser.add_argument("--duration-seconds", type=int, default=240)
    args = parser.parse_args()
    args.market = args.market.strip().upper()
    parts = args.market.split(":")
    if len(parts) != 2 or any(not p.isalnum() or not 2 <= len(p) <= 12 for p in parts) or parts[0] == parts[1]:
        parser.error("--market must be an exact BASE:QUOTE pair")
    if not 60 <= args.duration_seconds <= 900:
        parser.error("--duration-seconds must be between 60 and 900")
    return args


async def run_shadow(args: argparse.Namespace) -> Path:
    base, quote = args.market.split(":")
    instrument = base + quote
    run_dir = args.output_dir.expanduser().resolve() / (
        "public-feed-compact-shadow-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    )
    run_dir.mkdir(parents=True, exist_ok=False)
    store_path = run_dir / "disposable-market-evidence.sqlite3"
    journal_path = run_dir / "compact-l2-events.sqlite3"
    store = MarketStore(database_url=str(URL.create("sqlite+aiosqlite", database=str(store_path))))
    await store.initialize()
    journal = CompactShadowJournal(journal_path, base=base, quote=quote)

    async def on_health(provider: str, market: str, state: str, detail: str | None, row_id: int | None) -> None:
        del provider, market, state, detail, row_id

    async def run_coinbase() -> None:
        await run_coinbase_exchange_spot_evidence_collector(
            store=store,
            instrument=instrument,
            base_asset=base,
            quote_asset=quote,
            on_health=on_health,
            transport=CoinbaseExchangeSpotWebSocketTransport(evidence_depth=10),
            on_native_book=lambda frame, observation: _accept(journal, "coinbase_exchange", frame, observation),
        )

    async def run_kraken() -> None:
        await run_kraken_spot_v2_evidence_collector(
            store=store,
            symbol=f"{base}/{quote}",
            on_health=on_health,
            depth=10,
            on_native_book=lambda frame, observation: _accept(journal, "kraken_spot", frame, observation),
        )

    tasks = [
        asyncio.create_task(run_coinbase(), name="compact-shadow-coinbase"),
        asyncio.create_task(run_kraken(), name="compact-shadow-kraken"),
    ]
    try:
        deadline = asyncio.get_running_loop().time() + args.duration_seconds
        while asyncio.get_running_loop().time() < deadline:
            for task in tasks:
                if task.done():
                    if task.cancelled():
                        raise RuntimeError(f"{task.get_name()} was cancelled unexpectedly")
                    error = task.exception()
                    raise RuntimeError(f"{task.get_name()} stopped: {type(error).__name__ if error else 'unknown'}")
            await asyncio.sleep(1.0)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        await store.engine.dispose()
    try:
        result = journal.verify()
        result["market"] = args.market
        result["duration_seconds"] = args.duration_seconds
        result["read_only_public_feeds"] = True
        result["production_database_used"] = False
        (run_dir / "verification.json").write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        (run_dir / "run-summary.json").write_text(json.dumps({
            "market": args.market,
            "duration_seconds": args.duration_seconds,
            "compact_events": journal.counts,
            "verified": True,
        }, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    finally:
        journal.close()
    return run_dir


async def _accept(journal: CompactShadowJournal, provider_id: str, frame: dict[str, Any], observation: Any) -> None:
    journal.accept(provider_id, frame, observation)


def main() -> None:
    args = parse_args()
    output = asyncio.run(run_shadow(args))
    print(f"Compact shadow artifacts: {output}")


if __name__ == "__main__":
    main()
