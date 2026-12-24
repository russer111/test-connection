"""Read-only FastAPI portal with persistent BTC and THORChain market history."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import json
import time
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import httpx
import os
from fastapi import Depends, FastAPI, Header, HTTPException, Path as APIPath, Query, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError

from bot.providers.binance import BinanceMarketDataClient
from bot.providers.coingecko import CoinGeckoMarketDataClient
from bot.providers.dexscreener import DexScreenerSearchClient
from bot.risk_snapshot import (
    build_risk_snapshot,
    calculate_btc_risk_metrics,
    calculate_pool_liquidity_change,
    calculate_oracle_divergence,
    calculate_stablecoin_depeg,
    calculate_protocol_incident_status,
)
from bot.providers.thorchain import ThorchainClient
from bot.providers.okx_copytrading import OKXCopyTradingPublicClient
from bot.portfolio import calculate_portfolio_nav, load_portfolio_positions
from bot.historical_research import analyze_price_history, correlate_daily_returns
from bot.market_liquidity import analyze_order_book, analyze_order_book_history
from bot.market_flow_analytics import analyze_flow_liquidity
from bot.storage import MarketStore
from bot.btc_security_oidc_http import (
    BtcOidcHttpDependencies,
    create_btc_oidc_http_router,
)
from bot.market_research_storage import MarketResearchStore
from bot.paper_valuation_scheduler import PaperValuationSettings, run_paper_valuation_scheduler
from bot.paper_observer_scheduler import PaperObserverSettings, run_paper_observer_scheduler
from bot.paper_btc_valuation_scheduler import (
    PaperBtcValuationSettings,
    run_paper_btc_valuation_scheduler,
)
from bot.paper_observer import get_paper_run_status


_INTERVAL_SECONDS = {
    "1m": 60,
    "5m": 300,
    "15m": 900,
    "30m": 1800,
    "1h": 3600,
    "4h": 14400,
    "1d": 86400,
    "1w": 604800,
    "1M": 2592000,
}


def _btc_data_quality(
    candles: list[Any],
    interval: str,
    stale_fallback: bool,
    *,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Assess candle freshness, future timestamps and continuity without hiding uncertainty."""
    interval_seconds = _INTERVAL_SECONDS.get(interval)
    if not candles or interval_seconds is None:
        return {
            "status": "no_data" if not candles else "unknown_interval",
            "continuity_status": "unknown",
            "is_stale": True,
            "future_dated": False,
            "sample_count": len(candles),
            "gap_count": 0,
            "last_close_at": None,
            "age_seconds": None,
            "max_age_seconds": None,
        }
    observed_now = now or datetime.now(UTC)
    if observed_now.tzinfo is None or observed_now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    observed_now = observed_now.astimezone(UTC)
    last_open = candles[-1].open_time
    last_open = last_open.replace(tzinfo=UTC) if last_open.tzinfo is None else last_open.astimezone(UTC)
    raw_age = (observed_now - last_open).total_seconds()
    future_dated = raw_age < -1
    age_seconds = max(0, int(raw_age))
    last_close = candles[-1].close_time
    last_close = last_close.replace(tzinfo=UTC) if last_close.tzinfo is None else last_close.astimezone(UTC)
    max_age_seconds = int(interval_seconds * 2.5)
    gap_count = 0
    for previous, current in zip(candles, candles[1:]):
        previous_open = previous.open_time
        current_open = current.open_time
        previous_open = previous_open.replace(tzinfo=UTC) if previous_open.tzinfo is None else previous_open.astimezone(UTC)
        current_open = current_open.replace(tzinfo=UTC) if current_open.tzinfo is None else current_open.astimezone(UTC)
        difference = (current_open - previous_open).total_seconds()
        if abs(difference - interval_seconds) > 1:
            gap_count += 1
    continuity_status = (
        "unknown" if len(candles) < 2
        else "gaps_detected" if gap_count
        else "healthy"
    )
    is_stale = stale_fallback or future_dated or raw_age > max_age_seconds
    status = (
        "stale" if is_stale
        else "gaps_detected" if gap_count
        else "warming_up" if len(candles) < 2
        else "healthy"
    )
    return {
        "status": status,
        "continuity_status": continuity_status,
        "is_stale": is_stale,
        "future_dated": future_dated,
        "sample_count": len(candles),
        "gap_count": gap_count,
        "last_close_at": last_close.isoformat(),
        "age_seconds": age_seconds,
        "max_age_seconds": max_age_seconds,
    }



def _protection_source_state(
    observed_at: datetime | None, now: datetime, max_age: int
) -> dict[str, Any]:
    """Classify missing, stale and future-dated source observations fail-closed."""
    if observed_at is None:
        return {
            "status": "unknown",
            "observed_at": None,
            "age_seconds": None,
            "future_dated": False,
        }
    timestamp = observed_at.replace(tzinfo=UTC) if observed_at.tzinfo is None else observed_at
    raw_age = (now - timestamp).total_seconds()
    # Keep the public age field integer while freshness uses exact fractional age.
    age = max(0, int(raw_age))
    future_dated = raw_age < -1
    return {
        "status": "stale" if future_dated or raw_age > max_age else "healthy",
        "observed_at": timestamp.isoformat(),
        "age_seconds": age,
        "future_dated": future_dated,
    }


