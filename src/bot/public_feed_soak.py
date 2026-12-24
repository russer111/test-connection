"""Isolated public-feed soak runner for Coinbase Exchange and Kraken Spot v2.

This command uses a new disposable SQLite database under --output-dir. It does
not read DATABASE_URL, start the application, enable failover, or expose an API.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import text
from sqlalchemy.engine import URL

from bot.coinbase_exchange_spot_evidence_collector import (
    run_coinbase_exchange_spot_evidence_collector,
)
from bot.kraken_spot_v2_evidence_collector import (
    run_kraken_spot_v2_evidence_collector,
)
from bot.storage import MarketStore

LOGGER = logging.getLogger("bot.public_feed_soak")
MAX_DURATION_SECONDS = 24 * 60 * 60
PROVIDERS = ("coinbase_exchange", "kraken_spot")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run isolated, read-only Coinbase/Kraken public-feed soak tests."
    )
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--market", default="BTC:USD", help="Exact BASE:QUOTE market; default BTC:USD")
    parser.add_argument("--duration-seconds", type=int, default=900)
    parser.add_argument("--sample-interval-seconds", type=int, default=15)
    parser.add_argument("--require-both-healthy", action="store_true", help="Fail unless both providers persist book and trade evidence; Coinbase must also persist heartbeat checkpoints.")
    args = parser.parse_args()
    args.market = args.market.strip().upper()
    parts = args.market.split(":")
    if (
        len(parts) != 2
        or any(not part.isalnum() or not 2 <= len(part) <= 12 for part in parts)
        or parts[0] == parts[1]
    ):
        parser.error("--market must be an exact BASE:QUOTE pair, e.g. BTC:USD")
    if not 60 <= args.duration_seconds <= MAX_DURATION_SECONDS:
        parser.error("--duration-seconds must be between 60 and 86400")
    if not 5 <= args.sample_interval_seconds <= 300:
        parser.error("--sample-interval-seconds must be between 5 and 300")
    return args


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


async def _snapshot(store: MarketStore, db_path: Path, market: str) -> dict[str, Any]:
    async with store.engine.connect() as connection:
        l2_counts = (await connection.execute(text(
            "SELECT provider_id, COUNT(*) AS row_count FROM venue_spot_l2_evidence "
            "GROUP BY provider_id ORDER BY provider_id"
        ))).mappings().all()
        trade_counts = (await connection.execute(text(
            "SELECT provider_id, COUNT(*) AS row_count FROM venue_spot_trade_evidence "
            "GROUP BY provider_id ORDER BY provider_id"
        ))).mappings().all()
        checkpoint_count = int((await connection.execute(
            text("SELECT COUNT(*) FROM venue_spot_stream_checkpoint")
        )).scalar_one())
        latest_coinbase_trade_id = (await connection.execute(text(
            "SELECT CAST(venue_trade_id AS INTEGER) FROM venue_spot_trade_evidence "
            "WHERE provider_id = 'coinbase_exchange' AND instrument = :instrument "
            "ORDER BY id DESC LIMIT 1"
        ), {"instrument": market.replace(":", "")})).scalar_one_or_none()
        latest_coinbase_checkpoint = (await connection.execute(text(
            "SELECT last_trade_id, observed_trade_id, cursor_confirmed, received_at "
            "FROM venue_spot_stream_checkpoint "
            "WHERE provider_id = 'coinbase_exchange' AND instrument = :instrument "
            "AND market_type = 'spot' ORDER BY received_at DESC, id DESC LIMIT 1"
        ), {"instrument": market.replace(":", "")})).mappings().first()
        coinbase_cursor_confirmed = False
        if latest_coinbase_trade_id is not None and latest_coinbase_checkpoint is not None:
            checkpoint_time = latest_coinbase_checkpoint["received_at"]
            if isinstance(checkpoint_time, str):
                checkpoint_time = datetime.fromisoformat(checkpoint_time.replace("Z", "+00:00"))
            if checkpoint_time.tzinfo is None:
                checkpoint_time = checkpoint_time.replace(tzinfo=UTC)
            checkpoint_age = (datetime.now(UTC) - checkpoint_time.astimezone(UTC)).total_seconds()
            coinbase_cursor_confirmed = bool(
                latest_coinbase_checkpoint["cursor_confirmed"] is True
                and latest_coinbase_checkpoint["observed_trade_id"] == latest_coinbase_trade_id
                and latest_coinbase_checkpoint["last_trade_id"] == latest_coinbase_trade_id
                and 0 <= checkpoint_age <= 5
            )
        heartbeats = (await connection.execute(text(
            "SELECT service_name, status, last_heartbeat_at, last_success_at, last_error "
            "FROM service_heartbeats WHERE service_name IN "
            "('soak_coinbase_exchange_spot', 'soak_kraken_spot') "
            "ORDER BY service_name"
        ))).mappings().all()
        page_size = int((await connection.execute(text("PRAGMA page_size"))).scalar_one())
        page_count = int((await connection.execute(text("PRAGMA page_count"))).scalar_one())
    return {
        "timestamp": _utc_now(),
        "providers": list(PROVIDERS),
        "market": market,
        "l2_rows_by_provider": {row["provider_id"]: int(row["row_count"]) for row in l2_counts},
        "trade_rows_by_provider": {row["provider_id"]: int(row["row_count"]) for row in trade_counts},
        "checkpoint_rows": checkpoint_count,
        "coinbase_cursor_confirmed": coinbase_cursor_confirmed,
        "health_events_file": "health-events.jsonl",
        "heartbeats": [dict(row) for row in heartbeats],
        "sqlite_page_bytes": page_size * page_count,
        "database_file_bytes": db_path.stat().st_size if db_path.exists() else 0,
    }


def _preflight_failure(snapshot: dict[str, Any]) -> str | None:
    heartbeats = {row["service_name"]: row for row in snapshot["heartbeats"]}
    for provider, service in (("coinbase_exchange", "soak_coinbase_exchange_spot"), ("kraken_spot", "soak_kraken_spot")):
        heartbeat = heartbeats.get(service)
        if heartbeat is None or heartbeat["status"] != "healthy":
            status = "missing" if heartbeat is None else str(heartbeat["status"])
            return f"{provider} is not healthy at preflight end (status={status})"
        if snapshot["l2_rows_by_provider"].get(provider, 0) < 1:
            return f"{provider} has no persisted L2 evidence"
        if snapshot["trade_rows_by_provider"].get(provider, 0) < 1:
            return f"{provider} has no persisted trade evidence"
    if snapshot["checkpoint_rows"] < 1:
        return "Coinbase has no persisted heartbeat checkpoint evidence"
    if not snapshot.get("coinbase_cursor_confirmed", False):
        return "Coinbase latest persisted trade cursor is not confirmed by a fresh heartbeat"
    return None


async def run_soak(args: argparse.Namespace) -> Path:
    base, quote = args.market.split(":")
    instrument = base + quote
    kraken_symbol = f"{base}/{quote}"
    run_dir = args.output_dir.expanduser().resolve() / (
        "public-feed-soak-" + datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    )
    run_dir.mkdir(parents=True, exist_ok=False)
    db_path = run_dir / "evidence.sqlite3"
    telemetry_path = run_dir / "telemetry.jsonl"
    health_events_path = run_dir / "health-events.jsonl"
    database_url = str(URL.create("sqlite+aiosqlite", database=str(db_path)))
    store = MarketStore(database_url=database_url)
    await store.initialize()

    async def report_health(
        provider: str, market: str, state: str, detail: str | None, row_id: int | None,
    ) -> None:
        del row_id
        service_name = (
            "soak_coinbase_exchange_spot"
            if provider == "coinbase_exchange"
            else "soak_kraken_spot"
        )
        await store.update_service_heartbeat(
            service_name, state, last_error=detail,
            mark_success=state == "healthy", started=state == "starting",
        )
        event = {"timestamp": _utc_now(), "provider": provider, "market": market, "state": state, "detail": detail}
        with health_events_path.open("a", encoding="utf-8") as events:
            events.write(json.dumps(event, sort_keys=True) + "\n")
        LOGGER.info("%s %s %s %s", provider, market, state, detail or "")

    async def run_coinbase() -> None:
        await run_coinbase_exchange_spot_evidence_collector(
            store=store,
            instrument=instrument,
            base_asset=base,
            quote_asset=quote,
            on_health=report_health,
        )

    async def run_kraken() -> None:
        await run_kraken_spot_v2_evidence_collector(
            store=store, symbol=kraken_symbol, on_health=report_health,
        )

    tasks = [
        asyncio.create_task(run_coinbase(), name="soak-coinbase"),
        asyncio.create_task(run_kraken(), name="soak-kraken"),
    ]
    deadline = asyncio.get_running_loop().time() + args.duration_seconds
    try:
        with telemetry_path.open("a", encoding="utf-8") as telemetry:
            while True:
                finished = [task for task in tasks if task.done()]
                if finished:
                    for task in finished:
                        if task.cancelled():
                            LOGGER.error("%s was unexpectedly cancelled", task.get_name())
                        else:
                            exception = task.exception()
                            if exception is not None:
                                LOGGER.error("%s stopped: %s", task.get_name(), type(exception).__name__)
                    raise RuntimeError("A public-feed collector exited; soak aborted fail-closed")
                snapshot = await _snapshot(store, db_path, args.market)
                snapshot["elapsed_seconds"] = args.duration_seconds - max(
                    0, int(deadline - asyncio.get_running_loop().time())
                )
                telemetry.write(json.dumps(snapshot, sort_keys=True, default=str) + "\n")
                telemetry.flush()
                remaining = deadline - asyncio.get_running_loop().time()
                if remaining <= 0:
                    break
                await asyncio.sleep(min(args.sample_interval_seconds, remaining))
        if args.require_both_healthy:
            # A trade may arrive just after the final periodic heartbeat. Keep
            # collectors running briefly so the next native heartbeat can prove
            # that the latest persisted match cursor is complete.
            settle_deadline = asyncio.get_running_loop().time() + 10.0
            while asyncio.get_running_loop().time() < settle_deadline:
                settling = await _snapshot(store, db_path, args.market)
                states = {row["service_name"]: row["status"] for row in settling["heartbeats"]}
                if (
                    settling["coinbase_cursor_confirmed"]
                    and states.get("soak_coinbase_exchange_spot") == "healthy"
                    and states.get("soak_kraken_spot") == "healthy"
                ):
                    break
                await asyncio.sleep(0.2)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        final_snapshot = await _snapshot(store, db_path, args.market)
        final_snapshot["final"] = True
        with telemetry_path.open("a", encoding="utf-8") as telemetry:
            telemetry.write(json.dumps(final_snapshot, sort_keys=True, default=str) + "\n")
        await store.engine.dispose()
    if args.require_both_healthy:
        failure = _preflight_failure(final_snapshot)
        if failure is not None:
            raise RuntimeError(f"Public-feed health gate failed: {failure}; artifacts saved to {run_dir}")
    return run_dir


def main() -> None:
    args = parse_args()
    logging.basicConfig(
        level=os.getenv("SOAK_LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    output = asyncio.run(run_soak(args))
    print(f"Soak artifacts: {output}")


if __name__ == "__main__":
    main()
