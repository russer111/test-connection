"""Persist provider and lineage metadata for normalized aggregate trades."""

from alembic import op
import sqlalchemy as sa


revision = "0034_trade_source_provenance"
down_revision = "0033_collection_attempt_hash"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "aggregate_trade_records",
        sa.Column("source_id", sa.String(length=80), nullable=True),
    )
    op.add_column(
        "aggregate_trade_records",
        sa.Column("provider", sa.String(length=40), nullable=True),
    )
    op.add_column(
        "aggregate_trade_records",
        sa.Column("market_type", sa.String(length=20), nullable=True),
    )
    op.add_column(
        "aggregate_trade_records",
        sa.Column("endpoint_id", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "aggregate_trade_records",
        sa.Column("upstream_roots", sa.JSON(), nullable=True),
    )
    op.add_column(
        "aggregate_trade_records",
        sa.Column("ingested_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("aggregate_trade_records", "ingested_at")
    op.drop_column("aggregate_trade_records", "upstream_roots")
    op.drop_column("aggregate_trade_records", "endpoint_id")
    op.drop_column("aggregate_trade_records", "market_type")
    op.drop_column("aggregate_trade_records", "provider")
    op.drop_column("aggregate_trade_records", "source_id")
