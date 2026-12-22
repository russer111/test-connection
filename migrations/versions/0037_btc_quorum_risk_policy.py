"""Add immutable BTC quorum risk-policy snapshots and valuation pins."""
from alembic import op
import sqlalchemy as sa

revision = "0037_btc_quorum_risk_policy"
down_revision = "0036_canonical_registry_pins"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "btc_quorum_risk_policy_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("policy_id", sa.String(length=120), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("policy_sha256", sa.String(length=64), nullable=False, unique=True),
        sa.Column("policy_payload", sa.JSON(), nullable=False),
        sa.Column("persisted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("persisted_by", sa.String(length=120), nullable=False),
        sa.CheckConstraint("policy_version >= 1", name="ck_btc_risk_policy_positive_version"),
        sa.UniqueConstraint("policy_id", "policy_version", name="uq_btc_risk_policy_identity"),
    )
    op.create_table(
        "btc_quorum_risk_policy_pins",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("snapshot_key", sa.String(length=64), nullable=False),
        sa.Column("policy_id", sa.String(length=120), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("policy_sha256", sa.String(length=64), nullable=False),
        sa.Column("pin_payload", sa.JSON(), nullable=False),
        sa.Column("pin_sha256", sa.String(length=64), nullable=False, unique=True),
        sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("policy_version >= 1", name="ck_btc_risk_policy_pin_version"),
        sa.UniqueConstraint("snapshot_key", name="uq_btc_risk_policy_pin_snapshot"),
        sa.ForeignKeyConstraint(
            ["snapshot_key"], ["paper_portfolio_valuation_snapshots.snapshot_key"],
            ondelete="RESTRICT", name="fk_btc_risk_policy_pin_valuation",
        ),
        sa.ForeignKeyConstraint(
            ["policy_id", "policy_version"],
            ["btc_quorum_risk_policy_snapshots.policy_id",
             "btc_quorum_risk_policy_snapshots.policy_version"],
            ondelete="RESTRICT", name="fk_btc_risk_policy_pin_snapshot",
        ),
    )


def downgrade() -> None:
    op.drop_table("btc_quorum_risk_policy_pins")
    op.drop_table("btc_quorum_risk_policy_snapshots")
