"""Track the key version used to encrypt OIDC PKCE verifiers."""
from alembic import op
import sqlalchemy as sa

revision = "0043_btc_oidc_key_version"
down_revision = "0042_btc_oidc_login_tx"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Existing ciphertext was produced with the original v1 associated-data format.
    # Keep the compatibility default for rows already present at migration time.
    op.add_column(
        "btc_oidc_login_transactions",
        sa.Column(
            "encryption_key_version",
            sa.String(length=32),
            nullable=False,
            server_default="legacy-v1",
        ),
    )


def downgrade() -> None:
    op.drop_column("btc_oidc_login_transactions", "encryption_key_version")
