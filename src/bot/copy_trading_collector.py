"""One-shot discovery and snapshot collection for public copy-trading profiles."""
from __future__ import annotations

import asyncio
import logging
import os

import httpx

from bot.providers.okx_copytrading import OKXCopyTradingPublicClient
from bot.storage import MarketStore

logger = logging.getLogger("bot.copy_trading_collector")


async def collect_copy_traders_once(
    store: MarketStore,
    client: OKXCopyTradingPublicClient,
    *,
    markets: tuple[str, ...] = ("SWAP", "SPOT"),
    per_market: int = 10,
    min_lead_days: str = "3",
    last_days: str = "4",
    position_limit: int = 100,
) -> dict[str, int]:
    """Discover a bounded leaderboard slice and persist public trader profiles."""
    if not markets or any(market not in {"SWAP", "SPOT"} for market in markets):
        raise ValueError("markets must contain SWAP and/or SPOT")
    if not 1 <= per_market <= 20:
        raise ValueError("per_market must be between 1 and 20")
    discovered = saved = failed = 0
    for market in markets:
        try:
            page = await client.get_leaderboard(
                inst_type=market,
                sort_type="overview",
                page=1,
                limit=per_market,
                min_lead_days=min_lead_days,
            )
        except (httpx.HTTPError, ValueError) as exc:
            failed += 1
            logger.warning("OKX %s leaderboard unavailable: %s", market, exc)
            continue
        for trader in page.traders:
            discovered += 1
            try:
                profile = await client.get_trader_profile(
                    trader.unique_code,
                    inst_type=market,
                    last_days=last_days,
                    position_limit=position_limit,
                )
                if await store.save_copy_trader_snapshot(profile):
                    saved += 1
            except (httpx.HTTPError, ValueError) as exc:
                failed += 1
                logger.warning(
                    "OKX profile collection failed for %s/%s: %s",
                    market,
                    trader.unique_code,
                    exc,
                )
    return {"discovered": discovered, "snapshots_saved": saved, "failed": failed}


def get_refresh_interval_seconds(raw: str | None = None) -> int:
    """Return a conservative refresh interval; reject aggressive polling."""
    value = raw if raw is not None else os.getenv(
        "COPY_TRADING_REFRESH_INTERVAL_SECONDS", "21600"
    )
    try:
        interval = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("COPY_TRADING_REFRESH_INTERVAL_SECONDS must be an integer") from exc
    if not 900 <= interval <= 86400:
        raise ValueError("copy-trading refresh interval must be between 900 and 86400 seconds")
    return interval


async def _heartbeat_keepalive() -> None:
    """Keep process liveness visible between scheduled collection cycles."""
    while True:
        store = MarketStore()
        try:
            if store.is_sqlite:
                await store.initialize()
            else:
                await store.check_ready()
            record = await store.get_service_heartbeat("okx_copy_trading_collector")
            if record is not None:
                await store.update_service_heartbeat(
                    "okx_copy_trading_collector",
                    record.status,
                    last_error=record.last_error,
                )
        except Exception:
            logger.exception("OKX copy-trading heartbeat refresh failed")
        finally:
            await store.close()
        await asyncio.sleep(30)


async def run_collection_loop() -> None:
    """Refresh the shared trader cache and publish liveness between cycles."""
    interval = get_refresh_interval_seconds()
    logger.info("Copy-trading scheduled refresh enabled; interval=%s seconds", interval)
    heartbeat_task = asyncio.create_task(_heartbeat_keepalive())
    try:
        while True:
            try:
                await run_collection()
            except Exception:
                logger.exception("Copy-trading scheduled refresh failed")
            await asyncio.sleep(interval)
    finally:
        heartbeat_task.cancel()
        try:
            await heartbeat_task
        except asyncio.CancelledError:
            pass


async def run_collection() -> None:
    markets = tuple(
        item.strip().upper()
        for item in os.getenv("COPY_TRADING_MARKETS", "SWAP,SPOT").split(",")
        if item.strip()
    )
    per_market = int(os.getenv("COPY_TRADING_DISCOVERY_LIMIT", "10"))
    min_lead_days = os.getenv("COPY_TRADING_MIN_LEAD_DAYS", "3")
    last_days = os.getenv("COPY_TRADING_PROFILE_PERIOD", "4")
    store = MarketStore()
    try:
        if store.is_sqlite:
            await store.initialize()
        else:
            await store.check_ready()
        await store.update_service_heartbeat(
            "okx_copy_trading_collector", "starting", started=True
        )
        try:
            result = await collect_copy_traders_once(
                store,
                OKXCopyTradingPublicClient(),
                markets=markets,
                per_market=per_market,
                min_lead_days=min_lead_days,
                last_days=last_days,
            )
            degraded = result["failed"] > 0
            await store.update_service_heartbeat(
                "okx_copy_trading_collector",
                "degraded" if degraded else "healthy",
                last_error=f'{result["failed"]} profile/leaderboard collection failures' if degraded else None,
                mark_success=not degraded,
            )
            logger.info("Copy-trading discovery completed: %s", result)
        except Exception as exc:
            await store.update_service_heartbeat(
                "okx_copy_trading_collector",
                "degraded",
                last_error=f"{type(exc).__name__}: {exc}",
            )
            raise
    finally:
        await store.close()


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    if os.getenv("COPY_TRADING_LOOP", "0").strip().lower() in {"1", "true", "yes"}:
        asyncio.run(run_collection_loop())
    else:
        asyncio.run(run_collection())


if __name__ == "__main__":
    main()
