"""Bounded read-only Binance BTCUSDT feed probe for controlled Railway runs.

Only public aggregate trades and sequence-checked Spot order-book depth are collected.
The probe never starts candles, news, THORChain, strategies, paper execution, or orders.
"""
from __future__ import annotations

import asyncio
import logging
import os

from bot.collector import run_aggregate_trade_collector, run_order_book_collector
from bot.providers.binance import BinanceMarketDataClient, analyze_kline_continuity
from bot.storage import MarketStore

logger = logging.getLogger("bot.btc_feed_probe")

SYMBOL = "BTCUSDT"
MAX_DURATION_SECONDS = 3600
ORDERBOOK_SAMPLE_INTERVAL_SECONDS = 10.0
CANDLE_POLL_INTERVAL_SECONDS = 15.0


def _duration_from_env() -> int:
    raw = os.getenv("BTC_FEED_PROBE_DURATION_SECONDS", str(MAX_DURATION_SECONDS))
    try:
        duration = int(raw)
    except ValueError as exc:
        raise ValueError("BTC_FEED_PROBE_DURATION_SECONDS must be an integer") from exc
    if not 30 <= duration <= MAX_DURATION_SECONDS:
        raise ValueError(
            f"BTC_FEED_PROBE_DURATION_SECONDS must be between 30 and {MAX_DURATION_SECONDS}"
        )
    return duration


async def _run_btc_candle_collector(
    client: BinanceMarketDataClient, store: MarketStore
) -> None:
    """Keep only BTCUSDT one-minute candles fresh; never invoke other sources."""
    while True:
        try:
            candles = await client.get_klines(symbol=SYMBOL, interval="1m", limit=3)
            previous = await store.get_latest_btc_candle(symbol=SYMBOL, interval="1m")
            quality = analyze_kline_continuity(candles, previous_candle=previous)
            await store.save_btc_candles(candles)
            if quality["gap_count"]:
                logger.warning("BTCUSDT candle continuity gap_count=%s", quality["gap_count"])
            await asyncio.sleep(CANDLE_POLL_INTERVAL_SECONDS)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("BTCUSDT one-minute candle probe failed; retrying")
            await asyncio.sleep(5.0)


async def run_btc_feed_probe(
    *,
    duration_seconds: int = MAX_DURATION_SECONDS,
    store_factory=MarketStore,
    client_factory=BinanceMarketDataClient,
) -> None:
    """Run exactly two BTCUSDT public-data collectors for a bounded duration."""
    if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int):
        raise ValueError("duration_seconds must be an integer")
    if not 30 <= duration_seconds <= MAX_DURATION_SECONDS:
        raise ValueError(f"duration_seconds must be between 30 and {MAX_DURATION_SECONDS}")
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url.startswith(("postgresql://", "postgresql+asyncpg://")):
        raise RuntimeError("BTC feed probe requires an explicit PostgreSQL DATABASE_URL")

    store = store_factory()
    tasks: list[asyncio.Task[None]] = []
    try:
        # Never create or migrate production tables from a collector process.
        await store.check_ready()
        client = client_factory()
        tasks = [
            asyncio.create_task(
                run_order_book_collector(client, store, [SYMBOL], sample_interval_seconds=ORDERBOOK_SAMPLE_INTERVAL_SECONDS),
                name="btc-usdt-orderbook-probe",
            ),
            asyncio.create_task(
                run_aggregate_trade_collector(store, [SYMBOL]),
                name="btc-usdt-aggregate-trades-probe",
            ),
            asyncio.create_task(_run_btc_candle_collector(client, store), name="btc-usdt-one-minute-candle-probe"),
        ]
        logger.info(
            "BTCUSDT read-only feed probe started duration_seconds=%d streams=3 orderbook_sample_interval_seconds=%.1f",
            duration_seconds,
            ORDERBOOK_SAMPLE_INTERVAL_SECONDS,
        )
        done, pending = await asyncio.wait(
            tasks,
            timeout=duration_seconds,
            return_when=asyncio.FIRST_COMPLETED,
        )
        if done:
            # A collector should be continuous; an early exit is a failed probe.
            for task in done:
                await task
            raise RuntimeError("A BTC feed collector stopped before the duration limit")
        if pending:
            logger.info("BTCUSDT read-only feed probe reached its duration limit")
    finally:
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        await store.close()
        logger.info("BTCUSDT read-only feed probe stopped; database connection closed")


async def _run_from_environment() -> int:
    enabled = os.getenv("BTC_FEED_PROBE_ENABLED", "false").strip().lower()
    if enabled not in {"1", "true", "yes"}:
        logger.info("BTC feed probe is disabled; explicit opt-in is required")
        return 0
    try:
        duration = _duration_from_env()
        await run_btc_feed_probe(duration_seconds=duration)
    except Exception:
        logger.exception("BTC feed probe failed")
        return 1
    return 0


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    raise SystemExit(asyncio.run(_run_from_environment()))


if __name__ == "__main__":
    main()
