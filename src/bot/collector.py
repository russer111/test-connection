"""Background read-only collector for BTC candles and THORChain pool snapshots."""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import os
import random
import re
import time
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from bot.news import NewsAggregator, load_news_sources
from bot.notifications import TelegramNotifier
from bot.providers.binance import BinanceMarketDataClient, analyze_kline_continuity
from bot.orderbook_stream import BinanceOrderBookStream
from bot.trade_flow import (AggregateTrade, BinanceAggregateTradeStream, TradeFlowWindow, TradeStreamError, normalize_rest_aggregate_trade)
from bot.market_liquidity import analyze_order_book
from bot.market_data_evidence import L2BookObservation
from bot.market_data_sources import SourceLineage
from bot.providers.defillama import DefiLlamaStablecoinClient
from bot.providers.thorchain import ThorchainClient
from bot.storage import MarketStore
from bot.bybit_spot_evidence_collector import run_bybit_spot_evidence_collector
from bot.okx_spot_evidence_collector import run_okx_spot_evidence_collector
from bot.coinbase_exchange_spot_evidence_collector import run_coinbase_exchange_spot_evidence_collector
from bot.kraken_spot_v2_evidence_collector import run_kraken_spot_v2_evidence_collector

logger = logging.getLogger("bot.collector")

DEFAULT_ORDERBOOK_SYMBOLS = ("BTCUSDT", "ETHUSDT", "RUNEUSDT")



def parse_coinbase_exchange_spot_markets(raw: str | None = None) -> list[tuple[str, str, str]]:
    """Parse explicit BASE:QUOTE Coinbase Exchange Spot markets."""
    values = [item.strip().upper() for item in (raw or "BTC:USD").split(",") if item.strip()]
    markets: list[tuple[str, str, str]] = []
    for value in values:
        parts = value.split(":")
        if len(parts) != 2 or any(
            re.fullmatch(r"[A-Z0-9]{2,12}", part) is None for part in parts
        ):
            raise ValueError(f"Invalid Coinbase Spot market {value!r}; expected BASE:QUOTE")
        base, quote = parts
        if base == quote:
            raise ValueError("Coinbase Spot base and quote assets must differ")
        markets.append((base + quote, base, quote))
    unique = list(dict.fromkeys(markets))
    if len(unique) > 20:
        raise ValueError("At most 20 Coinbase Spot markets may be enabled per collector")
    return unique


def parse_kraken_spot_markets(raw: str | None = None) -> list[str]:
    """Parse explicit BASE:QUOTE Kraken Spot markets without quote substitution."""
    values = [item.strip().upper() for item in (raw or "BTC:USD").split(",") if item.strip()]
    markets: list[str] = []
    for value in values:
        parts = value.split(":")
        if len(parts) != 2 or any(
            re.fullmatch(r"[A-Z0-9]{2,12}", part) is None for part in parts
        ):
            raise ValueError(f"Invalid Kraken Spot market {value!r}; expected BASE:QUOTE")
        base, quote = parts
        if base == quote:
            raise ValueError("Kraken Spot base and quote assets must differ")
        markets.append(f"{base}/{quote}")
    unique = list(dict.fromkeys(markets))
    if len(unique) > 20:
        raise ValueError("At most 20 Kraken Spot markets may be enabled per collector")
    return unique


def kraken_spot_collector_enabled(raw: str | None = None) -> bool:
    """Feature flag is deliberately opt-in and disabled by default."""
    value = (raw or "false").strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off", ""}:
        return False
    raise ValueError("KRAKEN_SPOT_COLLECTOR_ENABLED must be a boolean value")


async def run_kraken_spot_market_collector(
    store: MarketStore,
    symbols: list[str],
) -> None:
    """Run isolated Kraken Spot v2 evidence collectors; never merge venue-local data."""
    async def run_market(symbol: str) -> None:
        service_name = "venue_kraken_spot_" + symbol.lower().replace("/", "_")
        backoff = 1.0

        async def report_health(
            provider: str, market: str, state: str, detail: str | None, row_id: int | None,
        ) -> None:
            del provider, market, row_id
            await store.update_service_heartbeat(
                service_name, state, last_error=detail,
                mark_success=state == "healthy", started=state == "starting",
            )

        while True:
            try:
                await run_kraken_spot_v2_evidence_collector(
                    store=store, symbol=symbol, on_health=report_health,
                )
                raise RuntimeError("Kraken Spot v2 evidence collector exited unexpectedly")
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Kraken Spot v2 collector failed for %s", symbol)
                await asyncio.sleep(backoff)
                backoff = min(30.0, backoff * 2.0)

    tasks = [
        asyncio.create_task(run_market(symbol), name=f"kraken-spot-v2-{symbol.lower().replace('/', '-')}")
        for symbol in symbols
    ]
    if not tasks:
        return
    try:
        await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def coinbase_exchange_spot_collector_enabled(raw: str | None = None) -> bool:
    """Feature flag is deliberately opt-in and disabled by default."""
    value = (raw or "false").strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off", ""}:
        return False
    raise ValueError("COINBASE_EXCHANGE_SPOT_COLLECTOR_ENABLED must be a boolean value")


