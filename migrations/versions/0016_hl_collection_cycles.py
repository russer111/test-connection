"""Persist per-root Hyperliquid collection-cycle manifests."""
from alembic import op
import sqlalchemy as sa

revision = "0016_hl_collection_cycles"
down_revision = "0015_hl_collection_sources"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hyperliquid_collection_cycles",
        sa.Column("cycle_id", sa.String(length=36), primary_key=True),
        sa.Column("venue", sa.String(length=30), nullable=False),
        sa.Column("root_account", sa.String(length=42), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("cycle_payload", sa.JSON(), nullable=True),
    )
    for column in ("venue", "root_account", "started_at", "status"):
        op.create_index(
            f"ix_hyperliquid_collection_cycles_{column}",
            "hyperliquid_collection_cycles",
            [column],
        )


def downgrade() -> None:
    for column in ("status", "started_at", "root_account", "venue"):
        op.drop_index(
            f"ix_hyperliquid_collection_cycles_{column}",
            table_name="hyperliquid_collection_cycles",
        )
    op.drop_table("hyperliquid_collection_cycles")
