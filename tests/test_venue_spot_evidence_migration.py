"""Regression tests for the provider-neutral Spot evidence migration."""
import importlib.util
from pathlib import Path

import sqlalchemy as sa
from alembic.migration import MigrationContext
from alembic.operations import Operations


MIGRATION_PATH = (
    Path(__file__).resolve().parents[1]
    / "migrations"
    / "versions"
    / "0046_venue_spot_evidence.py"
)
SPEC = importlib.util.spec_from_file_location("migration_0046_venue_spot_evidence", MIGRATION_PATH)
assert SPEC is not None and SPEC.loader is not None
MIGRATION = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MIGRATION)


def test_venue_spot_evidence_migration_creates_isolated_tables_and_indexes():
    engine = sa.create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            context = MigrationContext.configure(connection)
            with Operations.context(context):
                MIGRATION.upgrade()

        inspector = sa.inspect(engine)
        assert {
            "venue_spot_l2_evidence",
            "venue_spot_trade_evidence",
        }.issubset(set(inspector.get_table_names()))
        assert {
            "ix_venue_spot_l2_provider_instrument_event",
            "ix_venue_spot_l2_instrument_persisted",
        }.issubset({item["name"] for item in inspector.get_indexes("venue_spot_l2_evidence")})
        assert {
            "ix_venue_spot_trade_provider_instrument_event",
            "ix_venue_spot_trade_instrument_persisted",
        }.issubset({item["name"] for item in inspector.get_indexes("venue_spot_trade_evidence")})

        with engine.begin() as connection:
            connection.execute(
                sa.text(
                    """
                    INSERT INTO venue_spot_trade_evidence (
                        provider_id, source_id, instrument, base_asset, quote_asset,
                        market_type, endpoint_id, upstream_ids, venue_trade_id,
                        event_time, received_at, persisted_at, side, price,
                        base_quantity, quote_quantity, raw_payload_sha256,
                        normalized_payload_sha256, trade_payload
                    ) VALUES (
                        :provider, :source, 'BTCUSDT', 'BTC', 'USDT', 'spot',
                        :endpoint, '["exchange"]', 'same-id', CURRENT_TIMESTAMP,
                        CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, 'buy', '65000',
                        '0.001', '65', :raw_hash, :normalized_hash, '{}'
                    )
                    """
                ),
                {
                    "provider": "bybit_spot",
                    "source": "bybit_spot_trades",
                    "endpoint": "bybit_v5_public_spot_ws",
                    "raw_hash": "a" * 64,
                    "normalized_hash": "b" * 64,
                },
            )
            # Venue-local IDs may legitimately collide across providers.
            connection.execute(
                sa.text(
                    """
                    INSERT INTO venue_spot_trade_evidence (
                        provider_id, source_id, instrument, base_asset, quote_asset,
                        market_type, endpoint_id, upstream_ids, venue_trade_id,
                        event_time, received_at, persisted_at, side, price,
                        base_quantity, quote_quantity, raw_payload_sha256,
                        normalized_payload_sha256, trade_payload
                    ) VALUES (
                        'okx_spot', 'okx_spot_trades', 'BTCUSDT', 'BTC', 'USDT',
                        'spot', 'okx_public_ws', '["exchange"]', 'same-id',
                        CURRENT_TIMESTAMP, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP,
                        'buy', '65000', '0.001', '65', :raw_hash,
                        :normalized_hash, '{}'
                    )
                    """
                ),
                {"raw_hash": "c" * 64, "normalized_hash": "d" * 64},
            )
            assert connection.scalar(
                sa.text("SELECT count(*) FROM venue_spot_trade_evidence")
            ) == 2
    finally:
        engine.dispose()
