"""Add durable AI Hub usage quotas and idempotency records."""

from alembic import op
import sqlalchemy as sa

revision = "0024_ai_hub_usage_ledger"
down_revision = "0023_durable_paper_runs"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_usage_daily_buckets",
        sa.Column("principal_id", sa.String(length=128), nullable=False),
        sa.Column("usage_date", sa.Date(), nullable=False),
        sa.Column("request_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("principal_id", "usage_date", name="pk_ai_usage_daily_buckets"),
    )
    op.create_table(
        "ai_usage_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("principal_id", sa.String(length=128), nullable=False),
        sa.Column("request_id", sa.String(length=128), nullable=False),
        sa.Column("usage_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("total_tokens", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("reserved_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("settled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("principal_id", "request_id", name="uq_ai_usage_principal_request"),
    )
    op.create_index("ix_ai_usage_requests_principal_id", "ai_usage_requests", ["principal_id"])
    op.create_index("ix_ai_usage_requests_usage_date", "ai_usage_requests", ["usage_date"])


def downgrade() -> None:
    op.drop_index("ix_ai_usage_requests_usage_date", table_name="ai_usage_requests")
    op.drop_index("ix_ai_usage_requests_principal_id", table_name="ai_usage_requests")
    op.drop_table("ai_usage_requests")
    op.drop_table("ai_usage_daily_buckets")