async def run_coinbase_exchange_spot_market_collector(
    store: MarketStore,
    markets: list[tuple[str, str, str]],
) -> None:
    """Run isolated Coinbase Spot evidence collectors; never merge venue-local data."""
    async def run_market(instrument: str, base_asset: str, quote_asset: str) -> None:
        service_name = "venue_coinbase_exchange_spot_" + instrument.lower()

        async def report_health(
            provider: str, market: str, state: str, detail: str | None, row_id: int | None,
        ) -> None:
            del provider, market, row_id
            await store.update_service_heartbeat(
                service_name,
                state,
                last_error=detail,
                mark_success=state == "healthy",
                started=state == "starting",
            )

        backoff = 1.0
        while True:
            try:
                await run_coinbase_exchange_spot_evidence_collector(
                    store=store,
                    instrument=instrument,
                    base_asset=base_asset,
                    quote_asset=quote_asset,
                    on_health=report_health,
                )
                raise RuntimeError("Coinbase Exchange Spot evidence collector exited unexpectedly")
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Coinbase Exchange Spot collector failed for %s", instrument)
                await asyncio.sleep(backoff)
                backoff = min(30.0, backoff * 2)

    tasks = [
        asyncio.create_task(run_market(*market), name=f"coinbase-exchange-spot-{market[0].lower()}")
        for market in markets
    ]
    if not tasks:
        return
    try:
        await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def parse_bybit_spot_markets(raw: str | None = None) -> list[tuple[str, str, str]]:
    """Parse explicit BASE:QUOTE Bybit Spot markets without guessing quote assets."""
    values = [item.strip().upper() for item in (raw or "BTC:USDT").split(",") if item.strip()]
    markets: list[tuple[str, str, str]] = []
    for value in values:
        parts = value.split(":")
        if len(parts) != 2 or any(
            re.fullmatch(r"[A-Z0-9]{2,12}", part) is None for part in parts
        ):
            raise ValueError(f"Invalid Bybit Spot market {value!r}; expected BASE:QUOTE")
        base, quote = parts
        if base == quote:
            raise ValueError("Bybit Spot base and quote assets must differ")
        markets.append((base + quote, base, quote))
    unique = list(dict.fromkeys(markets))
    if len(unique) > 20:
        raise ValueError("At most 20 Bybit Spot markets may be enabled per collector")
    return unique


def bybit_spot_collector_enabled(raw: str | None = None) -> bool:
    """Feature flag is deliberately opt-in and disabled by default."""
    value = (raw or "false").strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off", ""}:
        return False
    raise ValueError("BYBIT_SPOT_COLLECTOR_ENABLED must be a boolean value")


async def run_bybit_spot_market_collector(
    store: MarketStore,
    markets: list[tuple[str, str, str]],
) -> None:
    """Run isolated Bybit Spot book+trade collectors; never merge venue-local data."""
    async def run_market(instrument: str, base_asset: str, quote_asset: str) -> None:
        service_name = "venue_bybit_spot_" + instrument.lower()
        backoff = 1.0

        async def report_health(
            provider: str, market: str, state: str, detail: str | None, row_id: int | None,
        ) -> None:
            del row_id  # Persistence IDs remain in evidence tables, not heartbeat metadata.
            await store.update_service_heartbeat(
                service_name,
                state,
                last_error=detail,
                mark_success=state == "healthy",
                started=state == "starting",
            )

        # A fatal callback/storage error for one instrument must not terminate
        # sibling market collectors. The transport supervisor handles ordinary
        # disconnects; this outer loop isolates and retries unexpected exits.
        while True:
            try:
                await run_bybit_spot_evidence_collector(
                    store=store,
                    instrument=instrument,
                    base_asset=base_asset,
                    quote_asset=quote_asset,
                    on_health=report_health,
                )
                raise RuntimeError("Bybit Spot evidence collector exited unexpectedly")
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception(
                    "Bybit Spot collector failed for %s; retrying independently",
                    instrument,
                )
                await asyncio.sleep(backoff)
                backoff = min(30.0, backoff * 2.0)

    tasks = [
        asyncio.create_task(run_market(instrument, base, quote), name=f"bybit-spot-{instrument.lower()}")
        for instrument, base, quote in markets
    ]
    if not tasks:
        return
    try:
        await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


def parse_okx_spot_markets(raw: str | None = None) -> list[str]:
    """Parse explicit BASE:QUOTE OKX Spot markets; never infer quote assets."""
    values = [item.strip().upper() for item in (raw or "BTC:USDT").split(",") if item.strip()]
    markets: list[str] = []
    for value in values:
        parts = value.split(":")
        if len(parts) != 2 or any(
            re.fullmatch(r"[A-Z0-9]{2,12}", part) is None for part in parts
        ):
            raise ValueError(f"Invalid OKX Spot market {value!r}; expected BASE:QUOTE")
        base, quote = parts
        if base == quote:
            raise ValueError("OKX Spot base and quote assets must differ")
        markets.append(f"{base}-{quote}")
    unique = list(dict.fromkeys(markets))
    if len(unique) > 20:
        raise ValueError("At most 20 OKX Spot markets may be enabled per collector")
    return unique


