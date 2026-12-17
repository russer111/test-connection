"""Persist observed Hyperliquid master/subaccount family snapshots."""
from alembic import op
import sqlalchemy as sa

revision = "0012_hl_account_family"
down_revision = "0011_hl_portfolio"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hyperliquid_account_family_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("venue", sa.String(length=30), nullable=False),
        sa.Column("requested_account", sa.String(length=42), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("master_account", sa.String(length=42), nullable=True),
        sa.Column("members", sa.JSON(), nullable=False),
        sa.Column("scope_verified", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=100), nullable=False),
        sa.Column("completeness", sa.String(length=100), nullable=False),
        sa.Column("raw_role_payload", sa.JSON(), nullable=False),
        sa.Column("raw_subaccounts_payload", sa.JSON(), nullable=False),
    )
    op.create_index("ix_hyperliquid_account_family_snapshots_venue", "hyperliquid_account_family_snapshots", ["venue"])
    op.create_index("ix_hyperliquid_account_family_snapshots_requested_account", "hyperliquid_account_family_snapshots", ["requested_account"])
    op.create_index("ix_hyperliquid_account_family_snapshots_master_account", "hyperliquid_account_family_snapshots", ["master_account"])
    op.create_index("ix_hyperliquid_account_family_snapshots_observed_at", "hyperliquid_account_family_snapshots", ["observed_at"])
    op.create_index("ix_hyperliquid_account_family_snapshots_source", "hyperliquid_account_family_snapshots", ["source"])


def downgrade() -> None:
    op.drop_index("ix_hyperliquid_account_family_snapshots_source", table_name="hyperliquid_account_family_snapshots")
    op.drop_index("ix_hyperliquid_account_family_snapshots_observed_at", table_name="hyperliquid_account_family_snapshots")
    op.drop_index("ix_hyperliquid_account_family_snapshots_master_account", table_name="hyperliquid_account_family_snapshots")
    op.drop_index("ix_hyperliquid_account_family_snapshots_requested_account", table_name="hyperliquid_account_family_snapshots")
    op.drop_index("ix_hyperliquid_account_family_snapshots_venue", table_name="hyperliquid_account_family_snapshots")
    op.drop_table("hyperliquid_account_family_snapshots")
