"""Add immutable Binance aggregate trade history."""
from alembic import op
import sqlalchemy as sa

revision = "0022_aggregate_trade_records"
down_revision = "0021_paper_equity_snapshots"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "aggregate_trade_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("symbol", sa.String(length=20), nullable=False),
        sa.Column("aggregate_trade_id", sa.BigInteger(), nullable=False),
        sa.Column("price", sa.Numeric(28, 12), nullable=False),
        sa.Column("quantity", sa.Numeric(32, 12), nullable=False),
        sa.Column("quote_quantity", sa.Numeric(38, 12), nullable=False),
        sa.Column("trade_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("aggressor_side", sa.String(length=4), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.UniqueConstraint("symbol", "aggregate_trade_id", name="uq_aggregate_trade_symbol_id"),
    )
    op.create_index("ix_aggregate_trade_records_symbol", "aggregate_trade_records", ["symbol"])
    op.create_index("ix_aggregate_trade_records_trade_time", "aggregate_trade_records", ["trade_time"])


def downgrade() -> None:
    op.drop_index("ix_aggregate_trade_records_trade_time", table_name="aggregate_trade_records")
    op.drop_index("ix_aggregate_trade_records_symbol", table_name="aggregate_trade_records")
    op.drop_table("aggregate_trade_records")
