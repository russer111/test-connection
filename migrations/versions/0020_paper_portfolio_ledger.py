"""Add persistent virtual paper portfolio and append-only ledger."""
from alembic import op
import sqlalchemy as sa

revision = "0020_paper_portfolio_ledger"
down_revision = "0019_risk_audit_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "paper_portfolios",
        sa.Column("strategy_id", sa.String(length=80), primary_key=True),
        sa.Column("base_currency", sa.String(length=3), nullable=False, server_default="USD"),
        sa.Column("initial_cash", sa.Numeric(28, 10), nullable=False),
        sa.Column("cash_balance", sa.Numeric(28, 10), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="ACTIVE"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_paper_portfolios_status", "paper_portfolios", ["status"])
    op.create_table(
        "paper_positions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("strategy_id", sa.String(length=80), nullable=False),
        sa.Column("asset", sa.String(length=40), nullable=False),
        sa.Column("quantity", sa.Numeric(28, 10), nullable=False),
        sa.Column("average_cost", sa.Numeric(28, 10), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("strategy_id", "asset", name="uq_paper_positions_strategy_asset"),
    )
    op.create_index("ix_paper_positions_strategy_id", "paper_positions", ["strategy_id"])
    op.create_index("ix_paper_positions_asset", "paper_positions", ["asset"])
    op.create_table(
        "paper_ledger_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_key", sa.String(length=64), nullable=False),
        sa.Column("strategy_id", sa.String(length=80), nullable=False),
        sa.Column("event_type", sa.String(length=24), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("asset", sa.String(length=40), nullable=True),
        sa.Column("side", sa.String(length=8), nullable=True),
        sa.Column("quantity", sa.Numeric(28, 10), nullable=True),
        sa.Column("price", sa.Numeric(28, 10), nullable=True),
        sa.Column("fee", sa.Numeric(28, 10), nullable=False, server_default="0"),
        sa.Column("cash_delta", sa.Numeric(28, 10), nullable=False),
        sa.Column("realized_pnl", sa.Numeric(28, 10), nullable=False, server_default="0"),
        sa.Column("risk_event_id", sa.Integer(), nullable=True),
        sa.Column("risk_event_key", sa.String(length=64), nullable=True),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint("event_key", name="uq_paper_ledger_events_event_key"),
    )
    op.create_index("ix_paper_ledger_events_event_key", "paper_ledger_events", ["event_key"])
    op.create_index("ix_paper_ledger_events_strategy_id", "paper_ledger_events", ["strategy_id"])
    op.create_index("ix_paper_ledger_events_event_type", "paper_ledger_events", ["event_type"])
    op.create_index("ix_paper_ledger_events_occurred_at", "paper_ledger_events", ["occurred_at"])


def downgrade() -> None:
    op.drop_index("ix_paper_ledger_events_occurred_at", table_name="paper_ledger_events")
    op.drop_index("ix_paper_ledger_events_event_type", table_name="paper_ledger_events")
    op.drop_index("ix_paper_ledger_events_strategy_id", table_name="paper_ledger_events")
    op.drop_index("ix_paper_ledger_events_event_key", table_name="paper_ledger_events")
    op.drop_table("paper_ledger_events")
    op.drop_index("ix_paper_positions_asset", table_name="paper_positions")
    op.drop_index("ix_paper_positions_strategy_id", table_name="paper_positions")
    op.drop_table("paper_positions")
    op.drop_index("ix_paper_portfolios_status", table_name="paper_portfolios")
    op.drop_table("paper_portfolios")
