"""Persist immutable Hyperliquid reconciliation coverage reports."""
from alembic import op
import sqlalchemy as sa

revision = "0014_hl_recon_audit"
down_revision = "0013_hl_vault_snapshots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hyperliquid_reconciliation_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("venue", sa.String(length=30), nullable=False),
        sa.Column("account", sa.String(length=42), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("report_hash", sa.String(length=64), nullable=False),
        sa.Column("source_snapshot_refs", sa.JSON(), nullable=False),
        sa.Column("report_payload", sa.JSON(), nullable=False),
        sa.Column("verified_return_available", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("ranking_eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.UniqueConstraint("venue", "account", "report_hash", name="uq_hyperliquid_reconciliation_report_hash"),
    )
    for column in ("venue", "account", "generated_at", "report_hash"):
        op.create_index(
            f"ix_hyperliquid_reconciliation_runs_{column}",
            "hyperliquid_reconciliation_runs",
            [column],
        )


def downgrade() -> None:
    for column in ("report_hash", "generated_at", "account", "venue"):
        op.drop_index(
            f"ix_hyperliquid_reconciliation_runs_{column}",
            table_name="hyperliquid_reconciliation_runs",
        )
    op.drop_table("hyperliquid_reconciliation_runs")
