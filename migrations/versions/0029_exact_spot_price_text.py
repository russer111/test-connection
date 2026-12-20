"""Preserve exact decimal text for raw spot prices."""

from alembic import op
import sqlalchemy as sa

revision = "0029_exact_spot_price_text"
down_revision = "0028_paper_portfolio_valuation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "raw_spot_observations",
        sa.Column("price_exact", sa.String(length=80), nullable=True),
    )
    op.execute(
        "UPDATE raw_spot_observations SET price_exact = CAST(price AS VARCHAR(80))"
    )
    with op.batch_alter_table("raw_spot_observations") as batch_op:
        batch_op.alter_column(
            "price_exact",
            existing_type=sa.String(length=80),
            nullable=False,
        )


def downgrade() -> None:
    op.drop_column("raw_spot_observations", "price_exact")
