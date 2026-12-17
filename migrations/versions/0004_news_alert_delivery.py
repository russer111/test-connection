"""Track Telegram delivery state for high-priority news."""
from alembic import op
import sqlalchemy as sa

revision = "0004_news_alert_delivery"
down_revision = "0003_news_articles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "news_articles",
        sa.Column("alerted_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("news_articles", "alerted_at")
