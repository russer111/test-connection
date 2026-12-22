"""Add provider-isolated OKX Spot L2 observations."""
from alembic import op
import sqlalchemy as sa

revision = "0038_okx_spot_l2_observations"
down_revision = "0037_btc_quorum_risk_policy"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "okx_spot_book_observations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider_id", sa.String(length=40), nullable=False),
        sa.Column("source_id", sa.String(length=80), nullable=False),
        sa.Column("instrument", sa.String(length=30), nullable=False),
        sa.Column("endpoint", sa.String(length=120), nullable=False),
        sa.Column("sequence_id", sa.String(length=40), nullable=False),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("raw_payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("normalized_book_sha256", sa.String(length=64), nullable=False),
        sa.Column("observation_payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint(
            "provider_id", "instrument", "sequence_id",
            name="uq_okx_spot_book_provider_instrument_sequence",
        ),
    )
    op.create_index(
        "ix_okx_spot_book_observations_instrument",
        "okx_spot_book_observations", ["instrument"],
    )
    op.create_index(
        "ix_okx_spot_book_observations_event_time",
        "okx_spot_book_observations", ["event_time"],
    )
    op.create_index(
        "ix_okx_spot_book_observations_received_at",
        "okx_spot_book_observations", ["received_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_okx_spot_book_observations_received_at", table_name="okx_spot_book_observations")
    op.drop_index("ix_okx_spot_book_observations_event_time", table_name="okx_spot_book_observations")
    op.drop_index("ix_okx_spot_book_observations_instrument", table_name="okx_spot_book_observations")
    op.drop_table("okx_spot_book_observations")
