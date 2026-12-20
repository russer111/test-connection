"""Link BTC paper observer cycles to their immutable valuation snapshots."""

from alembic import op
import sqlalchemy as sa

revision = "0032_btc_paper_run_observation_link"
down_revision = "0031_paper_ledger_unit_precision"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "paper_run_observations",
        sa.Column("btc_valuation_snapshot_key", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_paper_run_observations_btc_valuation_snapshot_key",
        "paper_run_observations",
        ["btc_valuation_snapshot_key"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_paper_run_observations_btc_valuation_snapshot_key",
        table_name="paper_run_observations",
    )
    op.drop_column("paper_run_observations", "btc_valuation_snapshot_key")
