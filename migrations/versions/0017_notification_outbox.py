"""Persist watchdog alert state and Telegram delivery outbox."""
from alembic import op
import sqlalchemy as sa

revision = "0017_notification_outbox"
down_revision = "0016_hl_collection_cycles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "watchdog_alert_state",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("active_signature", sa.JSON(), nullable=False),
        sa.Column("generation", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "notification_outbox",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_key", sa.String(length=64), nullable=False),
        sa.Column("channel", sa.String(length=20), nullable=False),
        sa.Column("event_type", sa.String(length=20), nullable=False),
        sa.Column("signature", sa.JSON(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(length=80), nullable=True),
        sa.UniqueConstraint("event_key", name="uq_notification_outbox_event_key"),
    )
    for column in ("channel", "event_type", "status", "created_at", "next_attempt_at"):
        op.create_index(
            f"ix_notification_outbox_{column}",
            "notification_outbox",
            [column],
        )


def downgrade() -> None:
    for column in ("next_attempt_at", "created_at", "status", "event_type", "channel"):
        op.drop_index(
            f"ix_notification_outbox_{column}",
            table_name="notification_outbox",
        )
    op.drop_table("notification_outbox")
    op.drop_table("watchdog_alert_state")
