"""Persist append-only risk decision audit events."""
from alembic import op
import sqlalchemy as sa

revision = "0019_risk_audit_events"
down_revision = "0018_news_source_health"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "risk_audit_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_key", sa.String(length=64), nullable=False),
        sa.Column("state", sa.String(length=20), nullable=False),
        sa.Column("profile_version", sa.String(length=40), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("payload_hash", sa.String(length=64), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.UniqueConstraint("event_key", name="uq_risk_audit_events_event_key"),
    )
    op.create_index("ix_risk_audit_events_event_key", "risk_audit_events", ["event_key"])
    op.create_index("ix_risk_audit_events_state", "risk_audit_events", ["state"])
    op.create_index("ix_risk_audit_events_created_at", "risk_audit_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_risk_audit_events_created_at", table_name="risk_audit_events")
    op.drop_index("ix_risk_audit_events_state", table_name="risk_audit_events")
    op.drop_index("ix_risk_audit_events_event_key", table_name="risk_audit_events")
    op.drop_table("risk_audit_events")
