"""Persist Hyperliquid user-vault equity and vault detail snapshots."""
from alembic import op
import sqlalchemy as sa

revision = "0013_hl_vault_snapshots"
down_revision = "0012_hl_account_family"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hyperliquid_user_vault_equity_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("venue", sa.String(length=30), nullable=False),
        sa.Column("account", sa.String(length=42), nullable=False),
        sa.Column("vault_address", sa.String(length=42), nullable=False),
        sa.Column("equity", sa.String(length=80), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=100), nullable=False),
        sa.Column("raw_payload", sa.JSON(), nullable=False),
    )
    for column in ("venue", "account", "vault_address", "observed_at", "source"):
        op.create_index(
            f"ix_hyperliquid_user_vault_equity_snapshots_{column}",
            "hyperliquid_user_vault_equity_snapshots",
            [column],
        )

    op.create_table(
        "hyperliquid_vault_details_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("venue", sa.String(length=30), nullable=False),
        sa.Column("vault_address", sa.String(length=42), nullable=False),
        sa.Column("leader", sa.String(length=42), nullable=False),
        sa.Column("user", sa.String(length=42), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("apr", sa.String(length=80), nullable=True),
        sa.Column("leader_fraction", sa.String(length=80), nullable=True),
        sa.Column("leader_commission", sa.String(length=80), nullable=True),
        sa.Column("max_distributable", sa.String(length=80), nullable=True),
        sa.Column("max_withdrawable", sa.String(length=80), nullable=True),
        sa.Column("is_closed", sa.Boolean(), nullable=True),
        sa.Column("allow_deposits", sa.Boolean(), nullable=True),
        sa.Column("always_close_on_withdraw", sa.Boolean(), nullable=True),
        sa.Column("raw_payload", sa.JSON(), nullable=False),
    )
    for column in ("venue", "vault_address", "leader", "user", "observed_at"):
        op.create_index(
            f"ix_hyperliquid_vault_details_snapshots_{column}",
            "hyperliquid_vault_details_snapshots",
            [column],
        )

    op.create_table(
        "hyperliquid_vault_discovery_ingestions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("venue", sa.String(length=30), nullable=False),
        sa.Column("account", sa.String(length=42), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=100), nullable=False),
        sa.Column("positions_count", sa.Integer(), nullable=False),
        sa.Column("details_count", sa.Integer(), nullable=False),
        sa.Column("details_complete", sa.Boolean(), nullable=False),
        sa.Column("stop_reason", sa.String(length=80), nullable=True),
        sa.Column("completeness", sa.String(length=100), nullable=False),
        sa.Column("vault_addresses", sa.JSON(), nullable=False),
        sa.Column("raw_equities_payload", sa.JSON(), nullable=False),
    )
    for column in ("venue", "account", "observed_at", "source", "fetched_at"):
        op.create_index(
            f"ix_hyperliquid_vault_discovery_ingestions_{column}",
            "hyperliquid_vault_discovery_ingestions",
            [column],
        )


def downgrade() -> None:
    for column in ("fetched_at", "source", "observed_at", "account", "venue"):
        op.drop_index(
            f"ix_hyperliquid_vault_discovery_ingestions_{column}",
            table_name="hyperliquid_vault_discovery_ingestions",
        )
    op.drop_table("hyperliquid_vault_discovery_ingestions")
    for column in ("observed_at", "user", "leader", "vault_address", "venue"):
        op.drop_index(
            f"ix_hyperliquid_vault_details_snapshots_{column}",
            table_name="hyperliquid_vault_details_snapshots",
        )
    op.drop_table("hyperliquid_vault_details_snapshots")
    for column in ("source", "observed_at", "vault_address", "account", "venue"):
        op.drop_index(
            f"ix_hyperliquid_user_vault_equity_snapshots_{column}",
            table_name="hyperliquid_user_vault_equity_snapshots",
        )
    op.drop_table("hyperliquid_user_vault_equity_snapshots")
