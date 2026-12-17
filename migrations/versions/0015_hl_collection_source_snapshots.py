"""Persist immutable, content-addressed Hyperliquid source snapshots."""
from alembic import op
import sqlalchemy as sa

revision = "0015_hl_collection_sources"
down_revision = "0014_hl_recon_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hyperliquid_collection_source_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("venue", sa.String(length=30), nullable=False),
        sa.Column("account", sa.String(length=42), nullable=False),
        sa.Column("source_key", sa.String(length=40), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("source_payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint(
            "venue", "account", "source_key", "payload_hash",
            name="uq_hl_collection_source_snapshot_content",
        ),
    )
    for column in ("venue", "account", "source_key", "captured_at"):
        op.create_index(
            f"ix_hyperliquid_collection_source_snapshots_{column}",
            "hyperliquid_collection_source_snapshots",
            [column],
        )


def downgrade() -> None:
    for column in ("captured_at", "source_key", "account", "venue"):
        op.drop_index(
            f"ix_hyperliquid_collection_source_snapshots_{column}",
            table_name="hyperliquid_collection_source_snapshots",
        )
    op.drop_table("hyperliquid_collection_source_snapshots")
