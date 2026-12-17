"""Create initial BTC candle and THORChain pool history tables."""

from alembic import op
import sqlalchemy as sa

revision = "0001_initial_market_data"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "btc_candles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("symbol", sa.String(length=20), nullable=False),
        sa.Column("interval", sa.String(length=8), nullable=False),
        sa.Column("open_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("close_time", sa.DateTime(timezone=True), nullable=False),
        sa.Column("open", sa.Numeric(28, 10), nullable=False),
        sa.Column("high", sa.Numeric(28, 10), nullable=False),
        sa.Column("low", sa.Numeric(28, 10), nullable=False),
        sa.Column("close", sa.Numeric(28, 10), nullable=False),
        sa.Column("volume", sa.Numeric(32, 10), nullable=False),
        sa.Column("quote_volume", sa.Numeric(32, 10), nullable=True),
        sa.Column("trades", sa.Integer(), nullable=True),
        sa.Column("source", sa.String(length=40), nullable=False, server_default="binance_spot_public"),
        sa.UniqueConstraint("symbol", "interval", "open_time", name="uq_btc_candles_symbol_interval_open_time"),
    )
    op.create_index("ix_btc_candles_symbol", "btc_candles", ["symbol"])
    op.create_index("ix_btc_candles_interval", "btc_candles", ["interval"])
    op.create_index("ix_btc_candles_open_time", "btc_candles", ["open_time"])

    op.create_table(
        "thorchain_pool_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pool", sa.String(length=100), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=True),
        sa.Column("asset_depth", sa.Numeric(38, 10), nullable=True),
        sa.Column("rune_depth", sa.Numeric(38, 10), nullable=True),
        sa.Column("asset_price_usd", sa.Numeric(28, 10), nullable=True),
        sa.Column("liquidity_usd", sa.Numeric(32, 10), nullable=True),
        sa.Column("volume_24h", sa.Numeric(38, 10), nullable=True),
        sa.Column("source", sa.String(length=40), nullable=False, server_default="thorchain_midgard"),
        sa.UniqueConstraint("pool", "observed_at", name="uq_thorchain_pool_snapshots_pool_observed_at"),
    )
    op.create_index("ix_thorchain_pool_snapshots_pool", "thorchain_pool_snapshots", ["pool"])
    op.create_index("ix_thorchain_pool_snapshots_observed_at", "thorchain_pool_snapshots", ["observed_at"])


def downgrade() -> None:
    op.drop_index("ix_thorchain_pool_snapshots_observed_at", table_name="thorchain_pool_snapshots")
    op.drop_index("ix_thorchain_pool_snapshots_pool", table_name="thorchain_pool_snapshots")
    op.drop_table("thorchain_pool_snapshots")
    op.drop_index("ix_btc_candles_open_time", table_name="btc_candles")
    op.drop_index("ix_btc_candles_interval", table_name="btc_candles")
    op.drop_index("ix_btc_candles_symbol", table_name="btc_candles")
    op.drop_table("btc_candles")
