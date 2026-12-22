"""Add a digest binding aggregate-trade source metadata to the event hash."""

from alembic import op
import sqlalchemy as sa


revision = "0035_trade_provenance_hash"
down_revision = "0034_trade_source_provenance"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "aggregate_trade_records",
        sa.Column("provenance_hash", sa.String(length=64), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("aggregate_trade_records", "provenance_hash")
