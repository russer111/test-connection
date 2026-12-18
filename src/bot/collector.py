"""Background read-only collector for BTC candles and THORChain pool snapshots."""
from __future__ import annotations

import asyncio
import logging
import os
import re
import time

from bot.news import NewsAggregator, load_news_sources
from bot.notifications import TelegramNotifier
from bot.providers.binance import BinanceMarketDataClient
from bot.orderbook_stream import BinanceOrderBookStream
from bot.market_liquidity import analyze_order_book
from bot.providers.defillama import DefiLlamaStablecoinClient
from bot.providers.thorchain import ThorchainClient
from bot.storage import MarketStore

logger = logging.getLogger("bot.collector")

DEFAULT_ORDERBOOK_SYMBOLS = ("BTCUSDT", "ETHUSDT", "RUNEUSDT")


def parse_orderbook_symbols(raw: str | None = None) -> list[str]:
    """Parse a bounded, deterministic Binance Spot symbol list for depth collection."""
    values = [item.strip().upper() for item in (raw or "").split(",") if item.strip()]
    if not values:
        return list(DEFAULT_ORDERBOOK_SYMBOLS)
    invalid = [item for item in values if re.fullmatch(r"[A-Z0-9]{5,20}", item) is None]
    if invalid:
        raise ValueError(f"Invalid order-book symbol(s): {invalid}")
    return list(dict.fromkeys(values))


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


async def run_order_book_symbol(symbol: str, stream: BinanceOrderBookStream, store: MarketStore, *, sample_interval_seconds: float = 15.0) -> None:
    """Continuously resynchronise and persist local order-book liquidity samples."""
    service_name = "orderbook_" + symbol.lower()
    await store.update_service_heartbeat(service_name, "starting", started=True)
    backoff = 1.0
    last_prune = time.monotonic()

    async def persist_sample(raw_book: dict[str, object]) -> None:
        nonlocal last_prune
        sampled_at = str(raw_book["sampled_at"])
        metrics = analyze_order_book(raw_book, symbol=symbol, observed_at=sampled_at)
        metrics["source"] = "Binance Spot diff-depth WebSocket + REST snapshot bridge"
        metrics["sampled_at"] = sampled_at
        metrics["data_status"] = "sequence_synchronised"
        metrics["last_update_id"] = int(raw_book["lastUpdateId"])
        metrics["last_exchange_event_time_ms"] = raw_book.get("event_time_ms")
        metrics["sequence_status"] = "synchronised"
        await store.save_order_book_sample(symbol, metrics)
        await store.update_service_heartbeat(service_name, "healthy", mark_success=True)
        if time.monotonic() - last_prune >= 3600:
            await store.prune_order_book_samples(retention_days=30)
            last_prune = time.monotonic()

    while True:
        try:
            await stream.run_once(symbol, persist_sample, sample_interval_seconds=sample_interval_seconds)
            backoff = 1.0
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.exception("Order-book stream failed for %s; discarding local book and resyncing", symbol)
            await store.update_service_heartbeat(service_name, "degraded", last_error=f"{type(exc).__name__}: {exc}")
            await asyncio.sleep(backoff)
            backoff = min(30.0, backoff * 2)


async def run_order_book_collector(bitcoin: BinanceMarketDataClient, store: MarketStore, symbols: list[str]) -> None:
    """Run independent sequence-checked streams for each configured Spot symbol."""
    stream = BinanceOrderBookStream(bitcoin)
    tasks = [asyncio.create_task(run_order_book_symbol(symbol, stream, store)) for symbol in sorted({item.upper() for item in symbols if item.strip()})]
    if not tasks:
        return
    try:
        await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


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
    orderbook_symbols = parse_orderbook_symbols(os.getenv("ORDERBOOK_SYMBOLS"))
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
    orderbook_task = asyncio.create_task(
        run_order_book_collector(bitcoin, store, orderbook_symbols),
        name="order-book-collector",
    )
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
                        health_persist_error = None
                        try:
                            await store.save_news_source_health(list(news_result.source_results))
                        except Exception as health_exc:
                            health_persist_error = type(health_exc).__name__
                            logger.exception("News source health persistence failed")
                        alerts_sent = await send_news_alerts(store, telegram)
                        news_errors = list(news_result.errors)
                        if health_persist_error:
                            news_errors.append(f"source_health_persist: {health_persist_error}")
                        news_status = "healthy" if not news_errors else "degraded"
                        await store.update_service_heartbeat(
                            "news_collector",
                            news_status,
                            last_error="; ".join(news_errors) if news_errors else None,
                            mark_success=not news_errors,
                        )
                        logger.info(
                            "News ingestion completed: items=%d errors=%d",
                            len(news_result.items),
                            len(news_errors),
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
        orderbook_task.cancel()
        await asyncio.gather(orderbook_task, return_exceptions=True)
        await store.close()


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    asyncio.run(run_collector())


if __name__ == "__main__":
    main()
