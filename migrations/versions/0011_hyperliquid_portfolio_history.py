"""Persist Hyperliquid account-value and PnL observations."""
from alembic import op
import sqlalchemy as sa

revision = "0011_hyperliquid_portfolio_history"
down_revision = "0010_hyperliquid_fill_storage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "hyperliquid_portfolio_observations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("venue", sa.String(length=30), nullable=False),
        sa.Column("account", sa.String(length=42), nullable=False),
        sa.Column("window", sa.String(length=30), nullable=False),
        sa.Column("metric", sa.String(length=20), nullable=False),
        sa.Column("occurred_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("value", sa.String(length=80), nullable=False),
        sa.Column("source", sa.String(length=100), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ranking_eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("raw_payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint(
            "venue", "account", "window", "metric", "occurred_at",
            name="uq_hyperliquid_portfolio_observation_identity",
        ),
    )
    op.create_index("ix_hyperliquid_portfolio_observations_venue", "hyperliquid_portfolio_observations", ["venue"])
    op.create_index("ix_hyperliquid_portfolio_observations_account", "hyperliquid_portfolio_observations", ["account"])
    op.create_index("ix_hyperliquid_portfolio_observations_window", "hyperliquid_portfolio_observations", ["window"])
    op.create_index("ix_hyperliquid_portfolio_observations_metric", "hyperliquid_portfolio_observations", ["metric"])
    op.create_index("ix_hyperliquid_portfolio_observations_occurred_at", "hyperliquid_portfolio_observations", ["occurred_at"])
    op.create_index("ix_hyperliquid_portfolio_observations_source", "hyperliquid_portfolio_observations", ["source"])

    op.create_table(
        "hyperliquid_portfolio_ingestions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("venue", sa.String(length=30), nullable=False),
        sa.Column("account", sa.String(length=42), nullable=False),
        sa.Column("source", sa.String(length=100), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("windows_count", sa.Integer(), nullable=False),
        sa.Column("points_count", sa.Integer(), nullable=False),
        sa.Column("completeness", sa.String(length=100), nullable=False),
        sa.Column("ranking_eligible", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("windows_payload", sa.JSON(), nullable=False),
    )
    op.create_index("ix_hyperliquid_portfolio_ingestions_venue", "hyperliquid_portfolio_ingestions", ["venue"])
    op.create_index("ix_hyperliquid_portfolio_ingestions_account", "hyperliquid_portfolio_ingestions", ["account"])
    op.create_index("ix_hyperliquid_portfolio_ingestions_source", "hyperliquid_portfolio_ingestions", ["source"])
    op.create_index("ix_hyperliquid_portfolio_ingestions_observed_at", "hyperliquid_portfolio_ingestions", ["observed_at"])
    op.create_index("ix_hyperliquid_portfolio_ingestions_fetched_at", "hyperliquid_portfolio_ingestions", ["fetched_at"])


def downgrade() -> None:
    op.drop_index("ix_hyperliquid_portfolio_ingestions_fetched_at", table_name="hyperliquid_portfolio_ingestions")
    op.drop_index("ix_hyperliquid_portfolio_ingestions_observed_at", table_name="hyperliquid_portfolio_ingestions")
    op.drop_index("ix_hyperliquid_portfolio_ingestions_source", table_name="hyperliquid_portfolio_ingestions")
    op.drop_index("ix_hyperliquid_portfolio_ingestions_account", table_name="hyperliquid_portfolio_ingestions")
    op.drop_index("ix_hyperliquid_portfolio_ingestions_venue", table_name="hyperliquid_portfolio_ingestions")
    op.drop_table("hyperliquid_portfolio_ingestions")
    op.drop_index("ix_hyperliquid_portfolio_observations_source", table_name="hyperliquid_portfolio_observations")
    op.drop_index("ix_hyperliquid_portfolio_observations_occurred_at", table_name="hyperliquid_portfolio_observations")
    op.drop_index("ix_hyperliquid_portfolio_observations_metric", table_name="hyperliquid_portfolio_observations")
    op.drop_index("ix_hyperliquid_portfolio_observations_window", table_name="hyperliquid_portfolio_observations")
    op.drop_index("ix_hyperliquid_portfolio_observations_account", table_name="hyperliquid_portfolio_observations")
    op.drop_index("ix_hyperliquid_portfolio_observations_venue", table_name="hyperliquid_portfolio_observations")
    op.drop_table("hyperliquid_portfolio_observations")
