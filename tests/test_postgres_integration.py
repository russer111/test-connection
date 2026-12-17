import os
import subprocess
from datetime import UTC, datetime
from decimal import Decimal

import pytest

from bot.storage import MarketStore


@pytest.mark.asyncio
async def test_postgres_market_store_integration():
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")

    # Exercise the same explicit migration path used by the Compose deployment.
    subprocess.run(
        ["alembic", "upgrade", "head"],
        check=True,
        env={**os.environ, "DATABASE_URL": database_url},
    )
    store = MarketStore(database_url)
    await store.check_ready()
    candle = {
        "symbol": "BTCUSDT",
        "interval": "1d",
        "open_time": datetime(2026, 12, 16, tzinfo=UTC),
        "close_time": datetime(2026, 12, 16, 23, 59, tzinfo=UTC),
        "open": Decimal("64000"),
        "high": Decimal("66000"),
        "low": Decimal("63500"),
        "close": Decimal("65000"),
        "volume": Decimal("12.5"),
        "quote_volume": Decimal("800000"),
        "trades": 100,
        "source": "postgres-integration-test",
    }
    try:
        await store.save_btc_candles([candle])
        rows = await store.get_btc_candles()
        assert any(row.source == "postgres-integration-test" for row in rows)
    finally:
        await store.close()
