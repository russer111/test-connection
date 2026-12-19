#!/usr/bin/env python3
"""Explicitly recover one detected aggregate-trade gap in a local SQLite database."""
from __future__ import annotations
import argparse
import asyncio
import json
import sys
from pathlib import Path
from sqlalchemy.engine import URL
from bot.providers.binance import BinanceMarketDataClient
from bot.storage import MarketStore
from bot.aggregate_trade_recovery import recover_aggregate_trade_gap


def writable_local_sqlite_url(database_file: Path) -> str:
    path = database_file.expanduser().resolve(strict=True)
    if not path.is_file():
        raise ValueError("database_file must point to an existing regular file")
    return str(URL.create("sqlite+aiosqlite", database=str(path)))


async def run_recovery(args: argparse.Namespace) -> dict[str, object]:
    store = MarketStore(writable_local_sqlite_url(args.sqlite_file))
    client = BinanceMarketDataClient()
    try:
        result = await recover_aggregate_trade_gap(
            store, client, symbol=args.symbol,
            first_missing_id=args.first_missing_id,
            last_missing_id=args.last_missing_id,
            apply=args.apply, max_trade_ids=args.max_trade_ids,
        )
        payload = result.to_payload()
        payload["database_mode"] = "local_sqlite"
        payload["write_mode"] = "explicit_apply" if args.apply else "dry_run"
        return payload
    finally:
        await store.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Recover one bounded ID gap from public Binance REST into local SQLite."
    )
    parser.add_argument("--sqlite-file", required=True, type=Path)
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--first-missing-id", required=True, type=int)
    parser.add_argument("--last-missing-id", required=True, type=int)
    parser.add_argument("--max-trade-ids", type=int, default=20000)
    parser.add_argument(
        "--apply", action="store_true",
        help="persist only after the entire requested range has been fetched and validated",
    )
    args = parser.parse_args(argv)
    try:
        payload = asyncio.run(run_recovery(args))
    except (OSError, ValueError, RuntimeError) as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, indent=2))
        return 4
    except Exception:
        print(json.dumps({
            "status": "error",
            "error": "recovery failed; database and provider details were omitted",
        }, indent=2))
        return 4
    print(json.dumps(payload, indent=2, sort_keys=True))
    return 0 if payload["status"] in {"validated_not_applied", "applied"} else 2


if __name__ == "__main__":
    sys.exit(main())
