"""Regression tests for the exact-decimal SQLite valuation migration."""

import hashlib
import importlib.util
import json
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations


MIGRATION_PATH = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "versions"
    / "0045_exact_paper_valuation.py"
)
SPEC = importlib.util.spec_from_file_location(
    "migration_0045_exact_paper_valuation", MIGRATION_PATH
)
assert SPEC is not None and SPEC.loader is not None
MIGRATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)


def _payload(
    *,
    equity: str = "0.135",
    cash_balance: str = "0.124",
    market_value: str = "0.011",
    unrealized_pnl: str = "0.001",
) -> tuple[dict[str, str], str]:
    payload = {
        "equity": equity,
        "cash_balance": cash_balance,
        "market_value": market_value,
        "unrealized_pnl": unrealized_pnl,
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return payload, hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _legacy_database(tmp_path: Path, rows: list[tuple[dict[str, str], str]]):
    database = tmp_path / "legacy-valuation.sqlite"
    engine = sa.create_engine(f"sqlite:///{database}")
    with engine.begin() as connection:
        connection.exec_driver_sql(
            """
            CREATE TABLE paper_portfolio_valuation_snapshots (
                id INTEGER NOT NULL PRIMARY KEY,
                snapshot_key VARCHAR(64) NOT NULL,
                strategy_id VARCHAR(80) NOT NULL,
                base_currency VARCHAR(3) NOT NULL,
                observed_at DATETIME NOT NULL,
                equity NUMERIC(38, 18) NOT NULL,
                cash_balance NUMERIC(38, 18) NOT NULL,
                market_value NUMERIC(38, 18) NOT NULL,
                unrealized_pnl NUMERIC(38, 18) NOT NULL,
                payload_hash VARCHAR(64) NOT NULL,
                payload JSON NOT NULL,
                CONSTRAINT uq_paper_portfolio_valuation_snapshot_key
                    UNIQUE (snapshot_key),
                CONSTRAINT ck_paper_portfolio_valuation_equity_balance
                    CHECK (equity = cash_balance + market_value),
                CONSTRAINT ck_paper_portfolio_valuation_nonnegative_values
                    CHECK (equity >= 0 AND cash_balance >= 0 AND market_value >= 0)
            )
            """
        )
        for index, (payload, digest) in enumerate(rows, start=1):
            connection.execute(
                sa.text(
                    """
                    INSERT INTO paper_portfolio_valuation_snapshots (
                        id, snapshot_key, strategy_id, base_currency, observed_at,
                        equity, cash_balance, market_value, unrealized_pnl,
                        payload_hash, payload
                    ) VALUES (
                        :id, :snapshot_key, :strategy_id, 'BTC', :observed_at,
                        :equity, :cash_balance, :market_value, :unrealized_pnl,
                        :payload_hash, :payload
                    )
                    """
                ),
                {
                    "id": index,
                    "snapshot_key": f"legacy-snapshot-{index}",
                    "strategy_id": "legacy-btc-strategy",
                    "observed_at": "2026-12-20 12:00:00",
                    # Bind strings through SQLite NUMERIC affinity to reproduce
                    # the legacy representation that may have lost precision.
                    **payload,
                    "payload_hash": digest,
                    "payload": json.dumps(payload, separators=(",", ":")),
                },
            )
    return engine


def _upgrade(connection) -> None:
    context = MigrationContext.configure(connection)
    with Operations.context(context):
        MIGRATION.upgrade()


def test_sqlite_valuation_migration_restores_exact_payload_decimals(tmp_path):
    payload, digest = _payload(
        equity="0.135000000000000001",
        cash_balance="0.124000000000000001",
        market_value="0.011000000000000000",
        unrealized_pnl="0.000000000000000001",
    )
    engine = _legacy_database(tmp_path, [(payload, digest)])
    try:
        with engine.begin() as connection:
            _upgrade(connection)

        with engine.connect() as connection:
            row = connection.execute(
                sa.text(
                    """
                    SELECT equity, cash_balance, market_value, unrealized_pnl,
                           payload_hash, payload,
                           typeof(equity) AS equity_storage
                    FROM paper_portfolio_valuation_snapshots
                    WHERE snapshot_key = 'legacy-snapshot-1'
                    """
                )
            ).mappings().one()

        assert row["equity"] == "0.135000000000000001"
        assert row["cash_balance"] == "0.124000000000000001"
        assert row["market_value"] == "0.011"
        assert row["unrealized_pnl"] == "0.000000000000000001"
        assert row["equity_storage"] == "text"
        assert row["payload_hash"] == digest
        assert json.loads(row["payload"]) == payload
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    "corruption",
    ["hash", "malformed-json", "missing-payload", "inconsistent-total"],
)
def test_sqlite_valuation_migration_fails_closed_and_rolls_back(
    tmp_path, corruption
):
    safe_payload, safe_digest = _payload()
    invalid_digest = "0" * 64
    legacy_payload, legacy_digest = (
        _payload(equity="0.135000000000000002")
        if corruption == "inconsistent-total"
        else (safe_payload, safe_digest)
    )
    engine = _legacy_database(
        tmp_path,
        [(legacy_payload, legacy_digest)],
    )
    try:
        if corruption == "hash":
            with engine.begin() as connection:
                connection.execute(
                    sa.text(
                        "UPDATE paper_portfolio_valuation_snapshots "
                        "SET payload_hash = :digest"
                    ),
                    {"digest": invalid_digest},
                )
        elif corruption == "malformed-json":
            with engine.begin() as connection:
                connection.execute(
                    sa.text(
                        "UPDATE paper_portfolio_valuation_snapshots "
                        "SET payload = :payload"
                    ),
                    {"payload": "{not-json"},
                )
        elif corruption == "missing-payload":
            with engine.begin() as connection:
                connection.execute(
                    sa.text(
                        "UPDATE paper_portfolio_valuation_snapshots "
                        "SET payload = 'null'"
                    )
                )

        with engine.connect() as connection:
            with pytest.raises(RuntimeError):
                with connection.begin():
                    _upgrade(connection)

        with engine.connect() as connection:
            columns = {
                row["name"]: row["type"]
                for row in connection.execute(
                    sa.text("PRAGMA table_info(paper_portfolio_valuation_snapshots)")
                ).mappings()
            }
            row = connection.execute(
                sa.text(
                    "SELECT equity, payload_hash, payload "
                    "FROM paper_portfolio_valuation_snapshots"
                )
            ).mappings().one()

        assert "NUMERIC" in columns["equity"].upper()
        expected_legacy_equity = (
            0.135000000000000002
            if corruption == "inconsistent-total"
            else 0.135
        )
        assert row["equity"] == pytest.approx(expected_legacy_equity)
        if corruption == "hash":
            assert row["payload_hash"] == invalid_digest
        elif corruption == "malformed-json":
            assert row["payload"] == "{not-json"
        elif corruption == "missing-payload":
            assert row["payload"] == "null"
        else:
            assert json.loads(row["payload"]) == legacy_payload
    finally:
        engine.dispose()


def test_sqlite_valuation_migration_handles_empty_legacy_table(tmp_path):
    engine = _legacy_database(tmp_path, [])
    try:
        with engine.begin() as connection:
            _upgrade(connection)
        with engine.connect() as connection:
            columns = {
                row["name"]: row["type"]
                for row in connection.execute(
                    sa.text("PRAGMA table_info(paper_portfolio_valuation_snapshots)")
                ).mappings()
            }
            count = connection.scalar(
                sa.text("SELECT count(*) FROM paper_portfolio_valuation_snapshots")
            )
        assert "CHAR" in columns["equity"].upper() or "TEXT" in columns["equity"].upper()
        assert count == 0
    finally:
        engine.dispose()
