"""Background read-only collector for BTC candles and THORChain pool snapshots."""
from __future__ import annotations

import asyncio
import logging
import os

from bot.providers.binance import BinanceMarketDataClient
from bot.providers.thorchain import ThorchainClient
from bot.storage import MarketStore

logger = logging.getLogger("bot.collector")


async def collect_once(
    bitcoin: BinanceMarketDataClient,
    thorchain: ThorchainClient,
    store: MarketStore,
) -> dict[str, object]:
    """Fetch one recent BTC candle window and current THORChain pool state."""
    results: dict[str, object] = {
        "btc_candles": 0,
        "thorchain_pools": 0,
        "source_status": {"bitcoin": "pending", "thorchain": "pending"},
        "errors": [],
    }
    source_status = results["source_status"]
    errors = results["errors"]
    try:
        candles = await bitcoin.get_klines(interval="1m", limit=3)
        results["btc_candles"] = await store.save_btc_candles(candles)
        source_status["bitcoin"] = "ok"
    except Exception as exc:
        source_status["bitcoin"] = "error"
        errors.append(f"bitcoin: {type(exc).__name__}: {exc}")
        logger.exception("BTC market-data collection failed")
    try:
        pools = await thorchain.get_pools(status="available")
        results["thorchain_pools"] = await store.save_pool_snapshots(pools)
        source_status["thorchain"] = "ok"
    except Exception as exc:
        source_status["thorchain"] = "error"
        errors.append(f"thorchain: {type(exc).__name__}: {exc}")
        logger.exception("THORChain pool collection failed")
    return results


async def run_collector() -> None:
    interval_seconds = max(15, int(os.getenv("COLLECTOR_INTERVAL_SECONDS", "60")))
    store = MarketStore()
    bitcoin = BinanceMarketDataClient()
    thorchain = ThorchainClient()
    if store.is_sqlite:
        await store.initialize()
    else:
        await store.check_ready()
    await store.update_service_heartbeat("market_collector", "starting", started=True)
    logger.info("Market collector started; interval=%s seconds", interval_seconds)
    try:
        while True:
            try:
                result = await collect_once(bitcoin, thorchain, store)
                errors = result["errors"]
                status = "healthy" if not errors else "degraded"
                await store.update_service_heartbeat(
                    "market_collector",
                    status,
                    last_error="; ".join(errors) if errors else None,
                    mark_success=not errors,
                )
                logger.info("Market collection completed: %s", result)
            except Exception:
                logger.exception("Collector cycle or heartbeat update failed; retrying next cycle")
            await asyncio.sleep(interval_seconds)
    finally:
        await store.close()


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    asyncio.run(run_collector())


if __name__ == "__main__":
    main()
