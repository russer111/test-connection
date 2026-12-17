"""Background read-only collector for BTC candles and THORChain pool snapshots."""
from __future__ import annotations

import asyncio
import logging
import os
import time

from bot.news import NewsAggregator, load_news_sources
from bot.notifications import TelegramNotifier
from bot.providers.binance import BinanceMarketDataClient
from bot.providers.defillama import DefiLlamaStablecoinClient
from bot.providers.thorchain import ThorchainClient
from bot.storage import MarketStore

logger = logging.getLogger("bot.collector")


async def send_news_alerts(store: MarketStore, notifier: TelegramNotifier) -> int:
    """Send grouped high-priority stories; persist delivery only after Telegram confirms."""
    if not notifier.enabled:
        return 0
    items = await store.get_unalerted_news_items(limit=30)
    groups: dict[str, list[object]] = {}
    for item in items:
        groups.setdefault(item.fingerprint, []).append(item)

    sent = 0
    for group in groups.values():
        first = group[0]
        severity = "CRITICAL REVIEW" if first.severity == "critical_review" else "HIGH PRIORITY REVIEW"
        sources = list(dict.fromkeys(item.source_name for item in group))
        links = list(dict.fromkeys(item.url for item in group))[:3]
        published = first.published_at.isoformat() if first.published_at else "publisher timestamp unavailable"
        message = "\n".join([
            f"🚨 CRYPTO NEWS — {severity}",
            first.title,
            "Sources: " + ", ".join(sources),
            "Published: " + published,
            "Keyword triage score: " + str(first.impact_score) + "/100 (not a probability)",
            first.summary[:500],
            *links,
            "Verify the original sources. This alert is not a trading instruction.",
        ])
        if await notifier.send(message):
            for item in group:
                await store.mark_news_item_alerted(item.id)
            sent += 1
    return sent


async def collect_once(
    bitcoin: BinanceMarketDataClient,
    thorchain: ThorchainClient,
    store: MarketStore,
    stablecoins: DefiLlamaStablecoinClient | None = None,
    stablecoin_symbols: list[str] | None = None,
    binance_symbols: list[str] | None = None,
) -> dict[str, object]:
    """Fetch one recent BTC candle window and current THORChain pool state."""
    results: dict[str, object] = {
        "btc_candles": 0,
        "thorchain_pools": 0,
        "stablecoin_prices": 0,
        "portfolio_candles": {},
        "source_status": {"bitcoin": "pending", "thorchain": "pending"},
        "errors": [],
    }
    source_status = results["source_status"]
    errors = results["errors"]
    symbols = sorted({symbol.strip().upper() for symbol in (binance_symbols or ["BTCUSDT"]) if symbol.strip()})
    for symbol in symbols:
        try:
            candles = await bitcoin.get_klines(
                symbol=symbol, interval="1m", limit=3
            )
            saved = await store.save_btc_candles(candles)
            if symbol == "BTCUSDT":
                results["btc_candles"] = saved
                source_status["bitcoin"] = "ok"
            else:
                results["portfolio_candles"][symbol] = saved
                source_status[f"binance_{symbol.lower()}"] = "ok"
        except Exception as exc:
            status_key = "bitcoin" if symbol == "BTCUSDT" else f"binance_{symbol.lower()}"
            source_status[status_key] = "error"
            errors.append(f"{symbol.lower()}: {type(exc).__name__}: {exc}")
            logger.exception("Binance market-data collection failed for %s", symbol)
    try:
        pools = await thorchain.get_pools(status="available")
        results["thorchain_pools"] = await store.save_pool_snapshots(pools)
        source_status["thorchain"] = "ok"
    except Exception as exc:
        source_status["thorchain"] = "error"
        errors.append(f"thorchain: {type(exc).__name__}: {exc}")
        logger.exception("THORChain pool collection failed")
    if stablecoins is not None:
        source_status["stablecoins"] = "pending"
        try:
            symbols = stablecoin_symbols or ["USDT", "USDC", "DAI", "USDS", "USDE"]
            quotes = await stablecoins.get_prices(symbols)
            results["stablecoin_prices"] = await store.save_stablecoin_prices(quotes)
            source_status["stablecoins"] = "ok"
        except Exception as exc:
            source_status["stablecoins"] = "error"
            errors.append(f"stablecoins: {type(exc).__name__}: {exc}")
            logger.exception("Stablecoin price collection failed")
    return results


async def run_collector() -> None:
    interval_seconds = max(15, int(os.getenv("COLLECTOR_INTERVAL_SECONDS", "60")))
    store = MarketStore()
    bitcoin = BinanceMarketDataClient()
    thorchain = ThorchainClient()
    stablecoins = DefiLlamaStablecoinClient()
    stablecoin_symbols = [
        symbol.strip().upper()
        for symbol in os.getenv("MONITORED_USD_STABLECOINS", "USDT,USDC,DAI,USDS,USDE").split(",")
        if symbol.strip()
    ]
    binance_symbols = [
        symbol.strip().upper()
        for symbol in os.getenv("PORTFOLIO_BINANCE_SYMBOLS", "BTCUSDT").split(",")
        if symbol.strip()
    ]
    if store.is_sqlite:
        await store.initialize()
    else:
        await store.check_ready()
    await store.update_service_heartbeat("market_collector", "starting", started=True)
    news_interval = max(60, int(os.getenv("NEWS_COLLECTION_INTERVAL_SECONDS", "300")))
    news_sources_path = os.getenv("NEWS_SOURCES_PATH", "config/news_sources.yaml")
    news = NewsAggregator(load_news_sources(news_sources_path))
    telegram = TelegramNotifier()
    await store.update_service_heartbeat("news_collector", "starting", started=True)
    last_news_poll = 0.0
    logger.info(
        "Market collector started; interval=%s seconds; news_interval=%s seconds",
        interval_seconds,
        news_interval,
    )
    try:
        while True:
            try:
                result = await collect_once(
                    bitcoin, thorchain, store, stablecoins, stablecoin_symbols, binance_symbols
                )
                errors = result["errors"]
                status = "healthy" if not errors else "degraded"
                await store.update_service_heartbeat(
                    "market_collector",
                    status,
                    last_error="; ".join(errors) if errors else None,
                    mark_success=not errors,
                )
                logger.info("Market collection completed: %s", result)
                if time.monotonic() - last_news_poll >= news_interval:
                    try:
                        news_result = await news.fetch_all()
                        await store.save_news_items(list(news_result.items))
                        alerts_sent = await send_news_alerts(store, telegram)
                        news_status = "healthy" if not news_result.errors else "degraded"
                        await store.update_service_heartbeat(
                            "news_collector",
                            news_status,
                            last_error="; ".join(news_result.errors) if news_result.errors else None,
                            mark_success=not news_result.errors,
                        )
                        logger.info(
                            "News ingestion completed: items=%d errors=%d",
                            len(news_result.items),
                            len(news_result.errors),
                        )
                        if alerts_sent:
                            logger.info("Delivered %d grouped high-priority news alert(s)", alerts_sent)
                    except Exception as exc:
                        await store.update_service_heartbeat(
                            "news_collector",
                            "degraded",
                            last_error=f"{type(exc).__name__}: {exc}",
                        )
                        logger.exception("News ingestion cycle failed")
                    finally:
                        last_news_poll = time.monotonic()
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
