"""Persist current USD stablecoin price observations."""
from alembic import op
import sqlalchemy as sa

revision = "0006_stablecoin_price_observations"
down_revision = "0005_protection_audit_events"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stablecoin_price_observations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("symbol", sa.String(length=20), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("price_usd", sa.Numeric(24, 12), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(length=40), nullable=False),
        sa.UniqueConstraint(
            "symbol",
            "observed_at",
            name="uq_stablecoin_price_symbol_observed_at",
        ),
    )
    op.create_index(
        "ix_stablecoin_price_observations_symbol",
        "stablecoin_price_observations",
        ["symbol"],
    )
    op.create_index(
        "ix_stablecoin_price_observations_observed_at",
        "stablecoin_price_observations",
        ["observed_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_stablecoin_price_observations_observed_at",
        table_name="stablecoin_price_observations",
    )
    op.drop_index(
        "ix_stablecoin_price_observations_symbol",
        table_name="stablecoin_price_observations",
    )
    op.drop_table("stablecoin_price_observations")
