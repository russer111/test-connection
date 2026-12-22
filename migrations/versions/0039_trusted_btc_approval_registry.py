"""Add persistent reviewer keys, lifecycle events, and signed decisions."""
from alembic import op
import sqlalchemy as sa

revision = "0039_trusted_btc_approval_registry"
down_revision = "0038_okx_spot_l2_observations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "btc_policy_reviewer_keys",
        sa.Column("principal_id", sa.String(length=120), nullable=False),
        sa.Column("key_version", sa.String(length=120), nullable=False),
        sa.Column("public_key_b64", sa.String(length=128), nullable=False),
        sa.Column("key_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("roles", sa.JSON(), nullable=False),
        sa.Column("valid_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("valid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("registered_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("registered_by", sa.String(length=120), nullable=False),
        sa.PrimaryKeyConstraint("principal_id", "key_version", name="pk_btc_policy_reviewer_key"),
        sa.UniqueConstraint("key_fingerprint", name="uq_btc_policy_reviewer_key_fingerprint"),
        sa.CheckConstraint("length(principal_id) BETWEEN 1 AND 120", name="ck_btc_reviewer_principal_length"),
        sa.CheckConstraint("length(key_version) BETWEEN 1 AND 120", name="ck_btc_reviewer_key_version_length"),
        sa.CheckConstraint("length(key_fingerprint) = 64", name="ck_btc_reviewer_fingerprint_length"),
        sa.CheckConstraint(
            "valid_until IS NULL OR valid_until > valid_from",
            name="ck_btc_reviewer_key_validity",
        ),
    )
    op.create_table(
        "btc_policy_reviewer_key_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.String(length=120), nullable=False),
        sa.Column("principal_id", sa.String(length=120), nullable=False),
        sa.Column("key_version", sa.String(length=120), nullable=False),
        sa.Column("event_type", sa.String(length=20), nullable=False),
        sa.Column("event_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("actor_principal_id", sa.String(length=120), nullable=False),
        sa.Column("evidence_ref", sa.String(length=512), nullable=False),
        sa.Column("event_payload", sa.JSON(), nullable=False),
        sa.Column("event_sha256", sa.String(length=64), nullable=False),
        sa.UniqueConstraint("event_id", name="uq_btc_reviewer_key_event_id"),
        sa.ForeignKeyConstraint(
            ["principal_id", "key_version"],
            ["btc_policy_reviewer_keys.principal_id", "btc_policy_reviewer_keys.key_version"],
            ondelete="RESTRICT", name="fk_btc_reviewer_key_event_key",
        ),
        sa.CheckConstraint(
            "event_type IN ('registered', 'activated', 'suspended', 'revoked')",
            name="ck_btc_reviewer_key_event_type",
        ),
        sa.CheckConstraint("length(event_sha256) = 64", name="ck_btc_reviewer_event_digest_length"),
    )
    op.create_index(
        "ix_btc_policy_reviewer_key_events_key_time",
        "btc_policy_reviewer_key_events",
        ["principal_id", "key_version", "event_at", "id"],
    )
    op.create_table(
        "btc_policy_approval_decisions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("decision_id", sa.String(length=120), nullable=False),
        sa.Column("nonce", sa.String(length=256), nullable=False),
        sa.Column("policy_id", sa.String(length=120), nullable=False),
        sa.Column("policy_version", sa.Integer(), nullable=False),
        sa.Column("policy_sha256", sa.String(length=64), nullable=False),
        sa.Column("policy_scope", sa.String(length=20), nullable=False),
        sa.Column("principal_id", sa.String(length=120), nullable=False),
        sa.Column("key_version", sa.String(length=120), nullable=False),
        sa.Column("key_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("decision", sa.String(length=10), nullable=False),
        sa.Column("deployment_environment", sa.String(length=120), nullable=False),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("canonical_payload", sa.JSON(), nullable=False),
        sa.Column("signature_b64", sa.String(length=128), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("verification_result", sa.JSON(), nullable=False),
        sa.UniqueConstraint("decision_id", name="uq_btc_policy_approval_decision_id"),
        sa.UniqueConstraint("nonce", name="uq_btc_policy_approval_nonce"),
        sa.ForeignKeyConstraint(
            ["policy_id", "policy_version"],
            ["btc_quorum_risk_policy_snapshots.policy_id",
             "btc_quorum_risk_policy_snapshots.policy_version"],
            ondelete="RESTRICT", name="fk_btc_policy_decision_policy",
        ),
        sa.ForeignKeyConstraint(
            ["principal_id", "key_version"],
            ["btc_policy_reviewer_keys.principal_id", "btc_policy_reviewer_keys.key_version"],
            ondelete="RESTRICT", name="fk_btc_policy_decision_reviewer_key",
        ),
        sa.CheckConstraint("policy_version >= 1", name="ck_btc_policy_decision_version"),
        sa.CheckConstraint("policy_scope IN ('production', 'test')", name="ck_btc_policy_decision_scope"),
        sa.CheckConstraint("decision IN ('approve', 'reject')", name="ck_btc_policy_decision_type"),
        sa.CheckConstraint("expires_at > issued_at", name="ck_btc_policy_decision_validity"),
        sa.CheckConstraint("length(policy_sha256) = 64", name="ck_btc_policy_decision_policy_digest"),
        sa.CheckConstraint("length(key_fingerprint) = 64", name="ck_btc_policy_decision_key_fingerprint"),
    )
    op.create_index(
        "ix_btc_policy_approval_decisions_policy",
        "btc_policy_approval_decisions",
        ["policy_id", "policy_version", "policy_sha256"],
    )


def downgrade() -> None:
    op.drop_index("ix_btc_policy_approval_decisions_policy", table_name="btc_policy_approval_decisions")
    op.drop_table("btc_policy_approval_decisions")
    op.drop_index("ix_btc_policy_reviewer_key_events_key_time", table_name="btc_policy_reviewer_key_events")
    op.drop_table("btc_policy_reviewer_key_events")
    op.drop_table("btc_policy_reviewer_keys")
