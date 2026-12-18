"""Track per-source news feed polling and last successful observations."""
from alembic import op
import sqlalchemy as sa

revision = "0018_news_source_health"
down_revision = "0017_notification_outbox"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "news_source_health",
        sa.Column("source_id", sa.String(length=80), primary_key=True),
        sa.Column("source_name", sa.String(length=120), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("trust_tier", sa.String(length=30), nullable=False),
        sa.Column("last_status", sa.String(length=20), nullable=False),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_http_status", sa.Integer(), nullable=True),
        sa.Column("last_success_item_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("latest_published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(length=80), nullable=True),
    )
    op.create_index(
        "ix_news_source_health_last_status",
        "news_source_health",
        ["last_status"],
    )
    op.create_index(
        "ix_news_source_health_last_attempt_at",
        "news_source_health",
        ["last_attempt_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_news_source_health_last_attempt_at", table_name="news_source_health")
    op.drop_index("ix_news_source_health_last_status", table_name="news_source_health")
    op.drop_table("news_source_health")
