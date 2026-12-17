"""One-shot historical backfill for BTC and the THORChain BTC pool."""
from __future__ import annotations

import asyncio
import logging
import os

from bot.providers.binance import BinanceMarketDataClient
from bot.providers.thorchain import ThorchainClient
from bot.storage import MarketStore

logger = logging.getLogger("bot.backfill")


async def backfill_once(
    store: MarketStore,
    bitcoin: BinanceMarketDataClient,
    thorchain: ThorchainClient,
    days: int = 365,
) -> dict[str, int]:
    """Fetch and persist bounded daily BTC and BTC.BTC pool history."""
    if not 1 <= days <= 365:
        raise ValueError("days must be between 1 and 365")
    btc_candles = await bitcoin.get_klines(interval="1d", limit=days)
    saved_btc = await store.save_btc_candles(btc_candles)
    pool_payload = await thorchain.get_pool_depth_history(
        "BTC.BTC", interval="day", count=days
    )
    intervals = pool_payload.get("intervals", [])
    saved_pool = await store.save_pool_history("BTC.BTC", intervals)
    return {
        "btc_candles_fetched": len(btc_candles),
        "btc_candles_saved": saved_btc,
        "pool_buckets_fetched": len(intervals),
        "pool_buckets_saved": saved_pool,
    }


async def run_backfill() -> None:
    days = int(os.getenv("HISTORY_BACKFILL_DAYS", "365"))
    store = MarketStore()
    try:
        if store.is_sqlite:
            await store.initialize()
        else:
            await store.check_ready()
        result = await backfill_once(
            store,
            BinanceMarketDataClient(),
            ThorchainClient(),
            days=days,
        )
        logger.info("Historical backfill completed: %s", result)
    finally:
        await store.close()


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    asyncio.run(run_backfill())


if __name__ == "__main__":
    main()
