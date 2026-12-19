from __future__ import annotations
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
import pytest
from bot.storage import MarketStore

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "audit_aggregate_trade_history.py"


async def make_database(path: Path, trade_ids: list[int]) -> None:
    store = MarketStore(f"sqlite+aiosqlite:///{path}")
    await store.initialize()
    now = datetime(2026, 12, 19, tzinfo=UTC)
    await store.save_aggregate_trades([{
        "symbol": "BTCUSDT", "aggregate_trade_id": trade_id,
        "price": "90000", "quantity": "0.001", "quote_quantity": "90",
        "trade_time": now, "event_time": now, "aggressor_side": "buy", "source": "test",
    } for trade_id in trade_ids])
    await store.close()


def invoke_cli(path: Path, *extra: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--sqlite-file", str(path),
         "--symbol", "BTCUSDT", *extra],
        cwd=ROOT, env=env, capture_output=True, text=True, check=False, timeout=30,
    )


@pytest.mark.asyncio
async def test_cli_reports_complete_history_using_read_only_sqlite(tmp_path):
    db = tmp_path / "market.db"
    await make_database(db, [100, 101, 102, 103])
    result = invoke_cli(db, "--page-size", "2")
    assert result.returncode == 0, result.stderr + result.stdout
    payload = json.loads(result.stdout)
    assert payload["status"] == "complete"
    assert payload["scan_complete"] is True
    assert payload["observed_count"] == payload["expected_count"] == 4
    assert payload["database_mode"] == "sqlite_read_only"
    assert payload["read_only"] is True
    assert payload["execution_authorized"] is False
    assert "does not prove complete exchange history" in payload["historical_scope_warning"]


@pytest.mark.asyncio
async def test_cli_reports_gaps_with_distinct_exit_code(tmp_path):
    db = tmp_path / "gaps.db"
    await make_database(db, [100, 102, 105])
    result = invoke_cli(db)
    assert result.returncode == 2
    payload = json.loads(result.stdout)
    assert payload["status"] == "gaps_detected"
    assert payload["missing_count"] == 3
    assert payload["gap_ranges"] == [
        {"first_missing_id": 101, "last_missing_id": 101},
        {"first_missing_id": 103, "last_missing_id": 104},
    ]


def test_cli_refuses_to_create_missing_database(tmp_path):
    missing = tmp_path / "missing.db"
    result = invoke_cli(missing)
    assert result.returncode == 4
    assert json.loads(result.stdout)["status"] == "error"
    assert not missing.exists()


@pytest.mark.asyncio
async def test_cli_does_not_change_database_rows(tmp_path):
    db = tmp_path / "readonly.db"
    await make_database(db, [1, 2, 4])
    store = MarketStore(f"sqlite+aiosqlite:///{db}")
    before = await store.get_aggregate_trade_ids("BTCUSDT", limit=10)
    await store.close()
    result = invoke_cli(db)
    check = MarketStore(f"sqlite+aiosqlite:///{db}")
    after = await check.get_aggregate_trade_ids("BTCUSDT", limit=10)
    await check.close()
    assert result.returncode == 2
    assert after == before == [1, 2, 4]


def test_cli_does_not_disclose_database_path_for_directory_input(tmp_path):
    directory = tmp_path / "private-database-location"
    directory.mkdir()
    result = invoke_cli(directory)
    payload = json.loads(result.stdout)
    assert result.returncode == 4
    assert payload == {
        "status": "error",
        "error": "invalid database path or audit input",
    }
    assert str(tmp_path) not in result.stdout
    assert str(directory) not in result.stderr


def test_cli_sanitizes_corrupt_database_errors(tmp_path):
    db = tmp_path / "private-corrupt-market.db"
    db.write_text("not a sqlite database", encoding="utf-8")
    result = invoke_cli(db)
    payload = json.loads(result.stdout)
    assert result.returncode == 4
    assert payload["status"] == "error"
    assert payload["error"] == "audit failed; database details were intentionally omitted"
    assert str(tmp_path) not in result.stdout
    assert str(db) not in result.stderr
