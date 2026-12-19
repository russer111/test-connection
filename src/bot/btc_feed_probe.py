"""Bounded read-only Binance BTCUSDT feed probe for controlled Railway runs.

Only BTCUSDT public aggregate trades, sequence-checked Spot order-book depth, and one-minute candles are collected.
The probe never starts news, THORChain, strategies, paper execution, or orders.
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
    """Run exactly three BTCUSDT public-data collectors for a bounded duration."""
    if isinstance(duration_seconds, bool) or not isinstance(duration_seconds, int):
        raise ValueError("duration_seconds must be an integer")
    if not 30 <= duration_seconds <= MAX_DURATION_SECONDS:
        raise ValueError(f"duration_seconds must be between 30 and {MAX_DURATION_SECONDS}")
    database_url = os.getenv("DATABASE_URL", "").strip()
    if not database_url.startswith(("postgresql://", "postgresql+asyncpg://")):
        raise RuntimeError("BTC feed probe requires an explicit PostgreSQL DATABASE_URL")

    store = store_factory()
    tasks: list[asyncio.Task[None]] = []
    soak_task: asyncio.Task[int] | None = None
    try:
        # Never create or migrate production tables from a collector process.
        await store.check_ready()
        client = client_factory()
        tasks = [
            asyncio.create_task(
                run_order_book_collector(client, store, [SYMBOL]),
                name="btc-usdt-orderbook-probe",
            ),
            asyncio.create_task(
                run_aggregate_trade_collector(store, [SYMBOL], history_client=client),
                name="btc-usdt-aggregate-trades-probe",
            ),
            asyncio.create_task(
                _run_btc_candle_collector(client, store),
                name="btc-usdt-one-minute-candle-probe",
            ),
        ]
        soak_task = _start_concurrent_soak(duration_seconds)
        logger.info(
            "BTCUSDT read-only feed probe started duration_seconds=%d sources=3 orderbook_sample_interval_seconds=15 concurrent_soak=%s",
            duration_seconds,
            soak_task is not None,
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
        if soak_task is not None:
            soak_exit_code = await soak_task
            logger.info(
                "BTCUSDT concurrent read-only soak finished while collectors were active exit_code=%d",
                soak_exit_code,
            )
            if soak_exit_code != 0:
                raise RuntimeError(
                    f"Concurrent BTC market-data soak did not pass (exit_code={soak_exit_code})"
                )
    finally:
        if soak_task is not None and not soak_task.done():
            soak_task.cancel()
            await asyncio.gather(soak_task, return_exceptions=True)
        for task in tasks:
            if not task.done():
                task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        await store.close()
        logger.info("BTCUSDT read-only feed probe stopped; database connection closed")


def _start_concurrent_soak(duration_seconds: int) -> asyncio.Task[int] | None:
    """Start the API evidence soak inside the collector lifetime, never after shutdown."""
    enabled = os.getenv("BTC_FEED_PROBE_CONCURRENT_SOAK_ENABLED", "false").strip().lower()
    if enabled not in {"1", "true", "yes"}:
        return None

    soak_enabled = os.getenv("MARKET_DATA_SOAK_ENABLED", "false").strip().lower()
    if soak_enabled not in {"1", "true", "yes"}:
        raise RuntimeError(
            "Concurrent BTC feed soak requires MARKET_DATA_SOAK_ENABLED=true"
        )

    base_url = os.getenv("MARKET_DATA_API_BASE_URL", "").strip()
    if not base_url.startswith(("https://", "http://")):
        raise RuntimeError(
            "Concurrent BTC feed soak requires an explicit MARKET_DATA_API_BASE_URL"
        )

    def read_number(name: str, default: float, minimum: float, maximum: float) -> float:
        raw = os.getenv(name, str(default))
        try:
            value = float(raw)
        except ValueError as exc:
            raise ValueError(f"{name} must be numeric") from exc
        if not minimum <= value <= maximum:
            raise ValueError(f"{name} must be between {minimum} and {maximum}")
        return value

    delay = read_number("BTC_FEED_PROBE_SOAK_START_DELAY_SECONDS", 3060, 0, 3300)
    cycles = read_number("MARKET_DATA_SOAK_MAX_CYCLES", 10, 1, 1000)
    interval = read_number("MARKET_DATA_SOAK_INTERVAL_SECONDS", 15, 0, 3600)
    timeout = read_number("MARKET_DATA_SOAK_REQUEST_TIMEOUT_SECONDS", 5, 0.1, 30)
    # Two sequential endpoint requests can each consume the full timeout.
    estimated_seconds = delay + cycles * (interval + 2 * timeout)
    if estimated_seconds >= duration_seconds - 30:
        raise ValueError(
            "Concurrent soak schedule must finish at least 30 seconds before the probe ends"
        )

    async def run_after_delay() -> int:
        if delay:
            logger.info(
                "Concurrent read-only API soak scheduled after %d seconds; collectors remain active",
                int(delay),
            )
            await asyncio.sleep(delay)
        from bot.market_data_soak import _run_http_soak

        return await _run_http_soak()

    return asyncio.create_task(run_after_delay(), name="btc-feed-concurrent-api-soak")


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
