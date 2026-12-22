"""Add isolated BTC administrator sessions."""
from alembic import op
import sqlalchemy as sa

revision = "0041_btc_admin_sessions"
down_revision = "0040_btc_security_roles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "btc_admin_sessions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("csrf_hash", sa.String(length=64), nullable=False),
        sa.Column("principal_id", sa.String(length=36), nullable=False),
        sa.Column("issuer", sa.String(length=512), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("auth_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("acr", sa.String(length=255), nullable=False),
        sa.Column("amr", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("step_up_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("token_hash", name="uq_btc_admin_sessions_token_hash"),
        sa.ForeignKeyConstraint(
            ["principal_id"], ["portal_users.id"],
            ondelete="RESTRICT", name="fk_btc_admin_session_principal",
        ),
        sa.CheckConstraint("length(token_hash) = 64", name="ck_btc_admin_session_token_hash"),
        sa.CheckConstraint("length(csrf_hash) = 64", name="ck_btc_admin_session_csrf_hash"),
        sa.CheckConstraint("length(issuer) BETWEEN 1 AND 512", name="ck_btc_admin_session_issuer"),
        sa.CheckConstraint("length(subject) BETWEEN 1 AND 255", name="ck_btc_admin_session_subject"),
        sa.CheckConstraint("length(acr) BETWEEN 1 AND 255", name="ck_btc_admin_session_acr"),
        sa.CheckConstraint("expires_at > created_at", name="ck_btc_admin_session_expiry"),
    )
    op.create_index(
        "ix_btc_admin_sessions_principal_id",
        "btc_admin_sessions",
        ["principal_id"],
    )
    op.create_index(
        "ix_btc_admin_sessions_expires_at",
        "btc_admin_sessions",
        ["expires_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_btc_admin_sessions_expires_at", table_name="btc_admin_sessions")
    op.drop_index("ix_btc_admin_sessions_principal_id", table_name="btc_admin_sessions")
    op.drop_table("btc_admin_sessions")
