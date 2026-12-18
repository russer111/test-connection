"""Add immutable paper portfolio equity history."""
from alembic import op
import sqlalchemy as sa

revision = "0021_paper_equity_snapshots"
down_revision = "0020_paper_portfolio_ledger"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "paper_equity_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("snapshot_key", sa.String(length=64), nullable=False),
        sa.Column("strategy_id", sa.String(length=80), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("equity_usd", sa.Numeric(28, 10), nullable=False),
        sa.Column("cash_balance_usd", sa.Numeric(28, 10), nullable=False),
        sa.Column("market_value_usd", sa.Numeric(28, 10), nullable=False),
        sa.Column("unrealized_pnl_usd", sa.Numeric(28, 10), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint("snapshot_key", name="uq_paper_equity_snapshots_snapshot_key"),
    )
    op.create_index("ix_paper_equity_snapshots_snapshot_key", "paper_equity_snapshots", ["snapshot_key"])
    op.create_index("ix_paper_equity_snapshots_strategy_id", "paper_equity_snapshots", ["strategy_id"])
    op.create_index("ix_paper_equity_snapshots_observed_at", "paper_equity_snapshots", ["observed_at"])


def downgrade() -> None:
    op.drop_index("ix_paper_equity_snapshots_observed_at", table_name="paper_equity_snapshots")
    op.drop_index("ix_paper_equity_snapshots_strategy_id", table_name="paper_equity_snapshots")
    op.drop_index("ix_paper_equity_snapshots_snapshot_key", table_name="paper_equity_snapshots")
    op.drop_table("paper_equity_snapshots")
