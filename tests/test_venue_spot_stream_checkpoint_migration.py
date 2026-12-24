"""Regression tests for durable venue stream heartbeat checkpoints."""
import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations


MIGRATION_PATH = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "versions"
    / "0047_venue_spot_stream_checkpoints.py"
)
SPEC = importlib.util.spec_from_file_location("migration_0047_venue_spot_stream_checkpoints", MIGRATION_PATH)
assert SPEC is not None and SPEC.loader is not None
MIGRATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)


def test_stream_checkpoint_migration_creates_table_and_indexes():
    engine = sa.create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            context = MigrationContext.configure(connection)
            with Operations.context(context):
                MIGRATION.upgrade()
        inspector = sa.inspect(engine)
        assert "venue_spot_stream_checkpoint" in inspector.get_table_names()
        assert "ix_venue_spot_stream_checkpoint_latest" in {
            item["name"] for item in inspector.get_indexes("venue_spot_stream_checkpoint")
        }
        columns = {item["name"] for item in inspector.get_columns("venue_spot_stream_checkpoint")}
        assert {
            "sequence", "last_trade_id", "observed_trade_id", "cursor_confirmed",
            "raw_payload_sha256", "previous_evidence_sha256", "evidence_sha256",
            "heartbeat_payload",
        }.issubset(columns)
    finally:
        engine.dispose()
