"""Persist Hyperliquid ledger events and ingestion completeness metadata."""
from alembic import op
import sqlalchemy as sa

revision = "0009_hyperliquid_ledger_storage"
down_revision = "0008_copy_trader_snapshots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hyperliquid_ledger_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("venue", sa.String(length=30), nullable=False),
        sa.Column("account", sa.String(length=42), nullable=False),
        sa.Column("event_id", sa.String(length=64), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("transaction_hash", sa.String(length=128), nullable=True),
        sa.Column("source", sa.String(length=100), nullable=False),
        sa.Column("trust_tier", sa.String(length=20), nullable=False, server_default="A"),
        sa.Column("ranking_eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("delta", sa.JSON(), nullable=False),
        sa.Column("raw_payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint("venue", "account", "event_id", name="uq_hyperliquid_ledger_event_identity"),
    )
    op.create_index("ix_hyperliquid_ledger_events_venue", "hyperliquid_ledger_events", ["venue"])
    op.create_index("ix_hyperliquid_ledger_events_account", "hyperliquid_ledger_events", ["account"])
    op.create_index("ix_hyperliquid_ledger_events_occurred_at", "hyperliquid_ledger_events", ["occurred_at"])
    op.create_index("ix_hyperliquid_ledger_events_event_type", "hyperliquid_ledger_events", ["event_type"])
    op.create_index("ix_hyperliquid_ledger_events_source", "hyperliquid_ledger_events", ["source"])

    op.create_table(
        "hyperliquid_ledger_ingestions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("venue", sa.String(length=30), nullable=False),
        sa.Column("account", sa.String(length=42), nullable=False),
        sa.Column("source", sa.String(length=100), nullable=False),
        sa.Column("start_time_ms", sa.BigInteger(), nullable=False),
        sa.Column("end_time_ms", sa.BigInteger(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("events_count", sa.Integer(), nullable=False),
        sa.Column("possible_truncation", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("complete", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint(
            "venue", "account", "source", "start_time_ms", "end_time_ms",
            name="uq_hyperliquid_ledger_ingestion_window",
        ),
    )
    op.create_index("ix_hyperliquid_ledger_ingestions_venue", "hyperliquid_ledger_ingestions", ["venue"])
    op.create_index("ix_hyperliquid_ledger_ingestions_account", "hyperliquid_ledger_ingestions", ["account"])
    op.create_index("ix_hyperliquid_ledger_ingestions_source", "hyperliquid_ledger_ingestions", ["source"])
    op.create_index("ix_hyperliquid_ledger_ingestions_fetched_at", "hyperliquid_ledger_ingestions", ["fetched_at"])


def downgrade() -> None:
    op.drop_index("ix_hyperliquid_ledger_ingestions_fetched_at", table_name="hyperliquid_ledger_ingestions")
    op.drop_index("ix_hyperliquid_ledger_ingestions_source", table_name="hyperliquid_ledger_ingestions")
    op.drop_index("ix_hyperliquid_ledger_ingestions_account", table_name="hyperliquid_ledger_ingestions")
    op.drop_index("ix_hyperliquid_ledger_ingestions_venue", table_name="hyperliquid_ledger_ingestions")
    op.drop_table("hyperliquid_ledger_ingestions")
    op.drop_index("ix_hyperliquid_ledger_events_source", table_name="hyperliquid_ledger_events")
    op.drop_index("ix_hyperliquid_ledger_events_event_type", table_name="hyperliquid_ledger_events")
    op.drop_index("ix_hyperliquid_ledger_events_occurred_at", table_name="hyperliquid_ledger_events")
    op.drop_index("ix_hyperliquid_ledger_events_account", table_name="hyperliquid_ledger_events")
    op.drop_index("ix_hyperliquid_ledger_events_venue", table_name="hyperliquid_ledger_events")
    op.drop_table("hyperliquid_ledger_events")
