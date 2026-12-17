"""Persist sampled sequence-synchronised CEX order-book liquidity metrics."""
from alembic import op
import sqlalchemy as sa

revision = "0007_orderbook_samples"
down_revision = "0006_stablecoin_prices"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "order_book_samples",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("symbol", sa.String(length=20), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_update_id", sa.BigInteger(), nullable=False),
        sa.Column("data_status", sa.String(length=40), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint(
            "symbol",
            "observed_at",
            name="uq_order_book_samples_symbol_observed_at",
        ),
    )
    op.create_index("ix_order_book_samples_symbol", "order_book_samples", ["symbol"])
    op.create_index("ix_order_book_samples_observed_at", "order_book_samples", ["observed_at"])
    op.create_index(
        "ix_order_book_samples_symbol_observed_at",
        "order_book_samples",
        ["symbol", "observed_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_order_book_samples_symbol_observed_at", table_name="order_book_samples")
    op.drop_index("ix_order_book_samples_observed_at", table_name="order_book_samples")
    op.drop_index("ix_order_book_samples_symbol", table_name="order_book_samples")
    op.drop_table("order_book_samples")
