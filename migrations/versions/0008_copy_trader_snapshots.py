"""Persist public copy-trader profile observations."""
from alembic import op
import sqlalchemy as sa

revision = "0008_copy_trader_snapshots"
down_revision = "0007_orderbook_samples"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "copy_trader_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("venue", sa.String(length=30), nullable=False),
        sa.Column("unique_code", sa.String(length=32), nullable=False),
        sa.Column("instrument_type", sa.String(length=12), nullable=False),
        sa.Column("source", sa.String(length=80), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("trust_tier", sa.String(length=20), nullable=False, server_default="B"),
        sa.Column("ranking_eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint(
            "venue",
            "unique_code",
            "instrument_type",
            "source",
            "observed_at",
            name="uq_copy_trader_snapshot_identity_time",
        ),
    )
    op.create_index("ix_copy_trader_snapshots_venue", "copy_trader_snapshots", ["venue"])
    op.create_index("ix_copy_trader_snapshots_unique_code", "copy_trader_snapshots", ["unique_code"])
    op.create_index("ix_copy_trader_snapshots_instrument_type", "copy_trader_snapshots", ["instrument_type"])
    op.create_index("ix_copy_trader_snapshots_observed_at", "copy_trader_snapshots", ["observed_at"])


def downgrade() -> None:
    op.drop_index("ix_copy_trader_snapshots_observed_at", table_name="copy_trader_snapshots")
    op.drop_index("ix_copy_trader_snapshots_instrument_type", table_name="copy_trader_snapshots")
    op.drop_index("ix_copy_trader_snapshots_unique_code", table_name="copy_trader_snapshots")
    op.drop_index("ix_copy_trader_snapshots_venue", table_name="copy_trader_snapshots")
    op.drop_table("copy_trader_snapshots")
