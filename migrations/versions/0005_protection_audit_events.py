"""Persist immutable, deduplicated Capital Protection input snapshots."""
from alembic import op
import sqlalchemy as sa

revision = "0005_protection_audit_events"
down_revision = "0004_news_alert_delivery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "protection_audit_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("schema_version", sa.String(length=20), nullable=False),
        sa.Column("state", sa.String(length=50), nullable=False),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snapshot_hash", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint("snapshot_hash", name="uq_protection_audit_events_snapshot_hash"),
    )
    op.create_index(
        "ix_protection_audit_events_event_type", "protection_audit_events", ["event_type"]
    )
    op.create_index("ix_protection_audit_events_state", "protection_audit_events", ["state"])
    op.create_index(
        "ix_protection_audit_events_generated_at", "protection_audit_events", ["generated_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_protection_audit_events_generated_at", table_name="protection_audit_events")
    op.drop_index("ix_protection_audit_events_state", table_name="protection_audit_events")
    op.drop_index("ix_protection_audit_events_event_type", table_name="protection_audit_events")
    op.drop_table("protection_audit_events")