def okx_spot_collector_enabled(raw: str | None = None) -> bool:
    """Feature flag is deliberately opt-in and disabled by default."""
    value = (raw or "false").strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off", ""}:
        return False
    raise ValueError("OKX_SPOT_COLLECTOR_ENABLED must be a boolean value")


async def run_okx_spot_market_collector(
    store: MarketStore,
    instruments: list[str],
) -> None:
    """Run isolated OKX Spot book+trade sessions; never merge venue-local data."""
    async def run_market(instrument: str) -> None:
        service_name = "venue_okx_spot_" + instrument.lower()
        backoff = 1.0

        async def report_health(
            provider: str, market: str, state: str, detail: str | None, row_id: int | None,
        ) -> None:
            del row_id
            await store.update_service_heartbeat(
                service_name,
                state,
                last_error=detail,
                mark_success=state == "healthy",
                started=state == "starting",
            )

        while True:
            try:
                await run_okx_spot_evidence_collector(
                    store=store,
                    instrument=instrument,
                    on_health=report_health,
                )
                raise RuntimeError("OKX Spot evidence collector exited unexpectedly")
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception(
                    "OKX Spot collector failed for %s; retrying independently",
                    instrument,
                )
                await asyncio.sleep(backoff)
                backoff = min(30.0, backoff * 2.0)

    tasks = [
        asyncio.create_task(run_market(instrument), name=f"okx-spot-{instrument.lower()}")
        for instrument in instruments
    ]
    if not tasks:
        return
    try:
        await asyncio.gather(*tasks)
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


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


def _missing_1m_candle_opens(
    candles: list[dict[str, object]], previous_candle: object | None
) -> list[object]:
    """Return exact missing minute opens at the persisted boundary and within a batch."""
    if any(not isinstance(row, dict) or "open_time" not in row for row in candles):
        return []
    anchors: list[object] = []
    if previous_candle is not None:
        previous_open = (
            previous_candle["open_time"]
            if isinstance(previous_candle, dict)
            else previous_candle.open_time
        )
        if previous_open.tzinfo is None or previous_open.utcoffset() is None:
            previous_open = previous_open.replace(tzinfo=UTC)
        else:
            previous_open = previous_open.astimezone(UTC)
        anchors.append(previous_open)
    anchors.extend(row["open_time"] for row in candles)
    missing: list[object] = []
    for left, right in zip(anchors, anchors[1:]):
        expected = left + timedelta(minutes=1)
        while expected < right:
            missing.append(expected)
            if len(missing) > 5:
                raise ValueError("kline gap exceeds bounded recovery limit")
            expected += timedelta(minutes=1)
    return missing


