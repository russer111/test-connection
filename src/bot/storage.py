"""Async SQLAlchemy storage for BTC candles and THORChain pool snapshots."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from sqlalchemy import JSON, BigInteger, DateTime, Integer, Numeric, String, Text, UniqueConstraint, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class BTCCandle(Base):
    __tablename__ = "btc_candles"
    __table_args__ = (UniqueConstraint("symbol", "interval", "open_time"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20), index=True)
    interval: Mapped[str] = mapped_column(String(8), index=True)
    open_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    close_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    open: Mapped[Decimal] = mapped_column(Numeric(28, 10))
    high: Mapped[Decimal] = mapped_column(Numeric(28, 10))
    low: Mapped[Decimal] = mapped_column(Numeric(28, 10))
    close: Mapped[Decimal] = mapped_column(Numeric(28, 10))
    volume: Mapped[Decimal] = mapped_column(Numeric(32, 10))
    quote_volume: Mapped[Decimal | None] = mapped_column(Numeric(32, 10), nullable=True)
    trades: Mapped[int | None] = mapped_column(Integer, nullable=True)
    source: Mapped[str] = mapped_column(String(40), default="binance_spot_public")


class ThorchainPoolSnapshot(Base):
    __tablename__ = "thorchain_pool_snapshots"
    __table_args__ = (UniqueConstraint("pool", "observed_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    pool: Mapped[str] = mapped_column(String(100), index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    asset_depth: Mapped[Decimal | None] = mapped_column(Numeric(38, 10), nullable=True)
    rune_depth: Mapped[Decimal | None] = mapped_column(Numeric(38, 10), nullable=True)
    asset_price_usd: Mapped[Decimal | None] = mapped_column(Numeric(28, 10), nullable=True)
    liquidity_usd: Mapped[Decimal | None] = mapped_column(Numeric(32, 10), nullable=True)
    volume_24h: Mapped[Decimal | None] = mapped_column(Numeric(38, 10), nullable=True)
    source: Mapped[str] = mapped_column(String(40), default="thorchain_midgard")



class ServiceHeartbeat(Base):
    __tablename__ = "service_heartbeats"

    service_name: Mapped[str] = mapped_column(String(40), primary_key=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_heartbeat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20))
    last_error: Mapped[str | None] = mapped_column(String(500), nullable=True)


class NewsArticle(Base):
    __tablename__ = "news_articles"
    __table_args__ = (UniqueConstraint("source_id", "fingerprint"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    source_id: Mapped[str] = mapped_column(String(80), index=True)
    source_name: Mapped[str] = mapped_column(String(120))
    source_type: Mapped[str] = mapped_column(String(40))
    trust_tier: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(300))
    url: Mapped[str] = mapped_column(String(2048))
    summary: Mapped[str] = mapped_column(Text, default="")
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    timestamp_quality: Mapped[str] = mapped_column(String(30))
    tags: Mapped[str] = mapped_column(String(240), default="||")
    severity: Mapped[str] = mapped_column(String(30), index=True)
    impact_score: Mapped[int] = mapped_column(Integer)
    alerted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)



class ProtectionAuditEvent(Base):
    __tablename__ = "protection_audit_events"
    __table_args__ = (UniqueConstraint("snapshot_hash", name="uq_protection_audit_events_snapshot_hash"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    event_type: Mapped[str] = mapped_column(String(40), index=True)
    schema_version: Mapped[str] = mapped_column(String(20))
    state: Mapped[str] = mapped_column(String(50), index=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    snapshot_hash: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)



class OrderBookSample(Base):
    __tablename__ = "order_book_samples"
    __table_args__ = (UniqueConstraint("symbol", "observed_at", name="uq_order_book_samples_symbol_observed_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20), index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_update_id: Mapped[int] = mapped_column(BigInteger)
    data_status: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class StablecoinPriceObservation(Base):
    __tablename__ = "stablecoin_price_observations"
    __table_args__ = (UniqueConstraint("symbol", "observed_at", name="uq_stablecoin_price_symbol_observed_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20), index=True)
    name: Mapped[str] = mapped_column(String(120))
    price_usd: Mapped[Decimal] = mapped_column(Numeric(24, 12))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    source: Mapped[str] = mapped_column(String(40), default="defillama_stablecoins")


def _decimal(value: Any) -> Decimal | None:
    if value in (None, ""):
        return None
    try:
        return Decimal(str(value))
    except Exception:
        return None


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)



class CopyTraderSnapshot(Base):
    __tablename__ = "copy_trader_snapshots"
    __table_args__ = (
        UniqueConstraint("venue", "unique_code", "instrument_type", "source", "observed_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    venue: Mapped[str] = mapped_column(String(30), index=True)
    unique_code: Mapped[str] = mapped_column(String(32), index=True)
    instrument_type: Mapped[str] = mapped_column(String(12), index=True)
    source: Mapped[str] = mapped_column(String(80))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    trust_tier: Mapped[str] = mapped_column(String(20), default="B")
    ranking_eligible: Mapped[bool] = mapped_column(default=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)




class HyperliquidLedgerEvent(Base):
    __tablename__ = "hyperliquid_ledger_events"
    __table_args__ = (
        UniqueConstraint("venue", "account", "event_id", name="uq_hyperliquid_ledger_event_identity"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    venue: Mapped[str] = mapped_column(String(30), index=True)
    account: Mapped[str] = mapped_column(String(42), index=True)
    event_id: Mapped[str] = mapped_column(String(64))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    event_type: Mapped[str] = mapped_column(String(80), index=True)
    transaction_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source: Mapped[str] = mapped_column(String(100), index=True)
    trust_tier: Mapped[str] = mapped_column(String(20), default="A")
    ranking_eligible: Mapped[bool] = mapped_column(default=False)
    delta: Mapped[dict[str, Any]] = mapped_column(JSON)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class HyperliquidLedgerIngestion(Base):
    __tablename__ = "hyperliquid_ledger_ingestions"
    __table_args__ = (
        UniqueConstraint(
            "venue", "account", "source", "start_time_ms", "end_time_ms",
            name="uq_hyperliquid_ledger_ingestion_window",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    venue: Mapped[str] = mapped_column(String(30), index=True)
    account: Mapped[str] = mapped_column(String(42), index=True)
    source: Mapped[str] = mapped_column(String(100), index=True)
    start_time_ms: Mapped[int] = mapped_column(BigInteger)
    end_time_ms: Mapped[int] = mapped_column(BigInteger)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    events_count: Mapped[int] = mapped_column(Integer)
    possible_truncation: Mapped[bool] = mapped_column(default=False)
    complete: Mapped[bool] = mapped_column(default=False)




class HyperliquidFillEvent(Base):
    __tablename__ = "hyperliquid_fill_events"
    __table_args__ = (
        UniqueConstraint("venue", "account", "event_id", name="uq_hyperliquid_fill_event_identity"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    venue: Mapped[str] = mapped_column(String(30), index=True)
    account: Mapped[str] = mapped_column(String(42), index=True)
    event_id: Mapped[str] = mapped_column(String(128))
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    symbol: Mapped[str] = mapped_column(String(80), index=True)
    side: Mapped[str] = mapped_column(String(8))
    direction: Mapped[str] = mapped_column(String(80))
    quantity: Mapped[str] = mapped_column(String(80))
    price: Mapped[str] = mapped_column(String(80))
    closed_pnl: Mapped[str] = mapped_column(String(80))
    fee: Mapped[str | None] = mapped_column(String(80), nullable=True)
    fee_token: Mapped[str | None] = mapped_column(String(20), nullable=True)
    transaction_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    source: Mapped[str] = mapped_column(String(100), index=True)
    trust_tier: Mapped[str] = mapped_column(String(20), default="A")
    ranking_eligible: Mapped[bool] = mapped_column(default=False)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class HyperliquidFillIngestion(Base):
    __tablename__ = "hyperliquid_fill_ingestions"
    __table_args__ = (
        UniqueConstraint(
            "venue", "account", "source", "start_time_ms", "end_time_ms",
            name="uq_hyperliquid_fill_ingestion_window",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    venue: Mapped[str] = mapped_column(String(30), index=True)
    account: Mapped[str] = mapped_column(String(42), index=True)
    source: Mapped[str] = mapped_column(String(100), index=True)
    start_time_ms: Mapped[int] = mapped_column(BigInteger)
    end_time_ms: Mapped[int] = mapped_column(BigInteger)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    events_count: Mapped[int] = mapped_column(Integer)
    pagination_complete: Mapped[bool] = mapped_column(default=False)
    possible_truncation: Mapped[bool] = mapped_column(default=True)
    history_cap_may_apply: Mapped[bool] = mapped_column(default=True)
    history_cap_reached: Mapped[bool] = mapped_column(default=False)
    api_history_limit: Mapped[int] = mapped_column(Integer)
    estimated_request_weight: Mapped[int] = mapped_column(Integer)
    request_weight_budget: Mapped[int] = mapped_column(Integer)
    stop_reason: Mapped[str | None] = mapped_column(String(80), nullable=True)


class MarketStore:
    """Small async repository. Defaults to local SQLite; accepts PostgreSQL URLs."""

    def __init__(self, database_url: str | None = None) -> None:
        url = database_url or os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./portal.db")
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        self.engine = create_async_engine(url, pool_pre_ping=True)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    @property
    def is_sqlite(self) -> bool:
        return self.engine.url.get_backend_name() == "sqlite"

    async def initialize(self) -> None:
        """Create tables for isolated local/test databases only.

        Production PostgreSQL schema changes are applied by the one-shot Alembic
        migration service, never by concurrent API/collector startup.
        """
        if not self.is_sqlite:
            raise RuntimeError("Production schema must be managed by Alembic migrations.")
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    async def check_ready(self) -> None:
        """Verify DB connectivity and that all required tables exist."""
        async with self.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
            tables = await connection.run_sync(
                lambda sync_connection: set(inspect(sync_connection).get_table_names())
            )
        required = {"btc_candles", "thorchain_pool_snapshots", "service_heartbeats", "news_articles", "protection_audit_events", "stablecoin_price_observations", "order_book_samples", "copy_trader_snapshots", "hyperliquid_ledger_events", "hyperliquid_ledger_ingestions", "hyperliquid_fill_events", "hyperliquid_fill_ingestions"}
        missing = required - tables
        if missing:
            raise RuntimeError(f"Database schema is incomplete; missing tables: {sorted(missing)}")

    async def update_service_heartbeat(
        self,
        service_name: str,
        status: str,
        last_error: str | None = None,
        mark_success: bool = False,
        started: bool = False,
    ) -> None:
        """Persist collector liveness and last successful collection time."""
        now = datetime.now(UTC)
        async with self.sessions() as session:
            async with session.begin():
                record = await session.get(ServiceHeartbeat, service_name)
                if record is None:
                    record = ServiceHeartbeat(
                        service_name=service_name,
                        started_at=now,
                        last_heartbeat_at=now,
                        status=status,
                        last_error=last_error[:500] if last_error else None,
                        last_success_at=now if mark_success else None,
                    )
                    session.add(record)
                else:
                    if started:
                        record.started_at = now
                    record.last_heartbeat_at = now
                    record.status = status
                    record.last_error = last_error[:500] if last_error else None
                    if mark_success:
                        record.last_success_at = now



    async def save_stablecoin_prices(self, observations: list[dict[str, Any]]) -> int:
        """Persist current USD stablecoin price observations idempotently."""
        saved = 0
        async with self.sessions() as session:
            async with session.begin():
                for item in observations:
                    symbol = str(item["symbol"]).upper()
                    observed_at = _utc(item["observed_at"])
                    existing = await session.scalar(
                        select(StablecoinPriceObservation).where(
                            StablecoinPriceObservation.symbol == symbol,
                            StablecoinPriceObservation.observed_at == observed_at,
                        )
                    )
                    values = {
                        "name": str(item.get("name") or symbol)[:120],
                        "price_usd": Decimal(str(item["price_usd"])),
                        "source": str(item.get("source") or "defillama_stablecoins")[:40],
                    }
                    if existing is None:
                        session.add(StablecoinPriceObservation(
                            symbol=symbol,
                            observed_at=observed_at,
                            **values,
                        ))
                    else:
                        for name, value in values.items():
                            setattr(existing, name, value)
                    saved += 1
        return saved

    async def get_latest_stablecoin_prices(
        self, symbols: list[str]
    ) -> list[StablecoinPriceObservation]:
        rows: list[StablecoinPriceObservation] = []
        async with self.sessions() as session:
            for symbol in sorted({value.upper() for value in symbols}):
                item = await session.scalar(
                    select(StablecoinPriceObservation)
                    .where(StablecoinPriceObservation.symbol == symbol)
                    .order_by(StablecoinPriceObservation.observed_at.desc())
                    .limit(1)
                )
                if item is not None:
                    rows.append(item)
        return rows

    async def record_protection_snapshot(self, snapshot: dict[str, Any]) -> int:
        """Persist a deduplicated, immutable audit record for a protection snapshot."""
        def stable_value(value: Any) -> Any:
            if isinstance(value, dict):
                return {
                    key: stable_value(item)
                    for key, item in value.items()
                    if key not in {"generated_at", "age_seconds"}
                }
            if isinstance(value, list):
                return [stable_value(item) for item in value]
            return value

        canonical = json.dumps(
            stable_value(snapshot),
            sort_keys=True,
            separators=(",", ":"),
            default=str,
        )
        digest = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        generated_at = datetime.fromisoformat(str(snapshot["generated_at"]).replace("Z", "+00:00"))
        generated_at = _utc(generated_at)
        try:
            async with self.sessions() as session:
                async with session.begin():
                    existing = await session.scalar(
                        select(ProtectionAuditEvent).where(
                            ProtectionAuditEvent.snapshot_hash == digest
                        )
                    )
                    if existing is not None:
                        return existing.id
                    event = ProtectionAuditEvent(
                        event_type="input_snapshot",
                        schema_version=str(snapshot.get("schema_version", "unknown")),
                        state=str(snapshot.get("state", "unknown")),
                        generated_at=generated_at,
                        snapshot_hash=digest,
                        payload=snapshot,
                    )
                    session.add(event)
                    await session.flush()
                    return event.id
        except IntegrityError:
            # Concurrent identical snapshots can race on the unique fingerprint.
            async with self.sessions() as session:
                existing = await session.scalar(
                    select(ProtectionAuditEvent).where(
                        ProtectionAuditEvent.snapshot_hash == digest
                    )
                )
                if existing is not None:
                    return existing.id
            raise

    async def get_protection_events(self, limit: int = 100) -> list[ProtectionAuditEvent]:
        async with self.sessions() as session:
            result = await session.scalars(
                select(ProtectionAuditEvent)
                .order_by(ProtectionAuditEvent.generated_at.desc(), ProtectionAuditEvent.id.desc())
                .limit(limit)
            )
            return list(result.all())

    async def save_order_book_sample(self, symbol: str, payload: dict[str, Any]) -> int:
        """Persist a sampled, sequence-synchronised local book summary."""
        observed_at = _utc(datetime.fromisoformat(str(payload["sampled_at"]).replace("Z", "+00:00")))
        async with self.sessions() as session:
            async with session.begin():
                session.add(OrderBookSample(
                    symbol=symbol.upper(),
                    observed_at=observed_at,
                    last_update_id=int(payload["lastUpdateId"]),
                    data_status=str(payload.get("data_status", "sequence_synchronised")),
                    payload=payload,
                ))
            return 1

    async def get_latest_order_book_sample(self, symbol: str) -> OrderBookSample | None:
        async with self.sessions() as session:
            return await session.scalar(
                select(OrderBookSample)
                .where(OrderBookSample.symbol == symbol.upper())
                .order_by(OrderBookSample.observed_at.desc(), OrderBookSample.id.desc())
                .limit(1)
            )

    async def get_order_book_samples(
        self, symbol: str, hours: int = 24, limit: int = 5000
    ) -> list[OrderBookSample]:
        cutoff = datetime.now(UTC) - timedelta(hours=max(1, min(hours, 720)))
        async with self.sessions() as session:
            result = await session.scalars(
                select(OrderBookSample)
                .where(
                    OrderBookSample.symbol == symbol.upper(),
                    OrderBookSample.observed_at >= cutoff,
                )
                .order_by(OrderBookSample.observed_at.desc())
                .limit(max(1, min(limit, 20000)))
            )
            return list(reversed(result.all()))

    async def prune_order_book_samples(self, retention_days: int = 30) -> int:
        from sqlalchemy import delete

        cutoff = datetime.now(UTC) - timedelta(days=max(1, retention_days))
        async with self.sessions() as session:
            async with session.begin():
                result = await session.execute(
                    delete(OrderBookSample).where(OrderBookSample.observed_at < cutoff)
                )
                return int(result.rowcount or 0)

    async def get_service_heartbeat(self, service_name: str) -> ServiceHeartbeat | None:
        async with self.sessions() as session:
            return await session.get(ServiceHeartbeat, service_name)

    async def close(self) -> None:
        await self.engine.dispose()

    async def save_btc_candles(self, candles: list[dict[str, Any]]) -> int:
        if not candles:
            return 0
        async with self.sessions() as session:
            async with session.begin():
                for candle in candles:
                    key = (candle["symbol"], candle["interval"], _utc(candle["open_time"]))
                    existing = await session.scalar(
                        select(BTCCandle).where(
                            BTCCandle.symbol == key[0],
                            BTCCandle.interval == key[1],
                            BTCCandle.open_time == key[2],
                        )
                    )
                    values = {k: v for k, v in candle.items() if k != "open_time"}
                    values["open_time"] = key[2]
                    if existing is None:
                        session.add(BTCCandle(**values))
                    else:
                        for name, value in values.items():
                            setattr(existing, name, value)
            return len(candles)

    async def save_news_items(self, items: list[Any]) -> int:
        """Upsert feed items by source and stable headline fingerprint."""
        saved = 0
        async with self.sessions() as session:
            async with session.begin():
                for item in items:
                    existing = await session.scalar(
                        select(NewsArticle).where(
                            NewsArticle.source_id == item.source_id,
                            NewsArticle.fingerprint == item.fingerprint,
                        )
                    )
                    values = {
                        "source_name": item.source_name,
                        "source_type": item.source_type,
                        "trust_tier": item.trust_tier,
                        "title": item.title[:300],
                        "url": item.url[:2048],
                        "summary": item.summary,
                        "published_at": _utc(item.published_at) if item.published_at else None,
                        "fetched_at": _utc(item.fetched_at),
                        "timestamp_quality": item.timestamp_quality,
                        "tags": "|" + "|".join(item.tags) + "|",
                        "severity": item.severity,
                        "impact_score": item.impact_score,
                    }
                    if existing is None:
                        session.add(NewsArticle(
                            fingerprint=item.fingerprint,
                            source_id=item.source_id,
                            **values,
                        ))
                    else:
                        for name, value in values.items():
                            setattr(existing, name, value)
                    saved += 1
        return saved


    async def get_recent_high_priority_news(
        self, hours: int = 24, limit: int = 30
    ) -> list[NewsArticle]:
        """Return recent high/critical news for conservative incident triage."""
        cutoff = datetime.now(UTC) - timedelta(hours=max(1, hours))
        async with self.sessions() as session:
            result = await session.scalars(
                select(NewsArticle)
                .where(
                    NewsArticle.severity.in_({"critical_review", "high_review"}),
                    NewsArticle.fetched_at >= cutoff,
                )
                .order_by(NewsArticle.impact_score.desc(), NewsArticle.fetched_at.desc())
                .limit(max(1, min(limit, 200)))
            )
            return list(result.all())

    async def get_unalerted_news_items(self, limit: int = 20) -> list[NewsArticle]:
        cutoff = datetime.now(UTC) - timedelta(hours=24)
        async with self.sessions() as session:
            result = await session.scalars(
                select(NewsArticle)
                .where(
                    NewsArticle.severity.in_({"critical_review", "high_review"}),
                    NewsArticle.alerted_at.is_(None),
                    NewsArticle.fetched_at >= cutoff,
                )
                .order_by(NewsArticle.impact_score.desc(), NewsArticle.fetched_at.desc())
                .limit(limit)
            )
            return list(result.all())

    async def mark_news_item_alerted(self, item_id: int) -> None:
        async with self.sessions() as session:
            async with session.begin():
                item = await session.get(NewsArticle, item_id)
                if item is not None and item.alerted_at is None:
                    item.alerted_at = datetime.now(UTC)

    async def get_news_items(