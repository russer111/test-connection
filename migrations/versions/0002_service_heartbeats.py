"""Add collector heartbeat tracking."""

from alembic import op
import sqlalchemy as sa

revision = "0002_service_heartbeats"
revision_down_revision = "0001_initial_market_data"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "service_heartbeats",
        sa.Column("service_name", sa.String(length=40), primary_key=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_heartbeat_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("last_error", sa.String(length=500), nullable=True),
    )
    op.create_index("ix_service_heartbeats_last_heartbeat_at", "service_heartbeats", ["last_heartbeat_at"])


def downgrade() -> None:
    op.drop_index("ix_service_heartbeats_last_heartbeat_at", table_name="service_heartbeats")
    op.drop_table("service_heartbeats")
