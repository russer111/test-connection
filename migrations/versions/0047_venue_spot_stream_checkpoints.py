"""Persist provider-native stream heartbeat and cursor checkpoints."""
from alembic import op
import sqlalchemy as sa

revision = "0047_venue_spot_stream_checkpoints"
down_revision = "0046_venue_spot_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "venue_spot_stream_checkpoint",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("provider_id", sa.String(40), nullable=False),
        sa.Column("instrument", sa.String(40), nullable=False),
        sa.Column("market_type", sa.String(20), nullable=False),
        sa.Column("endpoint_id", sa.String(160), nullable=False),
        sa.Column("sequence", sa.BigInteger(), nullable=False),
        sa.Column("last_trade_id", sa.BigInteger(), nullable=False),
        sa.Column("observed_trade_id", sa.BigInteger(), nullable=True),
        sa.Column("cursor_confirmed", sa.Boolean(), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("persisted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("raw_payload_sha256", sa.String(64), nullable=False),
        sa.Column("previous_evidence_sha256", sa.String(64), nullable=True),
        sa.Column("evidence_sha256", sa.String(64), nullable=False),
        sa.Column("heartbeat_payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint(
            "provider_id", "instrument", "market_type", "sequence",
            name="uq_venue_spot_stream_checkpoint_sequence",
        ),
    )
    op.create_index(
        "ix_venue_spot_stream_checkpoint_latest",
        "venue_spot_stream_checkpoint",
        ["provider_id", "instrument", "received_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_venue_spot_stream_checkpoint_latest",
        table_name="venue_spot_stream_checkpoint",
    )
    op.drop_table("venue_spot_stream_checkpoint")
