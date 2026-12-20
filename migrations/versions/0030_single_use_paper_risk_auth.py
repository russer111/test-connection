"""Make each persisted risk authorization single-use for paper fills."""

from alembic import op
import sqlalchemy as sa

revision = "0030_single_use_paper_risk_auth"
down_revision = "0029_exact_spot_price_text"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_index(
        "uq_paper_ledger_events_risk_event_id",
        "paper_ledger_events",
        ["risk_event_id"],
        unique=True,
        sqlite_where=sa.text("risk_event_id IS NOT NULL"),
        postgresql_where=sa.text("risk_event_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_paper_ledger_events_risk_event_id",
        table_name="paper_ledger_events",
    )
