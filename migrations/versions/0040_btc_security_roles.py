"""Add append-only BTC security role history."""
from alembic import op
import sqlalchemy as sa

revision = "0040_btc_security_roles"
down_revision = "0039_btc_approval_registry"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "btc_security_role_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("event_id", sa.String(length=120), nullable=False),
        sa.Column("principal_id", sa.String(length=36), nullable=False),
        sa.Column("role", sa.String(length=40), nullable=False),
        sa.Column("event_type", sa.String(length=12), nullable=False),
        sa.Column("event_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_principal_id", sa.String(length=36), nullable=False),
        sa.Column("reason_ref", sa.String(length=512), nullable=False),
        sa.Column("event_payload", sa.JSON(), nullable=False),
        sa.Column("event_sha256", sa.String(length=64), nullable=False),
        sa.UniqueConstraint("event_id", name="uq_btc_security_role_event_id"),
        sa.ForeignKeyConstraint(
            ["principal_id"], ["portal_users.id"],
            ondelete="RESTRICT", name="fk_btc_security_role_principal",
        ),
        sa.ForeignKeyConstraint(
            ["actor_principal_id"], ["portal_users.id"],
            ondelete="RESTRICT", name="fk_btc_security_role_actor",
        ),
        sa.CheckConstraint(
            "role IN ('policy_author', 'btc_policy_reviewer', 'security_admin', 'audit_reader')",
            name="ck_btc_security_role_name",
        ),
        sa.CheckConstraint(
            "event_type IN ('granted', 'revoked')",
            name="ck_btc_security_role_event_type",
        ),
        sa.CheckConstraint(
            "length(event_id) BETWEEN 1 AND 120",
            name="ck_btc_security_role_event_id",
        ),
        sa.CheckConstraint(
            "length(reason_ref) BETWEEN 1 AND 512",
            name="ck_btc_security_role_reason",
        ),
        sa.CheckConstraint(
            "length(event_sha256) = 64",
            name="ck_btc_security_role_digest",
        ),
    )
    op.create_index(
        "ix_btc_security_role_principal_role_time",
        "btc_security_role_events",
        ["principal_id", "role", "event_at", "id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_btc_security_role_principal_role_time",
        table_name="btc_security_role_events",
    )
    op.drop_table("btc_security_role_events")