def _public_portfolio_summary(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Redact private quantities, position names and NAV until authenticated access exists."""
    result = {
        "status": snapshot.get("status", "unknown"),
        "coverage_complete": bool(snapshot.get("coverage_complete", False)),
        "new_risk_allowed": False,
        "details_redacted": True,
    }
    if snapshot.get("reason"):
        result["reason"] = snapshot["reason"]
    return result


def _redact_protection_payload(snapshot: dict[str, Any]) -> dict[str, Any]:
    """Return a public-safe copy while keeping the complete snapshot in private storage."""
    public = dict(snapshot)
    inputs = dict(public.get("inputs") or {})
    portfolio = inputs.get("portfolio_exposure_and_nav")
    if isinstance(portfolio, dict):
        inputs["portfolio_exposure_and_nav"] = _public_portfolio_summary(portfolio)
    public["inputs"] = inputs
    return public



def _binance_spot_trade_evidence_integrity(
    row: Any, instrument: str, base_asset: str, quote_asset: str,
) -> bool:
    """Verify every Binance trade row used to establish a contiguous ID run."""
    try:
        if (
            row.provider_id != "binance"
            or row.instrument != instrument
            or row.base_asset != base_asset
            or row.quote_asset != quote_asset
            or row.market_type != "spot"
            or row.source_id != "binance_spot_trades"
            or tuple(row.upstream_ids or ()) != ("exchange:binance",)
            or row.endpoint_id not in {
                "binance_spot_ws_aggtrade", "binance_spot_rest_aggtrades",
            }
            or not isinstance(row.trade_payload, dict)
        ):
            return False
        raw = row.trade_payload
        expected_raw_digest = hashlib.sha256(json.dumps(
            raw, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")).hexdigest()
        if expected_raw_digest != row.raw_payload_sha256:
            return False
        raw_id = raw.get("a")
        if isinstance(raw_id, bool) or not isinstance(raw_id, int) or str(raw_id) != row.venue_trade_id:
            return False
        if row.endpoint_id == "binance_spot_ws_aggtrade":
            if raw.get("e") != "aggTrade" or str(raw.get("s", "")).upper() != instrument:
                return False
            event_ms = raw.get("E")
        else:
            event_ms = raw.get("T")
        row_event_time = row.event_time
        if not isinstance(row_event_time, datetime):
            return False
        row_event_time = (
            row_event_time.replace(tzinfo=UTC)
            if row_event_time.tzinfo is None
            else row_event_time.astimezone(UTC)
        )
        if (
            isinstance(event_ms, bool) or not isinstance(event_ms, int)
            or event_ms < 0
            or datetime.fromtimestamp(event_ms / 1000, tz=UTC) != row_event_time
        ):
            return False
        maker = raw.get("m")
        if not isinstance(maker, bool):
            return False
        side = "sell" if maker else "buy"
        price = Decimal(str(row.price))
        quantity = Decimal(str(row.base_quantity))
        quote_quantity = Decimal(str(row.quote_quantity))
        raw_price = Decimal(str(raw.get("p")))
        raw_quantity = Decimal(str(raw.get("q")))
        if (
            not price.is_finite() or price <= 0
            or not quantity.is_finite() or quantity <= 0
            or not quote_quantity.is_finite() or quote_quantity <= 0
            or raw_price != price or raw_quantity != quantity
            or quote_quantity != price * quantity
            or row.side != side
        ):
            return False
        canonical = {
            "provider_id": "binance",
            "instrument": instrument,
            "market_type": "spot",
            "venue_trade_id": row.venue_trade_id,
            "side": side,
            "price": format(price, "f"),
            "base_quantity": format(quantity, "f"),
            "quote_quantity": format(quote_quantity, "f"),
            "event_time": row_event_time.isoformat(),
        }
        expected_normalized_digest = hashlib.sha256(json.dumps(
            canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        ).encode("utf-8")).hexdigest()
        return expected_normalized_digest == row.normalized_payload_sha256
    except (InvalidOperation, TypeError, ValueError, AttributeError, OverflowError):
        return False


def _coinbase_exchange_spot_trade_evidence_integrity(
    row: Any, instrument: str, base_asset: str, quote_asset: str,
) -> bool:
    """Verify Coinbase raw match provenance and maker-to-taker side normalization."""
    try:
        if (
            row.provider_id != "coinbase_exchange"
            or row.instrument != instrument
            or row.base_asset != base_asset
            or row.quote_asset != quote_asset
            or row.market_type != "spot"
            or row.source_id != "coinbase_exchange_spot_trades"
            or tuple(row.upstream_ids or ()) != ("exchange:coinbase",)
            or row.endpoint_id != "coinbase_exchange_public_ws"
            or not isinstance(row.trade_payload, dict)
        ):
            return False
        raw = row.trade_payload
        expected_raw_digest = hashlib.sha256(json.dumps(
            raw, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")).hexdigest()
        if expected_raw_digest != row.raw_payload_sha256:
            return False
        raw_id = raw.get("trade_id")
        if (
            isinstance(raw_id, bool)
            or not isinstance(raw_id, (int, str))
            or not str(raw_id).isascii() or not str(raw_id).isdigit()
            or str(raw_id) != row.venue_trade_id
            or raw.get("type") != "match"
            or raw.get("product_id") != f"{base_asset}-{quote_asset}"
            or raw.get("side") not in {"buy", "sell"}
        ):
            return False
        raw_time = raw.get("time")
        if not isinstance(raw_time, str):
            return False
        event_time = datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
        if event_time.tzinfo is None or event_time.utcoffset() is None:
            return False
        event_time = event_time.astimezone(UTC)
        row_event_time = row.event_time
        if not isinstance(row_event_time, datetime):
            return False
        row_event_time = (
            row_event_time.replace(tzinfo=UTC)
            if row_event_time.tzinfo is None else row_event_time.astimezone(UTC)
        )
        price = Decimal(str(row.price))
        quantity = Decimal(str(row.base_quantity))
        quote_quantity = Decimal(str(row.quote_quantity))
        raw_price = Decimal(str(raw.get("price")))
        raw_quantity = Decimal(str(raw.get("size")))
        expected_taker_side = "sell" if raw["side"] == "buy" else "buy"
        if (
            event_time != row_event_time
            or not price.is_finite() or price <= 0
            or not quantity.is_finite() or quantity <= 0
            or not quote_quantity.is_finite() or quote_quantity <= 0
            or raw_price != price or raw_quantity != quantity
            or quote_quantity != price * quantity
            or row.side != expected_taker_side
        ):
            return False
        canonical = {
            "provider_id": "coinbase_exchange",
            "instrument": instrument,
            "market_type": "spot",
            "venue_trade_id": row.venue_trade_id,
            "side": expected_taker_side,
            "price": format(price, "f"),
            "base_quantity": format(quantity, "f"),
            "quote_quantity": format(quote_quantity, "f"),
            "event_time": row_event_time.isoformat(),
        }
        expected_normalized_digest = hashlib.sha256(json.dumps(
            canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        ).encode("utf-8")).hexdigest()
        return expected_normalized_digest == row.normalized_payload_sha256
    except (InvalidOperation, TypeError, ValueError, AttributeError, OverflowError):
        return False


def _binance_l2_checkpoint_integrity(book: Any, digest_valid: Any) -> bool:
    """Verify Binance's native snapshot/event/checkpoint chain and normalized book."""
    metadata = getattr(book, "sequence_metadata", None)
    if not isinstance(metadata, dict):
        return False
    if (
        getattr(book, "sequence_semantics", None) != "binance_diff_depth_update_id_bridge_v1"
        or getattr(book, "evidence_hash_semantics", None)
        != "binance_spot_l2_snapshot_ws_event_chain_normalized_book_checkpoint_v3"
    ):
        return False
    snapshot_update_id = metadata.get("snapshot_update_id")
    first_update_id = metadata.get("first_update_id")
    latest_update_id = metadata.get("latest_update_id")
    event_digests = metadata.get("checkpoint_event_payload_sha256")
    if (
        type(snapshot_update_id) is not int or snapshot_update_id < 0
        or type(first_update_id) is not int or first_update_id < 0
        or type(latest_update_id) is not int or latest_update_id < snapshot_update_id
        or not isinstance(event_digests, list) or len(event_digests) > 5000
        or any(not digest_valid(value) for value in event_digests)
        or type(getattr(book, "applied_event_count", None)) is not int
        or book.applied_event_count != len(event_digests)
        or getattr(book, "sequence_id", None) != str(latest_update_id)
    ):
        return False
    if event_digests and getattr(book, "raw_payload_sha256", None) != event_digests[-1]:
        return False
    previous = getattr(book, "previous_evidence_sha256", None)
    if previous is None:
        chain = hashlib.sha256(
            b"binance-spot-l2-snapshot-v1:"
            + bytes.fromhex(book.snapshot_payload_sha256)
        ).hexdigest()
    elif digest_valid(previous):
        chain = previous
    else:
        return False
    for event_digest in event_digests:
        chain = hashlib.sha256(
            b"binance-spot-l2-bridge-v1:"
            + bytes.fromhex(chain)
            + bytes.fromhex(event_digest)
        ).hexdigest()
    payload = getattr(book, "observation_payload", None)
    if not isinstance(payload, dict) or not {"bids", "asks"} <= set(payload):
        return False
    normalized_book = {
        "symbol": book.instrument,
        "last_update_id": latest_update_id,
        "bids": payload["bids"],
        "asks": payload["asks"],
    }
    normalized_digest = hashlib.sha256(json.dumps(
        normalized_book, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")).hexdigest()
    if normalized_digest != book.normalized_book_sha256:
        return False
    expected_checkpoint = hashlib.sha256(
        b"binance-spot-l2-checkpoint-v1:"
        + bytes.fromhex(chain)
        + bytes.fromhex(normalized_digest)
    ).hexdigest()
    return expected_checkpoint == book.evidence_sha256


def create_app(
    thorchain_client: ThorchainClient | None = None,
    btc_client: BinanceMarketDataClient | None = None,
    store: MarketStore | None = None,
    okx_client: OKXCopyTradingPublicClient | None = None,
    market_catalog_client: CoinGeckoMarketDataClient | None = None,
    dex_search_client: DexScreenerSearchClient | None = None,
    oidc_http_dependencies: BtcOidcHttpDependencies | None = None,
) -> FastAPI:
    """Create the API; clients and storage can be injected for deterministic tests."""
    thorchain = thorchain_client or ThorchainClient()
    bitcoin = btc_client or BinanceMarketDataClient()
    market_store = store or MarketStore()
    copy_trading_source = okx_client or OKXCopyTradingPublicClient()
    market_catalog = market_catalog_client or CoinGeckoMarketDataClient()
    dex_search = dex_search_client or DexScreenerSearchClient()
    # Process-local shared caches prevent a burst of page views from fan-out to OKX.
    leaderboard_cache: dict[tuple[Any, ...], tuple[float, Any]] = {}
    profile_cache: dict[tuple[Any, ...], tuple[float, Any]] = {}
    leaderboard_cache_lock = asyncio.Lock()
    profile_cache_lock = asyncio.Lock()

    async def cached_copy_source_value(cache, lock, key, ttl_seconds, loader):
        """Coalesce identical requests and serve explicitly marked stale data on source outages."""
        async with lock:
            now = time.monotonic()
            cached = cache.get(key)
            if cached is not None and cached[1] > now:
                return cached[2], {
                    "status": "cached",
                    "age_seconds": max(0, int(now - cached[0])),
                }
            try:
                value = await loader()
            except (httpx.HTTPError, ValueError):
                if cached is None:
                    raise
                return cached[2], {
                    "status": "stale",
                    "age_seconds": max(0, int(now - cached[0])),
                }
            fetched_at = time.monotonic()
            cache[key] = (fetched_at, fetched_at + ttl_seconds, value)
            return value, {"status": "fresh", "age_seconds": 0}

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        scheduler_tasks: list[asyncio.Task[None]] = []
        if market_store.is_sqlite:
            await market_store.initialize()
        else:
            await market_store.check_ready()
        try:
            valuation_settings = PaperValuationSettings.from_env()
            observer_settings = PaperObserverSettings.from_env()
            btc_valuation_settings = PaperBtcValuationSettings.from_env()
            if valuation_settings.enabled and observer_settings.enabled:
                raise ValueError("PAPER_VALUATION_ENABLED and PAPER_OBSERVER_ENABLED cannot both be enabled")

            active_strategy_ids = {
                settings.strategy_id
                for settings in (
                    valuation_settings,
                    observer_settings,
                    btc_valuation_settings,
                )
                if settings.enabled
            }
            configured_strategy_ids = [
                settings.strategy_id
                for settings in (
                    valuation_settings,
                    observer_settings,
                    btc_valuation_settings,
                )
                if settings.enabled
            ]
            if len(active_strategy_ids) != len(configured_strategy_ids):
                raise ValueError("Enabled paper schedulers must use distinct strategy IDs")

            if valuation_settings.enabled:
                scheduler_tasks.append(asyncio.create_task(
                    run_paper_valuation_scheduler(
                        store=market_store,
                        quote_client=market_catalog,
                        settings=valuation_settings,
                    ),
                    name="paper-valuation-scheduler",
                ))
            if observer_settings.enabled:
                scheduler_tasks.append(asyncio.create_task(
                    run_paper_observer_scheduler(
                        store=market_store,
                        quote_client=market_catalog,
                        settings=observer_settings,
                    ),
                    name="paper-observer-scheduler",
                ))
            if btc_valuation_settings.enabled:
                research_store = MarketResearchStore(market_store.sessions)
                scheduler_tasks.append(asyncio.create_task(
                    run_paper_btc_valuation_scheduler(
                        store=market_store,
                        research_store=research_store,
                        settings=btc_valuation_settings,
                    ),
                    name="paper-btc-valuation-scheduler",
                ))
            yield
        finally:
            for task in scheduler_tasks:
                task.cancel()
            if scheduler_tasks:
                await asyncio.gather(*scheduler_tasks, return_exceptions=True)
            await market_store.close()

    app = FastAPI(
        title="THORCHAIN BTC ACCUMULATOR API",
        version="0.2.0",
        description="Read-only market data API with persistent historical observations.",
        lifespan=lifespan,
    )
    # OIDC routes are absent unless a complete, explicitly enabled dependency bundle is injected.
    if oidc_http_dependencies is not None:
        app.include_router(create_btc_oidc_http_router(oidc_http_dependencies))

    async def build_portfolio_snapshot(now: datetime | None = None) -> dict[str, Any]:
        timestamp = now or datetime.now(UTC)
        config_path = os.getenv("PORTFOLIO_CONFIG_PATH", "config/portfolio.yaml")
        try:
            positions = load_portfolio_positions(config_path)
        except FileNotFoundError:
            return {
                "status": "unknown",
                "reason": "portfolio_config_not_found",
                "total_nav_usd": None,
                "coverage_complete": False,
                "new_risk_allowed": False,
            }
        except (ValueError, OSError) as exc:
            return {
                "status": "invalid",
                "reason": str(exc),
                "total_nav_usd": None,
                "coverage_complete": False,
                "new_risk_allowed": False,
            }

        quotes: dict[tuple[str, str], dict[str, Any]] = {}
        for position in positions:
            key = (position.price_source, position.reference)
            if position.price_source == "binance":
                candles = await market_store.get_btc_candles(
                    symbol=position.reference, interval="1m", limit=3
                )
                closed = [
                    candle
                    for candle in candles
                    if (
                        candle.close_time.replace(tzinfo=UTC)
                        if candle.close_time.tzinfo is None
                        else candle.close_time
                    ) <= timestamp + timedelta(seconds=1)
                ]
                if closed:
                    candle = closed[-1]
                    quotes[key] = {
                        "price_usd": candle.close,
                        "observed_at": candle.close_time,
                        "source": "Binance public market data",
                    }
            elif position.price_source == "stablecoin":
                rows = await market_store.get_latest_stablecoin_prices([position.reference])
                if rows:
                    quotes[key] = {
                        "price_usd": rows[0].price_usd,
                        "observed_at": rows[0].observed_at,
                        "source": "DeFiLlama stablecoins API",
                    }
            elif position.price_source == "thorchain_pool":
                pool_quote = await market_store.get_latest_pool_snapshot(pool=position.reference)
                if pool_quote and pool_quote.asset_price_usd is not None:
                    quotes[key] = {
                        "price_usd": pool_quote.asset_price_usd,
                        "observed_at": pool_quote.observed_at,
                        "source": "THORChain Midgard",
                    }
        return calculate_portfolio_nav(positions, quotes, now=timestamp)

    @app.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        """Process liveness only; dependency checks belong to /ready."""
        return {"status": "ok"}

    @app.get("/ready", tags=["system"])
    async def readiness() -> dict[str, str]:
        """Return ready only when the database and required schema are usable."""
        try:
            await market_store.check_ready()
        except (SQLAlchemyError, RuntimeError, OSError) as exc:
            raise HTTPException(status_code=503, detail="Database is not ready.") from exc
        return {"status": "ready", "storage": "ready"}

    @app.get("/v1/market/venue-selection/{instrument}", tags=["market-data"])
    async def venue_market_data_selection(
        instrument: str,
        base_asset: str = Query(..., min_length=1, max_length=20),
        quote_asset: str = Query(..., min_length=1, max_length=20),
        current_provider: str | None = Query(default=None, max_length=40),
    ) -> dict[str, Any]:
        """Report a fail-closed venue choice from persisted, venue-local Spot evidence.

        This is an observability/validation endpoint only; it does not switch
        execution or override the existing MarketDataQualityReport gate.
        """
        from bot.venue_market_data_failover import (
            VENUE_FAILOVER_PRIORITY,
            select_active_venue,
        )
        from bot.kraken_spot_v2_integrity import (
            kraken_spot_l2_integrity,
            kraken_spot_l2_history_integrity,
            kraken_spot_trade_integrity,
        )

        normalized = instrument.strip().upper()
        base = base_asset.strip().upper()
        quote = quote_asset.strip().upper()
        if (
            not normalized.isascii() or not normalized.isalnum()
            or not base.isascii() or not base.isalnum()
            or not quote.isascii() or not quote.isalnum()
            or base == quote
            or normalized not in {base + quote, f"{base}-{quote}", f"{base}/{quote}"}
        ):
            raise HTTPException(status_code=400, detail="Instrument/base/quote identity is invalid.")
        now = datetime.now(UTC)
        max_book_age_seconds = 15
        max_trade_ingest_age_seconds = 30
        max_coinbase_heartbeat_age_seconds = 3
        try:
            books = await market_store.get_venue_spot_l2_evidence(normalized)
            trades_by_provider = await market_store.get_venue_spot_trade_evidence(
                normalized, limit_per_provider=100,
            )
            coinbase_checkpoints = (
                await market_store.get_venue_spot_stream_checkpoints(
                    normalized, provider_id="coinbase_exchange", limit=100,
                )
                if "coinbase_exchange" in trades_by_provider else []
            )
            kraken_l2_history = (
                await market_store.get_venue_spot_l2_evidence_history(
                    normalized, provider_id="kraken_spot", limit=5001,
                )
                if any(row.provider_id == "kraken_spot" for row in books) else []
            )
        except (SQLAlchemyError, ValueError) as exc:
            raise HTTPException(status_code=503, detail="Venue evidence storage is unavailable.") from exc

        def utc(value: datetime) -> datetime:
            return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

        def digest_valid(value: Any) -> bool:
            return (
                isinstance(value, str) and len(value) == 64
                and all(character in "0123456789abcdef" for character in value)
            )

        evidence: dict[str, dict[str, dict[str, Any]]] = {}
        provider_reports: dict[str, dict[str, Any]] = {}
        book_by_provider = {row.provider_id: row for row in books}
        for provider in VENUE_FAILOVER_PRIORITY:
            book = book_by_provider.get(provider)
            trade_rows = trades_by_provider.get(provider, [])
            trade = trade_rows[-1] if trade_rows else None
            trade_sequence_valid = True
            kraken_book_history_valid = True
            if provider == "kraken_spot":
                kraken_book_history_valid = bool(
                    book is not None
                    and kraken_spot_l2_history_integrity(
                        kraken_l2_history, book, normalized, base, quote,
                        history_limit=5001,
                    )
                )
                trade_sequence_valid = bool(trade_rows)
                previous_event_time: datetime | None = None
                for row in trade_rows:
                    current_event_time = utc(row.event_time)
                    if (
                        not kraken_spot_trade_integrity(row, normalized, base, quote)
                        or previous_event_time is not None
                        and current_event_time < previous_event_time
                    ):
                        trade_sequence_valid = False
                        break
                    previous_event_time = current_event_time
            if provider == "binance":
                trade_sequence_valid = len(trade_rows) >= 2
                previous_id: int | None = None
                previous_event_time: datetime | None = None
                for row in trade_rows:
                    raw_id = row.venue_trade_id
                    if (
                        not isinstance(raw_id, str) or not raw_id.isascii()
                        or not raw_id.isdigit() or str(int(raw_id)) != raw_id
                        or row.provider_id != "binance"
                        or row.instrument != normalized
                        or row.market_type != "spot"
                        or not _binance_spot_trade_evidence_integrity(
                            row, normalized, base, quote,
                        )
                    ):
                        trade_sequence_valid = False
                        break
                    current_id = int(raw_id)
                    current_event_time = utc(row.event_time)
                    if (
                        previous_id is not None and current_id != previous_id + 1
                        or previous_event_time is not None
                        and current_event_time < previous_event_time
                    ):
                        trade_sequence_valid = False
                        break
                    previous_id = current_id
                    previous_event_time = current_event_time
            if book is None or trade is None:
                provider_reports[provider] = {
                    "status": "incomplete", "book_present": book is not None,
                    "trades_present": trade is not None,
                }
                continue
            book_age = (now - utc(book.received_at)).total_seconds()
            trade_ingest_age = (now - utc(trade.received_at)).total_seconds()
            book_integrity = (
                digest_valid(book.evidence_sha256)
                and digest_valid(book.snapshot_payload_sha256)
                and digest_valid(book.raw_payload_sha256)
                and digest_valid(book.normalized_book_sha256)
                and isinstance(book.evidence_hash_semantics, str)
                and bool(book.evidence_hash_semantics.strip())
                and isinstance(book.sequence_metadata, dict)
            )
            if book_integrity:
                if provider == "binance":
                    book_integrity = _binance_l2_checkpoint_integrity(book, digest_valid)
                elif provider == "kraken_spot":
                    book_integrity = (
                        kraken_spot_l2_integrity(book, normalized, base, quote)
                        and kraken_book_history_valid
                    )
                elif provider == "coinbase_exchange":
                    metadata = book.sequence_metadata
                    book_integrity = bool(
                        book.sequence_id is None
                        and book.sequence_semantics == "coinbase_exchange_level2_batch_no_sequence_v1"
                        and book.evidence_hash_semantics == "coinbase_exchange_spot_l2_chain_v1"
                        and metadata.get("channel") == "level2_batch"
                        and metadata.get("native_sequence_available") is False
                    )
                elif provider == "okx_spot":
                    metadata = book.sequence_metadata
                    seq_id = metadata.get("seq_id")
                    prev_seq_id = metadata.get("prev_seq_id")
                    action = metadata.get("action")
                    event_count = book.applied_event_count
                    metadata_valid = (
                        book.sequence_semantics == "okx_seq_id_prev_seq_id"
                        and book.evidence_hash_semantics == "okx_spot_l2_seqid_chain_v2"
                        and type(seq_id) is int and seq_id >= 0
                        and str(seq_id) == book.sequence_id
                        and type(prev_seq_id) is int
                        and type(event_count) is int and event_count >= 0
                        and (
                            action == "snapshot" and prev_seq_id == -1 and event_count == 0
                            or action == "update" and prev_seq_id >= 0 and event_count >= 1
                        )
                    )
                    if metadata_valid:
                        metadata_digest = hashlib.sha256(json.dumps(
                            {"seq_id": seq_id, "prev_seq_id": prev_seq_id, "action": action},
                            sort_keys=True, separators=(",", ":"),
                            ensure_ascii=False, allow_nan=False,
                        ).encode("utf-8")).hexdigest()
                        if action == "snapshot":
                            expected_book_evidence = hashlib.sha256(
                                b"okx_spot-spot-l2-snapshot-v2:"
                                + bytes.fromhex(book.snapshot_payload_sha256)
                                + bytes.fromhex(metadata_digest)
                            ).hexdigest()
                            book_integrity = (
                                book.previous_evidence_sha256 is None
                                and book.raw_payload_sha256 == book.snapshot_payload_sha256
                                and book.evidence_sha256 == expected_book_evidence
                            )
                        else:
                            expected_book_evidence = (
                                hashlib.sha256(
                                    b"okx_spot-spot-l2-update-v2:"
                                    + bytes.fromhex(book.previous_evidence_sha256)
                                    + bytes.fromhex(book.raw_payload_sha256)
                                    + bytes.fromhex(metadata_digest)
                                ).hexdigest()
                                if digest_valid(book.previous_evidence_sha256) else None
                            )
                            book_integrity = (
                                expected_book_evidence is not None
                                and book.evidence_sha256 == expected_book_evidence
                            )
                    else:
                        book_integrity = False
                elif book.applied_event_count == 0:
                    expected_book_evidence = hashlib.sha256(
                        f"{provider}-spot-l2-snapshot-v1:".encode("ascii")
                        + bytes.fromhex(book.snapshot_payload_sha256)
                    ).hexdigest()
                    book_integrity = (
                        book.previous_evidence_sha256 is None
                        and book.raw_payload_sha256 == book.snapshot_payload_sha256
                        and book.evidence_sha256 == expected_book_evidence
                    )
                else:
                    expected_book_evidence = (
                        hashlib.sha256(
                            f"{provider}-spot-l2-update-v1:".encode("ascii")
                            + bytes.fromhex(book.previous_evidence_sha256)
                            + bytes.fromhex(book.raw_payload_sha256)
                        ).hexdigest()
                        if digest_valid(book.previous_evidence_sha256) else None
                    )
                    book_integrity = (
                        expected_book_evidence is not None
                        and book.evidence_sha256 == expected_book_evidence
                    )
                if book_integrity and provider != "binance":
                    try:
                        stored_book = book.observation_payload
                        normalized_book = {
                            "instrument": book.instrument,
                            **(
                                {}
                                if provider == "coinbase_exchange"
                                else {"sequence_id": book.sequence_id}
                            ),
                            "bids": stored_book["bids"],
                            "asks": stored_book["asks"],
                        }
                        expected_normalized_book = hashlib.sha256(json.dumps(
                            normalized_book, sort_keys=True, separators=(",", ":"),
                            ensure_ascii=False, allow_nan=False,
                        ).encode("utf-8")).hexdigest()
                        book_integrity = (
                            expected_normalized_book == book.normalized_book_sha256
                        )
                    except (KeyError, TypeError, ValueError):
                        book_integrity = False
            trade_integrity = (
                digest_valid(trade.raw_payload_sha256)
                and digest_valid(trade.normalized_payload_sha256)
                and isinstance(trade.trade_payload, dict)
            )
            coinbase_checkpoint_valid = False
            if provider == "coinbase_exchange":
                try:
                    trade_sequence_valid = len(trade_rows) >= 2
                    previous_trade_id = None
                    previous_trade_event_time = None
                    for row in trade_rows:
                        raw_id = row.venue_trade_id
                        if (
                            not isinstance(raw_id, str) or not raw_id.isascii()
                            or not raw_id.isdigit() or str(int(raw_id)) != raw_id
                            or not _coinbase_exchange_spot_trade_evidence_integrity(
                                row, normalized, base, quote,
                            )
                        ):
                            trade_sequence_valid = False
                            break
                        current_trade_id = int(raw_id)
                        current_event_time = utc(row.event_time)
                        if (
                            previous_trade_id is not None
                            and current_trade_id != previous_trade_id + 1
                            or previous_trade_event_time is not None
                            and current_event_time < previous_trade_event_time
                        ):
                            trade_sequence_valid = False
                            break
                        previous_trade_id = current_trade_id
                        previous_trade_event_time = current_event_time
                    checkpoint_rows = list(reversed(coinbase_checkpoints))
                    previous_sequence = None
                    previous_digest = None
                    chain_valid = bool(checkpoint_rows)
                    for checkpoint in checkpoint_rows:
                        raw = checkpoint.heartbeat_payload
                        raw_digest = hashlib.sha256(json.dumps(
                            raw, sort_keys=True, separators=(",", ":"),
                            ensure_ascii=False, allow_nan=False,
                        ).encode("utf-8")).hexdigest()
                        canonical_checkpoint = {
                            "provider_id": "coinbase_exchange",
                            "instrument": normalized,
                            "market_type": "spot",
                            "endpoint_id": "coinbase_exchange_public_ws",
                            "sequence": checkpoint.sequence,
                            "last_trade_id": checkpoint.last_trade_id,
                            "observed_trade_id": checkpoint.observed_trade_id,
                            "cursor_confirmed": checkpoint.cursor_confirmed,
                            "received_at": utc(checkpoint.received_at).isoformat(),
                            "raw_payload_sha256": raw_digest,
                            "previous_evidence_sha256": checkpoint.previous_evidence_sha256,
                        }
                        expected_checkpoint_digest = hashlib.sha256(json.dumps(
                            canonical_checkpoint, sort_keys=True, separators=(",", ":"),
                            ensure_ascii=False,
                        ).encode("utf-8")).hexdigest()
                        chain_valid = chain_valid and (
                            checkpoint.provider_id == "coinbase_exchange"
                            and checkpoint.instrument == normalized
                            and checkpoint.market_type == "spot"
                            and checkpoint.endpoint_id == "coinbase_exchange_public_ws"
                            and raw.get("type") == "heartbeat"
                            and raw.get("product_id") == f"{base}-{quote}"
                            and raw.get("sequence") == checkpoint.sequence
                            and raw.get("last_trade_id") == checkpoint.last_trade_id
                            and raw_digest == checkpoint.raw_payload_sha256
                            and expected_checkpoint_digest == checkpoint.evidence_sha256
                            and (
                                previous_sequence is None
                                or checkpoint.sequence > previous_sequence
                            )
                            and (
                                previous_digest is None
                                or checkpoint.previous_evidence_sha256 == previous_digest
                            )
                        )
                        previous_sequence = checkpoint.sequence
                        previous_digest = checkpoint.evidence_sha256
                    latest_checkpoint = checkpoint_rows[-1] if checkpoint_rows else None
                    latest_trade_id = (
                        int(trade.venue_trade_id)
                        if isinstance(trade.venue_trade_id, str)
                        and trade.venue_trade_id.isascii()
                        and trade.venue_trade_id.isdigit()
                        else None
                    )
                    checkpoint_age = (
                        (now - utc(latest_checkpoint.received_at)).total_seconds()
                        if latest_checkpoint is not None else float("inf")
                    )
                    coinbase_checkpoint_valid = bool(
                        chain_valid and trade_sequence_valid and latest_checkpoint is not None
                        and latest_checkpoint.cursor_confirmed is True
                        and latest_checkpoint.observed_trade_id == latest_trade_id
                        and latest_checkpoint.last_trade_id == latest_trade_id
                        and latest_trade_id is not None
                        and -1 <= checkpoint_age <= max_coinbase_heartbeat_age_seconds
                    )
                except (InvalidOperation, TypeError, ValueError, AttributeError, OverflowError):
                    coinbase_checkpoint_valid = False
                trade_integrity = trade_integrity and coinbase_checkpoint_valid
            if trade_integrity:
                try:
                    price = Decimal(str(trade.price))
                    base_quantity = Decimal(str(trade.base_quantity))
                    quote_quantity = (
                        None if trade.quote_quantity is None
                        else Decimal(str(trade.quote_quantity))
                    )
                    trade_event_time = utc(trade.event_time)
                    canonical_trade = {
                        "provider_id": trade.provider_id,
                        "instrument": trade.instrument,
                        "market_type": "spot",
                        "venue_trade_id": trade.venue_trade_id,
                        "side": trade.side,
                        "price": format(price, "f"),
                        "base_quantity": format(base_quantity, "f"),
                        "quote_quantity": (
                            None if quote_quantity is None
                            else format(quote_quantity, "f")
                        ),
                        "event_time": trade_event_time.isoformat(),
                    }
                    expected_trade_digest = hashlib.sha256(json.dumps(
                        canonical_trade,
                        sort_keys=True,
                        separators=(",", ":"),
                        ensure_ascii=False,
                    ).encode("utf-8")).hexdigest()
                    trade_integrity = (
                        price.is_finite() and price > 0
                        and base_quantity.is_finite() and base_quantity > 0
                        and (
                            quote_quantity is None
                            or quote_quantity.is_finite() and quote_quantity > 0
                        )
                        and trade.side in {"buy", "sell"}
                        and isinstance(trade.venue_trade_id, str)
                        and bool(trade.venue_trade_id)
                        and expected_trade_digest == trade.normalized_payload_sha256
                    )
                    if provider in {"binance", "okx_spot", "kraken_spot"}:
                        expected_raw_digest = hashlib.sha256(json.dumps(
                            trade.trade_payload, sort_keys=True, separators=(",", ":"),
                            ensure_ascii=False, allow_nan=False,
                        ).encode("utf-8")).hexdigest()
                        trade_integrity = (
                            trade_integrity
                            and expected_raw_digest == trade.raw_payload_sha256
                        )
                    if provider == "binance":
                        trade_integrity = trade_integrity and trade_sequence_valid
                    elif provider == "kraken_spot":
                        trade_integrity = (
                            trade_integrity
                            and trade_sequence_valid
                            and kraken_spot_trade_integrity(trade, normalized, base, quote)
                        )
                    elif provider == "okx_spot":
                        raw = trade.trade_payload
                        raw_ts = raw.get("ts")
                        try:
                            raw_event_time = datetime.fromtimestamp(int(raw_ts) / 1000, tz=UTC)
                        except (TypeError, ValueError, OverflowError, OSError):
                            raw_event_time = None
                        trade_integrity = (
                            trade_integrity
                            and raw.get("instId") == f"{base}-{quote}"
                            and raw.get("tradeId") == trade.venue_trade_id
                            and raw.get("px") == format(price, "f")
                            and raw.get("sz") == format(base_quantity, "f")
                            and raw.get("side") == trade.side
                            and isinstance(raw.get("count"), str)
                            and raw["count"].isascii()
                            and raw["count"].isdigit()
                            and int(raw["count"]) >= 1
                            and raw.get("source") in {"0", "1"}
                            and raw_event_time == trade_event_time
                        )
                except (InvalidOperation, TypeError, ValueError, AttributeError):
                    trade_integrity = False
            book_fresh = -1 <= book_age <= max_book_age_seconds
            trade_event_age = (now - utc(trade.event_time)).total_seconds()
            trade_fresh = (
                -1 <= trade_ingest_age <= max_trade_ingest_age_seconds
                and (provider not in {"binance", "okx_spot", "coinbase_exchange", "kraken_spot"} or -1 <= trade_event_age <= max_trade_ingest_age_seconds)
            )
            roots_book = tuple(book.upstream_ids or ())
            roots_trade = tuple(trade.upstream_ids or ())
            evidence[provider] = {
                "book": {
                    "provider_id": book.provider_id, "instrument": book.instrument,
                    "base_asset": book.base_asset, "quote_asset": book.quote_asset,
                    "market_type": book.market_type, "source_id": book.source_id,
                    "endpoint_id": book.endpoint_id, "upstream_roots": roots_book,
                    "sequence_id": book.sequence_id,
                    "sequence_metadata": book.sequence_metadata,
                    "fresh": book_fresh, "persisted": True,
                    "integrity_valid": book_integrity,
                },
                "trades": {
                    "provider_id": trade.provider_id, "instrument": trade.instrument,
                    "base_asset": trade.base_asset, "quote_asset": trade.quote_asset,
                    "market_type": trade.market_type, "source_id": trade.source_id,
                    "endpoint_id": trade.endpoint_id, "upstream_roots": roots_trade,
                    "fresh": trade_fresh, "persisted": True,
                    "integrity_valid": trade_integrity,
                },
            }
            provider_reports[provider] = {
                "status": "eligible" if (
                    book_fresh and trade_fresh and book_integrity and trade_integrity
                ) else "degraded",
                "book_age_seconds": round(max(0.0, book_age), 3),
                "trade_ingest_age_seconds": round(max(0.0, trade_ingest_age), 3),
                "book_integrity_valid": book_integrity,
                "trade_integrity_valid": trade_integrity,
                "trade_sequence_valid": (
                    trade_sequence_valid if provider in {"binance", "coinbase_exchange", "kraken_spot"} else None
                ),
                "heartbeat_checkpoint_valid": (
                    coinbase_checkpoint_valid if provider == "coinbase_exchange" else None
                ),
                "book_received_at": utc(book.received_at).isoformat(),
                "trade_received_at": utc(trade.received_at).isoformat(),
            }

        selection = select_active_venue(
            evidence,
            instrument=normalized,
            base_asset=base,
            quote_asset=quote,
            market_type="spot",
            current_provider=current_provider,
        )
        return {
            "instrument": normalized,
            "base_asset": base,
            "quote_asset": quote,
            "market_type": "spot",
            "checked_at": now.isoformat(),
            "active_provider": selection.provider_id,
            "selection_reason": selection.reason,
            "execution_enabled": False,
            "max_book_age_seconds": max_book_age_seconds,
            "max_trade_ingest_age_seconds": max_trade_ingest_age_seconds,
            "providers": provider_reports,
        }

    @app.get("/v1/system/status", tags=["system"])
    async def system_status() -> dict[str, Any]:
        collector_status: dict[str, Any] = {"status": "unknown", "last_heartbeat_at": None, "age_seconds": None}
        stablecoin_status: dict[str, Any] = {"status": "unknown", "age_seconds": None}
        protocol_incident_status: dict[str, Any] = {"status": "unknown"}
        portfolio_status: dict[str, Any] = {"status": "unknown"}
        copy_loop_enabled = os.getenv("COPY_TRADING_LOOP", "1").strip().lower() in {"1", "true", "yes"}
        hyperliquid_configured = bool(os.getenv("HYPERLIQUID_ACCOUNTS", "").strip())
        try:
            await market_store.check_ready()
            storage_status = "ready"
            heartbeat = await market_store.get_service_heartbeat("market_collector")
            news_heartbeat = await market_store.get_service_heartbeat("news_collector")
            now = datetime.now(UTC)

            async def stream_heartbeat_report(service_name: str, max_age_seconds: int) -> dict[str, Any]:
                record = await market_store.get_service_heartbeat(service_name)
                if record is None or record.last_heartbeat_at is None:
                    return {"status": "unknown", "age_seconds": None, "future_dated": False,
                            "last_heartbeat_at": None, "last_success_at": None, "last_error": None}
                heartbeat_time = record.last_heartbeat_at
                heartbeat_time = heartbeat_time.replace(tzinfo=UTC) if heartbeat_time.tzinfo is None else heartbeat_time.astimezone(UTC)
                raw_age = (now - heartbeat_time).total_seconds()
                age = max(0, int(raw_age))
                future_dated = raw_age < -1
                status = "stale" if future_dated or raw_age > max_age_seconds else record.status
                if status not in {"healthy", "degraded", "starting", "stale"}:
                    status = "unknown"
                success_time = record.last_success_at
                if success_time is not None:
                    success_time = success_time.replace(tzinfo=UTC) if success_time.tzinfo is None else success_time.astimezone(UTC)
                return {"status": status, "age_seconds": age, "future_dated": future_dated,
                        "last_heartbeat_at": heartbeat_time.isoformat(),
                        "last_success_at": success_time.isoformat() if success_time else None,
                        "last_error": record.last_error}

            copy_loop_enabled = os.getenv("COPY_TRADING_LOOP", "1").strip().lower() in {"1", "true", "yes"}
            try:
                copy_refresh_interval = max(900, min(86400, int(os.getenv("COPY_TRADING_REFRESH_INTERVAL_SECONDS", "21600"))))
            except ValueError:
                copy_refresh_interval = 21600
            try:
                hyperliquid_refresh_interval = max(900, min(86400, int(os.getenv("HYPERLIQUID_REFRESH_INTERVAL_SECONDS", "21600"))))
            except ValueError:
                hyperliquid_refresh_interval = 21600
            if copy_loop_enabled:
                copy_heartbeat = await stream_heartbeat_report("okx_copy_trading_collector", 90)
                copy_collector_status = {
                    **copy_heartbeat, "configured": True,
                    "refresh_interval_seconds": copy_refresh_interval,
                }
            else:
                copy_collector_status = {
                    "status": "disabled", "configured": False,
                    "refresh_interval_seconds": copy_refresh_interval,
                    "age_seconds": None, "future_dated": False,
                    "last_heartbeat_at": None, "last_success_at": None, "last_error": None,
                }
            hyperliquid_configured = bool(os.getenv("HYPERLIQUID_ACCOUNTS", "").strip())
            if hyperliquid_configured:
                hyper_heartbeat = await stream_heartbeat_report("hyperliquid_collector", 90)
                hyperliquid_collector_status = {
                    **hyper_heartbeat, "configured": True,
                    "refresh_interval_seconds": hyperliquid_refresh_interval,
                }
            else:
                hyperliquid_collector_status = {
                    "status": "not_configured", "configured": False,
                    "refresh_interval_seconds": hyperliquid_refresh_interval,
                    "age_seconds": None, "future_dated": False,
                    "last_heartbeat_at": None, "last_success_at": None, "last_error": None,
                }

            orderbook_btc_heartbeat = await stream_heartbeat_report("orderbook_btcusdt", 30)
            orderbook_rune_heartbeat = await stream_heartbeat_report("orderbook_runeusdt", 30)
            aggtrade_btc_heartbeat = await stream_heartbeat_report("aggtrade_btcusdt", 30)
            aggtrade_rune_heartbeat = await stream_heartbeat_report("aggtrade_runeusdt", 30)
            recent_incidents = await market_store.get_recent_high_priority_news(hours=24, limit=30)
            protocol_incident_status = calculate_protocol_incident_status(
                recent_incidents, news_heartbeat, now=now
            )
            monitored_symbols = [
                symbol.strip().upper()
                for symbol in os.getenv(
                    "MONITORED_USD_STABLECOINS", "USDT,USDC,DAI,USDS,USDE"
                ).split(",")
                if symbol.strip()
            ]
            stablecoin_rows = await market_store.get_latest_stablecoin_prices(monitored_symbols)
            stablecoin_status = calculate_stablecoin_depeg(
                stablecoin_rows, monitored_symbols, now=now
            )
            portfolio_status = await build_portfolio_snapshot(now=now)
            btc_latest = await market_store.get_latest_btc_candle(interval="1m")
            btc_candle_history = await market_store.get_btc_candles(interval="1m", limit=5)
            btc_candle_history_quality = _btc_data_quality(
                btc_candle_history, "1m", stale_fallback=False, now=now
            )
            pool_latest = await market_store.get_latest_pool_snapshot()
            # A Binance kline's close_time is the scheduled interval boundary,
            # which is normally in the future while the current candle is open.
            # Measure source age from open_time and expose closed/open separately.
            btc_open_time = btc_latest.open_time if btc_latest else None
            if btc_open_time is not None and btc_open_time.tzinfo is None:
                btc_open_time = btc_open_time.replace(tzinfo=UTC)
            elif btc_open_time is not None:
                btc_open_time = btc_open_time.astimezone(UTC)
            btc_raw_age = (now - btc_open_time).total_seconds() if btc_open_time else None
            btc_age = max(0, int(btc_raw_age)) if btc_raw_age is not None else None
            btc_future_dated = btc_raw_age is not None and btc_raw_age < -1
            btc_close_time = btc_latest.close_time if btc_latest else None
            if btc_close_time is not None and btc_close_time.tzinfo is None:
                btc_close_time = btc_close_time.replace(tzinfo=UTC)
            elif btc_close_time is not None:
                btc_close_time = btc_close_time.astimezone(UTC)
            btc_candle_closed = btc_close_time <= now if btc_close_time else None

            pool_time = pool_latest.observed_at if pool_latest else None
            if pool_time is not None and pool_time.tzinfo is None:
                pool_time = pool_time.replace(tzinfo=UTC)
            elif pool_time is not None:
                pool_time = pool_time.astimezone(UTC)
            pool_raw_age = (now - pool_time).total_seconds() if pool_time else None
            pool_age = max(0, int(pool_raw_age)) if pool_raw_age is not None else None
            pool_future_dated = pool_raw_age is not None and pool_raw_age < -1
            orderbook_latest = await market_store.get_latest_order_book_sample("BTCUSDT")
            orderbook_rune_latest = await market_store.get_latest_order_book_sample("RUNEUSDT")
            orderbook_rune_history = await market_store.get_order_book_samples("RUNEUSDT", hours=1, limit=240)
            orderbook_rune_analysis = analyze_order_book_history(orderbook_rune_history)
            orderbook_history = await market_store.get_order_book_samples("BTCUSDT", hours=1, limit=240)
            orderbook_history_analysis = analyze_order_book_history(orderbook_history)
            aggtrade_btc_rows = await market_store.get_aggregate_trades("BTCUSDT", limit=1)
            aggtrade_rune_rows = await market_store.get_aggregate_trades("RUNEUSDT", limit=1)

            def sample_freshness(rows: list[Any], max_age_seconds: int = 30) -> dict[str, Any]:
                latest_trade = rows[-1] if rows else None
                if latest_trade is None:
                    return {"status": "unknown", "age_seconds": None, "future_dated": False, "last_observed_at": None}
                event_time = latest_trade.event_time
                event_time = event_time.replace(tzinfo=UTC) if event_time.tzinfo is None else event_time.astimezone(UTC)
                raw_age = (now - event_time).total_seconds()
                age = max(0, int(raw_age))
                future_dated = raw_age < -1
                return {"status": "stale" if future_dated or age > max_age_seconds else "healthy",
                        "age_seconds": age, "future_dated": future_dated, "last_observed_at": event_time.isoformat()}

            aggtrade_btc_sample = sample_freshness(aggtrade_btc_rows)
            aggtrade_rune_sample = sample_freshness(aggtrade_rune_rows)

            def combine_stream_status(heartbeat_status: str, sample_status: str) -> str:
                if heartbeat_status in {"stale", "degraded", "starting", "unknown"}:
                    return heartbeat_status
                if sample_status != "healthy":
                    return sample_status
                return "healthy"

            orderbook_rune_raw_age = None
            if orderbook_rune_latest is not None:
                rune_book_time = orderbook_rune_latest.observed_at.replace(tzinfo=UTC) if orderbook_rune_latest.observed_at.tzinfo is None else orderbook_rune_latest.observed_at
                orderbook_rune_raw_age = int((now - rune_book_time).total_seconds())
            orderbook_age = None
            if orderbook_latest is not None:
                orderbook_time = orderbook_latest.observed_at
                if orderbook_time.tzinfo is None:
                    orderbook_time = orderbook_time.replace(tzinfo=UTC)
                orderbook_raw_age = int((now - orderbook_time).total_seconds())
                orderbook_age = max(0, orderbook_raw_age)
            else:
                orderbook_raw_age = None
            market_data_status = {
                "orderbook_btcusdt": {
                    "status": combine_stream_status(
                        orderbook_btc_heartbeat["status"],
                        "unknown" if orderbook_latest is None else (
                            "stale" if orderbook_raw_age is None or orderbook_raw_age < -1 or orderbook_raw_age > 30
                            else "review_required" if orderbook_history_analysis.get("status") == "review_required"
                            else "warming_up" if orderbook_history_analysis.get("status") == "warming_up"
                            else "healthy" if orderbook_latest.data_status == "sequence_synchronised"
                            else "degraded"
                        ),
                    ),
                    "age_seconds": orderbook_age,
                    "liquidity_condition": orderbook_history_analysis,
                    "future_dated": orderbook_raw_age is not None and orderbook_raw_age < -1,
                    "last_observed_at": orderbook_latest.observed_at.isoformat() if orderbook_latest else None,
                    "last_update_id": orderbook_latest.last_update_id if orderbook_latest else None,
                },
                "orderbook_runeusdt": {
                    "status": combine_stream_status(
                        orderbook_rune_heartbeat["status"],
                        "unknown" if orderbook_rune_latest is None else (
                            "stale" if orderbook_rune_raw_age is None or orderbook_rune_raw_age < -1 or orderbook_rune_raw_age > 30
                            else "review_required" if orderbook_rune_analysis.get("status") == "review_required"
                            else "warming_up" if orderbook_rune_analysis.get("status") == "warming_up"
                            else "healthy" if orderbook_rune_latest.data_status == "sequence_synchronised"
                            else "degraded"
                        ),
                    ),
                    "age_seconds": max(0, orderbook_rune_raw_age) if orderbook_rune_raw_age is not None else None,
                    "future_dated": orderbook_rune_raw_age is not None and orderbook_rune_raw_age < -1,
                    "liquidity_condition": orderbook_rune_analysis,
                    "last_observed_at": orderbook_rune_latest.observed_at.isoformat() if orderbook_rune_latest else None,
                    "last_update_id": orderbook_rune_latest.last_update_id if orderbook_rune_latest else None,
                },
                "bitcoin_1m": {
                    "status": "unknown" if btc_age is None else (
                        "stale" if btc_future_dated or (btc_raw_age is not None and btc_raw_age > 180) else "healthy"
                    ),
                    "age_seconds": btc_age,
                    "future_dated": btc_future_dated,
                    "freshness_basis": "candle_open_time",
                    "last_candle_open_time": btc_open_time.isoformat() if btc_open_time else None,
                    "last_candle_close_time": btc_close_time.isoformat() if btc_close_time else None,
                    "candle_closed": btc_candle_closed,
                    "history_status": btc_candle_history_quality["continuity_status"],
                    "history_count": btc_candle_history_quality["sample_count"],
                    "history_gap_count": btc_candle_history_quality["gap_count"],
                    "history_future_dated": btc_candle_history_quality["future_dated"],
                    "last_observed_at": btc_close_time.isoformat() if btc_close_time else None,
                },
                "thorchain_pools": {
                    "status": "unknown" if pool_age is None else (
                        "stale" if pool_future_dated or (pool_raw_age is not None and pool_raw_age > 180) else "healthy"
                    ),
                    "age_seconds": pool_age,
                    "future_dated": pool_future_dated,
                    "last_observed_at": pool_time.isoformat() if pool_time else None,
                },
            }
            stream_health = {
                "orderbook_btcusdt": {
                    "status": market_data_status["orderbook_btcusdt"]["status"],
                    "heartbeat": orderbook_btc_heartbeat,
                    "sample": {
                        "status": "unknown" if orderbook_latest is None else ("stale" if orderbook_raw_age is None or orderbook_raw_age < -1 or orderbook_raw_age > 30 else "healthy" if orderbook_latest.data_status == "sequence_synchronised" else "degraded"),
                        "age_seconds": orderbook_age, "future_dated": orderbook_raw_age is not None and orderbook_raw_age < -1,
                        "last_observed_at": orderbook_latest.observed_at.isoformat() if orderbook_latest else None}},
                "orderbook_runeusdt": {
                    "status": market_data_status["orderbook_runeusdt"]["status"],
                    "heartbeat": orderbook_rune_heartbeat,
                    "sample": {
                        "status": "unknown" if orderbook_rune_latest is None else ("stale" if orderbook_rune_raw_age is None or orderbook_rune_raw_age < -1 or orderbook_rune_raw_age > 30 else "healthy" if orderbook_rune_latest.data_status == "sequence_synchronised" else "degraded"),
                        "age_seconds": max(0, orderbook_rune_raw_age) if orderbook_rune_raw_age is not None else None,
                        "future_dated": orderbook_rune_raw_age is not None and orderbook_rune_raw_age < -1,
                        "last_observed_at": orderbook_rune_latest.observed_at.isoformat() if orderbook_rune_latest else None}},
                "aggtrade_btcusdt": {
                    "status": combine_stream_status(aggtrade_btc_heartbeat["status"], aggtrade_btc_sample["status"]),
                    "heartbeat": aggtrade_btc_heartbeat, "sample": aggtrade_btc_sample},
                "aggtrade_runeusdt": {
                    "status": combine_stream_status(aggtrade_rune_heartbeat["status"], aggtrade_rune_sample["status"]),
                    "heartbeat": aggtrade_rune_heartbeat, "sample": aggtrade_rune_sample},
            }
            configured_orderbook_symbols = [
                item.strip().upper() for item in os.getenv(
                    "ORDERBOOK_SYMBOLS", "BTCUSDT,ETHUSDT,RUNEUSDT"
                ).split(",") if item.strip()
            ] or ["BTCUSDT", "ETHUSDT", "RUNEUSDT"]
            configured_trade_symbols = [
                item.strip().upper() for item in os.getenv(
                    "TRADE_FLOW_SYMBOLS", "BTCUSDT,ETHUSDT,RUNEUSDT"
                ).split(",") if item.strip()
            ] or ["BTCUSDT", "ETHUSDT", "RUNEUSDT"]

            # Report every configured stream, not just the two legacy dashboard symbols.
            # BTC/RUNE retain their richer liquidity-history reports above.
            for symbol in configured_orderbook_symbols:
                key = "orderbook_" + symbol.lower()
                if key in stream_health:
                    continue
                heartbeat_report = await stream_heartbeat_report(key, 30)
                latest = await market_store.get_latest_order_book_sample(symbol)
                if latest is None:
                    sample_report = {
                        "status": "unknown", "age_seconds": None,
                        "future_dated": False, "last_observed_at": None,
                    }
                else:
                    observed = latest.observed_at
                    observed = observed.replace(tzinfo=UTC) if observed.tzinfo is None else observed.astimezone(UTC)
                    raw_age = (now - observed).total_seconds()
                    age = max(0, int(raw_age))
                    future = raw_age < -1
                    sample_status = (
                        "stale" if future or raw_age > 30
                        else "healthy" if latest.data_status == "sequence_synchronised"
                        else "degraded"
                    )
                    sample_report = {
                        "status": sample_status, "age_seconds": age,
                        "future_dated": future, "last_observed_at": observed.isoformat(),
                    }
                stream_health[key] = {
                    "status": combine_stream_status(heartbeat_report["status"], sample_report["status"]),
                    "heartbeat": heartbeat_report, "sample": sample_report,
                }

            for symbol in configured_trade_symbols:
                key = "aggtrade_" + symbol.lower()
                if key in stream_health:
                    continue
                heartbeat_report = await stream_heartbeat_report(key, 30)
                sample_report = sample_freshness(
                    await market_store.get_aggregate_trades(symbol, limit=1)
                )
                stream_health[key] = {
                    "status": combine_stream_status(heartbeat_report["status"], sample_report["status"]),
                    "heartbeat": heartbeat_report, "sample": sample_report,
                }

            news_status: dict[str, Any] = {"status": "unknown", "age_seconds": None}
            if news_heartbeat is not None:
                news_time = news_heartbeat.last_heartbeat_at
                if news_time.tzinfo is None:
                    news_time = news_time.replace(tzinfo=UTC)
                news_raw_age = (now - news_time).total_seconds()
                news_age = max(0, int(news_raw_age))
                news_future_dated = news_raw_age < -1
                news_status = {
                    "status": "stale" if news_future_dated or news_age > 600 else news_heartbeat.status,
                    "age_seconds": news_age,
                    "future_dated": news_future_dated,
                    "last_heartbeat_at": news_time.isoformat(),
                    "last_success_at": news_heartbeat.last_success_at.isoformat() if news_heartbeat.last_success_at else None,
                    "last_error": news_heartbeat.last_error,
                }
            if heartbeat is not None:
                last_heartbeat = heartbeat.last_heartbeat_at
                if last_heartbeat.tzinfo is None:
                    last_heartbeat = last_heartbeat.replace(tzinfo=UTC)
                heartbeat_raw_age = (now - last_heartbeat).total_seconds()
                age_seconds = max(0, int(heartbeat_raw_age))
                heartbeat_future_dated = heartbeat_raw_age < -1
                collector_status = {
                    "status": "stale" if heartbeat_future_dated or heartbeat_raw_age > 180 else heartbeat.status,
                    "last_heartbeat_at": last_heartbeat.isoformat(),
                    "age_seconds": age_seconds,
                    "future_dated": heartbeat_future_dated,
                    "last_success_at": heartbeat.last_success_at.isoformat() if heartbeat.last_success_at else None,
                    "last_error": heartbeat.last_error,
                }
        except (SQLAlchemyError, RuntimeError, OSError):
            storage_status = "degraded"
        return {
            "application": "thorchain-btc-accumulator",
            "mode": "read_only_paper",
            "live_execution_enabled": False,
            "storage": storage_status,
            "collector": collector_status,
            "auxiliary_collectors": {
                "okx_copy_trading": copy_collector_status if storage_status == "ready" else {"status": "unavailable", "configured": copy_loop_enabled},
                "hyperliquid": hyperliquid_collector_status if storage_status == "ready" else {"status": "unavailable", "configured": hyperliquid_configured},
            },
            "news_collector": news_status if storage_status == "ready" else {"status": "unavailable", "age_seconds": None},
            "stablecoins": stablecoin_status if storage_status == "ready" else {"status": "unavailable", "age_seconds": None},
            "protocol_incidents": protocol_incident_status if storage_status == "ready" else {"status": "unavailable"},
            "portfolio": _public_portfolio_summary(portfolio_status) if storage_status == "ready" else {"status": "unavailable", "details_redacted": True},
            "stream_health": stream_health if storage_status == "ready" else {},
            "market_data": market_data_status if storage_status == "ready" else {
                "bitcoin_1m": {"status": "unavailable", "age_seconds": None, "last_observed_at": None},
                "thorchain_pools": {"status": "unavailable", "age_seconds": None, "last_observed_at": None},
            },
            "providers": {
                "thorchain": {"mode": "read_only", "health": "checked_on_request"},
                "bitcoin": {"mode": "read_only", "source": "Binance public market data"},
            },
        }

    def _trade_flow_payload(symbol: str, rows: list[Any], window_seconds: int, heartbeat: Any) -> dict[str, Any]:
        now = datetime.now(UTC)
        buy_volume = sum((row.quote_quantity for row in rows if row.aggressor_side == "buy"), start=__import__("decimal").Decimal("0"))
        sell_volume = sum((row.quote_quantity for row in rows if row.aggressor_side == "sell"), start=__import__("decimal").Decimal("0"))
        gap_count = 0
        for previous, current in zip(rows, rows[1:]):
            if current.aggregate_trade_id != previous.aggregate_trade_id + 1:
                gap_count += 1
        latest = rows[-1] if rows else None
        latest_time = None
        age_seconds = None
        future_dated = False
        if latest is not None:
            latest_time = latest.event_time.replace(tzinfo=UTC) if latest.event_time.tzinfo is None else latest.event_time
            raw_age = (now - latest_time).total_seconds()
            # Preserve fractional seconds: truncating 30.9 to 30 would let a
            # stale trade pass the 30-second freshness gate for almost one second.
            age_seconds = max(0.0, raw_age)
            future_dated = raw_age < -1
        trade_freshness = "unknown" if latest is None else (
            "stale" if future_dated or age_seconds is None or age_seconds > 30 else "fresh"
        )
        heartbeat_status = getattr(heartbeat, "status", None) if heartbeat is not None else None
        heartbeat_age_seconds = None
        heartbeat_future_dated = False
        if heartbeat is not None:
            heartbeat_time = getattr(heartbeat, "last_heartbeat_at", None)
            if heartbeat_time is not None:
                heartbeat_time = heartbeat_time.replace(tzinfo=UTC) if heartbeat_time.tzinfo is None else heartbeat_time.astimezone(UTC)
                heartbeat_raw_age = (now - heartbeat_time).total_seconds()
                heartbeat_age_seconds = max(0, int(heartbeat_raw_age))
                heartbeat_future_dated = heartbeat_raw_age < -1
        if heartbeat is None or heartbeat_age_seconds is None:
            freshness = "unknown"
        elif heartbeat_future_dated or heartbeat_raw_age > 30:
            freshness = "stale"
        elif heartbeat_status == "degraded":
            freshness = "degraded"
        elif heartbeat_status == "starting":
            freshness = "warming_up"
        elif heartbeat_status != "healthy":
            freshness = "unknown"
        else:
            freshness = trade_freshness
        coverage = "unknown" if not rows else (
            "incomplete" if gap_count else "contiguous_in_sample"
        )
        return {
            "symbol": symbol,
            "source": "Binance Spot aggTrade",
            "window_seconds": window_seconds,
            "trade_count": len(rows),
            "buy_aggressor_quote_volume": str(buy_volume),
            "sell_aggressor_quote_volume": str(sell_volume),
            "cvd_quote": str(buy_volume - sell_volume),
            "coverage": coverage,
            "gap_count": gap_count,
            "first_aggregate_trade_id": rows[0].aggregate_trade_id if rows else None,
            "last_aggregate_trade_id": latest.aggregate_trade_id if latest else None,
            "first_trade_time": rows[0].trade_time.isoformat() if rows else None,
            "last_trade_time": latest.trade_time.isoformat() if latest else None,
            "last_event_time": latest_time.isoformat() if latest_time else None,
            "age_seconds": age_seconds,
            "trade_freshness": trade_freshness,
            "freshness": freshness,
            "heartbeat_age_seconds": heartbeat_age_seconds,
            "heartbeat_future_dated": heartbeat_future_dated,
            "collector_heartbeat": heartbeat_status or "unknown",
            "interpretation": "Observed public trade flow only; sample continuity does not prove complete market coverage or predict price direction.",
        }

    @app.get("/v1/market/trade-flow/{symbol}", tags=["market-microstructure"])
    async def market_trade_flow(
        symbol: str,
        response: Response,
        window_seconds: int = Query(default=300, ge=60, le=3600),
        limit: int = Query(default=5000, ge=1, le=20000),
    ) -> dict[str, Any]:
        """Return read-only aggressor flow and quote CVD with explicit quality metadata."""
        normalized = symbol.upper()
        if not normalized.isalnum() or not 5 <= len(normalized) <= 20:
            raise HTTPException(status_code=400, detail="Invalid market symbol.")
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
        start = datetime.now(UTC) - timedelta(seconds=window_seconds)
        try:
            rows = await market_store.get_aggregate_trades(normalized, start=start, limit=limit)
            heartbeat = await market_store.get_service_heartbeat("aggtrade_" + normalized.lower())
            result = _trade_flow_payload(normalized, rows, window_seconds, heartbeat)
            try:
                book = await market_store.get_latest_order_book_sample(normalized)
            except (AttributeError, SQLAlchemyError):
                book = None
            if book is None:
                result["orderbook_context"] = {"status": "unknown", "observed_at": None}
            else:
                observed = book.observed_at.replace(tzinfo=UTC) if book.observed_at.tzinfo is None else book.observed_at
                book_age = max(0, int((datetime.now(UTC) - observed).total_seconds()))
                book_payload = book.payload if isinstance(book.payload, dict) else {}
                depth_quote = book_payload.get("depth_quote")
                depth_half = depth_quote.get("0.5") if isinstance(depth_quote, dict) else {}
                result["orderbook_context"] = {
                    "status": "fresh" if -1 <= (datetime.now(UTC) - observed).total_seconds() <= 30 and book.data_status == "sequence_synchronised" else "stale",
                    "observed_at": observed.isoformat(),
                    "age_seconds": book_age,
                    "spread_bps": book_payload.get("spread_bps"),
                    "depth_imbalance": (
                        book_payload.get("depth_imbalance")
                        if book_payload.get("depth_imbalance") is not None
                        else depth_half.get("imbalance") if isinstance(depth_half, dict) else None
                    ),
                    "quote_currency": book_payload.get("quote_currency"),
                    "data_status": book.data_status,
                }
            return result
        except SQLAlchemyError as exc:
            raise HTTPException(status_code=503, detail="Aggregate-trade history storage is unavailable.") from exc

    @app.get("/v1/market/flow-analytics/{symbol}", tags=["market-microstructure"])
    async def market_flow_analytics(
        symbol: str,
        response: Response,
        window_seconds: int = Query(default=3600, ge=60, le=3600),
        limit: int = Query(default=20000, ge=1, le=20000),
    ) -> dict[str, Any]:
        """Return historical flow buckets with strictly point-in-time sampled L2 context."""
        normalized = symbol.upper()
        if not normalized.isalnum() or not 5 <= len(normalized) <= 20:
            raise HTTPException(status_code=400, detail="Invalid market symbol.")
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
        now = datetime.now(UTC)
        start = now - timedelta(seconds=window_seconds)
        try:
            rows = await market_store.get_aggregate_trades(normalized, start=start, limit=limit)
            books = await market_store.get_order_book_samples(normalized, hours=2, limit=500)
            trade_heartbeat = await market_store.get_service_heartbeat("aggtrade_" + normalized.lower())
            book_heartbeat = await market_store.get_service_heartbeat("orderbook_" + normalized.lower())
            result = analyze_flow_liquidity(
                rows,
                books,
                now=now,
                bucket_seconds=60,
                max_book_age_seconds=20,
                trades_truncated=len(rows) >= limit,
            )

            trade_health = _trade_flow_payload(normalized, rows, window_seconds, trade_heartbeat)
            trade_status = trade_health["freshness"]
            if result["trade_coverage"] == "unknown" and trade_status == "fresh":
                trade_status = "unknown"
            elif result["trade_coverage"] == "incomplete" and trade_status == "fresh":
                trade_status = "degraded"

            # Provenance is derived only from persisted per-trade metadata.
            # Legacy rows without it remain usable for historical analytics,
            # but cannot qualify as execution-quality evidence.
            trade_provenance_rows = []
            trade_provenance_valid = bool(rows)
            allowed_trade_endpoints = {
                "binance_spot_ws_aggtrade", "binance_spot_rest_aggtrades"
            }
            for trade_row in rows:
                ingested = getattr(trade_row, "ingested_at", None)
                ingested = (
                    ingested.replace(tzinfo=UTC)
                    if isinstance(ingested, datetime) and ingested.tzinfo is None
                    else ingested.astimezone(UTC) if isinstance(ingested, datetime) else None
                )
                endpoint = getattr(trade_row, "endpoint_id", None)
                roots = getattr(trade_row, "upstream_roots", None)
                expected_endpoint = (
                    "binance_spot_ws_aggtrade"
                    if getattr(trade_row, "source", None) == "binance_spot_aggtrade"
                    else "binance_spot_rest_aggtrades"
                    if getattr(trade_row, "source", None) == "binance_spot_aggtrade_rest"
                    else None
                )
                provenance_identity = (
                    {
                        "source_id": getattr(trade_row, "source_id", None),
                        "provider": getattr(trade_row, "provider", None),
                        "market_type": getattr(trade_row, "market_type", None),
                        "endpoint_id": endpoint,
                        "upstream_roots": roots,
                        "ingested_at": ingested.isoformat(),
                        "payload_hash": getattr(trade_row, "payload_hash", None),
                    }
                    if ingested is not None else None
                )
                expected_provenance_hash = (
                    hashlib.sha256(json.dumps(
                        provenance_identity, sort_keys=True, separators=(",", ":"),
                        ensure_ascii=False, allow_nan=False,
                    ).encode("utf-8")).hexdigest()
                    if provenance_identity is not None else None
                )
                valid_row = (
                    getattr(trade_row, "source_id", None) == "binance_spot_aggtrade"
                    and getattr(trade_row, "provider", None) == "binance"
                    and getattr(trade_row, "market_type", None) == "spot"
                    and endpoint == expected_endpoint
                    and endpoint in allowed_trade_endpoints
                    and roots == ["binance.com"]
                    and isinstance(getattr(trade_row, "payload_hash", None), str)
                    and len(trade_row.payload_hash) == 64
                    and isinstance(getattr(trade_row, "provenance_hash", None), str)
                    and trade_row.provenance_hash == expected_provenance_hash
                    and ingested is not None
                )
                trade_provenance_valid = trade_provenance_valid and valid_row
                trade_provenance_rows.append((trade_row, ingested, endpoint))
            latest_trade_ingested_at = (
                max((item[1] for item in trade_provenance_rows if item[1] is not None), default=None)
            )
            if (
                latest_trade_ingested_at is None
                or (now - latest_trade_ingested_at).total_seconds() < -1
                or (now - latest_trade_ingested_at).total_seconds() > 30
            ):
                trade_provenance_valid = False
            trade_window_hash = None
            if trade_provenance_valid:
                trade_window_payload = [
                    {
                        "symbol": row.symbol,
                        "aggregate_trade_id": row.aggregate_trade_id,
                        "payload_hash": row.payload_hash,
                        "endpoint_id": endpoint,
                    }
                    for row, _, endpoint in trade_provenance_rows
                ]
                trade_window_hash = hashlib.sha256(json.dumps(
                    trade_window_payload, sort_keys=True, separators=(",", ":"), allow_nan=False
                ).encode("utf-8")).hexdigest()

            def heartbeat_health(record: Any) -> dict[str, Any]:
                if record is None or record.last_heartbeat_at is None:
                    return {"status": "unknown", "age_seconds": None, "future_dated": False}
                heartbeat_time = record.last_heartbeat_at
                heartbeat_time = heartbeat_time.replace(tzinfo=UTC) if heartbeat_time.tzinfo is None else heartbeat_time.astimezone(UTC)
                raw_age = (now - heartbeat_time).total_seconds()
                age = max(0, int(raw_age))
                future = raw_age < -1
                status = "stale" if future or raw_age > 30 else record.status
                if status not in {"healthy", "degraded", "starting", "stale"}:
                    status = "unknown"
                return {"status": status, "age_seconds": age, "future_dated": future}

            book_heartbeat_health = heartbeat_health(book_heartbeat)
            latest_book = books[-1] if books else None
            if latest_book is None:
                book_sample_health = {
                    "status": "unknown", "age_seconds": None, "last_observed_at": None,
                    "symbol": normalized, "venue": "binance", "source": "binance_spot_diff_depth",
                    "best_bid": None, "best_ask": None, "quote_currency": None,
                    "exchange_event_time": None,
                }
            else:
                sample_time = latest_book.observed_at
                sample_time = sample_time.replace(tzinfo=UTC) if sample_time.tzinfo is None else sample_time.astimezone(UTC)
                sample_age = (now - sample_time).total_seconds()
                levels = latest_book.payload if isinstance(latest_book.payload, dict) else {}
                provenance = levels.get("evidence_provenance")
                provenance = provenance if isinstance(provenance, dict) else {}
                payload_without_provenance = {
                    key: value for key, value in levels.items() if key != "evidence_provenance"
                }
                try:
                    canonical_payload = json.dumps(
                        payload_without_provenance, sort_keys=True, separators=(",", ":"),
                        ensure_ascii=False, allow_nan=False,
                    ).encode("utf-8")
                    payload_hash_valid = (
                        isinstance(provenance.get("payload_sha256"), str)
                        and len(provenance["payload_sha256"]) == 64
                        and hashlib.sha256(canonical_payload).hexdigest() == provenance["payload_sha256"]
                    )
                except (TypeError, ValueError):
                    payload_hash_valid = False
                received_at_raw = provenance.get("received_at")
                received_at = None
                if isinstance(received_at_raw, str):
                    try:
                        parsed_received_at = datetime.fromisoformat(received_at_raw.replace("Z", "+00:00"))
                        if parsed_received_at.tzinfo is not None and parsed_received_at.utcoffset() is not None:
                            received_at = parsed_received_at.astimezone(UTC)
                    except ValueError:
                        received_at = None
                provenance_without_hash = {
                    key: value for key, value in provenance.items() if key != "provenance_sha256"
                }
                try:
                    canonical_provenance = json.dumps(
                        provenance_without_hash, sort_keys=True, separators=(",", ":"),
                        ensure_ascii=False, allow_nan=False,
                    ).encode("utf-8")
                    provenance_hash_valid = (
                        isinstance(provenance.get("provenance_sha256"), str)
                        and hashlib.sha256(canonical_provenance).hexdigest()
                        == provenance["provenance_sha256"]
                    )
                except (TypeError, ValueError):
                    provenance_hash_valid = False
                provenance_valid = (
                    provenance_hash_valid
                    and provenance.get("schema_version") == 1
                    and provenance.get("source_id") == "binance_spot_l2"
                    and provenance.get("provider") == "binance"
                    and provenance.get("venue") == "binance"
                    and provenance.get("market_type") == "spot"
                    and provenance.get("instrument") == normalized
                    and provenance.get("quote_currency") == levels.get("quote_currency")
                    and provenance.get("endpoint_id") == "binance_spot_ws_diff_depth+rest_depth_snapshot"
                    and provenance.get("upstream_roots") == ["binance.com"]
                    and provenance.get("sequence_id") == str(latest_book.last_update_id)
                    and provenance.get("observed_at") == latest_book.observed_at.isoformat()
                    and received_at is not None
                    and -1 <= (now - received_at).total_seconds() <= 30
                    and payload_hash_valid
                )
                sample_status = (
                    "stale" if sample_age < -1 or sample_age > 30
                    else "healthy" if latest_book.data_status == "sequence_synchronised" and provenance_valid
                    else "degraded"
                )
                # Persisted order-book samples store normalized top-of-book fields,
                # not the raw bid/ask level arrays.
                best_bid = levels.get("best_bid")
                best_ask = levels.get("best_ask")
                quote_currency = levels.get("quote_currency")
                exchange_time_ms = levels.get("last_exchange_event_time_ms")
                exchange_event_time = None
                if isinstance(exchange_time_ms, int) and not isinstance(exchange_time_ms, bool) and exchange_time_ms > 0:
                    try:
                        exchange_event_time = datetime.fromtimestamp(exchange_time_ms / 1000, UTC).isoformat()
                    except (OverflowError, OSError, ValueError):
                        exchange_event_time = None
                book_sample_health = {
                    "status": sample_status,
                    "age_seconds": round(max(0, sample_age), 3),
                    "last_observed_at": sample_time.isoformat(),
                    "symbol": normalized,
                    "venue": provenance.get("venue") if provenance_valid else None,
                    "provider": provenance.get("provider") if provenance_valid else None,
                    "source_id": provenance.get("source_id") if provenance_valid else None,
                    "source": "binance_spot_diff_depth" if provenance_valid else None,
                    "market_type": provenance.get("market_type") if provenance_valid else None,
                    "endpoint_id": provenance.get("endpoint_id") if provenance_valid else None,
                    "upstream_roots": provenance.get("upstream_roots") if provenance_valid else None,
                    "payload_sha256": provenance.get("payload_sha256") if provenance_valid else None,
                    "provenance_sha256": provenance.get("provenance_sha256") if provenance_valid else None,
                    "sequence_id": provenance.get("sequence_id") if provenance_valid else None,
                    "received_at": provenance.get("received_at") if provenance_valid else None,
                    "provenance_valid": provenance_valid,
                    "best_bid": str(best_bid) if best_bid is not None else None,
                    "best_ask": str(best_ask) if best_ask is not None else None,
                    "quote_currency": quote_currency,
                    "last_update_id": latest_book.last_update_id if type(latest_book.last_update_id) is int and latest_book.last_update_id >= 0 else None,
                    "exchange_event_time": exchange_event_time,
                }
            book_status = book_heartbeat_health["status"]
            if book_status == "healthy":
                book_status = book_sample_health["status"]

            result["source_health"] = {
                "aggregate_trades": {
                    "status": trade_status,
                    "collector_heartbeat": trade_health["collector_heartbeat"],
                    "heartbeat_age_seconds": trade_health["heartbeat_age_seconds"],
                    "heartbeat_future_dated": trade_health["heartbeat_future_dated"],
                    "trade_freshness": trade_health["trade_freshness"],
                    "trade_age_seconds": trade_health["age_seconds"],
                    "last_trade_time": trade_health["last_trade_time"],
                    "coverage": result["trade_coverage"],
                    "source_id": "binance_spot_aggtrade" if trade_provenance_valid else None,
                    "provider": "binance" if trade_provenance_valid else None,
                    "market_type": "spot" if trade_provenance_valid else None,
                    "endpoint_ids": sorted({item[2] for item in trade_provenance_rows}) if trade_provenance_valid else None,
                    "upstream_roots": ["binance.com"] if trade_provenance_valid else None,
                    "payload_sha256": trade_window_hash,
                    "ingested_at": latest_trade_ingested_at.isoformat() if trade_provenance_valid else None,
                    "provenance_valid": trade_provenance_valid,
                    "gap_count": result["trade_id_gap_count"],
                    "duplicate_trade_id_count": result["duplicate_trade_id_count"],
                    "trades_truncated": result["trades_truncated"],
                },
                "orderbook": {
                    "status": book_status,
                    "collector_heartbeat": book_heartbeat_health["status"],
                    "heartbeat_age_seconds": book_heartbeat_health["age_seconds"],
                    "heartbeat_future_dated": book_heartbeat_health["future_dated"],
                    "sample": book_sample_health,
                },
                "note": "Freshness and collector liveness are separate from in-sample continuity; this report is observational and never authorizes execution.",
            }
        except SQLAlchemyError as exc:
            raise HTTPException(status_code=503, detail="Market flow history storage is unavailable.") from exc
        return {
            "symbol": normalized,
            "source": "Binance Spot aggTrade + sampled sequence-synchronised diff-depth",
            "window_seconds": window_seconds,
            "data": result,
        }

    @app.get("/v1/market/trades/{symbol}", tags=["market-microstructure"])
    async def market_trades(
        symbol: str,
        response: Response,
        window_seconds: int = Query(default=300, ge=60, le=3600),
        limit: int = Query(default=500, ge=1, le=2000),
    ) -> dict[str, Any]:
        """Return bounded, chronological normalized public aggregate trades."""
        normalized = symbol.upper()
        if not normalized.isalnum() or not 5 <= len(normalized) <= 20:
            raise HTTPException(status_code=400, detail="Invalid market symbol.")
        response.headers["Cache-Control"] = "no-store"
        response.headers["Pragma"] = "no-cache"
        start = datetime.now(UTC) - timedelta(seconds=window_seconds)
        try:
            rows = await market_store.get_aggregate_trades(normalized, start=start, limit=limit)
        except SQLAlchemyError as exc:
            raise HTTPException(status_code=503, detail="Aggregate-trade history storage is unavailable.") from exc
        return {
            "symbol": normalized,
            "source": "Binance Spot aggTrade",
            "window_seconds": window_seconds,
            "count": len(rows),
            "data": [
                {
                    "aggregate_trade_id": row.aggregate_trade_id,
                    "price": str(row.price),
                    "quantity": str(row.quantity),
                    "quote_quantity": str(row.quote_quantity),
                    "aggressor_side": row.aggressor_side,
                    "trade_time": row.trade_time.isoformat(),
                    "event_time": row.event_time.isoformat(),
                }
                for row in rows
            ],
        }

    @app.get("/v1/market/orderbook/{symbol}", tags=["market-liquidity"])
    async def market_orderbook(symbol: str, limit: int = Query(default=1000, ge=5, le=5000)) -> dict[str, Any]:
        """Return point-in-time public order-book depth analytics; no execution is performed."""
        normalized = symbol.upper()
        if not normalized.isalnum() or len(normalized) > 20:
            raise HTTPException(status_code=400, detail="Invalid market symbol.")
        if limit not in {5, 10, 20, 50, 100, 500, 1000, 5000}:
            raise HTTPException(status_code=400, detail="Unsupported order-book depth limit.")
        try:
            latest = await market_store.get_latest_order_book_sample(normalized)
            if latest is not None:
                observed_at = latest.observed_at.replace(tzinfo=UTC) if latest.observed_at.tzinfo is None else latest.observed_at
                raw_age = int((datetime.now(UTC) - observed_at).total_seconds())
                age = max(0, raw_age)
                payload = dict(latest.payload)
                payload["age_seconds"] = age
                payload["future_dated"] = raw_age < -1
                payload["data_status"] = (
                    "sequence_synchronised" if -1 <= raw_age <= 30 and latest.data_status == "sequence_synchronised"
                    else "stale"
                )
                payload["stale"] = payload["data_status"] == "stale"
                payload["max_age_seconds"] = 30
                history_rows = await market_store.get_order_book_samples(normalized, hours=1, limit=240)
                payload["liquidity_history_analysis"] = analyze_order_book_history(history_rows)
                return payload
            snapshot = await bitcoin.get_order_book(normalized, limit=limit)
            result = analyze_order_book(
                snapshot,
                symbol=normalized,
                observed_at=datetime.now(UTC).isoformat(),
            )
            result["age_seconds"] = 0
            result["stale"] = False
            result["live_stream_status"] = "not_yet_synchronised"
            return result
        except (httpx.HTTPError, SQLAlchemyError, OSError, ValueError) as exc:
            raise HTTPException(
                status_code=503,
                detail="Order-book data is unavailable or invalid; liquidity status is unknown.",
            ) from exc

    @app.get("/v1/market/orderbook/{symbol}/history", tags=["market-liquidity"])
    async def market_orderbook_history(
        symbol: str,
        hours: int = Query(default=24, ge=1, le=720),
        limit: int = Query(default=2000, ge=1, le=20000),
        before: datetime | None = Query(default=None),
        window_start: datetime | None = Query(default=None),
    ) -> dict[str, Any]:
        """Return a chronological page pinned to the first page's time window."""
        normalized = symbol.upper()
        if not normalized.isalnum() or len(normalized) > 20:
            raise HTTPException(status_code=400, detail="Invalid market symbol.")
        if before is not None:
            if before.tzinfo is None or before.utcoffset() is None:
                raise HTTPException(status_code=422, detail="The before cursor must include a timezone.")
            before = before.astimezone(UTC)
        if window_start is not None:
            if window_start.tzinfo is None or window_start.utcoffset() is None:
                raise HTTPException(status_code=422, detail="The window_start must include a timezone.")
            window_start = window_start.astimezone(UTC)
            if window_start > datetime.now(UTC):
                raise HTTPException(status_code=422, detail="The window_start cannot be in the future.")
        else:
            window_start = datetime.now(UTC) - timedelta(hours=hours)
        try:
            rows = await market_store.get_order_book_samples(
                normalized,
                hours=hours,
                limit=limit + 1,
                **({"before": before} if before is not None else {}),
                window_start=window_start,
            )
            truncated = len(rows) > limit
            # Storage returns ascending rows from the newest bounded window. Keep the
            # newest requested page; its first timestamp is the strict next-page cursor.
            rows = rows[-limit:] if truncated else rows
            next_before = rows[0].observed_at.isoformat() if truncated and rows else None
            analysis_rows = await market_store.get_order_book_samples(normalized, hours=min(hours, 1), limit=240)
        except SQLAlchemyError as exc:
            raise HTTPException(status_code=503, detail="Order-book history storage is unavailable.") from exc
        return {
            "symbol": normalized,
            "count": len(rows),
            "limit": limit,
            "truncated": truncated,
            "next_before": next_before,
            "window_start": window_start.isoformat(),
            "hours": hours,
            "source": "Binance Spot diff-depth WebSocket + REST snapshot bridge",
            "data": [
                {
                    "observed_at": row.observed_at.isoformat(),
                    "last_update_id": row.last_update_id,
                    "data_status": row.data_status,
                    "spread_bps": row.payload.get("spread_bps"),
                    "depth_quote": row.payload.get("depth_quote"),
                    "quote_currency": row.payload.get("quote_currency"),
                    "visible_large_orders": row.payload.get("visible_large_orders", []),
                }
                for row in rows
            ],
            "liquidity_analysis": analyze_order_book_history(analysis_rows),
            "retention_days": 30,
        }

    @app.get("/v1/protection/portfolio", tags=["capital-protection"])
    async def protection_portfolio() -> dict[str, Any]:
        """Return a read-only portfolio NAV only when all configured quotes are fresh."""
        try:
            await market_store.check_ready()
            return _public_portfolio_summary(await build_portfolio_snapshot())
        except (SQLAlchemyError, RuntimeError, OSError) as exc:
            raise HTTPException(
                status_code=503, detail="Portfolio valuation storage is unavailable."
            ) from exc

    @app.get("/v1/protection/inputs", tags=["capital-protection"])
    async def protection_inputs() -> dict[str, Any]:
        """Expose a fail-closed, versioned view of available protection inputs."""
        now = datetime.now(UTC)
        try:
            await market_store.check_ready()
            btc_history = await market_store.get_btc_candles(interval="1m", limit=8)
            btc_closed = [
                candle
                for candle in btc_history
                if (
                    candle.close_time.replace(tzinfo=UTC)
                    if candle.close_time.tzinfo is None
                    else candle.close_time
                ) <= now + timedelta(seconds=1)
            ]
            btc = btc_closed[-1] if btc_closed else None
            pool = await market_store.get_latest_pool_snapshot(pool="BTC.BTC")
            pool_history = await market_store.get_pool_snapshots("BTC.BTC", limit=2) if pool else []
            orderbook_latest = await market_store.get_latest_order_book_sample("BTCUSDT")
            orderbook_history = await market_store.get_order_book_samples("BTCUSDT", hours=1, limit=240)
            orderbook_history_analysis = analyze_order_book_history(orderbook_history)
            collector = await market_store.get_service_heartbeat("market_collector")
            news_heartbeat = await market_store.get_service_heartbeat("news_collector")
            recent_incidents = await market_store.get_recent_high_priority_news(hours=24, limit=30)
            incident_metrics = calculate_protocol_incident_status(
                recent_incidents, news_heartbeat, now=now
            )
            expected_stablecoins = [
                symbol.strip().upper()
                for symbol in os.getenv(
                    "MONITORED_USD_STABLECOINS", "USDT,USDC,DAI,USDS,USDE"
                ).split(",")
                if symbol.strip()
            ]
            stablecoin_rows = await market_store.get_latest_stablecoin_prices(expected_stablecoins)

            btc_state = _protection_source_state(btc.close_time if btc else None, now, 180)
            pool_state = _protection_source_state(pool.observed_at if pool else None, now, 180)
            btc_metrics = calculate_btc_risk_metrics(btc_history, now=now)
            liquidity_metrics = calculate_pool_liquidity_change(pool_history, now=now)
            oracle_metrics = calculate_oracle_divergence(
                btc.close if btc else None,
                pool.asset_price_usd if pool else None,
            )
            stablecoin_metrics = calculate_stablecoin_depeg(
                stablecoin_rows,
                expected_stablecoins,
                now=now,
            )
            if orderbook_latest is None:
                orderbook_metrics = {"status": "unknown", "reason": "no_sequence_synchronised_order_book_sample"}
            else:
                book_time = orderbook_latest.observed_at.replace(tzinfo=UTC) if orderbook_latest.observed_at.tzinfo is None else orderbook_latest.observed_at
                book_raw_age = int((now - book_time).total_seconds())
                book_age = max(0, book_raw_age)
                if book_raw_age < -1 or book_raw_age > 30 or orderbook_latest.data_status != "sequence_synchronised":
                    orderbook_metrics = {
                        "status": "stale" if book_raw_age < -1 or book_raw_age > 30 else "degraded",
                        "reason": "order_book_sample_stale_or_not_sequence_synchronised",
                        "age_seconds": book_age,
                    }
                else:
                    book_payload = orderbook_latest.payload
                    depth_half = book_payload.get("depth_quote", {}).get("0.5", {})
                    sell_10k = book_payload.get("simulated_execution", {}).get("10000", {}).get("sell", {})
                    orderbook_metrics = {
                        "status": "healthy",
                        "symbol": "BTCUSDT",
                        "age_seconds": book_age,
                        "spread_bps": book_payload.get("spread_bps"),
                        "quote_currency": book_payload.get("quote_currency"),
                        "bid_depth_0_5pct_quote": depth_half.get("bid_quote"),
                        "ask_depth_0_5pct_quote": depth_half.get("ask_quote"),
                        "depth_imbalance_0_5pct": depth_half.get("imbalance"),
                        "simulated_10k_sell_slippage_pct": sell_10k.get("estimated_slippage_pct"),
                        "simulated_10k_sell_fill_ratio_pct": sell_10k.get("fill_ratio_pct"),
                        "last_update_id": orderbook_latest.last_update_id,
                        "sequence_status": "synchronised",
                        "thresholds_calibrated": False,
                        "liquidity_history_analysis": orderbook_history_analysis,
                    }
                    if orderbook_history_analysis.get("status") == "review_required":
                        orderbook_metrics["status"] = "review_required"
                    elif orderbook_history_analysis.get("status") == "warming_up":
                        orderbook_metrics["status"] = "warming_up"
            portfolio_metrics = await build_portfolio_snapshot(now=now)
            if btc_state["status"] != "healthy" or pool_state["status"] != "healthy":
                source_statuses = {btc_state["status"], pool_state["status"]}
                oracle_status = "unknown" if "unknown" in source_statuses else "stale"
                oracle_metrics = {
                    "status": oracle_status,
                    "reason": "one_or_both_price_sources_not_fresh",
                    "reference_price_usd": float(btc.close) if btc else None,
                    "pool_price_usd": float(pool.asset_price_usd) if pool and pool.asset_price_usd else None,
                }
            if collector is None:
                collector_state = _protection_source_state(None, now, 180)
            else:
                collector_state = _protection_source_state(collector.last_heartbeat_at, now, 180)
                if collector_state["status"] == "healthy":
                    collector_state["status"] = collector.status
            inputs = {
                "bitcoin_1m": {**btc_state, "source": "Binance public market data"},
                "thorchain_pool": {**pool_state, "source": "THORChain Midgard"},
                "market_collector": {**collector_state, "source": "service heartbeat"},
                "btc_realized_volatility_and_5m_move": {
                    **btc_metrics, "source": "Binance BTCUSDT 1m candles"
                },
                "pool_liquidity_change": {
                    **liquidity_metrics, "source": "THORChain Midgard pool snapshots"
                },
                "btc_pool_price_divergence": {
                    **oracle_metrics,
                    "source": "Midgard BTC.BTC pool vs Binance BTCUSDT",
                },
                "stablecoin_depeg": stablecoin_metrics,
                "centralized_order_book_liquidity": orderbook_metrics,
                "protocol_incidents": incident_metrics,
                "portfolio_exposure_and_nav": portfolio_metrics,
            }
        except (SQLAlchemyError, RuntimeError, OSError) as exc:
            raise HTTPException(status_code=503, detail="Protection input storage is unavailable.") from exc

        missing = [
            "stablecoin_reserve_and_redemption_status",
        ]
        if inputs["centralized_order_book_liquidity"]["status"] != "healthy":
            missing.append("sequence_synchronised_centralized_order_book_depth_and_exit_cost")
        if inputs["btc_realized_volatility_and_5m_move"]["status"] != "healthy":
            missing.append("realized_volatility_and_5m_btc_move")
        if inputs["pool_liquidity_change"]["status"] != "healthy":
            missing.append("pool_liquidity_change_over_time")
        if inputs["btc_pool_price_divergence"]["status"] in {"unknown", "invalid"}:
            missing.append("oracle_divergence")
        if inputs["stablecoin_depeg"]["status"] in {"unknown", "invalid"}:
            missing.append("stablecoin_depeg_status")
        if inputs["protocol_incidents"]["status"] in {"unknown", "stale", "degraded"}:
            missing.append("protocol_incident_status")
        if inputs["portfolio_exposure_and_nav"]["status"] in {"unknown", "invalid"}:
            missing.append("portfolio_exposure_and_nav")
        snapshot = build_risk_snapshot(inputs=inputs, missing_inputs=missing, generated_at=now)
        try:
            event_id = await market_store.record_protection_snapshot(snapshot)
        except (SQLAlchemyError, RuntimeError, OSError, ValueError) as exc:
            raise HTTPException(status_code=503, detail="Protection audit storage is unavailable.") from exc
        return {
            **_redact_protection_payload(snapshot),
            "audit_event_id": event_id,
        }

    @app.get("/v1/protection/events", tags=["capital-protection"])
    async def protection_events(
        limit: int = Query(default=50, ge=1, le=200),
    ) -> dict[str, Any]:
        """Return persisted protection input snapshots for audit and review."""
        try:
            events = await market_store.get_protection_events(limit=limit)
        except (SQLAlchemyError, RuntimeError, OSError) as exc:
            raise HTTPException(status_code=503, detail="Protection audit storage is unavailable.") from exc
        public_events = []
        for event in events:
            payload = _redact_protection_payload(event.payload)
            public_events.append({
                "id": event.id,
                "event_type": event.event_type,
                "schema_version": event.schema_version,
                "state": event.state,
                "generated_at": event.generated_at.isoformat(),
                "snapshot_hash": event.snapshot_hash,
                "payload": payload,
            })
        return {"count": len(public_events), "data": public_events}

    @app.get("/v1/news/latest", tags=["news"])
    async def latest_news(
        limit: int = Query(default=100, ge=1, le=500),
        severity: str | None = Query(default=None, min_length=3, max_length=30),
        tag: str | None = Query(default=None, min_length=2, max_length=24),
    ) -> dict[str, Any]:
        try:
            items = await market_store.get_news_items(limit=limit, severity=severity, tag=tag)
        except (SQLAlchemyError, RuntimeError, OSError) as exc:
            raise HTTPException(status_code=503, detail="News storage is unavailable.") from exc
        return {
            "count": len(items),
            "filters": {"severity": severity, "tag": tag.upper() if tag else None},
            "data": [
                {
                    "source_id": item.source_id,
                    "source_name": item.source_name,
                    "source_type": item.source_type,
                    "trust_tier": item.trust_tier,
                    "title": item.title,
                    "url": item.url,
                    "summary": item.summary,
                    "published_at": item.published_at.isoformat() if item.published_at else None,
                    "fetched_at": item.fetched_at.isoformat(),
                    "timestamp_quality": item.timestamp_quality,
                    "tags": [tag for tag in item.tags.strip("|").split("|") if tag],
                    "severity": item.severity,
                    "impact_score": item.impact_score,
                    "alerted": item.alerted_at is not None,
                }
                for item in items
            ],
        }

    @app.get("/v1/news/sources", tags=["news"])
    async def news_source_health(
        limit: int = Query(default=100, ge=1, le=200),
    ) -> dict[str, Any]:
        try:
            sources = await market_store.get_news_source_health(limit=limit)
        except (SQLAlchemyError, RuntimeError, OSError, ValueError) as exc:
            raise HTTPException(status_code=503, detail="News source health is unavailable.") from exc
        try:
            stale_after = int(os.getenv("NEWS_SOURCE_STALE_AFTER_SECONDS", "900"))
        except (TypeError, ValueError):
            stale_after = 900
        stale_after = min(max(stale_after, 60), 86400)
        now = datetime.now(UTC)

        def normalize_utc(value: datetime | None) -> datetime | None:
            if value is None:
                return None
            return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)

        data = []
        for source in sources:
            last_success = normalize_utc(source.last_success_at)
            last_attempt = normalize_utc(source.last_attempt_at)
            last_error = normalize_utc(source.last_error_at)
            latest_published = normalize_utc(source.latest_published_at)
            future_dated = bool(last_success and last_success > now + timedelta(seconds=30))
            age_seconds = (
                max(0, int((now - last_success).total_seconds()))
                if last_success is not None else None
            )
            if future_dated or source.last_status != "healthy":
                availability = "degraded"
            elif last_success is None:
                availability = "unknown"
            elif age_seconds is not None and age_seconds > stale_after:
                availability = "stale"
            else:
                availability = "healthy"
            data.append({
                "source_id": source.source_id,
                "source_name": source.source_name,
                "source_type": source.source_type,
                "trust_tier": source.trust_tier,
                "last_status": source.last_status,
                "availability": availability,
                "last_attempt_at": last_attempt.isoformat() if last_attempt else None,
                "last_success_at": last_success.isoformat() if last_success else None,
                "last_error_at": last_error.isoformat() if last_error else None,
                "last_success_age_seconds": age_seconds,
                "stale_after_seconds": stale_after,
                "future_dated_success": future_dated,
                "last_http_status": source.last_http_status,
                "last_success_item_count": source.last_success_item_count,
                "latest_published_at": latest_published.isoformat() if latest_published else None,
                "last_error_code": source.last_error_code,
            })
        return {"count": len(data), "stale_after_seconds": stale_after, "data": data}

    @app.get("/v1/thorchain/pools", tags=["thorchain"])
    async def thorchain_pools(
        status: str = Query(default="available", min_length=1, max_length=32),
    ) -> dict[str, Any]:
        try:
            pools = await thorchain.get_pools(status=status)
            await market_store.save_pool_snapshots(pools)
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(
                status_code=503,
                detail="THORChain data provider is temporarily unavailable.",
            ) from exc
        return {
            "source": "THORChain Midgard",
            "status_filter": status,
            "count": len(pools),
            "data": pools,
            "persisted": True,
        }

    @app.get("/v1/research/btc/history", tags=["historical-research"])
    async def btc_historical_research(
        days: int = Query(default=365, ge=30, le=365),
        horizons: str = Query(default="1,7,30", min_length=1, max_length=30),
    ) -> dict[str, Any]:
        """Analyze cached, fully closed daily BTC candles; never fetches live data or changes risk policy."""
        try:
            selected_horizons = sorted({int(value.strip()) for value in horizons.split(",")})
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Horizons must be comma-separated integers.") from exc
        if not selected_horizons or any(value < 1 or value > 90 for value in selected_horizons):
            raise HTTPException(status_code=422, detail="Horizons must be between 1 and 90 observations.")
        now = datetime.now(UTC)
        try:
            cached = await market_store.get_btc_candles(
                symbol="BTCUSDT", interval="1d", limit=min(days + max(selected_horizons) + 1, 500)
            )
        except SQLAlchemyError as exc:
            raise HTTPException(status_code=503, detail="Historical research storage is unavailable.") from exc
        closed = []
        for candle in cached:
            close_time = candle.close_time.replace(tzinfo=UTC) if candle.close_time.tzinfo is None else candle.close_time
            if close_time <= now:
                closed.append(candle)
        cutoff = now - timedelta(days=days)
        selected = [
            candle for candle in closed
            if (candle.open_time.replace(tzinfo=UTC) if candle.open_time.tzinfo is None else candle.open_time) >= cutoff
        ]
        observations = [
            {"timestamp": item.close_time, "close": item.close}
            for item in selected
        ]
        report = analyze_price_history(
            observations,
            horizons=tuple(selected_horizons),
            expected_interval_seconds=86400,
            min_calibration_samples=100,
        )
        gap_count = sum(
            1 for previous, current in zip(selected, selected[1:])
            if (
                (current.open_time.replace(tzinfo=UTC) if current.open_time.tzinfo is None else current.open_time)
                - (previous.open_time.replace(tzinfo=UTC) if previous.open_time.tzinfo is None else previous.open_time)
            ).total_seconds() != 86400
        )
        last_close = selected[-1].close_time if selected else None
        if last_close is not None and last_close.tzinfo is None:
            last_close = last_close.replace(tzinfo=UTC)
        age_seconds = max(0, int((now - last_close).total_seconds())) if last_close else None
        stale = age_seconds is not None and age_seconds > 216000
        quality_status = (
            "no_data" if not selected else
            "stale" if stale else
            "gaps_detected" if gap_count else
            "checked"
        )
        report["requested_days"] = days
        report["source"] = "Binance Spot public market data · local database cache"
        report["interval"] = "1d"
        report["live_threshold_updated"] = False
        report["data_quality"] = {
            "status": quality_status,
            "candle_count": len(selected),
            "gap_count": gap_count,
            "stale": stale,
            "age_seconds": age_seconds,
            "first_candle_at": selected[0].open_time.isoformat() if selected else None,
            "last_candle_at": selected[-1].close_time.isoformat() if selected else None,
            "only_closed_candles": True,
        }
        report["notice"] = "Research only. Does not update live thresholds or authorize execution."
        return report

    @app.get("/v1/market/btc/candles", tags=["market-data"])
    async def btc_candles(
        interval: str = Query(default="1d", min_length=2, max_length=3),
        limit: int = Query(default=365, ge=1, le=1000),
    ) -> dict[str, Any]:
        try:
            fresh = await bitcoin.get_klines(interval=interval, limit=limit)
            await market_store.save_btc_candles(fresh)
            candles = await market_store.get_btc_candles(interval=interval, limit=limit)
            stale = False
        except (httpx.HTTPError, ValueError) as exc:
            candles = await market_store.get_btc_candles(interval=interval, limit=limit)
            if not candles:
                raise HTTPException(
                    status_code=503,
                    detail="BTC market-data provider is unavailable and no cached candles exist.",
                ) from exc
            stale = True
        return {
            "source": "Binance Spot public market data",
            "symbol": "BTCUSDT",
            "interval": interval,
            "count": len(candles),
            "stale_fallback": stale,
            "data_quality": _btc_data_quality(candles, interval, stale),
            "data": [
                {
                    "open_time": item.open_time.isoformat(),
                    "close_time": item.close_time.isoformat(),
                    "open": str(item.open),
                    "high": str(item.high),
                    "low": str(item.low),
                    "close": str(item.close),
                    "volume": str(item.volume),
                    "quote_volume": str(item.quote_volume) if item.quote_volume is not None else None,
                    "trades": item.trades,
                }
                for item in candles
            ],
        }

    @app.get("/v1/market/assets", tags=["market-data"])
    async def market_assets(
        per_page: int = Query(default=100, ge=1, le=100),
        page: int = Query(default=1, ge=1, le=10),
    ) -> dict[str, Any]:
        """Return the CoinGecko market-cap ranked catalogue; stale fallback is explicit."""
        try:
            result = await market_catalog.get_top_assets(per_page=per_page, page=page)
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(
                status_code=503,
                detail="CoinGecko market catalogue is unavailable and no cached result exists.",
            ) from exc
        return {
            **result,
            "count": len(result["data"]),
            "ranking": "market_cap_desc",
            "currency": "USD",
            "notice": "Public market data; quote freshness is provider-reported and may be delayed.",
        }

    @app.get("/v1/market/search", tags=["market-data"])
    async def market_asset_search(
        q: str = Query(min_length=1, max_length=80),
        limit: int = Query(default=10, ge=1, le=20),
    ) -> dict[str, Any]:
        """Search any CoinGecko-catalogued asset by name or ticker, then resolve its quote."""
        if not q.strip():
            raise HTTPException(status_code=422, detail="Search query must not be blank.")
        coin_result: dict[str, Any] | None = None
        dex_result: dict[str, Any] | None = None
        errors: list[str] = []
        try:
            coin_result = await market_catalog.search_assets(q, limit=limit)
        except (httpx.HTTPError, ValueError) as exc:
            errors.append(f"CoinGecko: {type(exc).__name__}")
        try:
            dex_result = await dex_search.search_pairs(q, limit=min(30, limit * 2))
        except (httpx.HTTPError, ValueError) as exc:
            errors.append(f"DEX Screener: {type(exc).__name__}")
        if coin_result is None and dex_result is None:
            raise HTTPException(
                status_code=503,
                detail="CoinGecko and DEX Screener searches are unavailable; no cached results exist.",
            )
        coin_rows = coin_result["data"] if coin_result else []
        dex_rows = dex_result["data"] if dex_result else []

        # A token is identified by chain + contract, never by ticker alone.
        # Pair venues remain nested so one token appears once with all its markets.
        grouped_tokens: dict[tuple[str, str], dict[str, Any]] = {}
        for pair in dex_rows:
            chain = str(pair.get("chain_id") or "").casefold()
            address = str(pair.get("token_address") or "").casefold()
            if not chain or not address:
                continue
            identity = (chain, address)
            token = grouped_tokens.get(identity)
            if token is None:
                token = dict(pair)
                token["dex_pairs"] = []
                grouped_tokens[identity] = token
            token["dex_pairs"].append({
                "dex_id": pair.get("dex_id"),
                "pair_address": pair.get("pair_address"),
                "pair_url": pair.get("pair_url"),
                "liquidity_usd": pair.get("liquidity_usd"),
                "total_volume": pair.get("total_volume"),
                "current_price": pair.get("current_price") if pair.get("matched_token_role", "base") == "base" else None,
                "liquidity_status": pair.get("liquidity_status", "unknown"),
                "market_data_warnings": pair.get("market_data_warnings", []),
                "matched_token_role": pair.get("matched_token_role", "base"),
            })
            if (pair.get("liquidity_usd") or 0) > (token.get("liquidity_usd") or 0):
                for field in ("total_volume", "liquidity_usd", "liquidity_status", "market_data_warnings", "dex_id", "pair_address", "pair_url"):
                    token[field] = pair.get(field)
                # A quote-side match has no base-token USD quote; never overwrite a
                # valid token price/change with metrics belonging to the other asset.
                if pair.get("current_price") is not None:
                    for field in ("current_price", "market_cap",
                                  "price_change_percentage_1h", "price_change_percentage_24h"):
                        token[field] = pair.get(field)
        # Pick the quote only from base-side matches with a real token USD price.
        # The deepest pool may be a quote-side match and must not hide a valid quote
        # from a shallower base-side pool.
        for identity, token in grouped_tokens.items():
            priced_pairs = [
                pair for pair in dex_rows
                if (
                    str(pair.get("chain_id") or "").casefold() == identity[0]
                    and str(pair.get("token_address") or "").casefold() == identity[1]
                    and pair.get("current_price") is not None
                    and pair.get("matched_token_role", "base") == "base"
                )
            ]
            if priced_pairs:
                best_quote = max(
                    priced_pairs, key=lambda pair: pair.get("liquidity_usd") or 0
                )
                for field in (
                    "current_price", "market_cap",
                    "price_change_percentage_1h", "price_change_percentage_24h",
                ):
                    token[field] = best_quote.get(field)
        dex_tokens = list(grouped_tokens.values())
        for token in dex_tokens:
            token["dex_pair_count"] = len(token["dex_pairs"])
            token["dex_pairs"].sort(
                key=lambda item: item.get("liquidity_usd") or 0, reverse=True
            )
            # Never derive a current-looking comparison from stale fallback data.
            # A stale provider response remains visible as a token listing, but its
            # cross-venue spread is suppressed until a fresh observation is available.
            dex_source_stale = bool(
                dex_result and (
                    dex_result.get("stale")
                    or dex_result.get("status") == "stale"
                )
            )
            if dex_source_stale:
                token["cross_dex_price_spread_pct"] = None
                token["cross_dex_venue_count"] = 0
                token["cross_dex_quote_quality"] = "stale_source"
            else:
                # Indicative quote dispersion only: distinct venues, base-side USD
                # quotes, and pools with at least $50k reported liquidity.
                eligible_quotes = [
                    pair for pair in token["dex_pairs"]
                    if (
                        pair.get("current_price") is not None
                        and (pair.get("liquidity_usd") or 0) >= 50_000
                        and pair.get("dex_id")
                    )
                ]
                venue_quotes: dict[str, tuple[float, float]] = {}
                for pair in eligible_quotes:
                    venue = str(pair["dex_id"]).casefold()
                    price = pair["current_price"]
                    liquidity = pair.get("liquidity_usd") or 0
                    if price > 0 and (
                        venue not in venue_quotes or liquidity > venue_quotes[venue][0]
                    ):
                        venue_quotes[venue] = (liquidity, price)
                venue_prices = [item[1] for item in venue_quotes.values()]
                if len(venue_prices) >= 2:
                    low = min(venue_prices)
                    high = max(venue_prices)
                    token["cross_dex_price_spread_pct"] = round((high / low - 1) * 100, 6)
                    token["cross_dex_venue_count"] = len(venue_quotes)
                    token["cross_dex_quote_quality"] = "indicative"
                else:
                    token["cross_dex_price_spread_pct"] = None
                    token["cross_dex_venue_count"] = len(venue_quotes)
                    token["cross_dex_quote_quality"] = "insufficient_liquid_venues"
        return {
            "data": coin_rows + dex_tokens,
            "count": len(coin_rows) + len(dex_tokens),
            "coin_count": len(coin_rows),
            "dex_token_count": len(dex_tokens),
            "dex_pair_count": len(dex_rows),
            "query": q.strip(),
            "currency": "USD",
            "sources": {
                "coingecko": coin_result["status"] if coin_result else "unavailable",
                "dex_screener": dex_result["status"] if dex_result else "unavailable",
            },
            "stale": bool(
                (coin_result and coin_result.get("stale"))
                or (dex_result and dex_result.get("stale"))
            ),
            "observed_at": {
                "coingecko": coin_result.get("observed_at") if coin_result else None,
                "dex_screener": dex_result.get("observed_at") if dex_result else None,
            },
            "source_errors": errors,
            "notice": "Search results list assets/tokens; DEX tokens are grouped by chain + contract and include separate links to every indexed DEX pair. Verify network and contract before trusting token identity.",
        }

    @app.get("/v1/research/thorchain/btc-pool", tags=["historical-research"])
    async def thorchain_btc_pool_research(
        days: int = Query(default=365, ge=30, le=365),
        horizons: str = Query(default="1,7,30", min_length=1, max_length=30),
    ) -> dict[str, Any]:
        """Research historical BTC.BTC pool depth using cached Midgard daily buckets only."""
        try:
            selected_horizons = sorted({int(value.strip()) for value in horizons.split(",")})
        except ValueError as exc:
            raise HTTPException(status_code=422, detail="Horizons must be comma-separated integers.") from exc
        if not selected_horizons or any(value < 1 or value > 90 for value in selected_horizons):
            raise HTTPException(status_code=422, detail="Horizons must be between 1 and 90 observations.")
        now = datetime.now(UTC)
        try:
            cached = await market_store.get_pool_snapshots(
                pool="BTC.BTC", limit=min(days + 1, 500), source="thorchain_midgard_history"
            )
        except SQLAlchemyError as exc:
            raise HTTPException(status_code=503, detail="THORChain historical storage is unavailable.") from exc
        cutoff = now - timedelta(days=days)
        selected = []
        for item in cached:
            observed_at = item.observed_at.replace(tzinfo=UTC) if item.observed_at.tzinfo is None else item.observed_at
            if cutoff <= observed_at <= now:
                selected.append(item)

        btc_cached = await market_store.get_btc_candles(
            symbol="BTCUSDT", interval="1d", limit=min(days + 1, 500)
        )
        btc_closed = [
            item for item in btc_cached
            if (item.close_time.replace(tzinfo=UTC) if item.close_time.tzinfo is None else item.close_time) <= now
        ]
        btc_cutoff = now - timedelta(days=days)
        btc_selected = [
            item for item in btc_closed
            if btc_cutoff <= (item.open_time.replace(tzinfo=UTC) if item.open_time.tzinfo is None else item.open_time) <= now
        ]
        correlation = correlate_daily_returns(
            [
                {"timestamp": item.open_time, "close": item.close}
                for item in btc_selected
            ],
            [
                {
                    "timestamp": item.observed_at,
                    "asset_depth": item.asset_depth,
                    "rune_depth": item.rune_depth,
                    "liquidity_usd": item.liquidity_usd,
                }
                for item in selected
            ],
            min_samples=30,
        )

        def series_report(field: str) -> dict[str, Any]:
            observations = [
                {"timestamp": item.observed_at, "close": getattr(item, field)}
                for item in selected
                if getattr(item, field) is not None and getattr(item, field) > 0
            ]
            report = analyze_price_history(
                observations,
                horizons=tuple(selected_horizons),
                expected_interval_seconds=86400,
                min_calibration_samples=100,
            )
            report["excluded_nonpositive_observations"] = sum(
                1 for item in selected
                if getattr(item, field) is not None and getattr(item, field) <= 0
            )
            return report

        gap_count = sum(
            1 for previous, current in zip(selected, selected[1:])
            if (
                (current.observed_at.replace(tzinfo=UTC) if current.observed_at.tzinfo is None else current.observed_at)
                - (previous.observed_at.replace(tzinfo=UTC) if previous.observed_at.tzinfo is None else previous.observed_at)
            ).total_seconds() > 86400 * 1.5
        )
        last_time = selected[-1].observed_at if selected else None
        if last_time is not None and last_time.tzinfo is None:
            last_time = last_time.replace(tzinfo=UTC)
        age_seconds = max(0, int((now - last_time).total_seconds())) if last_time else None
        stale = age_seconds is not None and age_seconds > 216000
        return {
            "schema_version": "1.0",
            "pool": "BTC.BTC",
            "source": "THORChain Midgard historical API · local database cache",
            "requested_days": days,
            "interval": "day",
            "data_quality": {
                "status": "no_data" if not selected else "stale" if stale else "gaps_detected" if gap_count else "checked",
                "observation_count": len(selected),
                "gap_count": gap_count,
                "stale": stale,
                "age_seconds": age_seconds,
                "first_observation_at": selected[0].observed_at.isoformat() if selected else None,
                "last_observation_at": selected[-1].observed_at.isoformat() if selected else None,
            },
            "asset_depth": series_report("asset_depth"),
            "rune_depth": series_report("rune_depth"),
            "liquidity_usd": series_report("liquidity_usd"),
            "btc_pool_correlation": correlation,
            "btc_data_quality": {
                "daily_candle_count": len(btc_selected),
                "first_candle_at": btc_selected[0].open_time.isoformat() if btc_selected else None,
                "last_candle_at": btc_selected[-1].close_time.isoformat() if btc_selected else None,
            },
            "research_only": True,
            "live_threshold_updated": False,
            "live_risk_gate_changed": False,
            "execution_authorized": False,
            "notice": "Asset and RUNE depths are separate units; they are not added or treated as USD liquidity. USD liquidity is reported only when supplied by the source.",
        }

    @app.get("/v1/thorchain/pools/{pool}/history", tags=["thorchain"])
    async def thorchain_pool_history(
        pool: str,
        interval: str = Query(default="day", min_length=3, max_length=7),
        count: int = Query(default=90, ge=1, le=400),
    ) -> dict[str, Any]:
        try:
            history = await thorchain.get_pool_depth_history(
                pool=pool, interval=interval, count=count
            )
            await market_store.save_pool_history(pool, history.get("intervals", []))
            source = "THORChain Midgard historical API"
            stale = False
        except (httpx.HTTPError, ValueError):
            history = None
            source = "Local historical cache"
            stale = True
        snapshots = await market_store.get_pool_snapshots(pool=pool, limit=count)
        if not snapshots and history is None:
            raise HTTPException(
                status_code=503,
                detail="THORChain history is unavailable and no cached observations exist.",
            )
        return {
            "pool": pool,
            "interval": interval,
            "source": source,
            "stale_fallback": stale,
            "count": len(snapshots),
            "data": [
                {
                    "observed_at": item.observed_at.isoformat(),
                    "status": item.status,
                    "asset_depth": str(item.asset_depth) if item.asset_depth is not None else None,
                    "rune_depth": str(item.rune_depth) if item.rune_depth is not None else None,
                    "asset_price_usd": str(item.asset_price_usd) if item.asset_price_usd is not None else None,
                    "liquidity_usd": str(item.liquidity_usd) if item.liquidity_usd is not None else None,
                    "volume_24h": str(item.volume_24h) if item.volume_24h is not None else None,
                }
                for item in snapshots
            ],
        }


    @app.get("/v1/copy-trading/leaderboard", tags=["copy-trading"])
    async def copy_trading_leaderboard(
        inst_type: str = Query(default="SWAP", pattern="^(SWAP|SPOT)$"),
        sort_type: str = Query(
            default="overview",
            pattern="^(overview|pnl|aum|win_ratio|pnl_ratio|current_copy_trader_pnl)$",
        ),
        page: int = Query(default=1, ge=1, le=1000),
        limit: int = Query(default=10, ge=1, le=20),
        min_lead_days: str | None = Query(default=None, pattern="^[1-4]$"),
    ) -> dict[str, Any]:
        """Exchange-reported discovery feed; never represented as verified performance."""
        try:
            cache_key = (inst_type, sort_type, page, limit, min_lead_days)
            result, cache_info = await cached_copy_source_value(
                leaderboard_cache,
                leaderboard_cache_lock,
                cache_key,
                600,
                lambda: copy_trading_source.get_leaderboard(
                    inst_type=inst_type,
                    sort_type=sort_type,
                    page=page,
                    limit=limit,
                    min_lead_days=min_lead_days,
                ),
            )
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(
                status_code=503,
                detail="OKX public trader discovery is unavailable or returned invalid data.",
            ) from exc
        return {
            "source": result.source,
            "trust_tier": "B",
            "ranking_eligible": False,
            "data_version": result.data_version,
            "cache": cache_info,
            "page": result.page,
            "total_pages": result.total_pages,
            "traders": [
                {
                    "venue": trader.venue,
                    "unique_code": trader.unique_code,
                    "nickname": trader.nickname,
                    "aum": str(trader.aum) if trader.aum is not None else None,
                    "pnl_90d": str(trader.pnl_90d) if trader.pnl_90d is not None else None,
                    "pnl_ratio_90d": (
                        str(trader.pnl_ratio_90d) if trader.pnl_ratio_90d is not None else None
                    ),
                    "win_ratio": str(trader.win_ratio) if trader.win_ratio is not None else None,
                    "lead_days": trader.lead_days,
                    "copy_trader_count": trader.copy_trader_count,
                    "instruments": list(trader.instruments),
                    "profile_image_url": trader.profile_image_url,
                    "trust_tier": trader.trust_tier,
                    "ranking_eligible": trader.ranking_eligible,
                    "observed_at": trader.observed_at.isoformat(),
                }
                for trader in result.traders
            ],
            "notice": (
                "Данные рейтинга публикует биржа OKX. Это источник обнаружения трейдеров, "
                "а не независимая проверка доходности; рейтинг платформы не является "
                "рекомендацией и не учитывает результат копирования конкретного пользователя."
            ),
        }


    @app.get("/v1/copy-trading/traders/{unique_code}", tags=["copy-trading"])
    async def copy_trading_trader_profile(
        unique_code: str,
        inst_type: str = Query(default="SWAP", pattern="^(SWAP|SPOT)$"),
        last_days: str = Query(default="4", pattern="^[1-4]$"),
        position_limit: int = Query(default=100, ge=1, le=100),
    ) -> dict[str, Any]:
        """Public exchange-reported trader profile; never marked independently verified."""
        try:
            cache_key = (unique_code, inst_type, last_days, position_limit)
            profile, cache_info = await cached_copy_source_value(
                profile_cache,
                profile_cache_lock,
                cache_key,
                1800,
                lambda: copy_trading_source.get_trader_profile(
                    unique_code,
                    inst_type=inst_type,
                    last_days=last_days,
                    position_limit=position_limit,
                ),
            )
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(
                status_code=503,
                detail="OKX public trader profile is unavailable or returned invalid data.",
            ) from exc
        await market_store.save_copy_trader_snapshot(profile)
        return {**profile, "cache": cache_info}

    async def require_admin_token(
        authorization: str | None = Header(default=None),
    ) -> None:
        configured_token = os.getenv("ADMIN_API_TOKEN", "").strip()
        if len(configured_token) < 32:
            raise HTTPException(
                status_code=503,
                detail="Administrative API access requires a strong configured secret.",
            )
        scheme, separator, supplied_token = (authorization or "").partition(" ")
        if (
            not separator
            or scheme.lower() != "bearer"
            or not supplied_token
            or not hmac.compare_digest(
                hashlib.sha256(supplied_token.encode("utf-8")).digest(),
                hashlib.sha256(configured_token.encode("utf-8")).digest(),
            )
        ):
            raise HTTPException(
                status_code=401,
                detail="A valid administrative bearer token is required.",
                headers={"WWW-Authenticate": "Bearer"},
            )

    @app.get(
        "/v1/admin/hyperliquid/collection-cycles",
        tags=["admin"],
        dependencies=[Depends(require_admin_token)],
    )
    async def hyperliquid_collection_cycles(
        response: Response,
        root_account: str | None = Query(
            default=None, pattern=r"^0x[a-fA-F0-9]{40}$"
        ),
        limit: int = Query(default=50, ge=1, le=100),
    ) -> dict[str, Any]:
        """Return safe cycle metadata only; never expose raw provider payloads."""
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["Pragma"] = "no-cache"
        try:
            cycles = await market_store.get_hyperliquid_collection_cycles(
                root_account, limit=limit
            )
        except SQLAlchemyError as exc:
            raise HTTPException(
                status_code=503,
                detail="Hyperliquid collection-cycle storage is unavailable.",
            ) from exc

        def iso_utc(value: datetime | None) -> str | None:
            if value is None:
                return None
            normalized = value.replace(tzinfo=UTC) if value.tzinfo is None else value
            return normalized.astimezone(UTC).isoformat()

        items = []
        for cycle in cycles:
            payload = cycle.cycle_payload or {}
            accounts = payload.get("accounts", [])
            items.append({
                "cycle_id": cycle.cycle_id,
                "root_account": cycle.root_account,
                "started_at": iso_utc(cycle.started_at),
                "finished_at": iso_utc(cycle.finished_at),
                "status": cycle.status,
                "summary": payload.get("summary", {}),
                "errors": payload.get("errors", []),
                "accounts": [
                    {
                        "account": item.get("account"),
                        "status": item.get("status"),
                        "source_snapshot_refs": item.get("source_snapshot_refs", {}),
                        "source_status": item.get("source_status", {}),
                        "audit_run_id": item.get("audit_run_id"),
                        "coverage_flags": item.get("coverage_flags", []),
                    }
                    for item in accounts if isinstance(item, dict)
                ],
                "verified_return_available": False,
                "ranking_eligible": False,
            })
        return {
            "schema_version": "1",
            "source": "internal_hyperliquid_collection_audit",
            "count": len(items),
            "cycles": items,
            "notice": (
                "Administrative provenance metadata only. Collection completion does not "
                "verify returns, historical completeness or trader ranking."
            ),
        }

    @app.get(
        "/v1/admin/hyperliquid/accounts/{account}/reconciliation-runs",
        tags=["admin"],
        dependencies=[Depends(require_admin_token)],
    )
    async def hyperliquid_reconciliation_runs(
        response: Response,
        account: str = APIPath(pattern=r"^0x[a-fA-F0-9]{40}$"),
        limit: int = Query(default=50, ge=1, le=100),
    ) -> dict[str, Any]:
        """Return persisted coverage reports to authenticated operators only."""
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["Pragma"] = "no-cache"
        normalized_account = account.lower()

        def format_timestamp(value: datetime) -> str:
            normalized = value.replace(tzinfo=UTC) if value.tzinfo is None else value
            return normalized.astimezone(UTC).isoformat()

        try:
            runs = await market_store.get_hyperliquid_reconciliation_runs(
                normalized_account, limit=limit
            )
        except SQLAlchemyError as exc:
            raise HTTPException(
                status_code=503,
                detail="Hyperliquid reconciliation storage is unavailable.",
            ) from exc
        return {
            "schema_version": "1",
            "source": "internal_hyperliquid_reconciliation_audit",
            "account": normalized_account,
            "count": len(runs),
            "runs": [
                {
                    "id": run.id,
                    "generated_at": format_timestamp(run.generated_at),
                    "report_hash": run.report_hash,
                    "classification": run.report_payload.get(
                        "classification", "coverage_only_unverified"
                    ),
                    "source_snapshot_refs": run.source_snapshot_refs,
                    "report": {
                        **run.report_payload.get("report", {}),
                        "verified_return_available": False,
                        "ranking_eligible": False,
                    },
                    "verified_return_available": False,
                    "ranking_eligible": False,
                }
                for run in runs
            ],
            "notice": (
                "Coverage and reconciliation evidence only. Candidate flows and observed "
                "PnL components are not verified returns and must not be used for rankings."
            ),
        }

    @app.get(
        "/v1/admin/notifications/outbox",
        tags=["admin"],
        dependencies=[Depends(require_admin_token)],
    )
    async def notification_outbox_status(
        response: Response,
        status: str = Query(default="all", pattern="^(all|pending|sending|sent)$"),
        limit: int = Query(default=50, ge=1, le=100),
    ) -> dict[str, Any]:
        """Expose delivery state only; never return message text or fault signatures."""
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["Pragma"] = "no-cache"
        try:
            summary = await market_store.get_notification_outbox_status()
            stored_events = await market_store.get_recent_notification_outbox_events(limit=1000)
        except SQLAlchemyError as exc:
            raise HTTPException(
                status_code=503,
                detail="Notification outbox storage is unavailable.",
            ) from exc

        filtered = [
            event for event in stored_events
            if status == "all" or event.status == status
        ]
        selected = filtered[:limit]

        def format_outbox_timestamp(value: datetime | None) -> str | None:
            if value is None:
                return None
            normalized = value.replace(tzinfo=UTC) if value.tzinfo is None else value
            return normalized.astimezone(UTC).isoformat()

        return {
            "schema_version": "1",
            "source": "internal_notification_outbox",
            "summary": {
                **summary,
                "oldest_pending_at": format_outbox_timestamp(
                    summary["oldest_pending_at"]
                ),
                "oldest_sending_at": format_outbox_timestamp(
                    summary["oldest_sending_at"]
                ),
            },
            "filter": {"status": status, "limit": limit},
            "events": [
                {
                    "id": event.id,
                    "channel": event.channel,
                    "event_type": event.event_type,
                    "status": event.status,
                    "attempts": event.attempts,
                    "created_at": format_outbox_timestamp(event.created_at),
                    "next_attempt_at": format_outbox_timestamp(event.next_attempt_at),
                    "lease_until": format_outbox_timestamp(event.lease_until),
                    "sent_at": format_outbox_timestamp(event.sent_at),
                    "last_error_code": event.last_error_code,
                }
                for event in selected
            ],
            "notice": (
                "Delivery metadata only. Message bodies, fault signatures, Telegram "
                "credentials and chat IDs are intentionally not exposed."
            ),
        }

    @app.get(
        "/v1/admin/risk/events",
        tags=["admin", "risk"],
        dependencies=[Depends(require_admin_token)],
    )
    async def risk_audit_events(
        response: Response,
        limit: int = Query(default=100, ge=1, le=500),
    ) -> dict[str, Any]:
        """Return persisted risk decisions to authenticated operators only."""
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["Pragma"] = "no-cache"
        try:
            events = await market_store.get_risk_events(limit=limit)
        except (SQLAlchemyError, ValueError) as exc:
            raise HTTPException(
                status_code=503,
                detail="Risk audit storage is unavailable.",
            ) from exc

        def risk_event_timestamp(value: datetime) -> str:
            normalized = value.replace(tzinfo=UTC) if value.tzinfo is None else value
            return normalized.astimezone(UTC).isoformat()

        return {
            "schema_version": "1",
            "source": "internal_risk_audit_events",
            "count": len(events),
            "events": [
                {
                    "id": event.id,
                    "event_key": event.event_key,
                    "state": event.state,
                    "profile_version": event.profile_version,
                    "created_at": risk_event_timestamp(event.created_at),
                    "payload_hash": event.payload_hash,
                    "payload": event.payload,
                }
                for event in events
            ],
            "notice": (
                "Audit history only. This endpoint reports recorded decisions; it does "
                "not execute orders or authorize live trading."
            ),
        }


    @app.get(
        "/v1/admin/paper/portfolios",
        tags=["admin", "paper"],
        dependencies=[Depends(require_admin_token)],
    )
    async def paper_portfolios(
        response: Response,
        limit: int = Query(default=100, ge=1, le=500),
    ) -> dict[str, Any]:
        """Return virtual portfolio summaries to authenticated operators only."""
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["Pragma"] = "no-cache"
        try:
            portfolios = await market_store.get_paper_portfolios(limit=limit)
        except (SQLAlchemyError, ValueError) as exc:
            raise HTTPException(
                status_code=503,
                detail="Paper portfolio storage is unavailable.",
            ) from exc
        return {
            "schema_version": "1",
            "source": "internal_paper_portfolios",
            "count": len(portfolios),
            "portfolios": portfolios,
            "notice": (
                "Virtual accounting only. Values are not live exchange balances; "
                "no real orders or withdrawals are possible."
            ),
        }

    @app.get(
        "/v1/admin/paper/portfolios/{strategy_id}",
        tags=["admin", "paper"],
        dependencies=[Depends(require_admin_token)],
    )
    async def paper_portfolio_detail(
        response: Response,
        strategy_id: str = APIPath(min_length=1, max_length=80),
        event_limit: int = Query(default=100, ge=1, le=500),
    ) -> dict[str, Any]:
        """Return one virtual portfolio, open positions and its ledger history."""
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["Pragma"] = "no-cache"
        try:
            portfolio = await market_store.get_paper_portfolio(
                strategy_id, event_limit=event_limit
            )
        except (SQLAlchemyError, ValueError) as exc:
            raise HTTPException(
                status_code=503,
                detail="Paper portfolio storage is unavailable.",
            ) from exc
        if portfolio is None:
            raise HTTPException(status_code=404, detail="Paper portfolio not found.")
        return {
            "schema_version": "1",
            "source": "internal_paper_ledger",
            "portfolio": portfolio,
            "notice": (
                "Weighted-average-cost virtual ledger. Open-position market value "
                "and unrealized PnL are not included until fresh mark prices are "
                "available; this is not a live account."
            ),
        }

    @app.get(
        "/v1/admin/paper/portfolios/{strategy_id}/equity",
        tags=["admin", "paper"],
        dependencies=[Depends(require_admin_token)],
    )
    async def paper_portfolio_equity_history(
        response: Response,
        strategy_id: str = APIPath(min_length=1, max_length=80),
        limit: int = Query(default=500, ge=1, le=5000),
    ) -> dict[str, Any]:
        """Return the latest bounded, chronological paper equity history."""
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["Pragma"] = "no-cache"
        try:
            history = await market_store.get_paper_equity_history(
                strategy_id, limit=limit
            )
        except (SQLAlchemyError, ValueError) as exc:
            raise HTTPException(
                status_code=503,
                detail="Paper equity history is unavailable.",
            ) from exc
        if history is None:
            raise HTTPException(status_code=404, detail="Paper portfolio not found.")
        return {
            "schema_version": "1",
            "source": "internal_paper_equity_snapshots",
            "history": history,
            "notice": (
                "Immutable virtual portfolio valuation history. This is not a live "
                "exchange balance and cannot authorize or execute real orders."
            ),
        }

    @app.get(
        "/v1/admin/paper/observer/{run_id}",
        tags=["admin", "paper"],
        dependencies=[Depends(require_admin_token)],
    )
    async def paper_observer_status(
        response: Response,
        run_id: str = APIPath(min_length=1, max_length=64),
    ) -> dict[str, Any]:
        """Return a bounded operational summary for an authenticated paper observer run."""
        response.headers["Cache-Control"] = "no-store, private"
        response.headers["Pragma"] = "no-cache"
        try:
            status = await get_paper_run_status(market_store, run_id=run_id)
        except (SQLAlchemyError, ValueError) as exc:
            raise HTTPException(
                status_code=503,
                detail="Paper observer status is unavailable.",
            ) from exc
        if status is None:
            raise HTTPException(status_code=404, detail="Paper observer run not found.")
        # The observer service already applies the database-side limit.
        return {
            "schema_version": "1",
            "source": "internal_paper_observer",
            "run": status,
            "notice": (
                "Read-only DEMO/Paper Trading telemetry. Historical run metrics are "
                "not proof of profitability and do not authorize live execution."
            ),
        }

    static_dir = Path(__file__).parent / "static"
    if static_dir.is_dir():
        @app.get("/", include_in_schema=False)
        async def portal_home() -> FileResponse:
            return FileResponse(static_dir / "index.html")

        app.mount("/assets", StaticFiles(directory=static_dir), name="portal-assets")

    return app


app = create_app()