async def _recover_missing_1m_candles(
    bitcoin: BinanceMarketDataClient,
    symbol: str,
    candles: list[dict[str, object]],
    missing_opens: list[object],
) -> list[dict[str, object]]:
    """Fetch only exact missing minute ranges and accept them only as a complete sequence."""
    if not missing_opens:
        return candles
    recovered: list[dict[str, object]] = []
    groups: list[list[object]] = []
    for open_time in missing_opens:
        if not groups or open_time != groups[-1][-1] + timedelta(minutes=1):
            groups.append([open_time])
        else:
            groups[-1].append(open_time)
    for group in groups:
        rows = await bitcoin.get_klines(
            symbol=symbol,
            interval="1m",
            limit=len(group),
            start_time=group[0],
            end_time=group[-1] + timedelta(minutes=1) - timedelta(milliseconds=1),
        )
        expected_opens = [row for row in group]
        actual_opens = [row["open_time"] for row in rows]
        if (
            len(rows) != len(expected_opens)
            or actual_opens != expected_opens
            or any(row.get("symbol") != symbol or row.get("interval") != "1m" for row in rows)
        ):
            raise ValueError("Binance kline recovery returned an incomplete or out-of-range sequence")
        recovered.extend(rows)
    merged = sorted([*candles, *recovered], key=lambda row: row["open_time"])
    return merged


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
            if not candles:
                raise ValueError("Binance returned no klines")
            previous_candle = await store.get_latest_btc_candle(
                symbol=symbol, interval="1m"
            )
            recovery_error = None
            try:
                missing_opens = _missing_1m_candle_opens(candles, previous_candle)
                candles = await _recover_missing_1m_candles(
                    bitcoin, symbol, candles, missing_opens
                )
            except Exception as exc:
                recovery_error = type(exc).__name__
                logger.warning(
                    "Bounded Binance kline recovery failed for %s (%s)",
                    symbol,
                    recovery_error,
                )
            quality = analyze_kline_continuity(candles, previous_candle=previous_candle)
            saved = await store.save_btc_candles(candles)
            status = (
                "ok"
                if quality["coverage"] == "contiguous" and recovery_error is None
                else "degraded"
            )
            if symbol == "BTCUSDT":
                results["btc_candles"] = saved
                source_status["bitcoin"] = status
            else:
                results["portfolio_candles"][symbol] = saved
                source_status[f"binance_{symbol.lower()}"] = status
            if quality["gap_count"]:
                errors.append(
                    f"{symbol.lower()}: kline_gaps={quality['gap_count']}"
                )
            if recovery_error is not None:
                errors.append(f"{symbol.lower()}: kline_recovery_failed={recovery_error}")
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
        # Capture provenance at ingestion. The API must never infer a source
        # identity from the configured collector or the requested symbol.
        evidence_payload = dict(metrics)
        raw_bytes = json.dumps(
            evidence_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
        # The canonical payload digest identifies the full REST-snapshot + applied-WS
        # evidence chain. The metrics digest is kept separate and is never labelled raw.
        bridge_digest = raw_book.get("bridge_evidence_sha256")
        received_at = raw_book.get("latest_update_received_at")
        if not isinstance(bridge_digest, str) or re.fullmatch(r"[0-9a-f]{64}", bridge_digest) is None:
            raise ValueError("Missing or invalid Binance L2 bridge evidence digest")
        if not isinstance(received_at, str) or not received_at:
            raise ValueError("Missing Binance L2 WebSocket receive timestamp")
        try:
            receive_timestamp = datetime.fromisoformat(received_at.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Invalid Binance L2 WebSocket receive timestamp") from exc
        if receive_timestamp.tzinfo is None or receive_timestamp.utcoffset() is None:
            raise ValueError("Binance L2 WebSocket receive timestamp must be timezone-aware")
        for field in ("snapshot_payload_sha256", "latest_update_payload_sha256"):
            digest = raw_book.get(field)
            if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
                raise ValueError(f"Missing or invalid Binance L2 {field}")
        event_time_ms = raw_book.get("event_time_ms")
        if isinstance(event_time_ms, bool) or not isinstance(event_time_ms, int) or event_time_ms <= 0:
            raise ValueError("Missing or invalid Binance L2 exchange event timestamp")
        event_time = datetime.fromtimestamp(event_time_ms / 1000, tz=UTC)
        normalized_symbol = symbol.upper()
        quote_asset = next(
            (quote for quote in ("USDT", "USDC", "FDUSD", "BTC", "ETH", "BNB", "TRY", "EUR")
             if normalized_symbol.endswith(quote) and len(normalized_symbol) > len(quote)),
            None,
        )
        if quote_asset is None:
            raise ValueError("Cannot determine Binance Spot quote asset for L2 observation")
        base_asset = normalized_symbol[:-len(quote_asset)]
        lineage = SourceLineage(
            provider_id="binance",
            upstream_ids=("exchange:binance",),
            instrument=normalized_symbol,
            market_type="spot",
            endpoint="binance_spot_ws_diff_depth+rest_depth_snapshot",
        )
        typed_observation = L2BookObservation(
            source_id="binance_spot_l2",
            lineage=lineage,
            instrument=normalized_symbol,
            base_asset=base_asset,
            quote_asset=quote_asset,
            event_time=event_time,
            received_at=receive_timestamp,
            sequence_id=str(int(raw_book["lastUpdateId"])),
            bids=tuple((Decimal(str(price)), Decimal(str(quantity))) for price, quantity in raw_book["bids"]),
            asks=tuple((Decimal(str(price)), Decimal(str(quantity))) for price, quantity in raw_book["asks"]),
            raw_payload_sha256=str(raw_book["latest_update_payload_sha256"]),
            evidence_sha256=bridge_digest,
            evidence_hash_semantics="binance_spot_l2_snapshot_ws_event_chain_normalized_book_checkpoint_v3",
            normalized_book_sha256=str(raw_book["normalized_book_sha256"]),
        )
        typed_observation_payload = {
            "schema_version": 2,
            "source_id": typed_observation.source_id,
            "provider_id": typed_observation.lineage.provider_id,
            "upstream_ids": list(typed_observation.lineage.upstream_ids),
            "instrument": typed_observation.instrument,
            "market_type": typed_observation.lineage.market_type,
            "endpoint": typed_observation.lineage.endpoint,
            "base_asset": typed_observation.base_asset,
            "quote_asset": typed_observation.quote_asset,
            "event_time": typed_observation.event_time.isoformat(),
            "received_at": typed_observation.received_at.isoformat(),
            "sequence_id": typed_observation.sequence_id,
            "bids": [[str(price), str(quantity)] for price, quantity in typed_observation.bids],
            "asks": [[str(price), str(quantity)] for price, quantity in typed_observation.asks],
            "raw_payload_sha256": typed_observation.raw_payload_sha256,
            "evidence_sha256": typed_observation.evidence_sha256,
            "evidence_hash_semantics": "binance_spot_l2_snapshot_ws_event_chain_normalized_book_checkpoint_v3",
            "snapshot_payload_sha256": raw_book["snapshot_payload_sha256"],
            "normalized_book_sha256": typed_observation.normalized_book_sha256,
            "previous_evidence_sha256": raw_book["bridge_previous_evidence_sha256"],
            "event_payload_sha256": list(raw_book["bridge_event_payload_sha256"]),
            "snapshot_update_id": raw_book["bridge_snapshot_update_id"],
            "first_update_id": raw_book["bridge_first_update_id"],
            "latest_update_id": raw_book["bridge_latest_update_id"],
            "applied_event_count": raw_book["bridge_applied_event_count"],
        }
        provenance = {
            "schema_version": 2,
            "source_id": "binance_spot_l2",
            "provider": "binance",
            "venue": "binance",
            "market_type": "spot",
            "instrument": symbol.upper(),
            "quote_currency": symbol.upper()[-4:] if symbol.upper().endswith("USDT") else None,
            "endpoint_id": "binance_spot_ws_diff_depth+rest_depth_snapshot",
            "upstream_roots": ["binance.com"],
            "observed_at": sampled_at,
            "received_at": received_at,
            "snapshot_received_at": raw_book.get("snapshot_received_at"),
            "exchange_event_time_ms": raw_book.get("event_time_ms"),
            "sequence_id": str(int(raw_book["lastUpdateId"])),
            "payload_sha256": bridge_digest,
            "payload_hash_semantics": "binance_spot_l2_snapshot_ws_event_chain_normalized_book_checkpoint_v3",
            "normalized_sample_sha256": hashlib.sha256(raw_bytes).hexdigest(),
            "snapshot_payload_sha256": raw_book.get("snapshot_payload_sha256"),
            "snapshot_payload_hash_semantics": "canonical_json_response_object_v1",
            "latest_update_payload_sha256": raw_book.get("latest_update_payload_sha256"),
            "bridge_snapshot_update_id": raw_book.get("bridge_snapshot_update_id"),
            "bridge_first_update_id": raw_book.get("bridge_first_update_id"),
            "bridge_latest_update_id": raw_book.get("bridge_latest_update_id"),
            "bridge_applied_event_count": raw_book.get("bridge_applied_event_count"),
        }
        provenance_bytes = json.dumps(
            provenance, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
        provenance["provenance_sha256"] = hashlib.sha256(provenance_bytes).hexdigest()
        metrics["evidence_provenance"] = provenance
        metrics["l2_observation"] = typed_observation_payload

        # Dual-write the same venue-local, sequence-checked book into the
        # provider-neutral evidence store. Fail this callback if the new write
        # fails so the stream does not advance its durable checkpoint.
        event_digests = raw_book.get("bridge_event_payload_sha256")
        if (
            not isinstance(event_digests, list)
            or len(event_digests) > 5000
            or any(
                not isinstance(value, str)
                or re.fullmatch(r"[0-9a-f]{64}", value) is None
                for value in event_digests
            )
        ):
            raise ValueError("Invalid Binance L2 checkpoint event digest list")
        snapshot_received_raw = raw_book.get("snapshot_received_at")
        if not isinstance(snapshot_received_raw, str):
            raise ValueError("Missing Binance L2 snapshot receive timestamp")
        snapshot_received = datetime.fromisoformat(
            snapshot_received_raw.replace("Z", "+00:00")
        )
        if snapshot_received.tzinfo is None or snapshot_received.utcoffset() is None:
            raise ValueError("Binance L2 snapshot receive timestamp must be timezone-aware")
        snapshot_update_id = raw_book.get("bridge_snapshot_update_id")
        first_update_id = raw_book.get("bridge_first_update_id")
        latest_update_id = raw_book.get("bridge_latest_update_id")
        if (
            type(snapshot_update_id) is not int or snapshot_update_id < 0
            or type(first_update_id) is not int or first_update_id < 0
            or type(latest_update_id) is not int or latest_update_id < snapshot_update_id
            or latest_update_id != int(raw_book["lastUpdateId"])
        ):
            raise ValueError("Invalid Binance L2 native update-ID checkpoint")
        # Freshness belongs to the complete local book sample, not only to
        # the last diff-depth event. Quiet books may have no recent update while
        # the stream is healthy and the collector continues sampling them.
        sampled_timestamp = datetime.fromisoformat(sampled_at.replace("Z", "+00:00"))
        if sampled_timestamp.tzinfo is None or sampled_timestamp.utcoffset() is None:
            raise ValueError("Binance L2 sample timestamp must be timezone-aware")
        evidence_received_at = max(
            sampled_timestamp.astimezone(UTC), snapshot_received.astimezone(UTC),
        )
        persisted_at = datetime.now(UTC)
        await store.save_venue_spot_l2_evidence({
            "provider_id": "binance",
            "source_id": "binance_spot_l2",
            "instrument": normalized_symbol,
            "base_asset": base_asset,
            "quote_asset": quote_asset,
            "market_type": "spot",
            "endpoint_id": "binance_spot_ws_diff_depth+rest_depth_snapshot",
            "upstream_ids": ["exchange:binance"],
            "sequence_semantics": "binance_diff_depth_update_id_bridge_v1",
            "sequence_id": str(latest_update_id),
            "sequence_metadata": {
                "snapshot_update_id": snapshot_update_id,
                "first_update_id": first_update_id,
                "latest_update_id": latest_update_id,
                "checkpoint_event_payload_sha256": event_digests,
            },
            "event_time": event_time,
            "received_at": evidence_received_at,
            "snapshot_received_at": snapshot_received,
            "persisted_at": persisted_at,
            "snapshot_payload_sha256": raw_book["snapshot_payload_sha256"],
            "raw_payload_sha256": raw_book["latest_update_payload_sha256"],
            "normalized_book_sha256": raw_book["normalized_book_sha256"],
            "previous_evidence_sha256": raw_book["bridge_previous_evidence_sha256"],
            "evidence_sha256": bridge_digest,
            "evidence_hash_semantics": (
                "binance_spot_l2_snapshot_ws_event_chain_normalized_book_checkpoint_v3"
            ),
            "applied_event_count": len(event_digests),
            "observation_payload": {
                "bids": raw_book["bids"],
                "asks": raw_book["asks"],
            },
        })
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


def parse_trade_flow_symbols(raw: str | None = None) -> list[str]:
    """Parse a bounded, deterministic Binance Spot symbol list for trade-flow collection."""
    values = [item.strip().upper() for item in (raw or "").split(",") if item.strip()]
    if not values:
        return list(DEFAULT_ORDERBOOK_SYMBOLS)
    invalid = [item for item in values if re.fullmatch(r"[A-Z0-9]{5,20}", item) is None]
    if invalid:
        raise ValueError(f"Invalid trade-flow symbol(s): {invalid}")
    return list(dict.fromkeys(values))


def build_binance_spot_trade_evidence(trade: AggregateTrade) -> dict[str, object]:
    """Build immutable, venue-scoped evidence from one validated Binance Spot aggTrade."""
    raw_payload = trade.raw_payload
    if not isinstance(raw_payload, dict) or not raw_payload:
        raise ValueError("Binance aggTrade raw payload is unavailable")
    raw_digest = hashlib.sha256(json.dumps(
        raw_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    ).encode("utf-8")).hexdigest()
    if trade.raw_payload_sha256 != raw_digest:
        raise ValueError("Binance aggTrade raw payload digest mismatch")
    received_at = trade.received_at
    if (
        not isinstance(received_at, datetime)
        or received_at.tzinfo is None or received_at.utcoffset() is None
    ):
        raise ValueError("Binance aggTrade receive timestamp is unavailable")
    instrument = trade.symbol.upper()
    quote_asset = next(
        (quote for quote in (
            "USDT", "USDC", "FDUSD", "TUSD", "BUSD", "BTC", "ETH", "BNB",
            "TRY", "EUR", "GBP", "AUD", "BRL", "RUB",
        ) if instrument.endswith(quote) and len(instrument) > len(quote)),
        None,
    )
    if quote_asset is None:
        raise ValueError("Cannot determine Binance Spot quote asset for trade evidence")
    base_asset = instrument[:-len(quote_asset)]
    if not base_asset or base_asset == quote_asset:
        raise ValueError("Invalid Binance Spot base/quote identity")
    endpoint_id = (
        "binance_spot_rest_aggtrades"
        if trade.source == "binance_spot_aggtrade_rest"
        else "binance_spot_ws_aggtrade"
    )
    event_time = trade.event_time.astimezone(UTC)
    received_at = received_at.astimezone(UTC)
    persisted_at = max(datetime.now(UTC), received_at)
    side = trade.aggressor_side
    canonical = {
        "provider_id": "binance",
        "instrument": instrument,
        "market_type": "spot",
        "venue_trade_id": str(trade.aggregate_trade_id),
        "side": side,
        "price": format(trade.price, "f"),
        "base_quantity": format(trade.quantity, "f"),
        "quote_quantity": format(trade.quote_quantity, "f"),
        "event_time": event_time.isoformat(),
    }
    normalized_digest = hashlib.sha256(json.dumps(
        canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")).hexdigest()
    return {
        "provider_id": "binance",
        "source_id": "binance_spot_trades",
        "instrument": instrument,
        "base_asset": base_asset,
        "quote_asset": quote_asset,
        "market_type": "spot",
        "endpoint_id": endpoint_id,
        "upstream_ids": ["exchange:binance"],
        "venue_trade_id": str(trade.aggregate_trade_id),
        "event_time": event_time,
        "received_at": received_at,
        "persisted_at": persisted_at,
        "side": side,
        "price": format(trade.price, "f"),
        "base_quantity": format(trade.quantity, "f"),
        "quote_quantity": format(trade.quote_quantity, "f"),
        "raw_payload_sha256": raw_digest,
        "normalized_payload_sha256": normalized_digest,
        "trade_payload": dict(raw_payload),
    }


async def run_aggregate_trade_symbol(
    symbol: str,
    stream: BinanceAggregateTradeStream,
    store: MarketStore,
    *,
    batch_size: int = 250,
    flush_interval_seconds: float = 1.0,
    queue_maxsize: int = 5000,
    history_client: BinanceMarketDataClient | None = None,
) -> None:
    """Collect public aggTrade events through a bounded queue and idempotent batch writer."""
    if not 1 <= batch_size <= 2000 or flush_interval_seconds <= 0 or queue_maxsize < batch_size:
        raise ValueError("Invalid aggregate-trade batching limits")
    market = symbol.upper()
    if re.fullmatch(r"[A-Z0-9]{5,20}", market) is None:
        raise ValueError("Invalid aggregate-trade symbol")
    service_name = "aggtrade_" + market.lower()
    queue: asyncio.Queue[AggregateTrade | None] = asyncio.Queue(maxsize=queue_maxsize)
    # Start a new in-memory continuity baseline for this live session. The
    # API separately audits persisted IDs inside its requested time window.
    flow = TradeFlowWindow(window_seconds=300, max_events=100_000)
    # REST backfill can prove historical ID continuity, but only fresh live
    # WebSocket events may promote this connection's heartbeat to healthy.
    live_events_since_connect = 0
    connection_active = False
    connection_failed = False
    await store.update_service_heartbeat(service_name, "starting", started=True)

    async def persist_batch(batch: list[AggregateTrade]) -> None:
        if not batch:
            return
        # Write provider-scoped evidence first. If the legacy write then fails,
        # REST recovery can replay these IDs idempotently; the reverse order could
        # advance the legacy cursor past missing venue evidence.
        for trade in batch:
            await store.save_venue_spot_trade_evidence(
                build_binance_spot_trade_evidence(trade)
            )
        saved = await store.save_aggregate_trades(batch)
        quality = flow.snapshot()
        coverage = quality["coverage"]
        if coverage == "incomplete":
            status = "degraded"
            last_error = (
                "aggregate_trade_coverage_incomplete:"
                f"gaps={quality['gap_count']},"
                f"out_of_order={quality['out_of_order_count']},"
                f"dropped={quality['dropped_count']}"
            )
        elif not connection_active:
            status = "degraded" if connection_failed else "starting"
            last_error = (
                "aggregate_trade_websocket_disconnected"
                if connection_failed
                else "aggregate_trade_websocket_connecting"
            )
        elif live_events_since_connect < 2:
            status = "starting"
            last_error = "awaiting_two_live_websocket_events"
        else:
            status = "healthy"
            last_error = None
        await store.update_service_heartbeat(
            service_name,
            status,
            last_error=last_error,
            mark_success=(
                coverage == "observed_contiguous"
                and connection_active
                and live_events_since_connect >= 2
            ),
        )
        logger.debug(
            "Aggregate-trade batch persisted for %s: received=%d inserted=%d flow=%s",
            market,
            len(batch),
            saved,
            quality,
        )

    async def writer() -> None:
        pending: list[AggregateTrade] = []
        while True:
            try:
                item = await asyncio.wait_for(queue.get(), timeout=flush_interval_seconds)
            except TimeoutError:
                await persist_batch(pending)
                pending.clear()
                continue
            if item is None:
                await persist_batch(pending)
                return
            pending.append(item)
            if len(pending) >= batch_size:
                await persist_batch(pending)
                pending.clear()

    async def recover_trade_history() -> int | None:
        """Backfill persisted-ID gaps while the connected WebSocket buffers live events."""
        if history_client is None:
            return None
        latest_id = await store.get_latest_aggregate_trade_id(market)
        if latest_id is None:
            return None
        next_id = latest_id + 1
        high_water = latest_id
        page_limit = 1000
        max_pages = 20
        for page_number in range(max_pages):
            rows = await history_client.get_aggregate_trades(
                symbol=market, from_id=next_id, limit=page_limit
            )
            if not rows:
                return high_water
            recovered: list[AggregateTrade] = []
            for row in rows:
                trade = normalize_rest_aggregate_trade(row, expected_symbol=market)
                if trade.aggregate_trade_id != next_id:
                    raise TradeStreamError(
                        f"REST recovery sequence mismatch: expected {next_id}, "
                        f"received {trade.aggregate_trade_id}"
                    )
                recovered.append(trade)
                next_id += 1
            for trade in recovered:
                await on_trade(trade)
            high_water = recovered[-1].aggregate_trade_id
            logger.info(
                "Aggregate-trade REST recovery symbol=%s page=%d recovered=%d through_id=%d",
                market, page_number + 1, len(recovered), high_water,
            )
            if len(rows) < page_limit:
                return high_water
        raise TradeStreamError(
            f"REST recovery exceeded safety cap of {max_pages * page_limit} aggregate trades"
        )

    async def on_trade(trade: AggregateTrade) -> None:
        nonlocal live_events_since_connect
        outcome = flow.add(trade)
        if outcome == "accepted":
            if trade.source == "binance_spot_aggtrade":
                live_events_since_connect += 1
            await queue.put(trade)

    async def prepare_connected() -> int | None:
        nonlocal connection_active, connection_failed, live_events_since_connect
        connection_active = False
        live_events_since_connect = 0
        high_water = await recover_trade_history()
        connection_active = True
        connection_failed = False
        await store.update_service_heartbeat(
            service_name,
            "starting",
            last_error="awaiting_two_live_websocket_events",
        )
        return high_water

    writer_task = asyncio.create_task(writer(), name=f"aggtrade-writer-{market}")
    backoff = 1.0
    try:
        while True:
            stream_task = asyncio.create_task(
                stream.run_once(market, on_trade, on_connected=prepare_connected),
                name=f"aggtrade-stream-{market}",
            )
            try:
                done, _ = await asyncio.wait(
                    {stream_task, writer_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )
                if writer_task in done:
                    await writer_task
                    raise TradeStreamError("Aggregate-trade persistence worker stopped")
                await stream_task
                raise TradeStreamError("Aggregate-trade stream ended unexpectedly")
            except asyncio.CancelledError:
                connection_active = False
                stream_task.cancel()
                await asyncio.gather(stream_task, return_exceptions=True)
                raise
            except Exception as exc:
                connection_active = False
                connection_failed = True
                if writer_task.done():
                    raise
                logger.exception("Aggregate-trade stream failed for %s; reconnecting", market)
                await store.update_service_heartbeat(
                    service_name,
                    "degraded",
                    last_error=f"{type(exc).__name__}: {exc}",
                )
                await asyncio.sleep(backoff * random.uniform(0.8, 1.2))
                backoff = min(30.0, backoff * 2)
            finally:
                if not stream_task.done():
                    stream_task.cancel()
                    await asyncio.gather(stream_task, return_exceptions=True)
    finally:
        if not writer_task.done():
            await queue.put(None)
        await writer_task


async def run_aggregate_trade_collector(
    store: MarketStore,
    symbols: list[str],
    history_client: BinanceMarketDataClient | None = None,
) -> None:
    """Run one supervised public aggregate-trade stream per configured Spot symbol."""
    stream = BinanceAggregateTradeStream()
    tasks = [
        asyncio.create_task(
            run_aggregate_trade_symbol(symbol, stream, store, history_client=history_client),
            name=f"aggtrade-collector-{symbol.lower()}",
        )
        for symbol in sorted({item.upper() for item in symbols if item.strip()})
    ]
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
    trade_flow_symbols = parse_trade_flow_symbols(os.getenv("TRADE_FLOW_SYMBOLS"))
    bybit_enabled = bybit_spot_collector_enabled(os.getenv("BYBIT_SPOT_COLLECTOR_ENABLED"))
    bybit_markets = parse_bybit_spot_markets(os.getenv("BYBIT_SPOT_MARKETS")) if bybit_enabled else []
    okx_enabled = okx_spot_collector_enabled(os.getenv("OKX_SPOT_COLLECTOR_ENABLED"))
    okx_markets = parse_okx_spot_markets(os.getenv("OKX_SPOT_MARKETS")) if okx_enabled else []
    coinbase_enabled = coinbase_exchange_spot_collector_enabled(os.getenv("COINBASE_EXCHANGE_SPOT_COLLECTOR_ENABLED"))
    coinbase_markets = parse_coinbase_exchange_spot_markets(os.getenv("COINBASE_EXCHANGE_SPOT_MARKETS")) if coinbase_enabled else []
    kraken_enabled = kraken_spot_collector_enabled(os.getenv("KRAKEN_SPOT_COLLECTOR_ENABLED"))
    kraken_markets = parse_kraken_spot_markets(os.getenv("KRAKEN_SPOT_MARKETS")) if kraken_enabled else []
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
    trade_flow_task = asyncio.create_task(
        run_aggregate_trade_collector(store, trade_flow_symbols, bitcoin),
        name="aggregate-trade-collector",
    )
    bybit_task = (
        asyncio.create_task(
            run_bybit_spot_market_collector(store, bybit_markets),
            name="bybit-spot-market-collector",
        )
        if bybit_enabled else None
    )
    okx_task = (
        asyncio.create_task(
            run_okx_spot_market_collector(store, okx_markets),
            name="okx-spot-market-collector",
        )
        if okx_enabled else None
    )
    coinbase_task = (
        asyncio.create_task(
            run_coinbase_exchange_spot_market_collector(store, coinbase_markets),
            name="coinbase-exchange-spot-market-collector",
        )
        if coinbase_enabled else None
    )
    kraken_task = (
        asyncio.create_task(
            run_kraken_spot_market_collector(store, kraken_markets),
            name="kraken-spot-market-collector",
        )
        if kraken_enabled else None
    )
    if bybit_enabled:
        logger.warning(
            "Bybit Spot evidence collector enabled for %s; data remains venue-local "
            "and does not activate trading or venue failover",
            [market[0] for market in bybit_markets],
        )
    if okx_enabled:
        logger.warning(
            "OKX Spot evidence collector enabled for %s; data remains venue-local "
            "and does not activate trading or venue failover",
            okx_markets,
        )
    if coinbase_enabled:
        logger.warning(
            "Coinbase Exchange Spot evidence collector enabled for %s; public read-only "
            "data remains venue-local and does not activate trading or venue failover",
            coinbase_markets,
        )
    if kraken_enabled:
        logger.warning(
            "Kraken Spot v2 evidence collector enabled for %s; public read-only "
            "data remains venue-local; failover remains disabled pending integrity qualification",
            kraken_markets,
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
        trade_flow_task.cancel()
        tasks_to_stop = [orderbook_task, trade_flow_task]
        if bybit_task is not None:
            bybit_task.cancel()
            tasks_to_stop.append(bybit_task)
        if okx_task is not None:
            okx_task.cancel()
            tasks_to_stop.append(okx_task)
        if coinbase_task is not None:
            coinbase_task.cancel()
            tasks_to_stop.append(coinbase_task)
        if kraken_task is not None:
            kraken_task.cancel()
            tasks_to_stop.append(kraken_task)
        await asyncio.gather(*tasks_to_stop, return_exceptions=True)
        await store.close()


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    asyncio.run(run_collector())


if __name__ == "__main__":
    main()
