"""Add immutable canonical registry snapshots and source-version pins."""
from alembic import op
import sqlalchemy as sa

revision = "0036_canonical_registry_pins"
down_revision = "0035_trade_provenance_hash"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "canonical_root_registry_snapshots",
        sa.Column("registry_version", sa.Integer(), primary_key=True),
        sa.Column("registry_sha256", sa.String(length=64), nullable=False, unique=True),
        sa.Column("snapshot_payload", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.String(length=120), nullable=False),
        sa.CheckConstraint("registry_version >= 1", name="ck_root_registry_positive_version"),
        sa.UniqueConstraint("registry_version", "registry_sha256", name="uq_root_registry_version_digest"),
    )
    op.create_table(
        "canonical_source_version_pins",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("source_id", sa.String(length=100), nullable=False),
        sa.Column("source_version", sa.Integer(), nullable=False),
        sa.Column("source_entry_hash", sa.String(length=64), nullable=False),
        sa.Column("registry_version", sa.Integer(), nullable=False),
        sa.Column("registry_sha256", sa.String(length=64), nullable=False),
        sa.Column("declared_roots", sa.JSON(), nullable=False),
        sa.Column("canonical_roots", sa.JSON(), nullable=False),
        sa.Column("pin_sha256", sa.String(length=64), nullable=False, unique=True),
        sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("pinned_by", sa.String(length=120), nullable=False),
        sa.CheckConstraint("source_version >= 1", name="ck_root_pin_positive_source_version"),
        sa.UniqueConstraint("source_id", "source_version", name="uq_root_pin_source_version"),
        sa.ForeignKeyConstraint(
            ["source_id", "source_version"],
            ["market_source_versions.source_id", "market_source_versions.version"],
            ondelete="RESTRICT", name="fk_root_pin_source_version",
        ),
        sa.ForeignKeyConstraint(
            ["registry_version", "registry_sha256"],
            ["canonical_root_registry_snapshots.registry_version",
             "canonical_root_registry_snapshots.registry_sha256"],
            ondelete="RESTRICT", name="fk_root_pin_registry_snapshot",
        ),
    )


def downgrade() -> None:
    op.drop_table("canonical_source_version_pins")
    op.drop_table("canonical_root_registry_snapshots")
