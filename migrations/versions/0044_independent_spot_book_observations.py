"""Persist provider-isolated sequence-less Coinbase/Kraken Spot L2 observations."""
from alembic import op
import sqlalchemy as sa

revision = "0044_independent_spot_book_observations"
down_revision = "0043_btc_oidc_key_version"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "independent_spot_book_observations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider_id", sa.String(length=40), nullable=False),
        sa.Column("source_id", sa.String(length=80), nullable=False),
        sa.Column("instrument", sa.String(length=30), nullable=False),
        sa.Column("market_type", sa.String(length=20), nullable=False),
        sa.Column("endpoint", sa.String(length=160), nullable=False),
        sa.Column("upstream_ids", sa.JSON(), nullable=False),
        sa.Column("sequence_id", sa.String(length=80), nullable=True),
        sa.Column("sequence_semantics", sa.String(length=100), nullable=False),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snapshot_received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("persisted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("raw_payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("snapshot_payload_sha256", sa.String(length=64), nullable=False),
        sa.Column("event_payload_sha256", sa.JSON(), nullable=False),
        sa.Column("evidence_sha256", sa.String(length=64), nullable=False),
        sa.Column("evidence_hash_semantics", sa.String(length=120), nullable=False),
        sa.Column("normalized_book_sha256", sa.String(length=64), nullable=False),
        sa.Column("applied_event_count", sa.Integer(), nullable=False),
        sa.Column("provider_metadata", sa.JSON(), nullable=False),
        sa.Column("observation_payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint(
            "provider_id", "instrument", "evidence_sha256",
            name="uq_independent_spot_book_provider_instrument_evidence",
        ),
    )
    op.create_index(
        "ix_independent_spot_book_provider_instrument_event_time",
        "independent_spot_book_observations",
        ["provider_id", "instrument", "event_time"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_independent_spot_book_provider_instrument_event_time",
        table_name="independent_spot_book_observations",
    )
    op.drop_table("independent_spot_book_observations")
