"""Persist Hyperliquid fills and API-window completeness metadata."""
from alembic import op
import sqlalchemy as sa

revision = "0010_hyperliquid_fill_storage"
down_revision = "0009_hyperliquid_ledger_storage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hyperliquid_fill_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("venue", sa.String(length=30), nullable=False),
        sa.Column("account", sa.String(length=42), nullable=False),
        sa.Column("event_id", sa.String(length=128), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("symbol", sa.String(length=80), nullable=False),
        sa.Column("side", sa.String(length=8), nullable=False),
        sa.Column("direction", sa.String(length=80), nullable=False),
        sa.Column("quantity", sa.String(length=80), nullable=False),
        sa.Column("price", sa.String(length=80), nullable=False),
        sa.Column("closed_pnl", sa.String(length=80), nullable=False),
        sa.Column("fee", sa.String(length=80), nullable=True),
        sa.Column("fee_token", sa.String(length=20), nullable=True),
        sa.Column("transaction_hash", sa.String(length=128), nullable=True),
        sa.Column("source", sa.String(length=100), nullable=False),
        sa.Column("trust_tier", sa.String(length=20), nullable=False, server_default="A"),
        sa.Column("ranking_eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("raw_payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint("venue", "account", "event_id", name="uq_hyperliquid_fill_event_identity"),
    )
    op.create_index("ix_hyperliquid_fill_events_venue", "hyperliquid_fill_events", ["venue"])
    op.create_index("ix_hyperliquid_fill_events_account", "hyperliquid_fill_events", ["account"])
    op.create_index("ix_hyperliquid_fill_events_occurred_at", "hyperliquid_fill_events", ["occurred_at"])
    op.create_index("ix_hyperliquid_fill_events_symbol", "hyperliquid_fill_events", ["symbol"])
    op.create_index("ix_hyperliquid_fill_events_source", "hyperliquid_fill_events", ["source"])

    op.create_table(
        "hyperliquid_fill_ingestions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("venue", sa.String(length=30), nullable=False),
        sa.Column("account", sa.String(length=42), nullable=False),
        sa.Column("source", sa.String(length=100), nullable=False),
        sa.Column("start_time_ms", sa.BigInteger(), nullable=False),
        sa.Column("end_time_ms", sa.BigInteger(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("events_count", sa.Integer(), nullable=False),
        sa.Column("pagination_complete", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("possible_truncation", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("history_cap_may_apply", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("history_cap_reached", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("api_history_limit", sa.Integer(), nullable=False),
        sa.Column("estimated_request_weight", sa.Integer(), nullable=False),
        sa.Column("request_weight_budget", sa.Integer(), nullable=False),
        sa.Column("stop_reason", sa.String(length=80), nullable=True),
        sa.UniqueConstraint(
            "venue", "account", "source", "start_time_ms", "end_time_ms",
            name="uq_hyperliquid_fill_ingestion_window",
        ),
    )
    op.create_index("ix_hyperliquid_fill_ingestions_venue", "hyperliquid_fill_ingestions", ["venue"])
    op.create_index("ix_hyperliquid_fill_ingestions_account", "hyperliquid_fill_ingestions", ["account"])
    op.create_index("ix_hyperliquid_fill_ingestions_source", "hyperliquid_fill_ingestions", ["source"])
    op.create_index("ix_hyperliquid_fill_ingestions_fetched_at", "hyperliquid_fill_ingestions", ["fetched_at"])


def downgrade() -> None:
    op.drop_index("ix_hyperliquid_fill_ingestions_fetched_at", table_name="hyperliquid_fill_ingestions")
    op.drop_index("ix_hyperliquid_fill_ingestions_source", table_name="hyperliquid_fill_ingestions")
    op.drop_index("ix_hyperliquid_fill_ingestions_account", table_name="hyperliquid_fill_ingestions")
    op.drop_index("ix_hyperliquid_fill_ingestions_venue", table_name="hyperliquid_fill_ingestions")
    op.drop_table("hyperliquid_fill_ingestions")
    op.drop_index("ix_hyperliquid_fill_events_source", table_name="hyperliquid_fill_events")
    op.drop_index("ix_hyperliquid_fill_events_symbol", table_name="hyperliquid_fill_events")
    op.drop_index("ix_hyperliquid_fill_events_occurred_at", table_name="hyperliquid_fill_events")
    op.drop_index("ix_hyperliquid_fill_events_account", table_name="hyperliquid_fill_events")
    op.drop_index("ix_hyperliquid_fill_events_venue", table_name="hyperliquid_fill_events")
    op.drop_table("hyperliquid_fill_events")
