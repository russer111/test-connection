"""Add durable paper trading runs and observation cycles."""

from alembic import op
import sqlalchemy as sa

revision = "0023_durable_paper_runs"
down_revision = "0022_aggregate_trade_records"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "paper_trading_runs",
        sa.Column("run_id", sa.String(length=64), primary_key=True),
        sa.Column("strategy_id", sa.String(length=80), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_observed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("config_hash", sa.String(length=64), nullable=False),
        sa.Column("config", sa.JSON(), nullable=False),
        sa.Column("observations_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("blocked_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_reconciliation_status", sa.String(length=16), nullable=True),
    )
    op.create_index("ix_paper_trading_runs_strategy_id", "paper_trading_runs", ["strategy_id"])
    op.create_index("ix_paper_trading_runs_status", "paper_trading_runs", ["status"])

    op.create_table(
        "paper_run_observations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("run_id", sa.String(length=64), nullable=False),
        sa.Column("observation_key", sa.String(length=64), nullable=False),
        sa.Column("strategy_id", sa.String(length=80), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("reconciliation_status", sa.String(length=16), nullable=False),
        sa.Column("equity_snapshot_key", sa.String(length=64), nullable=True),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint("run_id", "observation_key", name="uq_paper_run_observation_key"),
    )
    op.create_index("ix_paper_run_observations_run_id", "paper_run_observations", ["run_id"])
    op.create_index("ix_paper_run_observations_strategy_id", "paper_run_observations", ["strategy_id"])
    op.create_index("ix_paper_run_observations_observed_at", "paper_run_observations", ["observed_at"])
    op.create_index("ix_paper_run_observations_status", "paper_run_observations", ["status"])


def downgrade() -> None:
    op.drop_index("ix_paper_run_observations_status", table_name="paper_run_observations")
    op.drop_index("ix_paper_run_observations_observed_at", table_name="paper_run_observations")
    op.drop_index("ix_paper_run_observations_strategy_id", table_name="paper_run_observations")
    op.drop_index("ix_paper_run_observations_run_id", table_name="paper_run_observations")
    op.drop_table("paper_run_observations")
    op.drop_index("ix_paper_trading_runs_status", table_name="paper_trading_runs")
    op.drop_index("ix_paper_trading_runs_strategy_id", table_name="paper_trading_runs")
    op.drop_table("paper_trading_runs")
