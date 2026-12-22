"""Add generic base-currency paper portfolio valuation history."""
from alembic import op
import sqlalchemy as sa

revision = "0028_paper_portfolio_valuation"
down_revision = "0027_market_research_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "paper_portfolio_valuation_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("snapshot_key", sa.String(64), nullable=False),
        sa.Column("strategy_id", sa.String(80), nullable=False),
        sa.Column("base_currency", sa.String(3), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("equity", sa.Numeric(38, 18), nullable=False),
        sa.Column("cash_balance", sa.Numeric(38, 18), nullable=False),
        sa.Column("market_value", sa.Numeric(38, 18), nullable=False),
        sa.Column("unrealized_pnl", sa.Numeric(38, 18), nullable=False),
        sa.Column("payload_hash", sa.String(64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint("snapshot_key", name="uq_paper_portfolio_valuation_snapshot_key"),
        sa.CheckConstraint("length(base_currency) = 3", name="ck_paper_portfolio_valuation_currency_len"),
        sa.CheckConstraint("equity >= 0 AND cash_balance >= 0 AND market_value >= 0",
                           name="ck_paper_portfolio_valuation_nonnegative_values"),
        sa.CheckConstraint("equity = cash_balance + market_value",
                           name="ck_paper_portfolio_valuation_equity_balance"),
    )
    op.create_index("ix_paper_portfolio_valuation_snapshots_snapshot_key",
                    "paper_portfolio_valuation_snapshots", ["snapshot_key"])
    op.create_index("ix_paper_portfolio_valuation_snapshots_strategy_id",
                    "paper_portfolio_valuation_snapshots", ["strategy_id"])
    op.create_index("ix_paper_portfolio_valuation_snapshots_base_currency",
                    "paper_portfolio_valuation_snapshots", ["base_currency"])
    op.create_index("ix_paper_portfolio_valuation_snapshots_observed_at",
                    "paper_portfolio_valuation_snapshots", ["observed_at"])


def downgrade() -> None:
    op.drop_index("ix_paper_portfolio_valuation_snapshots_observed_at",
                  table_name="paper_portfolio_valuation_snapshots")
    op.drop_index("ix_paper_portfolio_valuation_snapshots_base_currency",
                  table_name="paper_portfolio_valuation_snapshots")
    op.drop_index("ix_paper_portfolio_valuation_snapshots_strategy_id",
                  table_name="paper_portfolio_valuation_snapshots")
    op.drop_index("ix_paper_portfolio_valuation_snapshots_snapshot_key",
                  table_name="paper_portfolio_valuation_snapshots")
    op.drop_table("paper_portfolio_valuation_snapshots")
