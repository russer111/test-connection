"""Add provider-neutral append-only Spot L2 and trade evidence tables."""
from alembic import op
import sqlalchemy as sa

revision = "0046_venue_spot_evidence"
down_revision = "0045_exact_paper_valuation"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "venue_spot_l2_evidence",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider_id", sa.String(40), nullable=False),
        sa.Column("source_id", sa.String(80), nullable=False),
        sa.Column("instrument", sa.String(40), nullable=False),
        sa.Column("base_asset", sa.String(20), nullable=False),
        sa.Column("quote_asset", sa.String(20), nullable=False),
        sa.Column("market_type", sa.String(20), nullable=False),
        sa.Column("endpoint_id", sa.String(160), nullable=False),
        sa.Column("upstream_ids", sa.JSON(), nullable=False),
        sa.Column("sequence_semantics", sa.String(120), nullable=False),
        sa.Column("sequence_id", sa.String(120), nullable=True),
        sa.Column("sequence_metadata", sa.JSON(), nullable=False),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snapshot_received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("persisted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snapshot_payload_sha256", sa.String(64), nullable=False),
        sa.Column("raw_payload_sha256", sa.String(64), nullable=False),
        sa.Column("normalized_book_sha256", sa.String(64), nullable=False),
        sa.Column("previous_evidence_sha256", sa.String(64), nullable=True),
        sa.Column("evidence_sha256", sa.String(64), nullable=False),
        sa.Column("evidence_hash_semantics", sa.String(120), nullable=False),
        sa.Column("applied_event_count", sa.Integer(), nullable=False),
        sa.Column("observation_payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint(
            "provider_id", "instrument", "evidence_sha256",
            name="uq_venue_spot_l2_provider_instrument_evidence",
        ),
    )
    op.create_index(
        "ix_venue_spot_l2_provider_instrument_event",
        "venue_spot_l2_evidence", ["provider_id", "instrument", "event_time"],
    )
    op.create_index(
        "ix_venue_spot_l2_instrument_persisted",
        "venue_spot_l2_evidence", ["instrument", "persisted_at"],
    )

    op.create_table(
        "venue_spot_trade_evidence",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider_id", sa.String(40), nullable=False),
        sa.Column("source_id", sa.String(80), nullable=False),
        sa.Column("instrument", sa.String(40), nullable=False),
        sa.Column("base_asset", sa.String(20), nullable=False),
        sa.Column("quote_asset", sa.String(20), nullable=False),
        sa.Column("market_type", sa.String(20), nullable=False),
        sa.Column("endpoint_id", sa.String(160), nullable=False),
        sa.Column("upstream_ids", sa.JSON(), nullable=False),
        sa.Column("venue_trade_id", sa.String(160), nullable=False),
        sa.Column("event_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("persisted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("side", sa.String(8), nullable=False),
        sa.Column("price", sa.String(80), nullable=False),
        sa.Column("base_quantity", sa.String(80), nullable=False),
        sa.Column("quote_quantity", sa.String(80), nullable=True),
        sa.Column("raw_payload_sha256", sa.String(64), nullable=False),
        sa.Column("normalized_payload_sha256", sa.String(64), nullable=False),
        sa.Column("trade_payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint(
            "provider_id", "instrument", "market_type", "venue_trade_id",
            name="uq_venue_spot_trade_provider_instrument_id",
        ),
    )
    op.create_index(
        "ix_venue_spot_trade_provider_instrument_event",
        "venue_spot_trade_evidence", ["provider_id", "instrument", "event_time"],
    )
    op.create_index(
        "ix_venue_spot_trade_instrument_persisted",
        "venue_spot_trade_evidence", ["instrument", "persisted_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_venue_spot_trade_instrument_persisted",
        table_name="venue_spot_trade_evidence",
    )
    op.drop_index(
        "ix_venue_spot_trade_provider_instrument_event",
        table_name="venue_spot_trade_evidence",
    )
    op.drop_table("venue_spot_trade_evidence")
    op.drop_index(
        "ix_venue_spot_l2_instrument_persisted",
        table_name="venue_spot_l2_evidence",
    )
    op.drop_index(
        "ix_venue_spot_l2_provider_instrument_event",
        table_name="venue_spot_l2_evidence",
    )
    op.drop_table("venue_spot_l2_evidence")
