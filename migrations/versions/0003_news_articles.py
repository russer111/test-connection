"""Add persisted news feed items."""
from alembic import op
import sqlalchemy as sa

revision = "0003_news_articles"
down_revision = "0002_service_heartbeats"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "news_articles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        sa.Column("source_id", sa.String(length=80), nullable=False),
        sa.Column("source_name", sa.String(length=120), nullable=False),
        sa.Column("source_type", sa.String(length=40), nullable=False),
        sa.Column("trust_tier", sa.String(length=30), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("timestamp_quality", sa.String(length=30), nullable=False),
        sa.Column("tags", sa.String(length=240), nullable=False),
        sa.Column("severity", sa.String(length=30), nullable=False),
        sa.Column("impact_score", sa.Integer(), nullable=False),
        sa.UniqueConstraint("source_id", "fingerprint", name="uq_news_articles_source_fingerprint"),
    )
    op.create_index("ix_news_articles_fingerprint", "news_articles", ["fingerprint"])
    op.create_index("ix_news_articles_source_id", "news_articles", ["source_id"])
    op.create_index("ix_news_articles_fetched_at", "news_articles", ["fetched_at"])
    op.create_index("ix_news_articles_severity", "news_articles", ["severity"])


def downgrade() -> None:
    op.drop_index("ix_news_articles_severity", table_name="news_articles")
    op.drop_index("ix_news_articles_fetched_at", table_name="news_articles")
    op.drop_index("ix_news_articles_source_id", table_name="news_articles")
    op.drop_index("ix_news_articles_fingerprint", table_name="news_articles")
    op.drop_table("news_articles")
