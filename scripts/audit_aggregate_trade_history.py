#!/usr/bin/env python3
"""Read-only bounded aggregate-trade ID audit against an existing local SQLite DB."""
from __future__ import annotations
import argparse
import asyncio
import json
import sys
from pathlib import Path
from sqlalchemy.engine import URL
from bot.aggregate_trade_audit import audit_aggregate_trade_history
from bot.storage import MarketStore


def read_only_sqlite_url(database_file: Path) -> str:
    path = database_file.expanduser().resolve(strict=True)
    if not path.is_file():
        raise ValueError("database_file must point to an existing regular file")
    return str(URL.create(
        "sqlite+aiosqlite", database=f"file:{path.as_posix()}",
        query={"mode": "ro", "uri": "true"},
    ))


async def run_audit(database_file: Path, *, symbol: str = "BTCUSDT",
                    page_size: int = 5000, max_pages: int = 20) -> dict[str, object]:
    store = MarketStore(read_only_sqlite_url(database_file))
    try:
        payload = (await audit_aggregate_trade_history(
            store, symbol=symbol, page_size=page_size, max_pages=max_pages
        )).to_payload()
        payload["database_mode"] = "sqlite_read_only"
        payload["historical_scope_warning"] = (
            "Coverage is only between the minimum and maximum IDs persisted locally; "
            "it does not prove complete exchange history."
        )
        return payload
    finally:
        await store.close()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Read-only audit of an existing local SQLite aggregate-trade database."
    )
    parser.add_argument("--sqlite-file", required=True, type=Path)
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--page-size", type=int, default=5000)
    parser.add_argument("--max-pages", type=int, default=20)
    args = parser.parse_args(argv)
    try:
        payload = asyncio.run(run_audit(
            args.sqlite_file, symbol=args.symbol,
            page_size=args.page_size, max_pages=args.max_pages,
        ))
    except OSError:
        print(json.dumps({
            "status": "error",
            "error": "database file could not be accessed",
        }, indent=2))
        return 4
    except ValueError:
        print(json.dumps({
            "status": "error",
            "error": "invalid database path or audit input",
        }, indent=2))
        return 4
    except RuntimeError:
        print(json.dumps({
            "status": "error",
            "error": "audit could not be completed for this database",
        }, indent=2))
        return 4
    except Exception:
        print(json.dumps({
            "status": "error",
            "error": "audit failed; database details were intentionally omitted",
        }, indent=2))
        return 4
    print(json.dumps(payload, indent=2, sort_keys=True))
    if payload["status"] in {"complete", "no_data"}:
        return 0
    if payload["status"] == "gaps_detected":
        return 2
    return 3


if __name__ == "__main__":
    sys.exit(main())
