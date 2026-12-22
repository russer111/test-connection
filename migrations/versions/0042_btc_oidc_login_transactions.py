"""Add single-use BTC OIDC login transactions."""
from alembic import op
import sqlalchemy as sa

revision = "0042_btc_oidc_login_tx"
down_revision = "0041_btc_admin_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "btc_oidc_login_transactions",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("nonce_hash", sa.String(length=64), nullable=False),
        sa.Column("browser_binding_hash", sa.String(length=64), nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("redirect_uri", sa.String(length=2048), nullable=False),
        sa.Column("encrypted_pkce_verifier", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("state_hash", name="uq_btc_oidc_login_state_hash"),
        sa.CheckConstraint("length(state_hash) = 64", name="ck_btc_oidc_login_state_hash"),
        sa.CheckConstraint("length(nonce_hash) = 64", name="ck_btc_oidc_login_nonce_hash"),
        sa.CheckConstraint(
            "length(browser_binding_hash) = 64",
            name="ck_btc_oidc_login_browser_binding_hash",
        ),
        sa.CheckConstraint(
            "length(provider_id) BETWEEN 1 AND 64",
            name="ck_btc_oidc_login_provider_id",
        ),
        sa.CheckConstraint(
            "length(redirect_uri) BETWEEN 1 AND 2048",
            name="ck_btc_oidc_login_redirect_uri",
        ),
        sa.CheckConstraint("expires_at > created_at", name="ck_btc_oidc_login_expiry"),
    )
    op.create_index(
        "ix_btc_oidc_login_expires_at",
        "btc_oidc_login_transactions",
        ["expires_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_btc_oidc_login_expires_at",
        table_name="btc_oidc_login_transactions",
    )
    op.drop_table("btc_oidc_login_transactions")
