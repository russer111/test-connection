"""Async SQLAlchemy storage for BTC candles and THORChain pool snapshots."""
from __future__ import annotations

import asyncio
import hashlib
import json
import math
import os
import re
import uuid
from collections import deque
from contextlib import asynccontextmanager
from dataclasses import fields, is_dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN, localcontext
from typing import Any

from sqlalchemy import JSON, BigInteger, Boolean, DateTime, Index, Integer, Numeric, String, Text, UniqueConstraint, delete, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator

from bot.market_data_evidence import L2BookObservation, canonical_payload_sha256
from bot.paper_intent import fingerprint_paper_intent, paper_intent_fill_mismatches


class Base(DeclarativeBase):
    pass


class ExactDecimalText(TypeDecorator[Decimal]):
    """Store Decimal values as canonical text to avoid SQLite REAL precision loss."""

    impl = String(80)
    cache_ok = True

    def process_bind_param(self, value: Decimal | str | None, dialect) -> str | None:
        if value is None:
            return None
        amount = Decimal(str(value))
        text_value = format(amount, "f")
        if "." in text_value:
            text_value = text_value.rstrip("0").rstrip(".")
        return text_value or "0"

    def process_result_value(self, value: str | None, dialect) -> Decimal | None:
        return Decimal(value) if value is not None else None

class ExactDecimalNumeric(TypeDecorator[Decimal]):
    """Use exact TEXT storage on SQLite and native NUMERIC on PostgreSQL."""

    impl = Numeric
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "sqlite":
            return dialect.type_descriptor(String(80))
        return dialect.type_descriptor(Numeric(38, 18))

    def process_bind_param(self, value: Decimal | str | int | None, dialect):
        if value is None:
            return None
        amount = Decimal(str(value))
        if not amount.is_finite():
            raise ValueError("stored decimal values must be finite")
        if dialect.name != "sqlite":
            return amount
        text_value = format(amount, "f")
        if "." in text_value:
            text_value = text_value.rstrip("0").rstrip(".")
        return text_value or "0"

    def process_result_value(self, value, dialect) -> Decimal | None:
        return Decimal(str(value)) if value is not None else None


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



class NewsSourceHealth(Base):
    __tablename__ = "news_source_health"

    source_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    source_name: Mapped[str] = mapped_column(String(120))
    source_type: Mapped[str] = mapped_column(String(40))
    trust_tier: Mapped[str] = mapped_column(String(30))
    last_status: Mapped[str] = mapped_column(String(20), index=True)
    last_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_success_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_success_item_count: Mapped[int] = mapped_column(Integer, default=0)
    latest_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)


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



class WatchdogAlertState(Base):
    __tablename__ = "watchdog_alert_state"

    id: Mapped[int] = mapped_column(primary_key=True)
    active_signature: Mapped[list[str]] = mapped_column(JSON)
    generation: Mapped[int] = mapped_column(Integer)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class NotificationOutbox(Base):
    __tablename__ = "notification_outbox"
    __table_args__ = (
        UniqueConstraint("event_key", name="uq_notification_outbox_event_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    event_key: Mapped[str] = mapped_column(String(64))
    channel: Mapped[str] = mapped_column(String(20), index=True)
    event_type: Mapped[str] = mapped_column(String(20), index=True)
    signature: Mapped[list[str]] = mapped_column(JSON)
    message: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), index=True)
    attempts: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    next_attempt_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    lease_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error_code: Mapped[str | None] = mapped_column(String(80), nullable=True)


_L2_DIGEST_RE = re.compile(r"^[0-9a-f]{64}$")
_L2_DECIMAL_RE = re.compile(r"^(?:0|[1-9][0-9]*)(?:\.[0-9]+)?$")


def _validate_persisted_l2_observation(
    symbol: str, last_update_id: int, observation: Any
) -> None:
    """Fail closed on malformed typed L2 evidence before it enters JSON history."""
    required = {
        "schema_version", "source_id", "provider_id", "upstream_ids",
        "instrument", "market_type", "endpoint", "base_asset", "quote_asset",
        "event_time", "received_at", "sequence_id", "bids", "asks",
        "raw_payload_sha256", "evidence_sha256", "evidence_hash_semantics",
        "snapshot_payload_sha256", "normalized_book_sha256", "previous_evidence_sha256",
        "event_payload_sha256", "snapshot_update_id", "first_update_id",
        "latest_update_id", "applied_event_count",
    }
    if not isinstance(observation, dict) or set(observation) != required:
        raise ValueError("Typed L2 observation has an invalid schema")
    if observation["schema_version"] != 2:
        raise ValueError("Unsupported typed L2 observation schema")
    normalized_symbol = symbol.strip().upper()
    if (
        observation["instrument"] != normalized_symbol
        or observation["market_type"] != "spot"
        or not all(isinstance(observation.get(key), str) and observation[key].strip()
                   for key in ("source_id", "provider_id", "instrument", "endpoint",
                               "base_asset", "quote_asset", "sequence_id",
                               "evidence_hash_semantics"))
    ):
        raise ValueError("Typed L2 observation identity is inconsistent")
    # This persisted path currently accepts only the Binance Spot adapter. Do not
    # let caller-supplied labels disguise another venue or an unknown lineage.
    if (
        observation["source_id"] != "binance_spot_l2"
        or observation["provider_id"] != "binance"
        or observation["endpoint"] != "binance_spot_ws_diff_depth+rest_depth_snapshot"
        or observation["upstream_ids"] != ["exchange:binance"]
        or observation["base_asset"] + observation["quote_asset"] != normalized_symbol
    ):
        raise ValueError("Typed L2 provider lineage or asset identity is inconsistent")
    if (
        not isinstance(observation["sequence_id"], str)
        or not re.fullmatch(r"[0-9]+", observation["sequence_id"])
        or observation["sequence_id"] != str(last_update_id)
    ):
        raise ValueError("Typed L2 sequence does not match stored sample")
    roots = observation["upstream_ids"]
    if not isinstance(roots, list) or not roots or any(
        not isinstance(root, str) or not root.strip() for root in roots
    ) or len(set(roots)) != len(roots):
        raise ValueError("Typed L2 upstream lineage is invalid")
    for field in (
        "raw_payload_sha256", "evidence_sha256", "snapshot_payload_sha256",
        "normalized_book_sha256", "previous_evidence_sha256",
    ):
        if not isinstance(observation[field], str) or not _L2_DIGEST_RE.fullmatch(observation[field]):
            raise ValueError(f"Typed L2 {field} is invalid")
    event_hashes = observation["event_payload_sha256"]
    if (
        not isinstance(event_hashes, list) or len(event_hashes) > 5000
        or any(not isinstance(item, str) or not _L2_DIGEST_RE.fullmatch(item) for item in event_hashes)
    ):
        raise ValueError("Typed L2 event evidence list is invalid")
    if (
        isinstance(observation["applied_event_count"], bool)
        or not isinstance(observation["applied_event_count"], int)
        or observation["applied_event_count"] < max(1, len(event_hashes))
        or isinstance(observation["snapshot_update_id"], bool)
        or not isinstance(observation["snapshot_update_id"], int)
        or observation["snapshot_update_id"] < 0
        or observation["first_update_id"] is None
        or isinstance(observation["latest_update_id"], bool)
        or not isinstance(observation["latest_update_id"], int)
        or observation["latest_update_id"] != last_update_id
        or observation["latest_update_id"] < observation["snapshot_update_id"]
        or observation["first_update_id"] is not None
           and (isinstance(observation["first_update_id"], bool)
                or not isinstance(observation["first_update_id"], int)
                or observation["first_update_id"] < 0
                or observation["first_update_id"] > observation["latest_update_id"])
    ):
        raise ValueError("Typed L2 bridge sequence metadata is invalid")
    if event_hashes and observation["raw_payload_sha256"] != event_hashes[-1]:
        raise ValueError("Typed L2 latest raw event hash does not match bridge segment")
    seed = hashlib.sha256(
        b"binance-spot-l2-snapshot-v1:" + bytes.fromhex(observation["snapshot_payload_sha256"])
    ).hexdigest()
    chain = observation["previous_evidence_sha256"]
    if chain == seed:
        pass
    for event_hash in event_hashes:
        chain = hashlib.sha256(
            b"binance-spot-l2-bridge-v1:"
            + bytes.fromhex(chain) + bytes.fromhex(event_hash)
        ).hexdigest()
    normalized_book = {
        "symbol": normalized_symbol,
        "last_update_id": last_update_id,
        "bids": observation["bids"],
        "asks": observation["asks"],
    }
    normalized_bytes = json.dumps(
        normalized_book, sort_keys=True, separators=(",", ":"),
        ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")
    normalized_digest = hashlib.sha256(normalized_bytes).hexdigest()
    if normalized_digest != observation["normalized_book_sha256"]:
        raise ValueError("Typed L2 normalized book digest does not match stored levels")
    checkpoint_digest = hashlib.sha256(
        b"binance-spot-l2-checkpoint-v1:"
        + bytes.fromhex(chain) + bytes.fromhex(normalized_digest)
    ).hexdigest()
    if checkpoint_digest != observation["evidence_sha256"]:
        raise ValueError("Typed L2 evidence checkpoint digest does not match event segment and book")
    try:
        event_time = datetime.fromisoformat(observation["event_time"].replace("Z", "+00:00"))
        received_at = datetime.fromisoformat(observation["received_at"].replace("Z", "+00:00"))
    except (AttributeError, TypeError, ValueError) as exc:
        raise ValueError("Typed L2 timestamps are invalid") from exc
    if (
        event_time.tzinfo is None or event_time.utcoffset() is None
        or received_at.tzinfo is None or received_at.utcoffset() is None
        or received_at < event_time
    ):
        raise ValueError("Typed L2 timestamps must be aware and ordered")

    def validate_side(levels: Any, *, bids: bool) -> None:
        if not isinstance(levels, list) or not levels or len(levels) > 5000:
            raise ValueError("Typed L2 book side must contain between 1 and 5000 levels")
        previous: Decimal | None = None
        for level in levels:
            if not isinstance(level, list) or len(level) != 2:
                raise ValueError("Typed L2 level must contain price and quantity")
            if any(not isinstance(value, str) or not _L2_DECIMAL_RE.fullmatch(value) for value in level):
                raise ValueError("Typed L2 levels must use canonical decimal strings")
            price, quantity = (Decimal(value) for value in level)
            if not price.is_finite() or not quantity.is_finite() or price <= 0 or quantity <= 0:
                raise ValueError("Typed L2 levels must be positive finite decimals")
            if previous is not None and ((bids and price >= previous) or (not bids and price <= previous)):
                raise ValueError("Typed L2 levels are not strictly price sorted")
            previous = price

    validate_side(observation["bids"], bids=True)
    validate_side(observation["asks"], bids=False)
    if Decimal(observation["bids"][0][0]) >= Decimal(observation["asks"][0][0]):
        raise ValueError("Typed L2 book is crossed")


class OrderBookSample(Base):
    __tablename__ = "order_book_samples"
    __table_args__ = (UniqueConstraint("symbol", "observed_at", name="uq_order_book_samples_symbol_observed_at"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20), index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    last_update_id: Mapped[int] = mapped_column(BigInteger)
    data_status: Mapped[str] = mapped_column(String(40))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class OKXSpotBookObservation(Base):
    """Provider-isolated immutable OKX Spot L2 observations; never a Binance quality input."""
    __tablename__ = "okx_spot_book_observations"
    __table_args__ = (
        UniqueConstraint(
            "provider_id", "instrument", "sequence_id",
            name="uq_okx_spot_book_provider_instrument_sequence",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[str] = mapped_column(String(40), default="okx")
    source_id: Mapped[str] = mapped_column(String(80))
    instrument: Mapped[str] = mapped_column(String(30), index=True)
    endpoint: Mapped[str] = mapped_column(String(120))
    sequence_id: Mapped[str] = mapped_column(String(40))
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    raw_payload_sha256: Mapped[str] = mapped_column(String(64))
    normalized_book_sha256: Mapped[str] = mapped_column(String(64))
    observation_payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class IndependentSpotBookObservation(Base):
    """Append-only Coinbase/Kraken L2 evidence without fabricated venue sequences."""
    __tablename__ = "independent_spot_book_observations"
    __table_args__ = (
        UniqueConstraint(
            "provider_id", "instrument", "evidence_sha256",
            name="uq_independent_spot_book_provider_instrument_evidence",
        ),
        Index(
            "ix_independent_spot_book_provider_instrument_event_time",
            "provider_id", "instrument", "event_time",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    provider_id: Mapped[str] = mapped_column(String(40))
    source_id: Mapped[str] = mapped_column(String(80))
    instrument: Mapped[str] = mapped_column(String(30))
    market_type: Mapped[str] = mapped_column(String(20))
    endpoint: Mapped[str] = mapped_column(String(160))
    upstream_ids: Mapped[list[str]] = mapped_column(JSON)
    sequence_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    sequence_semantics: Mapped[str] = mapped_column(String(100))
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    snapshot_received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    persisted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    raw_payload_sha256: Mapped[str] = mapped_column(String(64))
    snapshot_payload_sha256: Mapped[str] = mapped_column(String(64))
    previous_evidence_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    evidence_sha256: Mapped[str] = mapped_column(String(64))
    evidence_hash_semantics: Mapped[str] = mapped_column(String(120))
    normalized_book_sha256: Mapped[str] = mapped_column(String(64))
    applied_event_count: Mapped[int] = mapped_column(Integer)
    provider_metadata: Mapped[dict[str, str]] = mapped_column(JSON)
    observation_payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class AggregateTradeRecord(Base):
    """Immutable normalized public trade event, unique per venue symbol and aggregate ID."""
    __tablename__ = "aggregate_trade_records"
    __table_args__ = (
        UniqueConstraint("symbol", "aggregate_trade_id", name="uq_aggregate_trade_symbol_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20), index=True)
    aggregate_trade_id: Mapped[int] = mapped_column(BigInteger)
    price: Mapped[Decimal] = mapped_column(Numeric(28, 12))
    quantity: Mapped[Decimal] = mapped_column(Numeric(32, 12))
    quote_quantity: Mapped[Decimal] = mapped_column(Numeric(38, 12))
    trade_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    aggressor_side: Mapped[str] = mapped_column(String(4))
    source: Mapped[str] = mapped_column(String(40))
    payload_hash: Mapped[str] = mapped_column(String(64))
    source_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    provider: Mapped[str | None] = mapped_column(String(40), nullable=True)
    market_type: Mapped[str | None] = mapped_column(String(20), nullable=True)
    endpoint_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    upstream_roots: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    ingested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    provenance_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)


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


def _validate_btc_quote_event_time(
    event_time: datetime, observed_at: datetime, max_quote_age_seconds: int,
    max_future_skew_seconds: int = 0,
) -> None:
    if (
        not isinstance(event_time, datetime)
        or event_time.tzinfo is None
        or event_time.utcoffset() is None
        or not isinstance(observed_at, datetime)
        or observed_at.tzinfo is None
        or observed_at.utcoffset() is None
        or type(max_quote_age_seconds) is not int
        or max_quote_age_seconds < 1
        or type(max_future_skew_seconds) is not int
        or max_future_skew_seconds < 0
    ):
        raise ValueError("BTC quote freshness policy or timestamps are invalid")
    age = _utc(observed_at) - _utc(event_time)
    if (
        age < -timedelta(seconds=max_future_skew_seconds)
        or age > timedelta(seconds=max_quote_age_seconds)
    ):
        raise ValueError("BTC quote event time is outside the configured freshness window")


def _hyperliquid_snapshot_json_value(value: Any) -> Any:
    """Convert provider dataclasses to strict, loss-aware JSON primitives."""
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("Hyperliquid source snapshot contains a non-finite float")
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Hyperliquid source snapshot contains a non-finite Decimal")
        return str(value)
    if isinstance(value, datetime):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Hyperliquid source snapshot contains a naive datetime")
        return value.astimezone(UTC).isoformat()
    if is_dataclass(value) and not isinstance(value, type):
        return {
            item.name: _hyperliquid_snapshot_json_value(getattr(value, item.name))
            for item in fields(value)
        }
    if isinstance(value, dict):
        if any(not isinstance(key, str) for key in value):
            raise ValueError("Hyperliquid source snapshot object keys must be strings")
        return {
            key: _hyperliquid_snapshot_json_value(item)
            for key, item in value.items()
        }
    if isinstance(value, (tuple, list)):
        return [_hyperliquid_snapshot_json_value(item) for item in value]
    raise ValueError(f"Unsupported value in Hyperliquid source snapshot: {type(value).__name__}")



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




class HyperliquidPortfolioObservation(Base):
    __tablename__ = "hyperliquid_portfolio_observations"
    __table_args__ = (
        UniqueConstraint(
            "venue", "account", "window", "metric", "occurred_at",
            name="uq_hyperliquid_portfolio_observation_identity",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    venue: Mapped[str] = mapped_column(String(30), index=True)
    account: Mapped[str] = mapped_column(String(42), index=True)
    window: Mapped[str] = mapped_column(String(30), index=True)
    metric: Mapped[str] = mapped_column(String(20), index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    value: Mapped[str] = mapped_column(String(80))
    source: Mapped[str] = mapped_column(String(100), index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ranking_eligible: Mapped[bool] = mapped_column(default=False)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class HyperliquidPortfolioIngestion(Base):
    __tablename__ = "hyperliquid_portfolio_ingestions"

    id: Mapped[int] = mapped_column(primary_key=True)
    venue: Mapped[str] = mapped_column(String(30), index=True)
    account: Mapped[str] = mapped_column(String(42), index=True)
    source: Mapped[str] = mapped_column(String(100), index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    windows_count: Mapped[int] = mapped_column(Integer)
    points_count: Mapped[int] = mapped_column(Integer)
    completeness: Mapped[str] = mapped_column(String(100))
    ranking_eligible: Mapped[bool] = mapped_column(default=False)
    windows_payload: Mapped[dict[str, Any]] = mapped_column(JSON)




class HyperliquidAccountFamilySnapshot(Base):
    __tablename__ = "hyperliquid_account_family_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    venue: Mapped[str] = mapped_column(String(30), index=True)
    requested_account: Mapped[str] = mapped_column(String(42), index=True)
    role: Mapped[str] = mapped_column(String(20))
    master_account: Mapped[str | None] = mapped_column(String(42), nullable=True, index=True)
    members: Mapped[list[str]] = mapped_column(JSON)
    scope_verified: Mapped[bool] = mapped_column(default=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(100), index=True)
    completeness: Mapped[str] = mapped_column(String(100))
    raw_role_payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    raw_subaccounts_payload: Mapped[list[dict[str, Any]]] = mapped_column(JSON)




class HyperliquidUserVaultEquitySnapshot(Base):
    __tablename__ = "hyperliquid_user_vault_equity_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    venue: Mapped[str] = mapped_column(String(30), index=True)
    account: Mapped[str] = mapped_column(String(42), index=True)
    vault_address: Mapped[str] = mapped_column(String(42), index=True)
    equity: Mapped[str] = mapped_column(String(80))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    source: Mapped[str] = mapped_column(String(100), index=True)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class HyperliquidVaultDetailsSnapshot(Base):
    __tablename__ = "hyperliquid_vault_details_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    venue: Mapped[str] = mapped_column(String(30), index=True)
    vault_address: Mapped[str] = mapped_column(String(42), index=True)
    leader: Mapped[str] = mapped_column(String(42), index=True)
    user: Mapped[str | None] = mapped_column(String(42), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(200))
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    apr: Mapped[str | None] = mapped_column(String(80), nullable=True)
    leader_fraction: Mapped[str | None] = mapped_column(String(80), nullable=True)
    leader_commission: Mapped[str | None] = mapped_column(String(80), nullable=True)
    max_distributable: Mapped[str | None] = mapped_column(String(80), nullable=True)
    max_withdrawable: Mapped[str | None] = mapped_column(String(80), nullable=True)
    is_closed: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    allow_deposits: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    always_close_on_withdraw: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class HyperliquidVaultDiscoveryIngestion(Base):
    __tablename__ = "hyperliquid_vault_discovery_ingestions"

    id: Mapped[int] = mapped_column(primary_key=True)
    venue: Mapped[str] = mapped_column(String(30), index=True)
    account: Mapped[str] = mapped_column(String(42), index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    source: Mapped[str] = mapped_column(String(100), index=True)
    positions_count: Mapped[int] = mapped_column(Integer)
    details_count: Mapped[int] = mapped_column(Integer)
    details_complete: Mapped[bool] = mapped_column(Boolean)
    stop_reason: Mapped[str | None] = mapped_column(String(80), nullable=True)
    completeness: Mapped[str] = mapped_column(String(100))
    vault_addresses: Mapped[list[str]] = mapped_column(JSON)
    raw_equities_payload: Mapped[list[dict[str, Any]]] = mapped_column(JSON)


class HyperliquidReconciliationRun(Base):
    __tablename__ = "hyperliquid_reconciliation_runs"
    __table_args__ = (
        UniqueConstraint("venue", "account", "report_hash", name="uq_hyperliquid_reconciliation_report_hash"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    venue: Mapped[str] = mapped_column(String(30), index=True)
    account: Mapped[str] = mapped_column(String(42), index=True)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    report_hash: Mapped[str] = mapped_column(String(64))
    source_snapshot_refs: Mapped[dict[str, Any]] = mapped_column(JSON)
    report_payload: Mapped[dict[str, Any]] = mapped_column(JSON)
    verified_return_available: Mapped[bool] = mapped_column(default=False)
    ranking_eligible: Mapped[bool] = mapped_column(default=False)


class HyperliquidCollectionSourceSnapshot(Base):
    __tablename__ = "hyperliquid_collection_source_snapshots"
    __table_args__ = (
        UniqueConstraint(
            "venue", "account", "source_key", "payload_hash",
            name="uq_hl_collection_source_snapshot_content",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    venue: Mapped[str] = mapped_column(String(30), index=True)
    account: Mapped[str] = mapped_column(String(42), index=True)
    source_key: Mapped[str] = mapped_column(String(40), index=True)
    captured_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    source_payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class HyperliquidCollectionCycle(Base):
    __tablename__ = "hyperliquid_collection_cycles"

    cycle_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    venue: Mapped[str] = mapped_column(String(30), index=True)
    root_account: Mapped[str] = mapped_column(String(42), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    cycle_payload: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)


class RiskAuditEvent(Base):
    """Append-only, idempotent audit record for risk decisions."""

    __tablename__ = "risk_audit_events"
    __table_args__ = (
        UniqueConstraint("event_key", name="uq_risk_audit_events_event_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    event_key: Mapped[str] = mapped_column(String(64), index=True)
    state: Mapped[str] = mapped_column(String(20), index=True)
    profile_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class PaperPortfolio(Base):
    """Virtual-only portfolio account with one declared base-currency cash balance."""

    __tablename__ = "paper_portfolios"

    strategy_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    base_currency: Mapped[str] = mapped_column(String(3), default="USD")
    initial_cash: Mapped[Decimal] = mapped_column(Numeric(28, 10))
    cash_balance: Mapped[Decimal] = mapped_column(Numeric(28, 10))
    status: Mapped[str] = mapped_column(String(20), default="ACTIVE", index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PaperPosition(Base):
    """Average-cost open position maintained transactionally with ledger events."""

    __tablename__ = "paper_positions"
    __table_args__ = (
        UniqueConstraint("strategy_id", "asset", name="uq_paper_positions_strategy_asset"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    strategy_id: Mapped[str] = mapped_column(String(80), index=True)
    asset: Mapped[str] = mapped_column(String(40), index=True)
    quantity: Mapped[Decimal] = mapped_column(ExactDecimalText())
    average_cost: Mapped[Decimal] = mapped_column(ExactDecimalText())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PaperLedgerEvent(Base):
    """Append-only virtual cash/fill journal with idempotent event identity."""

    __tablename__ = "paper_ledger_events"
    __table_args__ = (
        UniqueConstraint("event_key", name="uq_paper_ledger_events_event_key"),
        Index(
            "uq_paper_ledger_events_risk_event_id",
            "risk_event_id",
            unique=True,
            sqlite_where=text("risk_event_id IS NOT NULL"),
            postgresql_where=text("risk_event_id IS NOT NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    event_key: Mapped[str] = mapped_column(String(64), index=True)
    strategy_id: Mapped[str] = mapped_column(String(80), index=True)
    event_type: Mapped[str] = mapped_column(String(24), index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    asset: Mapped[str | None] = mapped_column(String(40), nullable=True)
    side: Mapped[str | None] = mapped_column(String(8), nullable=True)
    quantity: Mapped[Decimal | None] = mapped_column(ExactDecimalText(), nullable=True)
    price: Mapped[Decimal | None] = mapped_column(ExactDecimalText(), nullable=True)
    fee: Mapped[Decimal] = mapped_column(Numeric(28, 10), default=Decimal("0"))
    cash_delta: Mapped[Decimal] = mapped_column(Numeric(28, 10))
    realized_pnl: Mapped[Decimal] = mapped_column(Numeric(28, 10), default=Decimal("0"))
    risk_event_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    risk_event_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class PaperEquitySnapshot(Base):
    """Immutable complete valuation snapshot for a virtual paper portfolio."""

    __tablename__ = "paper_equity_snapshots"
    __table_args__ = (
        UniqueConstraint("snapshot_key", name="uq_paper_equity_snapshots_snapshot_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    snapshot_key: Mapped[str] = mapped_column(String(64), index=True)
    strategy_id: Mapped[str] = mapped_column(String(80), index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    equity_usd: Mapped[Decimal] = mapped_column(Numeric(28, 10))
    cash_balance_usd: Mapped[Decimal] = mapped_column(Numeric(28, 10))
    market_value_usd: Mapped[Decimal] = mapped_column(Numeric(28, 10))
    unrealized_pnl_usd: Mapped[Decimal] = mapped_column(Numeric(28, 10))
    payload_hash: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class PaperPortfolioValuationSnapshot(Base):
    """Append-only complete valuation snapshot in the portfolio's declared base currency."""

    __tablename__ = "paper_portfolio_valuation_snapshots"
    __table_args__ = (
        UniqueConstraint("snapshot_key", name="uq_paper_portfolio_valuation_snapshot_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    snapshot_key: Mapped[str] = mapped_column(String(64), index=True)
    strategy_id: Mapped[str] = mapped_column(String(80), index=True)
    base_currency: Mapped[str] = mapped_column(String(3), index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    equity: Mapped[Decimal] = mapped_column(ExactDecimalNumeric())
    cash_balance: Mapped[Decimal] = mapped_column(ExactDecimalNumeric())
    market_value: Mapped[Decimal] = mapped_column(ExactDecimalNumeric())
    unrealized_pnl: Mapped[Decimal] = mapped_column(ExactDecimalNumeric())
    payload_hash: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class PaperTradingRun(Base):
    """Durable identity and lifecycle for one isolated paper-observation run."""

    __tablename__ = "paper_trading_runs"

    run_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    strategy_id: Mapped[str] = mapped_column(String(80), index=True)
    status: Mapped[str] = mapped_column(String(16), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    last_observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    config_hash: Mapped[str] = mapped_column(String(64))
    config: Mapped[dict[str, Any]] = mapped_column(JSON)
    observations_count: Mapped[int] = mapped_column(Integer, default=0)
    blocked_count: Mapped[int] = mapped_column(Integer, default=0)
    last_reconciliation_status: Mapped[str | None] = mapped_column(String(16), nullable=True)


class PaperRunObservation(Base):
    """Append-only, provenance-bearing valuation or blocked observation cycle."""

    __tablename__ = "paper_run_observations"
    __table_args__ = (
        UniqueConstraint("run_id", "observation_key", name="uq_paper_run_observation_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[str] = mapped_column(String(64), index=True)
    observation_key: Mapped[str] = mapped_column(String(64))
    strategy_id: Mapped[str] = mapped_column(String(80), index=True)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(16), index=True)
    reconciliation_status: Mapped[str] = mapped_column(String(16))
    equity_snapshot_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    btc_valuation_snapshot_key: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    payload_hash: Mapped[str] = mapped_column(String(64))
    payload: Mapped[dict[str, Any]] = mapped_column(JSON)


class AggregateTradeIdSnapshot:
    """Bounded aggregate-trade ID reader bound to one database snapshot."""

    def __init__(self, connection: Any) -> None:
        self._connection = connection

    @staticmethod
    def _normalize_symbol(symbol: str) -> str:
        normalized = str(symbol).strip().upper()
        if not normalized or not normalized.isalnum() or len(normalized) > 20:
            raise ValueError("Invalid aggregate-trade symbol")
        return normalized

    async def get_aggregate_trade_id_bounds(self, symbol: str) -> tuple[int, int] | None:
        normalized = self._normalize_symbol(symbol)
        bounds = (
            await self._connection.execute(
                select(
                    func.min(AggregateTradeRecord.aggregate_trade_id),
                    func.max(AggregateTradeRecord.aggregate_trade_id),
                ).where(AggregateTradeRecord.symbol == normalized)
            )
        ).one()
        if bounds[0] is None or bounds[1] is None:
            return None
        return int(bounds[0]), int(bounds[1])

    async def get_aggregate_trade_ids(
        self,
        symbol: str,
        *,
        after_id: int | None = None,
        through_id: int | None = None,
        limit: int = 5000,
    ) -> list[int]:
        normalized = self._normalize_symbol(symbol)
        if type(limit) is not int or not 1 <= limit <= 20_000:
            raise ValueError("limit must be between 1 and 20000")
        if after_id is not None and (type(after_id) is not int or after_id < 0):
            raise ValueError("after_id must be a non-negative integer")
        if through_id is not None and (type(through_id) is not int or through_id < 0):
            raise ValueError("through_id must be a non-negative integer")
        if after_id is not None and through_id is not None and after_id >= through_id:
            return []
        statement = select(AggregateTradeRecord.aggregate_trade_id).where(
            AggregateTradeRecord.symbol == normalized
        )
        if after_id is not None:
            statement = statement.where(AggregateTradeRecord.aggregate_trade_id > after_id)
        if through_id is not None:
            statement = statement.where(AggregateTradeRecord.aggregate_trade_id <= through_id)
        statement = statement.order_by(AggregateTradeRecord.aggregate_trade_id.asc()).limit(limit)
        return [int(value) for value in (await self._connection.scalars(statement)).all()]


_INDEPENDENT_L2_NO_SEQUENCE = "venue_protocol_has_no_monotonic_sequence_cursor"

_INDEPENDENT_L2_PROVIDERS = {
    "coinbase_exchange": {
        "source_id": "coinbase_exchange_spot_l2",
        "upstream_ids": ("exchange:coinbase",),
        "endpoint": "wss://ws-feed.exchange.coinbase.com#level2_batch",
        "separator": "-",
        "evidence_semantics": "coinbase_exchange_spot_l2_snapshot_update_chain_v1",
        "provider_metadata": (("channel", "level2_batch"),),
    },
    "kraken_spot": {
        "source_id": "kraken_spot_v2_l2",
        "upstream_ids": ("exchange:kraken",),
        "endpoint": "wss://ws.kraken.com/v2#book",
        "separator": "/",
        "evidence_semantics": "kraken_spot_v2_l2_snapshot_checksum_update_chain_v1",
    },
}


def _independent_spot_l2_observation_payload(
    observation: L2BookObservation,
) -> dict[str, Any]:
    """Validate allowlisted sequence-less venue evidence and return canonical JSON payload."""
    if not isinstance(observation, L2BookObservation):
        raise ValueError("independent Spot L2 persistence requires L2BookObservation")
    provider_id = observation.lineage.provider_id
    policy = _INDEPENDENT_L2_PROVIDERS.get(provider_id)
    if policy is None:
        raise ValueError("independent Spot L2 provider is not allowlisted")
    if (
        observation.source_id != policy["source_id"]
        or observation.lineage.upstream_ids != policy["upstream_ids"]
        or observation.lineage.endpoint != policy["endpoint"]
        or observation.lineage.market_type != "spot"
        or observation.sequence_id is not None
        or observation.sequence_semantics != _INDEPENDENT_L2_NO_SEQUENCE
        or observation.evidence_hash_semantics != policy["evidence_semantics"]
        or observation.provider_metadata != (
            policy["provider_metadata"]
            if provider_id == "coinbase_exchange"
            else observation.provider_metadata
        )
    ):
        raise ValueError("independent Spot L2 provider lineage or sequence semantics are inconsistent")
    if provider_id == "kraken_spot":
        metadata = dict(observation.provider_metadata)
        checksum = metadata.get("checksum_crc32")
        if (
            observation.provider_metadata[:1] != (("channel", "book"),)
            or not isinstance(checksum, str)
            or not checksum.isdigit()
            or not 0 <= int(checksum) <= 0xFFFFFFFF
            or len(observation.provider_metadata) != 2
        ):
            raise ValueError("Kraken L2 checksum metadata is invalid")
    instrument = observation.instrument
    separator = policy["separator"]
    if not isinstance(instrument, str) or instrument.count(separator) != 1:
        raise ValueError("independent Spot L2 instrument format is invalid")
    base_asset, quote_asset = instrument.split(separator, 1)
    if (
        not base_asset or not quote_asset
        or base_asset != observation.base_asset
        or quote_asset != observation.quote_asset
        or instrument != instrument.upper()
    ):
        raise ValueError("independent Spot L2 base/quote mapping is inconsistent")
    if (
        observation.snapshot_payload_sha256 is None
        or observation.snapshot_received_at is None
        or observation.evidence_sha256 is None
        or observation.normalized_book_sha256 is None
        or type(observation.applied_event_count) is not int
        or not 0 <= observation.applied_event_count <= 5000
        or len(observation.bids) > 5000
        or len(observation.asks) > 5000
    ):
        raise ValueError("independent Spot L2 evidence bundle is incomplete")
    seed = hashlib.sha256(
        f"{provider_id}-spot-l2-snapshot-v1:".encode("ascii")
        + bytes.fromhex(observation.snapshot_payload_sha256)
    ).hexdigest()
    if observation.applied_event_count == 0:
        if observation.previous_evidence_sha256 is not None:
            raise ValueError("snapshot checkpoint cannot have a previous evidence hash")
        if observation.raw_payload_sha256 != observation.snapshot_payload_sha256:
            raise ValueError("snapshot checkpoint raw digest must match snapshot digest")
        expected_evidence = seed
    else:
        if observation.previous_evidence_sha256 is None:
            raise ValueError("update checkpoint requires previous evidence hash")
        if (
            observation.applied_event_count == 1
            and observation.previous_evidence_sha256 != seed
        ):
            raise ValueError("first update checkpoint must link to snapshot seed")
        expected_evidence = hashlib.sha256(
            f"{provider_id}-spot-l2-update-v1:".encode("ascii")
            + bytes.fromhex(observation.previous_evidence_sha256)
            + bytes.fromhex(observation.raw_payload_sha256)
        ).hexdigest()
    if expected_evidence != observation.evidence_sha256:
        raise ValueError("independent Spot L2 evidence chain is inconsistent")

    bids = [[str(price), str(quantity)] for price, quantity in observation.bids]
    asks = [[str(price), str(quantity)] for price, quantity in observation.asks]
    normalized_digest = canonical_payload_sha256({
        "provider_id": provider_id,
        "instrument": instrument,
        "bids": bids,
        "asks": asks,
    })
    if normalized_digest != observation.normalized_book_sha256:
        raise ValueError("independent Spot L2 normalized book digest mismatch")

    persisted_at = datetime.now(UTC)
    payload = {
        "schema_version": 1,
        "source_id": observation.source_id,
        "provider_id": provider_id,
        "upstream_ids": list(observation.lineage.upstream_ids),
        "instrument": instrument,
        "market_type": observation.lineage.market_type,
        "endpoint": observation.lineage.endpoint,
        "base_asset": base_asset,
        "quote_asset": quote_asset,
        "event_time": _utc(observation.event_time).isoformat(),
        "received_at": _utc(observation.received_at).isoformat(),
        "snapshot_received_at": _utc(observation.snapshot_received_at).isoformat(),
        "persisted_at": persisted_at.isoformat(),
        "sequence_id": None,
        "sequence_semantics": observation.sequence_semantics,
        "bids": bids,
        "asks": asks,
        "raw_payload_sha256": observation.raw_payload_sha256,
        "snapshot_payload_sha256": observation.snapshot_payload_sha256,
        "previous_evidence_sha256": observation.previous_evidence_sha256,
        "evidence_sha256": observation.evidence_sha256,
        "evidence_hash_semantics": observation.evidence_hash_semantics,
        "normalized_book_sha256": normalized_digest,
        "applied_event_count": observation.applied_event_count,
        "provider_metadata": dict(observation.provider_metadata),
    }
    return payload


class MarketStore:
    """Small async repository. Defaults to local SQLite; accepts PostgreSQL URLs."""

    def __init__(self, database_url: str | None = None) -> None:
        url = database_url or os.getenv("DATABASE_URL", "sqlite+aiosqlite:///./portal.db")
        if url.startswith("postgresql://"):
            url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
        self.engine = create_async_engine(url, pool_pre_ping=True)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        # SQLite has no SELECT FOR UPDATE; serialize paper fills within this store instance.
        # PostgreSQL keeps using database row locks for cross-process serialization.
        self._paper_fill_lock = asyncio.Lock()

    @asynccontextmanager
    async def aggregate_trade_id_snapshot(self):
        """Yield a read-only, repeatable snapshot for a complete aggregate-ID audit.

        SQLite uses an explicit read transaction (and therefore a stable WAL snapshot).
        PostgreSQL uses REPEATABLE READ + READ ONLY. No general store isolation settings
        or write paths are changed.
        """
        async with self.engine.connect() as connection:
            dialect = self.engine.dialect.name
            if dialect == "sqlite":
                # SQLite's legacy driver does not begin a transaction for SELECT.
                # Explicit BEGIN is required before the first bounds query.
                await connection.exec_driver_sql("BEGIN")
            elif dialect == "postgresql":
                connection = await connection.execution_options(
                    isolation_level="REPEATABLE READ"
                )
                await connection.begin()
                # Must be the first SQL statement in the PostgreSQL transaction.
                await connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            else:
                raise RuntimeError(
                    f"Aggregate-trade snapshot audit is unsupported for {dialect!r}"
                )
            try:
                yield AggregateTradeIdSnapshot(connection)
            finally:
                if connection.in_transaction():
                    await connection.rollback()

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
        from bot import market_research_storage  # noqa: F401 — register append-only research tables
        from bot import btc_quorum_policy_storage  # noqa: F401 — register immutable BTC risk policy tables
        from bot import btc_policy_approval_storage  # noqa: F401 — register signed BTC approval tables
        from bot import btc_security_storage  # noqa: F401 — register BTC security role events
        from bot import btc_security_sessions  # noqa: F401 — register BTC admin sessions
        from bot import btc_security_oidc_transactions  # noqa: F401 — register BTC OIDC transactions
        from bot import venue_market_data_storage  # noqa: F401 — register provider-neutral Spot evidence
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    async def check_ready(self) -> None:
        """Verify DB connectivity and that all required tables exist."""
        async with self.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
            tables = await connection.run_sync(
                lambda sync_connection: set(inspect(sync_connection).get_table_names())
            )
        required = {
            "btc_candles", "thorchain_pool_snapshots", "service_heartbeats",
            "news_articles", "protection_audit_events", "stablecoin_price_observations",
            "order_book_samples", "independent_spot_book_observations", "copy_trader_snapshots", "hyperliquid_ledger_events",
            "hyperliquid_ledger_ingestions", "hyperliquid_fill_events",
            "hyperliquid_fill_ingestions", "hyperliquid_portfolio_observations",
            "hyperliquid_portfolio_ingestions", "hyperliquid_account_family_snapshots",
            "hyperliquid_user_vault_equity_snapshots", "hyperliquid_vault_details_snapshots",
            "hyperliquid_vault_discovery_ingestions", "hyperliquid_reconciliation_runs",
            "hyperliquid_collection_source_snapshots", "hyperliquid_collection_cycles",
            "watchdog_alert_state", "notification_outbox", "risk_audit_events",
            "paper_portfolios", "paper_positions", "paper_ledger_events", "paper_equity_snapshots",
            "paper_portfolio_valuation_snapshots",
            "aggregate_trade_records", "market_source_versions", "raw_spot_observations",
            "venue_spot_l2_evidence", "venue_spot_trade_evidence",
            "venue_spot_stream_checkpoint",
            "canonical_root_registry_snapshots", "canonical_source_version_pins",
            "btc_quorum_risk_policy_snapshots", "btc_quorum_risk_policy_pins",
            "btc_policy_reviewer_keys", "btc_policy_reviewer_key_events",
            "btc_policy_approval_decisions", "btc_security_role_events",
            "btc_admin_sessions", "btc_oidc_login_transactions",
            "market_anomaly_events", "market_anomaly_reviews", "research_evidence_records",
        }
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

    async def record_watchdog_alert_transition(
        self,
        signature: list[str] | tuple[str, ...],
        *,
        fault_message: str,
        recovery_message: str,
        now: datetime | None = None,
    ) -> int | None:
        """Persist a fault/recovery transition once and enqueue its Telegram delivery."""
        now = now or datetime.now(UTC)
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("watchdog alert timestamp must be timezone-aware")
        if not isinstance(signature, (list, tuple)) or any(
            not isinstance(item, str) for item in signature
        ):
            raise ValueError("watchdog alert signature must be a list or tuple of strings")
        normalized = sorted(set(signature))
        if len(normalized) > 100 or any(
            not item.strip() or len(item) > 500 for item in normalized
        ):
            raise ValueError("watchdog alert signature is invalid")
        if not isinstance(fault_message, str) or not fault_message.strip():
            raise ValueError("fault_message is required")
        if not isinstance(recovery_message, str) or not recovery_message.strip():
            raise ValueError("recovery_message is required")
        if len(fault_message) > 4000 or len(recovery_message) > 4000:
            raise ValueError("watchdog Telegram messages must not exceed 4000 characters")
        now = _utc(now)
        async with self.sessions() as session:
            async with session.begin():
                state = await session.scalar(
                    select(WatchdogAlertState)
                    .where(WatchdogAlertState.id == 1)
                    .with_for_update()
                )
                if state is None:
                    state = WatchdogAlertState(
                        id=1, active_signature=[], generation=0, updated_at=now
                    )
                    session.add(state)
                    await session.flush()
                previous = list(state.active_signature or [])
                if previous == normalized:
                    return None
                event_type = "fault" if normalized else "recovery"
                event_signature = normalized if normalized else previous
                state.generation += 1
                state.active_signature = normalized
                state.updated_at = now
                event_key = hashlib.sha256(json.dumps(
                    {
                        "generation": state.generation,
                        "event_type": event_type,
                        "signature": event_signature,
                    },
                    sort_keys=True, separators=(",", ":"),
                ).encode("utf-8")).hexdigest()
                row = NotificationOutbox(
                    event_key=event_key,
                    channel="telegram",
                    event_type=event_type,
                    signature=event_signature,
                    message=fault_message if normalized else recovery_message,
                    status="pending",
                    attempts=0,
                    created_at=now,
                    next_attempt_at=now,
                    lease_until=None,
                    sent_at=None,
                    last_error_code=None,
                )
                session.add(row)
                await session.flush()
                return int(row.id)

    async def claim_notification_outbox_event(
        self, *, now: datetime | None = None, lease_seconds: int = 60
    ) -> dict[str, Any] | None:
        now = now or datetime.now(UTC)
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("notification claim timestamp must be timezone-aware")
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int) or not 10 <= lease_seconds <= 300:
            raise ValueError("notification lease_seconds must be between 10 and 300")
        now = _utc(now)
        async with self.sessions() as session:
            async with session.begin():
                # Preserve event order: a later recovery must never overtake an
                # earlier fault whose retry is waiting or whose lease is active.
                row = await session.scalar(
                    select(NotificationOutbox)
                    .where(NotificationOutbox.status.in_(("pending", "sending")))
                    .order_by(NotificationOutbox.created_at, NotificationOutbox.id)
                    .with_for_update()
                    .limit(1)
                )
                if row is None:
                    return None
                if row.status == "pending" and _utc(row.next_attempt_at) > now:
                    return None
                if (
                    row.status == "sending"
                    and row.lease_until is not None
                    and _utc(row.lease_until) > now
                ):
                    return None
                row.status = "sending"
                row.attempts += 1
                row.lease_until = now + timedelta(seconds=lease_seconds)
                return {
                    "id": int(row.id),
                    "event_key": row.event_key,
                    "event_type": row.event_type,
                    "message": row.message,
                    "attempts": row.attempts,
                }

    async def complete_notification_outbox_event(
        self, event_id: int, *, delivered: bool, now: datetime | None = None
    ) -> int:
        now = now or datetime.now(UTC)
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("notification completion timestamp must be timezone-aware")
        if not isinstance(delivered, bool):
            raise ValueError("delivered must be a boolean")
        now = _utc(now)
        async with self.sessions() as session:
            async with session.begin():
                row = await session.scalar(
                    select(NotificationOutbox)
                    .where(NotificationOutbox.id == event_id)
                    .with_for_update()
                )
                if row is None:
                    raise ValueError("notification outbox event does not exist")
                if row.status == "sent" and delivered:
                    return int(row.id)
                if row.status != "sending":
                    raise ValueError("notification outbox event is not claimed")
                row.lease_until = None
                if delivered:
                    row.status = "sent"
                    row.sent_at = now
                    row.last_error_code = None
                else:
                    row.status = "pending"
                    retry_power = min(max(row.attempts - 1, 0), 5)
                    retry_seconds = min(30 * (2 ** retry_power), 900)
                    row.next_attempt_at = now + timedelta(seconds=retry_seconds)
                    row.last_error_code = "telegram_delivery_failed"
                return int(row.id)

    async def get_notification_outbox_status(self) -> dict[str, Any]:
        async with self.sessions() as session:
            result = await session.execute(
                select(NotificationOutbox.status, func.count(NotificationOutbox.id))
                .group_by(NotificationOutbox.status)
            )
            counts = {str(status): int(count) for status, count in result.all()}
            oldest_pending = await session.scalar(
                select(func.min(NotificationOutbox.created_at)).where(
                    NotificationOutbox.status == "pending"
                )
            )
            oldest_sending = await session.scalar(
                select(func.min(NotificationOutbox.created_at)).where(
                    NotificationOutbox.status == "sending"
                )
            )
            return {
                "total": sum(counts.values()),
                "pending": counts.get("pending", 0),
                "sending": counts.get("sending", 0),
                "sent": counts.get("sent", 0),
                "oldest_pending_at": oldest_pending,
                "oldest_sending_at": oldest_sending,
            }

    async def get_recent_notification_outbox_events(
        self, *, limit: int = 100
    ) -> list[NotificationOutbox]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("notification outbox limit must be between 1 and 1000")
        async with self.sessions() as session:
            result = await session.scalars(
                select(NotificationOutbox)
                .order_by(NotificationOutbox.created_at.desc(), NotificationOutbox.id.desc())
                .limit(limit)
            )
            return list(result.all())

    async def prune_notification_outbox(
        self, *, now: datetime | None = None, keep_days: int = 90
    ) -> int:
        now = now or datetime.now(UTC)
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("notification retention timestamp must be timezone-aware")
        if isinstance(keep_days, bool) or not isinstance(keep_days, int) or not 7 <= keep_days <= 365:
            raise ValueError("notification retention must be between 7 and 365 days")
        cutoff = _utc(now) - timedelta(days=keep_days)
        async with self.sessions() as session:
            async with session.begin():
                result = await session.execute(
                    delete(NotificationOutbox).where(
                        NotificationOutbox.status == "sent",
                        NotificationOutbox.created_at < cutoff,
                    )
                )
                return int(result.rowcount or 0)

    async def get_notification_outbox_events(
        self, *, limit: int = 100
    ) -> list[NotificationOutbox]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("notification outbox limit must be between 1 and 1000")
        async with self.sessions() as session:
            result = await session.scalars(
                select(NotificationOutbox)
                .order_by(NotificationOutbox.created_at, NotificationOutbox.id)
                .limit(limit)
            )
            return list(result.all())

    async def save_order_book_sample(self, symbol: str, payload: dict[str, Any]) -> int:
        """Persist a sampled, sequence-synchronised local book summary."""
        observed_at = _utc(datetime.fromisoformat(str(payload["sampled_at"]).replace("Z", "+00:00")))
        async with self.sessions() as session:
            async with session.begin():
                last_update_id = payload.get("lastUpdateId")
                if last_update_id is None:
                    last_update_id = payload.get("last_update_id")
                if last_update_id is None:
                    raise ValueError("Order-book sample is missing its update sequence ID")
                if (
                    isinstance(last_update_id, bool)
                    or not (
                        isinstance(last_update_id, int)
                        or isinstance(last_update_id, str)
                        and re.fullmatch(r"[0-9]+", last_update_id) is not None
                    )
                ):
                    raise ValueError("Order-book sample has an invalid update sequence ID")
                last_update_id = int(last_update_id)
                if last_update_id < 0:
                    raise ValueError("Order-book sample has an invalid update sequence ID")
                if "l2_observation" in payload:
                    observation = payload["l2_observation"]
                    _validate_persisted_l2_observation(symbol, last_update_id, observation)
                    seed = hashlib.sha256(
                        b"binance-spot-l2-snapshot-v1:"
                        + bytes.fromhex(observation["snapshot_payload_sha256"])
                    ).hexdigest()
                    previous_digest = observation["previous_evidence_sha256"]
                    if previous_digest != seed:
                        previous_row = await session.scalar(
                            select(OrderBookSample)
                            .where(OrderBookSample.symbol == symbol.upper())
                            .order_by(OrderBookSample.observed_at.desc(), OrderBookSample.id.desc())
                            .limit(1)
                        )
                        previous_observation = (
                            previous_row.payload.get("l2_observation", {})
                            if previous_row is not None and isinstance(previous_row.payload, dict)
                            else {}
                        )
                        if previous_observation.get("evidence_sha256") != previous_digest:
                            raise ValueError("Typed L2 evidence checkpoint does not link to prior history")
                session.add(OrderBookSample(
                    symbol=symbol.upper(),
                    observed_at=observed_at,
                    last_update_id=last_update_id,
                    data_status=str(payload.get("data_status", "sequence_synchronised")),
                    payload=payload,
                ))
            return 1

    async def save_okx_order_book_observation(self, observation: dict[str, Any]) -> int:
        """Persist a validated OKX L2 observation in its own provider-isolated table.

        The declared OKX upstream label is retained verbatim; this method does not
        approve canonical lineage, quorum membership, or Binance quality eligibility.
        """
        required = {
            "schema_version", "source_id", "provider_id", "upstream_ids",
            "instrument", "market_type", "endpoint", "base_asset", "quote_asset",
            "event_time", "received_at", "sequence_id", "bids", "asks",
            "raw_payload_sha256",
        }
        if not isinstance(observation, dict) or set(observation) != required:
            raise ValueError("OKX L2 observation has an invalid schema")
        if (
            observation["schema_version"] != 1
            or observation["source_id"] != "okx_spot_l2"
            or observation["provider_id"] != "okx"
            or observation["upstream_ids"] != ["okx.com"]
            or observation["instrument"] != "BTC-USDT"
            or observation["market_type"] != "spot"
            or observation["endpoint"] != "/ws/v5/public#books"
            or observation["base_asset"] != "BTC"
            or observation["quote_asset"] != "USDT"
        ):
            raise ValueError("OKX L2 provider lineage or instrument identity is inconsistent")
        sequence_id = observation["sequence_id"]
        if not isinstance(sequence_id, str) or re.fullmatch(r"[0-9]{1,40}", sequence_id) is None:
            raise ValueError("OKX L2 sequence ID is invalid")
        digest = observation["raw_payload_sha256"]
        if not isinstance(digest, str) or not _L2_DIGEST_RE.fullmatch(digest):
            raise ValueError("OKX L2 raw payload digest is invalid")
        try:
            event_time = datetime.fromisoformat(str(observation["event_time"]).replace("Z", "+00:00"))
            received_at = datetime.fromisoformat(str(observation["received_at"]).replace("Z", "+00:00"))
        except (TypeError, ValueError) as exc:
            raise ValueError("OKX L2 timestamps are invalid") from exc
        if (
            event_time.tzinfo is None or event_time.utcoffset() is None
            or received_at.tzinfo is None or received_at.utcoffset() is None
            or received_at < event_time
        ):
            raise ValueError("OKX L2 timestamps must be aware and ordered")

        def validate_side(levels: Any, *, bids: bool) -> list[list[str]]:
            if not isinstance(levels, (list, tuple)) or not levels or len(levels) > 400:
                raise ValueError("OKX L2 side must contain between 1 and 400 levels")
            normalized: list[list[str]] = []
            previous: Decimal | None = None
            for level in levels:
                if not isinstance(level, (list, tuple)) or len(level) != 2:
                    raise ValueError("OKX L2 level must contain price and quantity")
                price, quantity = (Decimal(str(value)) for value in level)
                if (
                    not price.is_finite() or not quantity.is_finite()
                    or price <= 0 or quantity <= 0
                ):
                    raise ValueError("OKX L2 levels must be positive finite decimals")
                if previous is not None and ((bids and price >= previous) or (not bids and price <= previous)):
                    raise ValueError("OKX L2 levels are not strictly price sorted")
                normalized.append([format(price, "f"), format(quantity, "f")])
                previous = price
            return normalized

        bids = validate_side(observation["bids"], bids=True)
        asks = validate_side(observation["asks"], bids=False)
        if Decimal(bids[0][0]) >= Decimal(asks[0][0]):
            raise ValueError("OKX L2 book is crossed")
        normalized_book = {
            "instrument": "BTC-USDT", "sequence_id": sequence_id,
            "bids": bids, "asks": asks,
        }
        normalized_bytes = json.dumps(
            normalized_book, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")
        normalized_digest = hashlib.sha256(normalized_bytes).hexdigest()
        payload = {
            **observation,
            "event_time": _utc(event_time).isoformat(),
            "received_at": _utc(received_at).isoformat(),
            "bids": bids,
            "asks": asks,
            "normalized_book_sha256": normalized_digest,
        }
        try:
            async with self.sessions() as session:
                async with session.begin():
                    existing = await session.scalar(
                        select(OKXSpotBookObservation).where(
                            OKXSpotBookObservation.provider_id == "okx",
                            OKXSpotBookObservation.instrument == "BTC-USDT",
                            OKXSpotBookObservation.sequence_id == sequence_id,
                        )
                    )
                    if existing is not None:
                        if (
                            existing.raw_payload_sha256 != digest
                            or existing.normalized_book_sha256 != normalized_digest
                        ):
                            raise ValueError("Conflicting OKX L2 observation for an existing sequence")
                        return int(existing.id)
                    row = OKXSpotBookObservation(
                        provider_id="okx", source_id="okx_spot_l2",
                        instrument="BTC-USDT", endpoint="/ws/v5/public#books",
                        sequence_id=sequence_id, event_time=_utc(event_time),
                        received_at=_utc(received_at), raw_payload_sha256=digest,
                        normalized_book_sha256=normalized_digest,
                        observation_payload=payload,
                    )
                    session.add(row)
                    await session.flush()
                    return int(row.id)
        except IntegrityError:
            async with self.sessions() as session:
                existing = await session.scalar(
                    select(OKXSpotBookObservation).where(
                        OKXSpotBookObservation.provider_id == "okx",
                        OKXSpotBookObservation.instrument == "BTC-USDT",
                        OKXSpotBookObservation.sequence_id == sequence_id,
                    )
                )
                if existing is not None:
                    if (
                        existing.raw_payload_sha256 == digest
                        and existing.normalized_book_sha256 == normalized_digest
                    ):
                        return int(existing.id)
                    raise ValueError(
                        "Conflicting OKX L2 observation for an existing sequence"
                    ) from None
            raise

    async def save_independent_spot_book_observation(
        self, observation: L2BookObservation
    ) -> int:
        """Persist Coinbase/Kraken L2 evidence separately from sequence-keyed venue books."""
        payload = _independent_spot_l2_observation_payload(observation)
        provider_id = observation.lineage.provider_id
        instrument = observation.instrument
        evidence_sha256 = observation.evidence_sha256
        payload_for_compare = {key: value for key, value in payload.items() if key != "persisted_at"}

        def matches(existing: IndependentSpotBookObservation) -> bool:
            stored = dict(existing.observation_payload)
            stored.pop("persisted_at", None)
            return stored == payload_for_compare

        try:
            async with self.sessions() as session:
                async with session.begin():
                    existing = await session.scalar(
                        select(IndependentSpotBookObservation).where(
                            IndependentSpotBookObservation.provider_id == provider_id,
                            IndependentSpotBookObservation.instrument == instrument,
                            IndependentSpotBookObservation.evidence_sha256 == evidence_sha256,
                        )
                    )
                    if existing is not None:
                        if not matches(existing):
                            raise ValueError(
                                "Conflicting independent Spot L2 observation for an existing evidence chain"
                            )
                        return int(existing.id)
                    if observation.applied_event_count > 1:
                        previous = await session.scalar(
                            select(IndependentSpotBookObservation).where(
                                IndependentSpotBookObservation.provider_id == provider_id,
                                IndependentSpotBookObservation.instrument == instrument,
                                IndependentSpotBookObservation.evidence_sha256
                                == observation.previous_evidence_sha256,
                            )
                        )
                        if (
                            previous is None
                            or previous.snapshot_payload_sha256
                            != observation.snapshot_payload_sha256
                            or previous.applied_event_count
                            != observation.applied_event_count - 1
                        ):
                            raise ValueError(
                                "Missing or inconsistent previous independent Spot L2 evidence checkpoint"
                            )
                    row = IndependentSpotBookObservation(
                        provider_id=provider_id,
                        source_id=observation.source_id,
                        instrument=instrument,
                        market_type=observation.lineage.market_type,
                        endpoint=observation.lineage.endpoint,
                        upstream_ids=list(observation.lineage.upstream_ids),
                        sequence_id=None,
                        sequence_semantics=observation.sequence_semantics,
                        event_time=_utc(observation.event_time),
                        received_at=_utc(observation.received_at),
                        snapshot_received_at=_utc(observation.snapshot_received_at),
                        persisted_at=datetime.fromisoformat(payload["persisted_at"]),
                        raw_payload_sha256=observation.raw_payload_sha256,
                        snapshot_payload_sha256=observation.snapshot_payload_sha256,
                        previous_evidence_sha256=observation.previous_evidence_sha256,
                        evidence_sha256=evidence_sha256,
                        evidence_hash_semantics=observation.evidence_hash_semantics,
                        normalized_book_sha256=observation.normalized_book_sha256,
                        applied_event_count=observation.applied_event_count,
                        provider_metadata=dict(observation.provider_metadata),
                        observation_payload=payload,
                    )
                    session.add(row)
                    await session.flush()
                    return int(row.id)
        except IntegrityError:
            async with self.sessions() as session:
                existing = await session.scalar(
                    select(IndependentSpotBookObservation).where(
                        IndependentSpotBookObservation.provider_id == provider_id,
                        IndependentSpotBookObservation.instrument == instrument,
                        IndependentSpotBookObservation.evidence_sha256 == evidence_sha256,
                    )
                )
                if existing is not None:
                    if matches(existing):
                        return int(existing.id)
                    raise ValueError(
                        "Conflicting independent Spot L2 observation for an existing evidence chain"
                    ) from None
            raise

    async def save_venue_spot_l2_evidence(self, observation: dict[str, Any]) -> int:
        """Append validated venue-local Spot L2 evidence; never merges venues."""
        from bot.venue_market_data_storage import VenueSpotL2Evidence

        required = {
            "provider_id", "source_id", "instrument", "base_asset", "quote_asset",
            "market_type", "endpoint_id", "upstream_ids", "sequence_semantics",
            "sequence_id", "sequence_metadata", "event_time", "received_at",
            "snapshot_received_at", "persisted_at", "snapshot_payload_sha256",
            "raw_payload_sha256", "normalized_book_sha256",
            "previous_evidence_sha256", "evidence_sha256",
            "evidence_hash_semantics", "applied_event_count", "observation_payload",
        }
        if not isinstance(observation, dict) or set(observation) != required:
            raise ValueError("Venue L2 evidence has an invalid schema")
        providers = {
            "binance": ("binance", "exchange:binance"),
            "okx_spot": ("okx", "exchange:okx"),
            "bybit_spot": ("bybit", "exchange:bybit"),
            "coinbase_exchange": ("coinbase_exchange", "exchange:coinbase"),
            "kraken_spot": ("kraken", "exchange:kraken"),
        }
        provider = observation["provider_id"]
        if provider not in providers:
            raise ValueError("Unsupported Spot L2 provider")
        source_prefix, upstream_root = providers[provider]
        if (
            observation["source_id"] != f"{source_prefix}_spot_l2"
            or observation["upstream_ids"] != [upstream_root]
            or observation["market_type"] != "spot"
        ):
            raise ValueError("Venue L2 provider lineage or market type is inconsistent")
        instrument = observation["instrument"]
        base, quote = observation["base_asset"], observation["quote_asset"]
        if (
            not all(isinstance(value, str) and value and value == value.strip().upper()
                    for value in (instrument, base, quote))
            or instrument not in {base + quote, f"{base}-{quote}", f"{base}/{quote}"}
            or base == quote
        ):
            raise ValueError("Venue L2 instrument and asset identity are inconsistent")
        for field in ("endpoint_id", "sequence_semantics", "evidence_hash_semantics"):
            if not isinstance(observation[field], str) or not observation[field].strip():
                raise ValueError(f"Venue L2 {field} is required")
        if not isinstance(observation["sequence_metadata"], dict):
            raise ValueError("Venue L2 sequence metadata must be an object")
        sequence_id = observation["sequence_id"]
        if sequence_id is not None and (
            not isinstance(sequence_id, str) or not sequence_id.isascii()
            or not sequence_id.isdigit() or len(sequence_id) > 120
        ):
            raise ValueError("Venue L2 sequence ID is invalid")
        if provider == "bybit_spot":
            metadata = observation["sequence_metadata"]
            update_id, cross_sequence = metadata.get("update_id"), metadata.get("cross_sequence")
            if (
                type(update_id) is not int or update_id < 0
                or type(cross_sequence) is not int or cross_sequence < 0
                or sequence_id != str(update_id)
                or observation["sequence_semantics"] != "bybit_update_id_and_cross_sequence"
            ):
                raise ValueError("Bybit update ID/cross-sequence metadata is invalid")
        elif provider == "okx_spot":
            metadata = observation["sequence_metadata"]
            seq_id = metadata.get("seq_id")
            prev_seq_id = metadata.get("prev_seq_id")
            action = metadata.get("action")
            event_count = observation["applied_event_count"]
            if (
                sequence_id is None
                or observation["sequence_semantics"] != "okx_seq_id_prev_seq_id"
                or observation["evidence_hash_semantics"] != "okx_spot_l2_seqid_chain_v2"
                or type(seq_id) is not int or seq_id < 0
                or str(seq_id) != sequence_id
                or type(prev_seq_id) is not int
                or type(event_count) is not int or event_count < 0
                or not (
                    action == "snapshot"
                    and prev_seq_id == -1
                    and event_count == 0
                    and observation["previous_evidence_sha256"] is None
                    and observation["raw_payload_sha256"] == observation["snapshot_payload_sha256"]
                    or action == "update"
                    and prev_seq_id >= 0
                    and event_count >= 1
                    and isinstance(observation["previous_evidence_sha256"], str)
                    and _L2_DIGEST_RE.fullmatch(observation["previous_evidence_sha256"]) is not None
                )
            ):
                raise ValueError("OKX seqId/action/prevSeqId evidence metadata is invalid")
        elif provider == "kraken_spot":
            if (
                sequence_id is not None
                or observation["sequence_metadata"].get("checksum_valid") is not True
            ):
                raise ValueError("Kraken L2 evidence requires a validated CRC32 checksum and sequence-less checkpoint")
        elif provider == "coinbase_exchange":
            metadata = observation["sequence_metadata"]
            if (
                sequence_id is not None
                or observation["sequence_semantics"] != "coinbase_exchange_level2_batch_no_sequence_v1"
                or observation["evidence_hash_semantics"] != "coinbase_exchange_spot_l2_chain_v1"
                or metadata.get("channel") != "level2_batch"
                or metadata.get("native_sequence_available") is not False
            ):
                raise ValueError("Coinbase L2 evidence requires explicit sequence-less level2_batch provenance and local hash-chain checkpoint")
        elif provider == "binance":
            if sequence_id is None or not sequence_id.isdigit():
                raise ValueError("Binance L2 evidence requires its native update ID")
        for field in (
            "snapshot_payload_sha256", "raw_payload_sha256",
            "normalized_book_sha256", "evidence_sha256",
        ):
            value = observation[field]
            if not isinstance(value, str) or _L2_DIGEST_RE.fullmatch(value) is None:
                raise ValueError(f"Venue L2 {field} is invalid")
        previous = observation["previous_evidence_sha256"]
        if previous is not None and (
            not isinstance(previous, str) or _L2_DIGEST_RE.fullmatch(previous) is None
        ):
            raise ValueError("Venue L2 previous evidence digest is invalid")
        if (
            type(observation["applied_event_count"]) is not int
            or observation["applied_event_count"] < 0
        ):
            raise ValueError("Venue L2 applied event count must be non-negative")
        if provider == "okx_spot":
            snapshot_digest = observation["snapshot_payload_sha256"]
            raw_digest = observation["raw_payload_sha256"]
            count = observation["applied_event_count"]
            metadata = observation["sequence_metadata"]
            seq_id = metadata.get("seq_id")
            prev_seq_id = metadata.get("prev_seq_id")
            action = metadata.get("action")
            metadata_valid = (
                observation["sequence_semantics"] == "okx_seq_id_prev_seq_id"
                and observation["evidence_hash_semantics"] == "okx_spot_l2_seqid_chain_v2"
                and type(seq_id) is int and seq_id >= 0
                and str(seq_id) == observation["sequence_id"]
                and type(prev_seq_id) is int
                and (
                    action == "snapshot" and prev_seq_id == -1 and count == 0
                    or action == "update" and prev_seq_id >= 0 and count >= 1
                )
            )
            if not metadata_valid:
                raise ValueError("OKX seqId/action/prevSeqId evidence metadata is invalid")
            metadata_digest = hashlib.sha256(json.dumps(
                {"seq_id": seq_id, "prev_seq_id": prev_seq_id, "action": action},
                sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False,
            ).encode("utf-8")).hexdigest()
            if action == "snapshot":
                if previous is not None or raw_digest != snapshot_digest:
                    raise ValueError("Venue L2 snapshot checkpoint lineage is invalid")
                expected_evidence = hashlib.sha256(
                    b"okx_spot-spot-l2-snapshot-v2:"
                    + bytes.fromhex(snapshot_digest)
                    + bytes.fromhex(metadata_digest)
                ).hexdigest()
            else:
                if previous is None:
                    raise ValueError("Venue L2 update checkpoint requires previous evidence")
                expected_evidence = hashlib.sha256(
                    b"okx_spot-spot-l2-update-v2:"
                    + bytes.fromhex(previous)
                    + bytes.fromhex(raw_digest)
                    + bytes.fromhex(metadata_digest)
                ).hexdigest()
            if observation["evidence_sha256"] != expected_evidence:
                raise ValueError("Venue L2 evidence hash chain is invalid")
        elif provider != "binance":
            snapshot_digest = observation["snapshot_payload_sha256"]
            raw_digest = observation["raw_payload_sha256"]
            count = observation["applied_event_count"]
            if count == 0:
                if previous is not None or raw_digest != snapshot_digest:
                    raise ValueError("Venue L2 snapshot checkpoint lineage is invalid")
                expected_evidence = hashlib.sha256(
                    f"{provider}-spot-l2-snapshot-v1:".encode("ascii")
                    + bytes.fromhex(snapshot_digest)
                ).hexdigest()
            else:
                if previous is None:
                    raise ValueError("Venue L2 update checkpoint requires previous evidence")
                expected_evidence = hashlib.sha256(
                    f"{provider}-spot-l2-update-v1:".encode("ascii")
                    + bytes.fromhex(previous)
                    + bytes.fromhex(raw_digest)
                ).hexdigest()
            if observation["evidence_sha256"] != expected_evidence:
                raise ValueError("Venue L2 evidence hash chain is invalid")
        timestamps = {}
        for field in ("event_time", "received_at", "snapshot_received_at", "persisted_at"):
            value = observation[field]
            if isinstance(value, str):
                try:
                    value = datetime.fromisoformat(value.replace("Z", "+00:00"))
                except ValueError as exc:
                    raise ValueError(f"Venue L2 {field} is invalid") from exc
            if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(f"Venue L2 {field} must be timezone-aware")
            timestamps[field] = _utc(value)
        if (
            timestamps["event_time"] > timestamps["received_at"]
            or timestamps["snapshot_received_at"] > timestamps["received_at"]
            or timestamps["received_at"] > timestamps["persisted_at"]
        ):
            raise ValueError("Venue L2 timestamps are not ordered")
        book = observation["observation_payload"]
        if not isinstance(book, dict) or not {"bids", "asks"} <= set(book):
            raise ValueError("Venue L2 normalized book payload is incomplete")

        def normalize_side(levels: Any, *, bid: bool) -> list[list[str]]:
            if not isinstance(levels, (list, tuple)) or not levels or len(levels) > 5000:
                raise ValueError("Venue L2 book side must contain 1..5000 levels")
            result: list[list[str]] = []
            prior: Decimal | None = None
            for level in levels:
                if not isinstance(level, (list, tuple)) or len(level) != 2:
                    raise ValueError("Venue L2 level must contain price and quantity")
                try:
                    price, quantity = Decimal(str(level[0])), Decimal(str(level[1]))
                except (InvalidOperation, TypeError, ValueError) as exc:
                    raise ValueError("Venue L2 level has invalid decimals") from exc
                if not price.is_finite() or not quantity.is_finite() or price <= 0 or quantity <= 0:
                    raise ValueError("Venue L2 levels must be positive finite decimals")
                if prior is not None and ((bid and price >= prior) or (not bid and price <= prior)):
                    raise ValueError("Venue L2 levels are not strictly price sorted")
                result.append([format(price, "f"), format(quantity, "f")])
                prior = price
            return result

        bids, asks = normalize_side(book["bids"], bid=True), normalize_side(book["asks"], bid=False)
        if Decimal(bids[0][0]) >= Decimal(asks[0][0]):
            raise ValueError("Venue L2 order book is crossed")
        if provider == "binance":
            normalized_book = {
                "symbol": instrument, "last_update_id": int(sequence_id),
                "bids": bids, "asks": asks,
            }
        elif provider == "coinbase_exchange":
            # Coinbase level2_batch has no native sequence cursor. Its adapter
            # hashes the venue-local book shape without a fabricated sequence field.
            normalized_book = {
                "instrument": instrument, "bids": bids, "asks": asks,
            }
        else:
            normalized_book = {
                "instrument": instrument, "sequence_id": sequence_id,
                "bids": bids, "asks": asks,
            }
        normalized_digest = hashlib.sha256(json.dumps(
            normalized_book, sort_keys=True, separators=(",", ":"),
            ensure_ascii=False, allow_nan=False,
        ).encode("utf-8")).hexdigest()
        if normalized_digest != observation["normalized_book_sha256"]:
            raise ValueError("Venue L2 normalized book hash mismatch")
        try:
            async with self.sessions() as session:
                async with session.begin():
                    existing = await session.scalar(select(VenueSpotL2Evidence).where(
                        VenueSpotL2Evidence.provider_id == provider,
                        VenueSpotL2Evidence.instrument == instrument,
                        VenueSpotL2Evidence.evidence_sha256 == observation["evidence_sha256"],
                    ))
                    if existing is not None:
                        comparable = (
                            existing.raw_payload_sha256 == observation["raw_payload_sha256"]
                            and existing.normalized_book_sha256 == normalized_digest
                            and existing.sequence_id == sequence_id
                        )
                        if not comparable:
                            raise ValueError("Conflicting venue L2 evidence digest replay")
                        return int(existing.id)
                    row = VenueSpotL2Evidence(
                        **{key: observation[key] for key in required
                           if key not in {"event_time", "received_at", "snapshot_received_at",
                                          "persisted_at", "observation_payload"}},
                        event_time=timestamps["event_time"],
                        received_at=timestamps["received_at"],
                        snapshot_received_at=timestamps["snapshot_received_at"],
                        persisted_at=timestamps["persisted_at"],
                        observation_payload={**book, "bids": bids, "asks": asks},
                    )
                    session.add(row)
                    await session.flush()
                    return int(row.id)
        except IntegrityError:
            async with self.sessions() as session:
                existing = await session.scalar(select(VenueSpotL2Evidence).where(
                    VenueSpotL2Evidence.provider_id == provider,
                    VenueSpotL2Evidence.instrument == instrument,
                    VenueSpotL2Evidence.evidence_sha256 == observation["evidence_sha256"],
                ))
                if existing is not None and (
                    existing.raw_payload_sha256 == observation["raw_payload_sha256"]
                    and existing.normalized_book_sha256 == normalized_digest
                    and existing.sequence_id == sequence_id
                ):
                    return int(existing.id)
                raise

    async def save_venue_spot_trade_evidence(self, trade: dict[str, Any]) -> int:
        """Append venue-scoped Spot trades; duplicate IDs must have identical payloads."""
        from bot.venue_market_data_storage import VenueSpotTradeEvidence

        required = {
            "provider_id", "source_id", "instrument", "base_asset", "quote_asset",
            "market_type", "endpoint_id", "upstream_ids", "venue_trade_id",
            "event_time", "received_at", "persisted_at", "side", "price",
            "base_quantity", "quote_quantity", "raw_payload_sha256",
            "normalized_payload_sha256", "trade_payload",
        }
        if not isinstance(trade, dict) or set(trade) != required:
            raise ValueError("Venue trade evidence has an invalid schema")
        providers = {
            "binance": ("binance", "exchange:binance"),
            "okx_spot": ("okx", "exchange:okx"),
            "bybit_spot": ("bybit", "exchange:bybit"),
            "coinbase_exchange": ("coinbase_exchange", "exchange:coinbase"),
            "kraken_spot": ("kraken", "exchange:kraken"),
        }
        provider = trade["provider_id"]
        if provider not in providers:
            raise ValueError("Unsupported Spot trade provider")
        source_prefix, upstream_root = providers[provider]
        if (
            trade["source_id"] != f"{source_prefix}_spot_trades"
            or trade["upstream_ids"] != [upstream_root]
            or trade["market_type"] != "spot"
        ):
            raise ValueError("Venue trade provider lineage or market type is inconsistent")
        instrument, base, quote = trade["instrument"], trade["base_asset"], trade["quote_asset"]
        if (
            not all(isinstance(value, str) and value == value.strip().upper() and value
                    for value in (instrument, base, quote))
            or instrument not in {base + quote, f"{base}-{quote}", f"{base}/{quote}"}
            or base == quote
        ):
            raise ValueError("Venue trade instrument and asset identity are inconsistent")
        if (
            not isinstance(trade["venue_trade_id"], str)
            or not trade["venue_trade_id"].isascii()
            or not trade["venue_trade_id"]
            or len(trade["venue_trade_id"]) > 160
            or trade["side"] not in {"buy", "sell"}
            or not isinstance(trade["endpoint_id"], str) or not trade["endpoint_id"]
            or not isinstance(trade["trade_payload"], dict)
        ):
            raise ValueError("Venue trade identity or payload is invalid")
        try:
            price = Decimal(str(trade["price"]))
            quantity = Decimal(str(trade["base_quantity"]))
            quote_quantity = None if trade["quote_quantity"] is None else Decimal(str(trade["quote_quantity"]))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError("Venue trade amounts are invalid") from exc
        if (
            not price.is_finite() or not quantity.is_finite() or price <= 0 or quantity <= 0
            or quote_quantity is not None and (not quote_quantity.is_finite() or quote_quantity <= 0)
        ):
            raise ValueError("Venue trade amounts must be positive finite decimals")
        digests = (trade["raw_payload_sha256"], trade["normalized_payload_sha256"])
        if any(not isinstance(value, str) or _L2_DIGEST_RE.fullmatch(value) is None for value in digests):
            raise ValueError("Venue trade payload digest is invalid")
        if provider == "binance":
            expected_raw_digest = hashlib.sha256(json.dumps(
                trade["trade_payload"], sort_keys=True, separators=(",", ":"),
                ensure_ascii=False, allow_nan=False,
            ).encode("utf-8")).hexdigest()
            if expected_raw_digest != trade["raw_payload_sha256"]:
                raise ValueError("Binance Spot trade raw payload hash mismatch")
        times = {}
        for field in ("event_time", "received_at", "persisted_at"):
            value = trade[field]
            if isinstance(value, str):
                try:
                    value = datetime.fromisoformat(value.replace("Z", "+00:00"))
                except ValueError as exc:
                    raise ValueError(f"Venue trade {field} is invalid") from exc
            if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(f"Venue trade {field} must be timezone-aware")
            times[field] = _utc(value)
        if times["event_time"] > times["received_at"] or times["received_at"] > times["persisted_at"]:
            raise ValueError("Venue trade timestamps are not ordered")
        canonical = {
            "provider_id": provider, "instrument": instrument,
            "market_type": "spot", "venue_trade_id": trade["venue_trade_id"],
            "side": trade["side"], "price": format(price, "f"),
            "base_quantity": format(quantity, "f"),
            "quote_quantity": None if quote_quantity is None else format(quote_quantity, "f"),
            "event_time": times["event_time"].isoformat(),
        }
        expected_digest = hashlib.sha256(json.dumps(
            canonical, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        ).encode("utf-8")).hexdigest()
        if expected_digest != trade["normalized_payload_sha256"]:
            raise ValueError("Venue trade normalized payload hash mismatch")
        try:
            async with self.sessions() as session:
                async with session.begin():
                    existing = await session.scalar(select(VenueSpotTradeEvidence).where(
                        VenueSpotTradeEvidence.provider_id == provider,
                        VenueSpotTradeEvidence.instrument == instrument,
                        VenueSpotTradeEvidence.market_type == "spot",
                        VenueSpotTradeEvidence.venue_trade_id == trade["venue_trade_id"],
                    ))
                    if existing is not None:
                        if existing.normalized_payload_sha256 != expected_digest:
                            raise ValueError("Conflicting venue trade ID replay")
                        return int(existing.id)
                    row = VenueSpotTradeEvidence(
                        provider_id=provider, source_id=trade["source_id"],
                        instrument=instrument, base_asset=base, quote_asset=quote,
                        market_type="spot", endpoint_id=trade["endpoint_id"],
                        upstream_ids=trade["upstream_ids"],
                        venue_trade_id=trade["venue_trade_id"],
                        event_time=times["event_time"], received_at=times["received_at"],
                        persisted_at=times["persisted_at"], side=trade["side"],
                        price=format(price, "f"), base_quantity=format(quantity, "f"),
                        quote_quantity=None if quote_quantity is None else format(quote_quantity, "f"),
                        raw_payload_sha256=trade["raw_payload_sha256"],
                        normalized_payload_sha256=expected_digest,
                        trade_payload=trade["trade_payload"],
                    )
                    session.add(row)
                    await session.flush()
                    return int(row.id)
        except IntegrityError:
            async with self.sessions() as session:
                existing = await session.scalar(select(VenueSpotTradeEvidence).where(
                    VenueSpotTradeEvidence.provider_id == provider,
                    VenueSpotTradeEvidence.instrument == instrument,
                    VenueSpotTradeEvidence.market_type == "spot",
                    VenueSpotTradeEvidence.venue_trade_id == trade["venue_trade_id"],
                ))
                if existing is not None and existing.normalized_payload_sha256 == expected_digest:
                    return int(existing.id)
                raise

    async def get_latest_independent_spot_book_observation(
        self, provider_id: str, instrument: str
    ) -> IndependentSpotBookObservation | None:
        async with self.sessions() as session:
            return await session.scalar(
                select(IndependentSpotBookObservation)
                .where(
                    IndependentSpotBookObservation.provider_id == provider_id,
                    IndependentSpotBookObservation.instrument == instrument,
                )
                .order_by(
                    IndependentSpotBookObservation.event_time.desc(),
                    IndependentSpotBookObservation.id.desc(),
                )
                .limit(1)
            )

    async def get_latest_okx_order_book_observation(self) -> OKXSpotBookObservation | None:
        async with self.sessions() as session:
            return await session.scalar(
                select(OKXSpotBookObservation)
                .where(OKXSpotBookObservation.provider_id == "okx")
                .order_by(OKXSpotBookObservation.received_at.desc(), OKXSpotBookObservation.id.desc())
                .limit(1)
            )

    async def get_latest_order_book_sample(self, symbol: str) -> OrderBookSample | None:
        async with self.sessions() as session:
            row = await session.scalar(
                select(OrderBookSample)
                .where(OrderBookSample.symbol == symbol.upper())
                .order_by(OrderBookSample.observed_at.desc(), OrderBookSample.id.desc())
                .limit(1)
            )
            if row is not None:
                # SQLite drops tzinfo from DateTime(timezone=True); persisted values are UTC.
                row.observed_at = _utc(row.observed_at)
            return row

    async def get_order_book_samples(
        self,
        symbol: str,
        hours: int = 24,
        limit: int = 5000,
        before: datetime | None = None,
        window_start: datetime | None = None,
    ) -> list[OrderBookSample]:
        if before is not None:
            if not isinstance(before, datetime) or before.tzinfo is None or before.utcoffset() is None:
                raise ValueError("order-book history cursor must be timezone-aware")
            before = _utc(before)
        if window_start is not None:
            if not isinstance(window_start, datetime) or window_start.tzinfo is None or window_start.utcoffset() is None:
                raise ValueError("order-book history window start must be timezone-aware")
            window_start = _utc(window_start)
        cutoff = window_start or (datetime.now(UTC) - timedelta(hours=max(1, min(hours, 720))))
        conditions = [
            OrderBookSample.symbol == symbol.upper(),
            OrderBookSample.observed_at >= cutoff,
        ]
        if before is not None:
            conditions.append(OrderBookSample.observed_at < before)
        async with self.sessions() as session:
            result = await session.scalars(
                select(OrderBookSample)
                .where(*conditions)
                .order_by(OrderBookSample.observed_at.desc())
                .limit(max(1, min(limit, 20001)))
            )
            rows = list(reversed(result.all()))
            # SQLite returns naive datetimes for DateTime(timezone=True); these were stored as UTC.
            for row in rows:
                row.observed_at = _utc(row.observed_at)
            return rows

    async def prune_order_book_samples(self, retention_days: int = 30) -> int:
        from sqlalchemy import delete

        cutoff = datetime.now(UTC) - timedelta(days=max(1, retention_days))
        async with self.sessions() as session:
            async with session.begin():
                result = await session.execute(
                    delete(OrderBookSample).where(OrderBookSample.observed_at < cutoff)
                )
                return int(result.rowcount or 0)

    async def save_aggregate_trades(self, trades: list[Any]) -> int:
        """Append normalized trades idempotently; reject conflicting replay payloads."""
        saved = 0
        async with self.sessions() as session:
            async with session.begin():
                for trade in trades:
                    def value(name: str) -> Any:
                        return trade[name] if isinstance(trade, dict) else getattr(trade, name)
                    symbol = str(value("symbol")).upper()
                    trade_id = value("aggregate_trade_id")
                    if (isinstance(trade_id, bool) or not isinstance(trade_id, int)
                        or trade_id < 0):
                        raise ValueError("Invalid normalized aggregate trade")
                    try:
                        price = Decimal(str(value("price")))
                        quantity = Decimal(str(value("quantity")))
                        quote_quantity = Decimal(str(value("quote_quantity")))
                    except (InvalidOperation, TypeError, ValueError) as exc:
                        raise ValueError("Invalid normalized aggregate trade") from exc
                    trade_time = _utc(value("trade_time"))
                    event_time = _utc(value("event_time"))
                    maker = value("buyer_is_maker") if not isinstance(trade, dict) else trade.get("buyer_is_maker")
                    side = str(value("aggressor_side") if (not isinstance(trade, dict) or "aggressor_side" in trade) else ("sell" if maker else "buy"))
                    source = str(value("source")) if (not isinstance(trade, dict) or "source" in trade) else "binance_spot_aggtrade"
                    if (not symbol.isalnum() or len(symbol) > 20 or trade_id < 0
                        or not all(item.is_finite() and item > 0 for item in (price, quantity, quote_quantity))
                        or side not in {"buy", "sell"}):
                        raise ValueError("Invalid normalized aggregate trade")
                    # A Binance aggregate-trade ID identifies the economic trade.
                    # REST recovery omits event time (we use trade time as a fallback)
                    # and the transport source necessarily differs from the later WS
                    # replay. Neither field is part of trade identity.
                    canonical = {
                        "symbol": symbol, "aggregate_trade_id": trade_id,
                        "price": str(price), "quantity": str(quantity),
                        "quote_quantity": str(quote_quantity),
                        "trade_time": trade_time.isoformat(),
                        "aggressor_side": side,
                    }
                    digest = hashlib.sha256(json.dumps(canonical, sort_keys=True).encode()).hexdigest()
                    existing = await session.scalar(
                        select(AggregateTradeRecord).where(
                            AggregateTradeRecord.symbol == symbol,
                            AggregateTradeRecord.aggregate_trade_id == trade_id,
                        )
                    )
                    if existing is not None:
                        if existing.payload_hash != digest:
                            raise ValueError("Aggregate trade ID replay has conflicting payload")
                        # Prefer the live WS event timestamp/source over the REST
                        # fallback when both transports deliver the same trade.
                        upgraded_to_websocket = (
                            existing.source == "binance_spot_aggtrade_rest"
                            and source == "binance_spot_aggtrade"
                        )
                        if upgraded_to_websocket:
                            existing.event_time = event_time
                            existing.source = source
                        # Backfill provenance only when a legacy row is replayed
                        # after deployment; do not rewrite already verified lineage
                        # on every duplicate delivery.
                        if (existing.source_id is None or upgraded_to_websocket) and existing.source in {
                            "binance_spot_aggtrade", "binance_spot_aggtrade_rest"
                        }:
                            existing.source_id = "binance_spot_aggtrade"
                            existing.provider = "binance"
                            existing.market_type = "spot"
                            existing.endpoint_id = (
                                "binance_spot_ws_aggtrade"
                                if existing.source == "binance_spot_aggtrade"
                                else "binance_spot_rest_aggtrades"
                            )
                            existing.upstream_roots = ["binance.com"]
                            existing.ingested_at = datetime.now(UTC)
                            provenance_identity = {
                                "source_id": existing.source_id,
                                "provider": existing.provider,
                                "market_type": existing.market_type,
                                "endpoint_id": existing.endpoint_id,
                                "upstream_roots": existing.upstream_roots,
                                "ingested_at": existing.ingested_at.isoformat(),
                                "payload_hash": existing.payload_hash,
                            }
                            existing.provenance_hash = hashlib.sha256(json.dumps(
                                provenance_identity, sort_keys=True, separators=(",", ":"),
                                ensure_ascii=False, allow_nan=False,
                            ).encode("utf-8")).hexdigest()
                        continue
                    if quote_quantity != price * quantity:
                        raise ValueError("Invalid normalized aggregate trade")
                    ingested_at = datetime.now(UTC)
                    source_id = (
                        "binance_spot_aggtrade"
                        if source in {"binance_spot_aggtrade", "binance_spot_aggtrade_rest"}
                        else None
                    )
                    provider = "binance" if source_id is not None else None
                    market_type = "spot" if source_id is not None else None
                    endpoint_id = (
                        "binance_spot_ws_aggtrade"
                        if source == "binance_spot_aggtrade"
                        else "binance_spot_rest_aggtrades"
                        if source == "binance_spot_aggtrade_rest"
                        else None
                    )
                    upstream_roots = ["binance.com"] if source_id is not None else None
                    provenance_identity = (
                        {
                            "source_id": source_id,
                            "provider": provider,
                            "market_type": market_type,
                            "endpoint_id": endpoint_id,
                            "upstream_roots": upstream_roots,
                            "ingested_at": ingested_at.isoformat(),
                            "payload_hash": digest,
                        }
                        if source_id is not None else None
                    )
                    provenance_hash = (
                        hashlib.sha256(json.dumps(
                            provenance_identity, sort_keys=True, separators=(",", ":"),
                            ensure_ascii=False, allow_nan=False,
                        ).encode("utf-8")).hexdigest()
                        if provenance_identity is not None else None
                    )
                    session.add(AggregateTradeRecord(
                        symbol=symbol,
                        aggregate_trade_id=trade_id,
                        trade_time=trade_time,
                        event_time=event_time,
                        aggressor_side=side,
                        source=source,
                        price=price,
                        quantity=quantity,
                        quote_quantity=quote_quantity,
                        payload_hash=digest,
                        source_id=source_id,
                        provider=provider,
                        market_type=market_type,
                        endpoint_id=endpoint_id,
                        upstream_roots=upstream_roots,
                        ingested_at=ingested_at,
                        provenance_hash=provenance_hash,
                    ))
                    saved += 1
        return saved

    async def get_aggregate_trade_id_bounds(self, symbol: str) -> tuple[int, int] | None:
        """Return the persisted minimum and maximum aggregate IDs for a symbol."""
        normalized = str(symbol).strip().upper()
        if not normalized or not normalized.isalnum() or len(normalized) > 20:
            raise ValueError("Invalid aggregate-trade symbol")
        async with self.sessions() as session:
            bounds = (
                await session.execute(
                    select(
                        func.min(AggregateTradeRecord.aggregate_trade_id),
                        func.max(AggregateTradeRecord.aggregate_trade_id),
                    ).where(AggregateTradeRecord.symbol == normalized)
                )
            ).one()
            if bounds[0] is None or bounds[1] is None:
                return None
            return int(bounds[0]), int(bounds[1])

    async def get_aggregate_trade_ids(
        self,
        symbol: str,
        *,
        after_id: int | None = None,
        through_id: int | None = None,
        limit: int = 5000,
    ) -> list[int]:
        """Read a bounded ascending page of IDs without loading trade payloads."""
        normalized = str(symbol).strip().upper()
        if not normalized or not normalized.isalnum() or len(normalized) > 20:
            raise ValueError("Invalid aggregate-trade symbol")
        if type(limit) is not int or not 1 <= limit <= 20_000:
            raise ValueError("limit must be between 1 and 20000")
        if after_id is not None and (type(after_id) is not int or after_id < 0):
            raise ValueError("after_id must be a non-negative integer")
        if through_id is not None and (type(through_id) is not int or through_id < 0):
            raise ValueError("through_id must be a non-negative integer")
        if after_id is not None and through_id is not None and after_id >= through_id:
            return []
        statement = select(AggregateTradeRecord.aggregate_trade_id).where(
            AggregateTradeRecord.symbol == normalized
        )
        if after_id is not None:
            statement = statement.where(AggregateTradeRecord.aggregate_trade_id > after_id)
        if through_id is not None:
            statement = statement.where(AggregateTradeRecord.aggregate_trade_id <= through_id)
        statement = statement.order_by(AggregateTradeRecord.aggregate_trade_id.asc()).limit(limit)
        async with self.sessions() as session:
            return [int(value) for value in (await session.scalars(statement)).all()]

    async def get_latest_aggregate_trade_id(self, symbol: str) -> int | None:
        """Return the persisted high-water aggregate ID for safe stream resumption."""
        async with self.sessions() as session:
            value = await session.scalar(
                select(func.max(AggregateTradeRecord.aggregate_trade_id)).where(
                    AggregateTradeRecord.symbol == symbol.upper()
                )
            )
            return int(value) if value is not None else None

    async def get_aggregate_trades(
        self, symbol: str, *, start: datetime | None = None, limit: int = 5000
    ) -> list[AggregateTradeRecord]:
        query = select(AggregateTradeRecord).where(AggregateTradeRecord.symbol == symbol.upper())
        if start is not None:
            query = query.where(AggregateTradeRecord.trade_time >= _utc(start))
        query = query.order_by(AggregateTradeRecord.trade_time.desc(), AggregateTradeRecord.aggregate_trade_id.desc()).limit(max(1, min(limit, 20000)))
        async with self.sessions() as session:
            rows = list(reversed((await session.scalars(query)).all()))
            # SQLite drops tzinfo on round-trip; writes normalize both timestamps to UTC.
            for row in rows:
                row.trade_time = _utc(row.trade_time)
                row.event_time = _utc(row.event_time)
                if row.ingested_at is not None:
                    row.ingested_at = _utc(row.ingested_at)
            return rows

    async def get_service_heartbeat(self, service_name: str) -> ServiceHeartbeat | None:
        async with self.sessions() as session:
            return await session.get(ServiceHeartbeat, service_name)

    async def get_venue_spot_l2_evidence(
        self, instrument: str, *, provider_id: str | None = None,
    ) -> list[Any]:
        """Read the latest persisted venue-local L2 checkpoint per provider."""
        from bot.venue_market_data_storage import VenueSpotL2Evidence

        normalized = instrument.strip().upper()
        if not normalized or not normalized.isascii():
            raise ValueError("Invalid venue Spot instrument")
        conditions = [
            VenueSpotL2Evidence.instrument == normalized,
            VenueSpotL2Evidence.market_type == "spot",
        ]
        if provider_id is not None:
            conditions.append(VenueSpotL2Evidence.provider_id == provider_id)
        async with self.sessions() as session:
            result = await session.scalars(
                select(VenueSpotL2Evidence)
                .where(*conditions)
                .order_by(
                    VenueSpotL2Evidence.provider_id.asc(),
                    VenueSpotL2Evidence.persisted_at.desc(),
                    VenueSpotL2Evidence.id.desc(),
                )
            )
            rows = result.all()
        latest: dict[str, Any] = {}
        for row in rows:
            if row.provider_id in latest:
                continue
            for field in ("event_time", "received_at", "snapshot_received_at", "persisted_at"):
                setattr(row, field, _utc(getattr(row, field)))
            latest[row.provider_id] = row
        return list(latest.values())

    async def get_venue_spot_l2_evidence_history(
        self, instrument: str, *, provider_id: str, limit: int = 5001,
    ) -> list[Any]:
        """Read a bounded venue-local L2 history in chronological order."""
        from bot.venue_market_data_storage import VenueSpotL2Evidence

        normalized = instrument.strip().upper()
        if not normalized or not normalized.isascii():
            raise ValueError("Invalid venue Spot instrument")
        if not isinstance(provider_id, str) or not provider_id.strip():
            raise ValueError("Invalid venue provider")
        if type(limit) is not int or not 1 <= limit <= 10000:
            raise ValueError("Venue L2 history limit must be between 1 and 10000")
        async with self.sessions() as session:
            result = await session.scalars(
                select(VenueSpotL2Evidence)
                .where(
                    VenueSpotL2Evidence.instrument == normalized,
                    VenueSpotL2Evidence.market_type == "spot",
                    VenueSpotL2Evidence.provider_id == provider_id,
                )
                .order_by(
                    VenueSpotL2Evidence.persisted_at.desc(),
                    VenueSpotL2Evidence.id.desc(),
                )
                .limit(limit)
            )
            rows = list(result.all())
        rows.reverse()
        for row in rows:
            for field in ("event_time", "received_at", "snapshot_received_at", "persisted_at"):
                setattr(row, field, _utc(getattr(row, field)))
        return rows

    async def get_venue_spot_trade_evidence(
        self, instrument: str, *, provider_id: str | None = None,
        start: datetime | None = None, limit_per_provider: int = 100,
    ) -> dict[str, list[Any]]:
        """Read bounded, isolated Spot trades grouped by provider."""
        from bot.venue_market_data_storage import VenueSpotTradeEvidence

        normalized = instrument.strip().upper()
        if not normalized or not normalized.isascii():
            raise ValueError("Invalid venue Spot instrument")
        if start is not None:
            if not isinstance(start, datetime) or start.tzinfo is None or start.utcoffset() is None:
                raise ValueError("Venue trade start must be timezone-aware")
            start = _utc(start)
        cap = max(1, min(int(limit_per_provider), 5000))
        conditions = [
            VenueSpotTradeEvidence.instrument == normalized,
            VenueSpotTradeEvidence.market_type == "spot",
        ]
        if provider_id is not None:
            conditions.append(VenueSpotTradeEvidence.provider_id == provider_id)
        if start is not None:
            conditions.append(VenueSpotTradeEvidence.event_time >= start)
        ranked = (
            select(
                VenueSpotTradeEvidence.id.label("evidence_id"),
                func.row_number().over(
                    partition_by=VenueSpotTradeEvidence.provider_id,
                    order_by=(
                        VenueSpotTradeEvidence.event_time.desc(),
                        VenueSpotTradeEvidence.id.desc(),
                    ),
                ).label("provider_rank"),
            )
            .where(*conditions)
            .subquery()
        )
        async with self.sessions() as session:
            result = await session.scalars(
                select(VenueSpotTradeEvidence)
                .join(ranked, VenueSpotTradeEvidence.id == ranked.c.evidence_id)
                .where(ranked.c.provider_rank <= cap)
                .order_by(
                    VenueSpotTradeEvidence.provider_id.asc(),
                    VenueSpotTradeEvidence.event_time.asc(),
                    VenueSpotTradeEvidence.id.asc(),
                )
            )
            rows = result.all()
        grouped: dict[str, list[Any]] = {}
        for row in rows:
            for field in ("event_time", "received_at", "persisted_at"):
                setattr(row, field, _utc(getattr(row, field)))
            grouped.setdefault(row.provider_id, []).append(row)
        return grouped

    async def save_venue_spot_stream_checkpoint(self, checkpoint: dict[str, Any]) -> int:
        """Append a Coinbase heartbeat cursor checkpoint with a verifiable hash chain."""
        from bot.venue_market_data_storage import VenueSpotStreamCheckpoint

        required = {
            "provider_id", "instrument", "market_type", "endpoint_id", "sequence",
            "last_trade_id", "observed_trade_id", "cursor_confirmed", "received_at",
            "persisted_at", "heartbeat_payload",
        }
        if not isinstance(checkpoint, dict) or set(checkpoint) != required:
            raise ValueError("Venue stream checkpoint has an invalid schema")
        if (
            checkpoint["provider_id"] != "coinbase_exchange"
            or checkpoint["market_type"] != "spot"
            or checkpoint["endpoint_id"] != "coinbase_exchange_public_ws"
            or not isinstance(checkpoint["instrument"], str)
            or not checkpoint["instrument"].isascii()
            or not checkpoint["instrument"].isalnum()
            or type(checkpoint["sequence"]) is not int or checkpoint["sequence"] < 0
            or type(checkpoint["last_trade_id"]) is not int or checkpoint["last_trade_id"] < 0
            or checkpoint["observed_trade_id"] is not None
            and (type(checkpoint["observed_trade_id"]) is not int or checkpoint["observed_trade_id"] < 0)
            or type(checkpoint["cursor_confirmed"]) is not bool
            or not isinstance(checkpoint["heartbeat_payload"], dict)
        ):
            raise ValueError("Venue stream checkpoint identity or cursor is invalid")
        received = checkpoint["received_at"]
        persisted = checkpoint["persisted_at"]
        for name, value in (("received_at", received), ("persisted_at", persisted)):
            if isinstance(value, str):
                try:
                    value = datetime.fromisoformat(value.replace("Z", "+00:00"))
                except ValueError as exc:
                    raise ValueError(f"Venue stream checkpoint {name} is invalid") from exc
            if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
                raise ValueError(f"Venue stream checkpoint {name} must be timezone-aware")
            if name == "received_at":
                received = _utc(value)
            else:
                persisted = _utc(value)
        if received > persisted:
            raise ValueError("Venue stream checkpoint timestamps are not ordered")
        payload = checkpoint["heartbeat_payload"]
        product_id = payload.get("product_id")
        if (
            not isinstance(product_id, str)
            or product_id.count("-") != 1
            or product_id.replace("-", "") != checkpoint["instrument"]
            or payload.get("type") != "heartbeat"
            or payload.get("sequence") != checkpoint["sequence"]
            or payload.get("last_trade_id") != checkpoint["last_trade_id"]
        ):
            raise ValueError("Coinbase heartbeat payload does not match checkpoint cursor")
        raw_digest = canonical_payload_sha256(payload)
        async with self.sessions() as session:
            async with session.begin():
                previous = await session.scalar(
                    select(VenueSpotStreamCheckpoint)
                    .where(
                        VenueSpotStreamCheckpoint.provider_id == "coinbase_exchange",
                        VenueSpotStreamCheckpoint.instrument == checkpoint["instrument"],
                        VenueSpotStreamCheckpoint.market_type == "spot",
                    )
                    .order_by(VenueSpotStreamCheckpoint.sequence.desc())
                    .limit(1)
                )
                if previous is not None and checkpoint["sequence"] <= previous.sequence:
                    raise ValueError("Coinbase heartbeat sequence must advance")
                previous_digest = previous.evidence_sha256 if previous is not None else None
                canonical = {
                    "provider_id": "coinbase_exchange",
                    "instrument": checkpoint["instrument"],
                    "market_type": "spot",
                    "endpoint_id": "coinbase_exchange_public_ws",
                    "sequence": checkpoint["sequence"],
                    "last_trade_id": checkpoint["last_trade_id"],
                    "observed_trade_id": checkpoint["observed_trade_id"],
                    "cursor_confirmed": checkpoint["cursor_confirmed"],
                    "received_at": received.isoformat(),
                    "raw_payload_sha256": raw_digest,
                    "previous_evidence_sha256": previous_digest,
                }
                evidence_digest = canonical_payload_sha256(canonical)
                row = VenueSpotStreamCheckpoint(
                    provider_id="coinbase_exchange",
                    instrument=checkpoint["instrument"],
                    market_type="spot",
                    endpoint_id="coinbase_exchange_public_ws",
                    sequence=checkpoint["sequence"],
                    last_trade_id=checkpoint["last_trade_id"],
                    observed_trade_id=checkpoint["observed_trade_id"],
                    cursor_confirmed=checkpoint["cursor_confirmed"],
                    received_at=received,
                    persisted_at=persisted,
                    raw_payload_sha256=raw_digest,
                    previous_evidence_sha256=previous_digest,
                    evidence_sha256=evidence_digest,
                    heartbeat_payload=payload,
                )
                session.add(row)
                await session.flush()
                return int(row.id)

    async def get_venue_spot_stream_checkpoints(
        self, instrument: str, *, provider_id: str = "coinbase_exchange",
        limit: int = 100,
    ) -> list[Any]:
        """Read a bounded, newest-first set of immutable stream checkpoints."""
        from bot.venue_market_data_storage import VenueSpotStreamCheckpoint

        normalized = instrument.strip().upper()
        if not normalized or not normalized.isascii():
            raise ValueError("Invalid venue Spot instrument")
        cap = max(1, min(int(limit), 1000))
        async with self.sessions() as session:
            result = await session.scalars(
                select(VenueSpotStreamCheckpoint).where(
                    VenueSpotStreamCheckpoint.provider_id == provider_id,
                    VenueSpotStreamCheckpoint.instrument == normalized,
                    VenueSpotStreamCheckpoint.market_type == "spot",
                ).order_by(
                    VenueSpotStreamCheckpoint.sequence.desc(),
                    VenueSpotStreamCheckpoint.id.desc(),
                ).limit(cap)
            )
            rows = result.all()
        for row in rows:
            row.received_at = _utc(row.received_at)
            row.persisted_at = _utc(row.persisted_at)
        return rows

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


    async def save_news_source_health(self, results: list[Any]) -> int:
        """Persist the latest attempt and last known success independently per feed."""
        saved = 0
        async with self.sessions() as session:
            async with session.begin():
                for item in results:
                    source_id = str(getattr(item, "source_id", "") or "").strip()
                    status = getattr(item, "status", None)
                    attempted_at = getattr(item, "attempted_at", None)
                    if not source_id or len(source_id) > 80:
                        raise ValueError("News source health requires a valid source_id")
                    if status not in {"healthy", "error"}:
                        raise ValueError("News source health status must be healthy or error")
                    if (
                        not isinstance(attempted_at, datetime)
                        or attempted_at.tzinfo is None
                        or attempted_at.utcoffset() is None
                    ):
                        raise ValueError("News source health attempted_at must be timezone-aware")
                    http_status = getattr(item, "http_status", None)
                    if http_status is not None and (
                        isinstance(http_status, bool)
                        or not isinstance(http_status, int)
                        or not 100 <= http_status <= 599
                    ):
                        raise ValueError("News source health HTTP status is invalid")
                    item_count = getattr(item, "item_count", None)
                    if (
                        isinstance(item_count, bool)
                        or not isinstance(item_count, int)
                        or item_count < 0
                    ):
                        raise ValueError("News source health item_count must be a non-negative integer")
                    error_code = getattr(item, "error_code", None)
                    if status == "healthy" and error_code is not None:
                        raise ValueError("Healthy news source result cannot contain an error code")
                    if status == "error" and (
                        not isinstance(error_code, str) or not error_code or len(error_code) > 80
                    ):
                        raise ValueError("Failed news source result requires a bounded error code")
                    source_name = str(getattr(item, "source_name", "") or "").strip()
                    source_type = str(getattr(item, "source_type", "") or "").strip()
                    trust_tier = str(getattr(item, "trust_tier", "") or "").strip()
                    if not source_name or len(source_name) > 120 or not source_type or len(source_type) > 40 or not trust_tier or len(trust_tier) > 30:
                        raise ValueError("News source health metadata is invalid")
                    attempted_at_utc = _utc(attempted_at)
                    existing = await session.get(NewsSourceHealth, source_id)
                    if existing is not None and attempted_at_utc < _utc(existing.last_attempt_at):
                        # A delayed concurrent poll must not overwrite newer source health.
                        continue
                    if existing is None:
                        existing = NewsSourceHealth(
                            source_id=source_id,
                            source_name=source_name,
                            source_type=source_type,
                            trust_tier=trust_tier,
                            last_status=status,
                            last_attempt_at=attempted_at_utc,
                            last_success_at=None,
                            last_error_at=None,
                            last_http_status=http_status,
                            last_success_item_count=0,
                            latest_published_at=None,
                            last_error_code=error_code,
                        )
                        session.add(existing)
                    else:
                        existing.source_name = source_name
                        existing.source_type = source_type
                        existing.trust_tier = trust_tier
                        existing.last_status = status
                        existing.last_attempt_at = attempted_at_utc
                        existing.last_http_status = http_status
                        existing.last_error_code = error_code
                    if status == "healthy":
                        existing.last_success_at = attempted_at_utc
                        existing.last_success_item_count = item_count
                        published_at = getattr(item, "latest_published_at", None)
                        if published_at is not None:
                            if (
                                not isinstance(published_at, datetime)
                                or published_at.tzinfo is None
                                or published_at.utcoffset() is None
                            ):
                                raise ValueError("News source latest_published_at must be timezone-aware")
                            normalized_published_at = _utc(published_at)
                            previous_published_at = (
                                _utc(existing.latest_published_at)
                                if existing.latest_published_at is not None else None
                            )
                            if (
                                previous_published_at is None
                                or normalized_published_at > previous_published_at
                            ):
                                existing.latest_published_at = normalized_published_at
                    else:
                        existing.last_error_at = attempted_at_utc
                    saved += 1
        return saved

    async def get_news_source_health(self, limit: int = 100) -> list[NewsSourceHealth]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise ValueError("limit must be between 1 and 200")
        async with self.sessions() as session:
            result = await session.scalars(
                select(NewsSourceHealth)
                .order_by(NewsSourceHealth.source_id.asc())
                .limit(limit)
            )
            return list(result.all())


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
        self, limit: int = 100, severity: str | None = None, tag: str | None = None
    ) -> list[NewsArticle]:
        async with self.sessions() as session:
            statement = select(NewsArticle)
            if severity:
                statement = statement.where(NewsArticle.severity == severity)
            if tag:
                statement = statement.where(NewsArticle.tags.contains(f"|{tag.upper()}|"))
            statement = statement.order_by(
                func.coalesce(NewsArticle.published_at, NewsArticle.fetched_at).desc()
            ).limit(limit)
            result = await session.scalars(statement)
            return list(result.all())

    async def get_latest_btc_candle(
        self, symbol: str = "BTCUSDT", interval: str = "1m"
    ) -> BTCCandle | None:
        async with self.sessions() as session:
            return await session.scalar(
                select(BTCCandle)
                .where(BTCCandle.symbol == symbol, BTCCandle.interval == interval)
                .order_by(BTCCandle.close_time.desc())
                .limit(1)
            )

    async def get_btc_candles(
        self, symbol: str = "BTCUSDT", interval: str = "1d", limit: int = 365
    ) -> list[BTCCandle]:
        async with self.sessions() as session:
            result = await session.scalars(
                select(BTCCandle)
                .where(BTCCandle.symbol == symbol, BTCCandle.interval == interval)
                .order_by(BTCCandle.open_time.desc())
                .limit(limit)
            )
            return list(reversed(result.all()))

    async def get_latest_pool_snapshot(
        self, pool: str | None = None
    ) -> ThorchainPoolSnapshot | None:
        async with self.sessions() as session:
            statement = select(ThorchainPoolSnapshot).where(
                ThorchainPoolSnapshot.source == "thorchain_midgard"
            )
            if pool:
                statement = statement.where(ThorchainPoolSnapshot.pool == pool)
            return await session.scalar(
                statement.order_by(ThorchainPoolSnapshot.observed_at.desc()).limit(1)
            )

    async def save_pool_snapshots(self, pools: list[dict[str, Any]]) -> int:
        if not pools:
            return 0
        observed_at = datetime.now(UTC)
        async with self.sessions() as session:
            async with session.begin():
                for pool in pools:
                    name = str(pool.get("asset", ""))
                    if not name:
                        continue
                    snapshot = ThorchainPoolSnapshot(
                        pool=name,
                        observed_at=observed_at,
                        status=pool.get("status"),
                        asset_depth=_decimal(pool.get("assetDepth")),
                        rune_depth=_decimal(pool.get("runeDepth")),
                        asset_price_usd=_decimal(pool.get("assetPriceUSD")),
                        liquidity_usd=_decimal(pool.get("liquidityUSD") or pool.get("liquidityInUSD")),
                        volume_24h=_decimal(pool.get("volume24h")),
                    )
                    session.add(snapshot)
            return len(pools)

    async def save_pool_history(self, pool: str, intervals: list[dict[str, Any]]) -> int:
        """Persist historical Midgard depth buckets using their bucket end timestamps."""
        saved = 0
        async with self.sessions() as session:
            async with session.begin():
                for item in intervals:
                    raw_time = item.get("endTime") or item.get("startTime")
                    if raw_time in (None, ""):
                        continue
                    try:
                        if isinstance(raw_time, str) and not raw_time.isdigit():
                            observed_at = datetime.fromisoformat(raw_time.replace("Z", "+00:00"))
                        else:
                            stamp = int(raw_time)
                            if stamp > 10**12:
                                stamp /= 1000
                            observed_at = datetime.fromtimestamp(stamp, tz=UTC)
                        observed_at = _utc(observed_at)
                    except (ValueError, TypeError, OverflowError):
                        continue
                    existing = await session.scalar(
                        select(ThorchainPoolSnapshot).where(
                            ThorchainPoolSnapshot.pool == pool,
                            ThorchainPoolSnapshot.observed_at == observed_at,
                        )
                    )
                    values = {
                        "status": None,
                        "asset_depth": _decimal(item.get("assetDepth")),
                        "rune_depth": _decimal(item.get("runeDepth")),
                        "asset_price_usd": _decimal(item.get("assetPriceUSD")),
                        "liquidity_usd": _decimal(item.get("liquidityUSD")),
                        "volume_24h": None,
                        "source": "thorchain_midgard_history",
                    }
                    if existing is None:
                        session.add(ThorchainPoolSnapshot(
                            pool=pool, observed_at=observed_at, **values
                        ))
                    else:
                        for name, value in values.items():
                            setattr(existing, name, value)
                    saved += 1
        return saved

    async def get_pool_snapshots(
        self, pool: str, limit: int = 365, source: str | None = None
    ) -> list[ThorchainPoolSnapshot]:
        async with self.sessions() as session:
            statement = select(ThorchainPoolSnapshot).where(
                ThorchainPoolSnapshot.pool == pool
            )
            if source is not None:
                statement = statement.where(ThorchainPoolSnapshot.source == source)
            result = await session.scalars(
                statement.order_by(ThorchainPoolSnapshot.observed_at.desc()).limit(limit)
            )
            return list(reversed(result.all()))

    async def save_copy_trader_snapshot(self, snapshot: dict[str, Any]) -> bool:
        """Append one public trader profile observation; never elevate its trust tier."""
        observed_raw = snapshot.get("observed_at")
        if not isinstance(observed_raw, str):
            raise ValueError("Copy trader snapshot requires an ISO observed_at timestamp")
        try:
            parsed_observed_at = datetime.fromisoformat(observed_raw.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("Copy trader snapshot observed_at must be valid ISO-8601") from exc
        if parsed_observed_at.tzinfo is None or parsed_observed_at.utcoffset() is None:
            raise ValueError("Copy trader snapshot observed_at must be timezone-aware")
        observed_at = _utc(parsed_observed_at)
        venue = str(snapshot.get("venue") or "").strip().lower()
        unique_code = str(snapshot.get("unique_code") or "").strip()
        instrument_type = str(snapshot.get("inst_type") or "SWAP").strip().upper()
        source = str(snapshot.get("source") or "").strip()
        if not venue or not unique_code or not instrument_type or not source:
            raise ValueError("Copy trader snapshot is missing identity or source fields")
        if len(venue) > 30 or len(unique_code) > 32 or len(instrument_type) > 12 or len(source) > 80:
            raise ValueError("Copy trader snapshot identity fields exceed storage limits")
        payload = dict(snapshot)
        payload["venue"] = venue
        payload["unique_code"] = unique_code
        payload["inst_type"] = instrument_type
        payload["source"] = source
        payload["observed_at"] = observed_at.isoformat()
        payload["trust_tier"] = "B"
        payload["ranking_eligible"] = False
        try:
            async with self.sessions() as session:
                async with session.begin():
                    existing = await session.scalar(
                        select(CopyTraderSnapshot).where(
                            CopyTraderSnapshot.venue == venue,
                            CopyTraderSnapshot.unique_code == unique_code,
                            CopyTraderSnapshot.instrument_type == instrument_type,
                            CopyTraderSnapshot.source == source,
                            CopyTraderSnapshot.observed_at == observed_at,
                        )
                    )
                    if existing is not None:
                        return False
                    session.add(CopyTraderSnapshot(
                        venue=venue,
                        unique_code=unique_code,
                        instrument_type=instrument_type,
                        source=source,
                        observed_at=observed_at,
                        trust_tier="B",
                        ranking_eligible=False,
                        payload=payload,
                    ))
            return True
        except IntegrityError:
            # API and scheduled collector may persist the same observation concurrently.
            async with self.sessions() as session:
                existing = await session.scalar(
                    select(CopyTraderSnapshot).where(
                        CopyTraderSnapshot.venue == venue,
                        CopyTraderSnapshot.unique_code == unique_code,
                        CopyTraderSnapshot.instrument_type == instrument_type,
                        CopyTraderSnapshot.source == source,
                        CopyTraderSnapshot.observed_at == observed_at,
                    )
                )
                if existing is not None:
                    return False
            raise

    async def get_copy_trader_snapshots(
        self, venue: str, unique_code: str, instrument_type: str = "SWAP", limit: int = 100
    ) -> list[CopyTraderSnapshot]:
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        async with self.sessions() as session:
            result = await session.scalars(
                select(CopyTraderSnapshot)
                .where(
                    CopyTraderSnapshot.venue == venue,
                    CopyTraderSnapshot.unique_code == unique_code,
                    CopyTraderSnapshot.instrument_type == instrument_type,
                )
                .order_by(CopyTraderSnapshot.observed_at.desc())
                .limit(limit)
            )
            return list(reversed(result.all()))

    async def save_hyperliquid_ledger_page(
        self, account: str, page: Any, *, complete: bool = False
    ) -> int:
        """Persist one public Hyperliquid ledger page idempotently.

        A page is incomplete by default. Callers may mark it complete only after
        pagination has established that the requested time window was exhausted.
        """
        account = str(account or "").strip().lower()
        if len(account) != 42 or not account.startswith("0x") or any(
            char not in "0123456789abcdef" for char in account[2:]
        ):
            raise ValueError("A normalized Hyperliquid account address is required")
        page_account = getattr(page, "account", None)
        if page_account and str(page_account).strip().lower() != account:
            raise ValueError("Hyperliquid ledger page account mismatch")
        if not isinstance(complete, bool):
            raise ValueError("complete must be a boolean")
        possible_truncation = getattr(page, "possible_truncation", None)
        if not isinstance(possible_truncation, bool):
            raise ValueError("possible_truncation must be a boolean")
        if possible_truncation and complete:
            raise ValueError("A possibly truncated Hyperliquid page cannot be marked complete")
        start = getattr(page, "start_time_ms", None)
        end = getattr(page, "end_time_ms", None)
        source = str(getattr(page, "source", "") or "").strip()
        if (
            isinstance(start, bool) or not isinstance(start, int) or start <= 0
            or isinstance(end, bool) or not isinstance(end, int) or end < start
            or not source or len(source) > 100
        ):
            raise ValueError("Hyperliquid ledger page has invalid range or source")
        events = tuple(getattr(page, "events", ()))
        normalized: list[dict[str, Any]] = []
        for event in events:
            event_account = str(getattr(event, "account", "") or "").strip().lower()
            event_venue = str(getattr(event, "venue", "") or "").strip().lower()
            event_id = str(getattr(event, "event_id", "") or "").strip().lower()
            event_source = str(getattr(event, "source", "") or "").strip()
            event_type = str(getattr(event, "event_type", "") or "unknown").strip()
            timestamp = getattr(event, "timestamp", None)
            delta = getattr(event, "delta", None)
            raw_payload = getattr(event, "raw_payload", None)
            if event_account != account or event_venue != "hyperliquid":
                raise ValueError("Hyperliquid ledger event account or venue mismatch")
            if len(event_id) != 64 or any(char not in "0123456789abcdef" for char in event_id):
                raise ValueError("Hyperliquid ledger event_id must be a SHA-256 hex digest")
            if not isinstance(timestamp, datetime) or timestamp.tzinfo is None or timestamp.utcoffset() is None:
                raise ValueError("Hyperliquid ledger event timestamp must be timezone-aware")
            event_time_ms = int(timestamp.timestamp() * 1000)
            if event_time_ms < start or event_time_ms > end:
                raise ValueError("Hyperliquid ledger event timestamp falls outside page range")
            if not isinstance(delta, dict) or not isinstance(raw_payload, dict):
                raise ValueError("Hyperliquid ledger event must preserve delta and raw payload objects")
            if not event_source or len(event_source) > 100 or not event_type or len(event_type) > 80:
                raise ValueError("Hyperliquid ledger event source or type exceeds storage contract")
            tx_hash = getattr(event, "transaction_hash", None)
            if tx_hash is not None and len(str(tx_hash)) > 128:
                raise ValueError("Hyperliquid transaction hash exceeds storage limit")
            normalized.append({
                "venue": "hyperliquid", "account": account, "event_id": event_id,
                "occurred_at": _utc(timestamp), "event_type": event_type,
                "transaction_hash": str(tx_hash) if tx_hash is not None else None,
                "source": event_source, "trust_tier": str(getattr(event, "trust_tier", "A"))[:20],
                "ranking_eligible": False, "delta": delta, "raw_payload": raw_payload,
            })

        async def persist() -> int:
            saved = 0
            async with self.sessions() as session:
                async with session.begin():
                    for values in normalized:
                        existing = await session.scalar(
                            select(HyperliquidLedgerEvent).where(
                                HyperliquidLedgerEvent.venue == values["venue"],
                                HyperliquidLedgerEvent.account == account,
                                HyperliquidLedgerEvent.event_id == values["event_id"],
                            )
                        )
                        if existing is None:
                            session.add(HyperliquidLedgerEvent(**values))
                            saved += 1
                    ingestion = await session.scalar(
                        select(HyperliquidLedgerIngestion).where(
                            HyperliquidLedgerIngestion.venue == "hyperliquid",
                            HyperliquidLedgerIngestion.account == account,
                            HyperliquidLedgerIngestion.source == source,
                            HyperliquidLedgerIngestion.start_time_ms == start,
                            HyperliquidLedgerIngestion.end_time_ms == end,
                        )
                    )
                    metadata = {
                        "fetched_at": datetime.now(UTC),
                        "events_count": len(normalized),
                        "possible_truncation": possible_truncation,
                        "complete": bool(complete),
                    }
                    if ingestion is None:
                        session.add(HyperliquidLedgerIngestion(
                            venue="hyperliquid", account=account, source=source,
                            start_time_ms=start, end_time_ms=end, **metadata,
                        ))
                    else:
                        for name, value in metadata.items():
                            setattr(ingestion, name, value)
            return saved

        try:
            return await persist()
        except IntegrityError:
            # A concurrent API/worker insert may win the same unique key.
            # Retry once after rollback; existing immutable events become no-ops.
            return await persist()

    async def get_hyperliquid_ledger_events(
        self, account: str, *, source: str | None = None, limit: int = 500
    ) -> list[HyperliquidLedgerEvent]:
        account = str(account or "").strip().lower()
        if not 1 <= limit <= 10000:
            raise ValueError("limit must be between 1 and 10000")
        async with self.sessions() as session:
            statement = select(HyperliquidLedgerEvent).where(
                HyperliquidLedgerEvent.venue == "hyperliquid",
                HyperliquidLedgerEvent.account == account,
            )
            if source is not None:
                statement = statement.where(HyperliquidLedgerEvent.source == source)
            result = await session.scalars(
                statement.order_by(HyperliquidLedgerEvent.occurred_at.asc(), HyperliquidLedgerEvent.event_id.asc())
                .limit(limit)
            )
            return list(result.all())

    async def get_hyperliquid_ledger_ingestions(
        self, account: str, *, limit: int = 100
    ) -> list[HyperliquidLedgerIngestion]:
        account = str(account or "").strip().lower()
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        async with self.sessions() as session:
            result = await session.scalars(
                select(HyperliquidLedgerIngestion)
                .where(HyperliquidLedgerIngestion.venue == "hyperliquid", HyperliquidLedgerIngestion.account == account)
                .order_by(HyperliquidLedgerIngestion.fetched_at.desc())
                .limit(limit)
            )
            return list(result.all())

    async def save_hyperliquid_fill_history(self, account: str, history: Any) -> int:
        """Persist a bounded Hyperliquid fills history without losing decimal precision."""
        account = str(account or "").strip().lower()
        if len(account) != 42 or not account.startswith("0x") or any(
            char not in "0123456789abcdef" for char in account[2:]
        ):
            raise ValueError("A normalized Hyperliquid account address is required")
        history_account = getattr(history, "account", None)
        if history_account and str(history_account).strip().lower() != account:
            raise ValueError("Hyperliquid fill history account mismatch")
        start = getattr(history, "start_time_ms", None)
        end = getattr(history, "end_time_ms", None)
        source = str(getattr(history, "source", "") or "").strip()
        if (
            isinstance(start, bool) or not isinstance(start, int) or start <= 0
            or isinstance(end, bool) or not isinstance(end, int) or end < start
            or source != "userFillsByTime"
        ):
            raise ValueError("Hyperliquid fill history has invalid range or source")

        pagination_complete = getattr(history, "pagination_complete", None)
        possible_truncation = getattr(history, "possible_truncation", None)
        history_cap_may_apply = getattr(history, "history_cap_may_apply", None)
        history_cap_reached = getattr(history, "history_cap_reached", None)
        for name, value in (
            ("pagination_complete", pagination_complete),
            ("possible_truncation", possible_truncation),
            ("history_cap_may_apply", history_cap_may_apply),
            ("history_cap_reached", history_cap_reached),
        ):
            if not isinstance(value, bool):
                raise ValueError(f"{name} must be a boolean")
        if pagination_complete == possible_truncation:
            raise ValueError("Hyperliquid fills completeness and truncation flags are inconsistent")
        if history_cap_reached and (pagination_complete or not history_cap_may_apply):
            raise ValueError("History-cap-reached fills cannot be marked complete or lack a source cap")
        stop_reason = getattr(history, "stop_reason", None)
        if stop_reason is not None and (not isinstance(stop_reason, str) or len(stop_reason) > 80):
            raise ValueError("Hyperliquid fills history stop_reason is invalid")
        if pagination_complete and stop_reason is not None:
            raise ValueError("Complete Hyperliquid fills history cannot have a stop_reason")
        if not pagination_complete and not stop_reason:
            raise ValueError("Incomplete Hyperliquid fills history must include a stop_reason")

        api_history_limit = getattr(history, "api_history_limit", None)
        estimated_weight = getattr(history, "estimated_request_weight", None)
        weight_budget = getattr(history, "request_weight_budget", None)
        if (
            isinstance(api_history_limit, bool) or not isinstance(api_history_limit, int) or api_history_limit <= 0
            or isinstance(estimated_weight, bool) or not isinstance(estimated_weight, int) or estimated_weight < 0
            or isinstance(weight_budget, bool) or not isinstance(weight_budget, int) or weight_budget <= 0
            or estimated_weight > weight_budget
        ):
            raise ValueError("Hyperliquid fills history has invalid API limit or request-weight metadata")

        fills = tuple(getattr(history, "fills", ()))
        normalized: list[dict[str, Any]] = []
        for fill in fills:
            fill_account = str(getattr(fill, "account", "") or "").strip().lower()
            venue = str(getattr(fill, "venue", "") or "").strip().lower()
            event_id = str(getattr(fill, "event_id", "") or "").strip()
            timestamp = getattr(fill, "timestamp", None)
            symbol = str(getattr(fill, "symbol", "") or "").strip()
            side = str(getattr(fill, "side", "") or "").strip().lower()
            direction = str(getattr(fill, "direction", "") or "")
            raw_payload = getattr(fill, "raw_payload", None)
            if fill_account != account or venue != "hyperliquid":
                raise ValueError("Hyperliquid fill account or venue mismatch")
            if not event_id or len(event_id) > 128:
                raise ValueError("Hyperliquid fill event_id is invalid")
            if not isinstance(timestamp, datetime) or timestamp.tzinfo is None or timestamp.utcoffset() is None:
                raise ValueError("Hyperliquid fill timestamp must be timezone-aware")
            try:
                timestamp_ms = int(timestamp.timestamp() * 1000)
            except (OverflowError, OSError, ValueError) as exc:
                raise ValueError("Hyperliquid fill timestamp is out of range") from exc
            if timestamp_ms < start or timestamp_ms > end:
                raise ValueError("Hyperliquid fill timestamp falls outside requested range")
            if not symbol or len(symbol) > 80 or side not in {"buy", "sell"} or len(direction) > 80:
                raise ValueError("Hyperliquid fill symbol, side or direction is invalid")
            if not isinstance(raw_payload, dict):
                raise ValueError("Hyperliquid fill must preserve its raw payload")
            quantity = getattr(fill, "quantity", None)
            price = getattr(fill, "price", None)
            closed_pnl = getattr(fill, "closed_pnl", None)
            fee = getattr(fill, "fee", None)
            decimals = [quantity, price, closed_pnl] + ([fee] if fee is not None else [])
            if any(not isinstance(value, Decimal) or not value.is_finite() for value in decimals):
                raise ValueError("Hyperliquid fill contains invalid or non-finite Decimal values")
            if quantity <= 0 or price <= 0:
                raise ValueError("Hyperliquid fill quantity and price must be positive")
            decimal_texts = [str(quantity), str(price), str(closed_pnl)] + (
                [str(fee)] if fee is not None else []
            )
            if any(len(value) > 80 for value in decimal_texts):
                raise ValueError("Hyperliquid fill Decimal value exceeds storage limit")
            fee_token = getattr(fill, "fee_token", None)
            tx_hash = getattr(fill, "transaction_hash", None)
            if fee_token is not None and len(str(fee_token)) > 20:
                raise ValueError("Hyperliquid fill fee token exceeds storage limit")
            if tx_hash is not None and len(str(tx_hash)) > 128:
                raise ValueError("Hyperliquid fill transaction hash exceeds storage limit")
            fill_source = str(getattr(fill, "source", "") or "").strip()
            if not fill_source or len(fill_source) > 100:
                raise ValueError("Hyperliquid fill source exceeds storage contract")
            normalized.append({
                "venue": "hyperliquid", "account": account, "event_id": event_id,
                "occurred_at": _utc(timestamp), "symbol": symbol, "side": side,
                "direction": direction, "quantity": str(quantity), "price": str(price),
                "closed_pnl": str(closed_pnl), "fee": str(fee) if fee is not None else None,
                "fee_token": str(fee_token) if fee_token is not None else None,
                "transaction_hash": str(tx_hash) if tx_hash is not None else None,
                "source": fill_source, "trust_tier": str(getattr(fill, "trust_tier", "A"))[:20],
                "ranking_eligible": False, "raw_payload": raw_payload,
            })

        async def persist() -> int:
            saved = 0
            async with self.sessions() as session:
                async with session.begin():
                    for values in normalized:
                        existing = await session.scalar(
                            select(HyperliquidFillEvent).where(
                                HyperliquidFillEvent.venue == "hyperliquid",
                                HyperliquidFillEvent.account == account,
                                HyperliquidFillEvent.event_id == values["event_id"],
                            )
                        )
                        if existing is None:
                            session.add(HyperliquidFillEvent(**values))
                            saved += 1
                    ingestion = await session.scalar(
                        select(HyperliquidFillIngestion).where(
                            HyperliquidFillIngestion.venue == "hyperliquid",
                            HyperliquidFillIngestion.account == account,
                            HyperliquidFillIngestion.source == source,
                            HyperliquidFillIngestion.start_time_ms == start,
                            HyperliquidFillIngestion.end_time_ms == end,
                        )
                    )
                    metadata = {
                        "fetched_at": datetime.now(UTC),
                        "events_count": len(normalized),
                        "pagination_complete": pagination_complete,
                        "possible_truncation": possible_truncation,
                        "history_cap_may_apply": history_cap_may_apply,
                        "history_cap_reached": history_cap_reached,
                        "api_history_limit": api_history_limit,
                        "estimated_request_weight": estimated_weight,
                        "request_weight_budget": weight_budget,
                        "stop_reason": stop_reason,
                    }
                    if ingestion is None:
                        session.add(HyperliquidFillIngestion(
                            venue="hyperliquid", account=account, source=source,
                            start_time_ms=start, end_time_ms=end, **metadata,
                        ))
                    else:
                        for name, value in metadata.items():
                            setattr(ingestion, name, value)
            return saved

        try:
            return await persist()
        except IntegrityError:
            # Resolve a concurrent duplicate insert once after rolling back.
            return await persist()

    async def get_hyperliquid_fills(
        self, account: str, *, source: str | None = None, limit: int = 500
    ) -> list[HyperliquidFillEvent]:
        account = str(account or "").strip().lower()
        if not 1 <= limit <= 10000:
            raise ValueError("limit must be between 1 and 10000")
        async with self.sessions() as session:
            statement = select(HyperliquidFillEvent).where(
                HyperliquidFillEvent.venue == "hyperliquid",
                HyperliquidFillEvent.account == account,
            )
            if source is not None:
                statement = statement.where(HyperliquidFillEvent.source == source)
            result = await session.scalars(
                statement.order_by(HyperliquidFillEvent.occurred_at.asc(), HyperliquidFillEvent.event_id.asc())
                .limit(limit)
            )
            return list(result.all())

    async def get_hyperliquid_fill_ingestions(
        self, account: str, *, limit: int = 100
    ) -> list[HyperliquidFillIngestion]:
        account = str(account or "").strip().lower()
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        async with self.sessions() as session:
            result = await session.scalars(
                select(HyperliquidFillIngestion)
                .where(HyperliquidFillIngestion.venue == "hyperliquid", HyperliquidFillIngestion.account == account)
                .order_by(HyperliquidFillIngestion.fetched_at.desc())
                .limit(limit)
            )
            return list(result.all())


    async def save_hyperliquid_portfolio_history(self, history: Any) -> int:
        """Store raw portfolio windows and normalized account-value/PnL points."""
        account = str(getattr(history, "account", "") or "").strip().lower()
        if len(account) != 42 or not account.startswith("0x") or any(
            char not in "0123456789abcdef" for char in account[2:]
        ):
            raise ValueError("A normalized Hyperliquid account address is required")
        observed_at = getattr(history, "observed_at", None)
        if not isinstance(observed_at, datetime) or observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Hyperliquid portfolio observed_at must be timezone-aware")
        source = str(getattr(history, "source", "") or "").strip()
        completeness = str(getattr(history, "completeness", "") or "").strip()
        if not source or len(source) > 100 or not completeness or len(completeness) > 100:
            raise ValueError("Hyperliquid portfolio source or completeness is invalid")

        windows = tuple(getattr(history, "windows", ()))
        points = tuple(getattr(history, "points", ()))
        if len(windows) > 16 or len(points) > 20000:
            raise ValueError("Hyperliquid portfolio history exceeds storage limits")
        window_payloads: dict[str, Any] = {}
        for window in windows:
            name = str(getattr(window, "name", "") or "").strip()
            raw_payload = getattr(window, "raw_payload", None)
            volume = getattr(window, "volume", None)
            if not name or len(name) > 30 or not isinstance(raw_payload, dict):
                raise ValueError("Hyperliquid portfolio window is invalid")
            if name in window_payloads:
                raise ValueError("Hyperliquid portfolio contains duplicate windows")
            if volume is not None and (
                not isinstance(volume, Decimal) or not volume.is_finite() or volume < 0
            ):
                raise ValueError("Hyperliquid portfolio volume is invalid")
            window_payloads[name] = raw_payload

        normalized: list[dict[str, Any]] = []
        for point in points:
            window = str(getattr(point, "window", "") or "").strip()
            metric = str(getattr(point, "metric", "") or "").strip()
            timestamp = getattr(point, "timestamp", None)
            value = getattr(point, "value", None)
            raw_payload = getattr(point, "raw_payload", None)
            if window not in window_payloads or metric not in {"account_value", "pnl"}:
                raise ValueError("Hyperliquid portfolio point window or metric is invalid")
            if not isinstance(timestamp, datetime) or timestamp.tzinfo is None or timestamp.utcoffset() is None:
                raise ValueError("Hyperliquid portfolio point timestamp must be timezone-aware")
            if not isinstance(value, Decimal) or not value.is_finite():
                raise ValueError("Hyperliquid portfolio point value must be a finite Decimal")
            if metric == "account_value" and value < 0:
                raise ValueError("Hyperliquid account value cannot be negative")
            value_text = str(value)
            if len(value_text) > 80 or not isinstance(raw_payload, dict):
                raise ValueError("Hyperliquid portfolio point exceeds storage contract")
            normalized.append({
                "venue": "hyperliquid", "account": account, "window": window,
                "metric": metric, "occurred_at": _utc(timestamp),
                "value": value_text, "source": source, "ranking_eligible": False,
                "raw_payload": raw_payload,
            })

        async def persist() -> int:
            inserted = 0
            fetched_at = datetime.now(UTC)
            async with self.sessions() as session:
                async with session.begin():
                    for values in normalized:
                        existing = await session.scalar(
                            select(HyperliquidPortfolioObservation).where(
                                HyperliquidPortfolioObservation.venue == "hyperliquid",
                                HyperliquidPortfolioObservation.account == account,
                                HyperliquidPortfolioObservation.window == values["window"],
                                HyperliquidPortfolioObservation.metric == values["metric"],
                                HyperliquidPortfolioObservation.occurred_at == values["occurred_at"],
                            )
                        )
                        if existing is None:
                            session.add(HyperliquidPortfolioObservation(
                                **values, fetched_at=fetched_at,
                            ))
                            inserted += 1
                        else:
                            for name in ("value", "source", "raw_payload"):
                                setattr(existing, name, values[name])
                            existing.fetched_at = fetched_at
                            existing.ranking_eligible = False
                    session.add(HyperliquidPortfolioIngestion(
                        venue="hyperliquid", account=account, source=source,
                        observed_at=_utc(observed_at), fetched_at=fetched_at,
                        windows_count=len(windows), points_count=len(normalized),
                        completeness=completeness, ranking_eligible=False,
                        windows_payload=window_payloads,
                    ))
            return inserted

        try:
            return await persist()
        except IntegrityError:
            # Retry once if another worker inserted the same timestamp first.
            return await persist()

    async def get_hyperliquid_portfolio_observations(
        self,
        account: str,
        *,
        window: str | None = None,
        metric: str | None = None,
        limit: int = 5000,
    ) -> list[HyperliquidPortfolioObservation]:
        account = str(account or "").strip().lower()
        if not 1 <= limit <= 20000:
            raise ValueError("limit must be between 1 and 20000")
        async with self.sessions() as session:
            statement = select(HyperliquidPortfolioObservation).where(
                HyperliquidPortfolioObservation.venue == "hyperliquid",
                HyperliquidPortfolioObservation.account == account,
            )
            if window is not None:
                statement = statement.where(HyperliquidPortfolioObservation.window == window)
            if metric is not None:
                statement = statement.where(HyperliquidPortfolioObservation.metric == metric)
            result = await session.scalars(
                statement.order_by(
                    HyperliquidPortfolioObservation.occurred_at.asc(),
                    HyperliquidPortfolioObservation.window.asc(),
                    HyperliquidPortfolioObservation.metric.asc(),
                ).limit(limit)
            )
            return list(result.all())

    async def get_hyperliquid_portfolio_ingestions(
        self, account: str, *, limit: int = 100
    ) -> list[HyperliquidPortfolioIngestion]:
        account = str(account or "").strip().lower()
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        async with self.sessions() as session:
            result = await session.scalars(
                select(HyperliquidPortfolioIngestion)
                .where(
                    HyperliquidPortfolioIngestion.venue == "hyperliquid",
                    HyperliquidPortfolioIngestion.account == account,
                )
                .order_by(HyperliquidPortfolioIngestion.fetched_at.desc())
                .limit(limit)
            )
            return list(result.all())


    async def save_hyperliquid_account_family(self, family: Any) -> int:
        """Append a source-auditable snapshot of a master/subaccount relationship."""
        requested = str(getattr(family, "requested_account", "") or "").strip().lower()
        if len(requested) != 42 or not requested.startswith("0x") or any(
            char not in "0123456789abcdef" for char in requested[2:]
        ):
            raise ValueError("A normalized Hyperliquid requested account is required")
        role = str(getattr(family, "role", "") or "").strip()
        if role not in {"missing", "user", "agent", "vault", "subAccount"}:
            raise ValueError("Hyperliquid account role is invalid")
        scope_verified = getattr(family, "scope_verified", None)
        if not isinstance(scope_verified, bool):
            raise ValueError("Hyperliquid account-family scope_verified must be boolean")
        master = getattr(family, "master_account", None)
        if master is not None:
            master = str(master).strip().lower()
            if len(master) != 42 or not master.startswith("0x") or any(
                char not in "0123456789abcdef" for char in master[2:]
            ):
                raise ValueError("Hyperliquid master account address is invalid")
        members = tuple(str(value).strip().lower() for value in getattr(family, "members", ()))
        if not members or len(members) > 1000 or len(set(members)) != len(members):
            raise ValueError("Hyperliquid account-family members are empty, duplicated or excessive")
        for member in members:
            if len(member) != 42 or not member.startswith("0x") or any(
                char not in "0123456789abcdef" for char in member[2:]
            ):
                raise ValueError("Hyperliquid account-family member address is invalid")
        if requested not in members:
            raise ValueError("Requested Hyperliquid account is not a family member")
        if scope_verified:
            if role != "user" or master != requested:
                raise ValueError("Verified family scope requires a user-role master account")
        elif master is not None or members != (requested,):
            raise ValueError("Unverified account-family scope cannot claim master or additional members")

        observed_at = getattr(family, "observed_at", None)
        if not isinstance(observed_at, datetime) or observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("Hyperliquid account-family observed_at must be timezone-aware")
        source = str(getattr(family, "source", "") or "").strip()
        completeness = str(getattr(family, "completeness", "") or "").strip()
        raw_role = getattr(family, "raw_role_payload", None)
        raw_subaccounts = tuple(getattr(family, "raw_subaccounts_payload", ()))
        if (
            not source or len(source) > 100 or not completeness or len(completeness) > 100
            or not isinstance(raw_role, dict) or len(raw_subaccounts) > 999
            or any(not isinstance(item, dict) for item in raw_subaccounts)
        ):
            raise ValueError("Hyperliquid account-family source or raw payload is invalid")

        if raw_role.get("role") != role:
            raise ValueError("Hyperliquid account-family role disagrees with raw role payload")
        if scope_verified:
            expected_members = {master}
            for item in raw_subaccounts:
                subaccount = str(item.get("subAccountUser", "")).strip().lower()
                row_master = str(item.get("master", "")).strip().lower()
                if (
                    row_master != master or len(subaccount) != 42 or not subaccount.startswith("0x")
                    or any(char not in "0123456789abcdef" for char in subaccount[2:])
                    or subaccount in expected_members
                ):
                    raise ValueError("Hyperliquid subaccount raw payload does not match verified master")
                expected_members.add(subaccount)
            if set(members) != expected_members:
                raise ValueError("Hyperliquid account-family members disagree with raw subaccount records")
        elif raw_subaccounts:
            raise ValueError("Unverified account-family scope cannot store subaccount membership claims")

        async with self.sessions() as session:
            async with session.begin():
                row = HyperliquidAccountFamilySnapshot(
                    venue="hyperliquid",
                    requested_account=requested,
                    role=role,
                    master_account=master,
                    members=list(members),
                    scope_verified=scope_verified,
                    observed_at=_utc(observed_at),
                    fetched_at=datetime.now(UTC),
                    source=source,
                    completeness=completeness,
                    raw_role_payload=raw_role,
                    raw_subaccounts_payload=list(raw_subaccounts),
                )
                session.add(row)
                await session.flush()
                return int(row.id)

    async def get_hyperliquid_account_family_snapshots(
        self, account: str, *, limit: int = 20
    ) -> list[HyperliquidAccountFamilySnapshot]:
        account = str(account or "").strip().lower()
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        async with self.sessions() as session:
            result = await session.scalars(
                select(HyperliquidAccountFamilySnapshot)
                .where(
                    HyperliquidAccountFamilySnapshot.venue == "hyperliquid",
                    HyperliquidAccountFamilySnapshot.requested_account == account,
                )
                .order_by(HyperliquidAccountFamilySnapshot.observed_at.desc())
                .limit(limit)
            )
            return list(result.all())


    async def save_hyperliquid_vault_discovery(self, discovery: Any) -> dict[str, int]:
        """Append user vault-equity and vault-detail snapshots without treating them as returns."""
        account = str(getattr(discovery, "account", "") or "").strip().lower()
        if len(account) != 42 or not account.startswith("0x") or any(
            char not in "0123456789abcdef" for char in account[2:]
        ):
            raise ValueError("A normalized Hyperliquid account is required")
        equities = getattr(discovery, "equities", None)
        if equities is None or str(getattr(equities, "account", "")).lower() != account:
            raise ValueError("Hyperliquid vault discovery equity account mismatch")
        positions = tuple(getattr(equities, "positions", ()))
        details = tuple(getattr(discovery, "details", ()))
        if len(positions) > 10000 or len(details) > 50:
            raise ValueError("Hyperliquid vault discovery exceeds storage limits")
        details_complete = getattr(discovery, "details_complete", None)
        if not isinstance(details_complete, bool):
            raise ValueError("Hyperliquid vault details_complete must be boolean")
        stop_reason = getattr(discovery, "stop_reason", None)
        if stop_reason is not None and (not isinstance(stop_reason, str) or len(stop_reason) > 80):
            raise ValueError("Hyperliquid vault discovery stop_reason is invalid")
        if details_complete and (stop_reason is not None or len(details) != len(positions)):
            raise ValueError("Complete Hyperliquid vault discovery has inconsistent detail coverage")
        if not details_complete and (not stop_reason or len(details) >= len(positions)):
            raise ValueError("Incomplete Hyperliquid vault discovery requires a stop reason and omitted details")

        discovery_observed_at = getattr(discovery, "observed_at", None)
        equities_observed_at = getattr(equities, "observed_at", None)
        for value in (discovery_observed_at, equities_observed_at):
            if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
                raise ValueError("Hyperliquid vault discovery timestamps must be timezone-aware")
        source = str(getattr(equities, "source", "") or "").strip()
        completeness = str(getattr(equities, "completeness", "") or "").strip()
        if not source or len(source) > 100 or not completeness or len(completeness) > 100:
            raise ValueError("Hyperliquid vault equity source metadata is invalid")

        position_by_vault: dict[str, Any] = {}
        equity_values: list[dict[str, Any]] = []
        for position in positions:
            position_account = str(getattr(position, "account", "") or "").strip().lower()
            vault = str(getattr(position, "vault_address", "") or "").strip().lower()
            equity = getattr(position, "equity", None)
            raw_payload = getattr(position, "raw_payload", None)
            timestamp = getattr(position, "observed_at", None)
            if position_account != account or len(vault) != 42 or not vault.startswith("0x") or any(
                char not in "0123456789abcdef" for char in vault[2:]
            ):
                raise ValueError("Hyperliquid user vault position account or address mismatch")
            if vault in position_by_vault:
                raise ValueError("Duplicate Hyperliquid user vault position")
            if not isinstance(equity, Decimal) or not equity.is_finite() or equity < 0 or len(str(equity)) > 80:
                raise ValueError("Hyperliquid user vault equity must be finite and non-negative")
            if not isinstance(timestamp, datetime) or timestamp.tzinfo is None or timestamp.utcoffset() is None:
                raise ValueError("Hyperliquid user vault position timestamp must be timezone-aware")
            if not isinstance(raw_payload, dict):
                raise ValueError("Hyperliquid user vault position raw payload is invalid")
            raw_vault = str(raw_payload.get("vaultAddress", "")).strip().lower()
            try:
                raw_equity = Decimal(str(raw_payload.get("equity")))
            except (InvalidOperation, TypeError, ValueError) as exc:
                raise ValueError("Hyperliquid raw vault equity payload is invalid") from exc
            if raw_vault != vault or not raw_equity.is_finite() or raw_equity != equity:
                raise ValueError("Hyperliquid raw vault equity payload disagrees with normalized values")
            position_by_vault[vault] = position
            equity_values.append({
                "vault_address": vault,
                "equity": str(equity),
                "observed_at": _utc(timestamp),
                "raw_payload": raw_payload,
            })

        detail_values: list[dict[str, Any]] = []
        seen_detail_vaults: set[str] = set()
        for detail in details:
            vault = str(getattr(detail, "vault_address", "") or "").strip().lower()
            leader = str(getattr(detail, "leader", "") or "").strip().lower()
            user = getattr(detail, "user", None)
            user = str(user).strip().lower() if user is not None else None
            if (
                vault not in position_by_vault or vault in seen_detail_vaults
                or len(leader) != 42 or not leader.startswith("0x")
                or any(char not in "0123456789abcdef" for char in leader[2:])
                or user != account
            ):
                raise ValueError("Hyperliquid vault detail is not linked to the requested user's equity snapshot")
            seen_detail_vaults.add(vault)
            name = str(getattr(detail, "name", "") or "")
            raw_payload = getattr(detail, "raw_payload", None)
            timestamp = getattr(detail, "observed_at", None)
            if not name or len(name) > 200 or not isinstance(raw_payload, dict):
                raise ValueError("Hyperliquid vault detail name or raw payload is invalid")
            if (
                str(raw_payload.get("vaultAddress", "")).strip().lower() != vault
                or str(raw_payload.get("leader", "")).strip().lower() != leader
            ):
                raise ValueError("Hyperliquid raw vault detail payload disagrees with normalized identity")
            if not isinstance(timestamp, datetime) or timestamp.tzinfo is None or timestamp.utcoffset() is None:
                raise ValueError("Hyperliquid vault detail timestamp must be timezone-aware")
            numeric_fields = {}
            for field in ("apr", "leader_fraction", "leader_commission", "max_distributable", "max_withdrawable"):
                value = getattr(detail, field, None)
                if value is not None and (not isinstance(value, Decimal) or not value.is_finite()):
                    raise ValueError(f"Hyperliquid vault detail {field} must be a finite Decimal")
                if value is not None and len(str(value)) > 80:
                    raise ValueError(f"Hyperliquid vault detail {field} exceeds storage limit")
                numeric_fields[field] = str(value) if value is not None else None
            bool_fields = {}
            for field in ("is_closed", "allow_deposits", "always_close_on_withdraw"):
                value = getattr(detail, field, None)
                if value is not None and not isinstance(value, bool):
                    raise ValueError(f"Hyperliquid vault detail {field} must be boolean")
                bool_fields[field] = value
            detail_values.append({
                "vault_address": vault, "leader": leader, "user": user, "name": name,
                "observed_at": _utc(timestamp), "raw_payload": raw_payload,
                **numeric_fields, **bool_fields,
            })

        if details_complete and seen_detail_vaults != set(position_by_vault):
            raise ValueError("Complete Hyperliquid vault discovery does not cover every vault position")

        async with self.sessions() as session:
            async with session.begin():
                fetched_at = datetime.now(UTC)
                for values in equity_values:
                    session.add(HyperliquidUserVaultEquitySnapshot(
                        venue="hyperliquid", account=account, source=source,
                        fetched_at=fetched_at, **values,
                    ))
                for values in detail_values:
                    session.add(HyperliquidVaultDetailsSnapshot(
                        venue="hyperliquid", fetched_at=fetched_at, **values,
                    ))
                ingestion = HyperliquidVaultDiscoveryIngestion(
                    venue="hyperliquid", account=account,
                    observed_at=_utc(discovery_observed_at), fetched_at=fetched_at,
                    source=source, positions_count=len(positions),
                    details_count=len(details), details_complete=details_complete,
                    stop_reason=stop_reason, completeness=completeness,
                    vault_addresses=[value["vault_address"] for value in equity_values],
                    raw_equities_payload=[value["raw_payload"] for value in equity_values],
                )
                session.add(ingestion)
                await session.flush()
                return {
                    "equity_snapshots": len(equity_values),
                    "vault_detail_snapshots": len(detail_values),
                    "ingestion_id": int(ingestion.id),
                }

    async def get_hyperliquid_user_vault_equity_snapshots(
        self, account: str, *, vault_address: str | None = None, limit: int = 1000
    ) -> list[HyperliquidUserVaultEquitySnapshot]:
        account = str(account or "").strip().lower()
        if not 1 <= limit <= 10000:
            raise ValueError("limit must be between 1 and 10000")
        async with self.sessions() as session:
            statement = select(HyperliquidUserVaultEquitySnapshot).where(
                HyperliquidUserVaultEquitySnapshot.venue == "hyperliquid",
                HyperliquidUserVaultEquitySnapshot.account == account,
            )
            if vault_address is not None:
                statement = statement.where(
                    HyperliquidUserVaultEquitySnapshot.vault_address == str(vault_address).lower()
                )
            result = await session.scalars(
                statement.order_by(HyperliquidUserVaultEquitySnapshot.observed_at.desc()).limit(limit)
            )
            return list(result.all())

    async def get_hyperliquid_vault_details_snapshots(
        self, vault_address: str, *, user: str | None = None, limit: int = 100
    ) -> list[HyperliquidVaultDetailsSnapshot]:
        vault = str(vault_address or "").strip().lower()
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        async with self.sessions() as session:
            statement = select(HyperliquidVaultDetailsSnapshot).where(
                HyperliquidVaultDetailsSnapshot.venue == "hyperliquid",
                HyperliquidVaultDetailsSnapshot.vault_address == vault,
            )
            if user is not None:
                statement = statement.where(HyperliquidVaultDetailsSnapshot.user == str(user).lower())
            result = await session.scalars(
                statement.order_by(HyperliquidVaultDetailsSnapshot.observed_at.desc()).limit(limit)
            )
            return list(result.all())


    async def save_hyperliquid_collection_source_snapshot(
        self, account: str, source_key: str, source: Any
    ) -> int:
        """Persist a content-addressed immutable copy of one provider source result."""
        account = str(account or "").strip().lower()
        if len(account) != 42 or not account.startswith("0x") or any(
            char not in "0123456789abcdef" for char in account[2:]
        ):
            raise ValueError("A normalized Hyperliquid account address is required")
        allowed_sources = {
            "account_family", "fills", "funding", "non_funding_ledger",
            "portfolio", "vault_discovery",
        }
        if not isinstance(source_key, str) or source_key not in allowed_sources:
            raise ValueError("Unsupported Hyperliquid collection source key")
        source_account = getattr(source, "account", None)
        if source_key == "account_family":
            requested_account = str(
                getattr(source, "requested_account", "") or ""
            ).strip().lower()
            family_members = {
                str(member).strip().lower()
                for member in getattr(source, "members", ())
            }
            if account != requested_account and account not in family_members:
                raise ValueError("Hyperliquid account-family snapshot does not include this account")
        elif str(source_account or "").strip().lower() != account:
            raise ValueError("Hyperliquid source snapshot account mismatch")
        payload = _hyperliquid_snapshot_json_value(source)
        if not isinstance(payload, dict):
            raise ValueError("Hyperliquid source snapshot must serialize to an object")
        canonical = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        )
        if len(canonical.encode("utf-8")) > 10_000_000:
            raise ValueError("Hyperliquid source snapshot exceeds the 10 MB limit")
        payload_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        try:
            async with self.sessions() as session:
                async with session.begin():
                    existing = await session.scalar(
                        select(HyperliquidCollectionSourceSnapshot).where(
                            HyperliquidCollectionSourceSnapshot.venue == "hyperliquid",
                            HyperliquidCollectionSourceSnapshot.account == account,
                            HyperliquidCollectionSourceSnapshot.source_key == source_key,
                            HyperliquidCollectionSourceSnapshot.payload_hash == payload_hash,
                        )
                    )
                    if existing is not None:
                        return int(existing.id)
                    row = HyperliquidCollectionSourceSnapshot(
                        venue="hyperliquid", account=account, source_key=source_key,
                        captured_at=datetime.now(UTC), payload_hash=payload_hash,
                        source_payload=payload,
                    )
                    session.add(row)
                    await session.flush()
                    return int(row.id)
        except IntegrityError:
            # Another collector may have inserted the identical content first.
            async with self.sessions() as session:
                existing = await session.scalar(
                    select(HyperliquidCollectionSourceSnapshot).where(
                        HyperliquidCollectionSourceSnapshot.venue == "hyperliquid",
                        HyperliquidCollectionSourceSnapshot.account == account,
                        HyperliquidCollectionSourceSnapshot.source_key == source_key,
                        HyperliquidCollectionSourceSnapshot.payload_hash == payload_hash,
                    )
                )
                if existing is not None:
                    return int(existing.id)
            raise

    async def get_hyperliquid_collection_source_snapshots(
        self, account: str, *, source_key: str | None = None, limit: int = 100
    ) -> list[HyperliquidCollectionSourceSnapshot]:
        account = str(account or "").strip().lower()
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        async with self.sessions() as session:
            statement = select(HyperliquidCollectionSourceSnapshot).where(
                HyperliquidCollectionSourceSnapshot.venue == "hyperliquid",
                HyperliquidCollectionSourceSnapshot.account == account,
            )
            if source_key is not None:
                statement = statement.where(
                    HyperliquidCollectionSourceSnapshot.source_key == source_key
                )
            result = await session.scalars(
                statement.order_by(
                    HyperliquidCollectionSourceSnapshot.captured_at.desc(),
                    HyperliquidCollectionSourceSnapshot.id.desc(),
                ).limit(limit)
            )
            return list(result.all())

    async def save_hyperliquid_reconciliation_run(self, payload: dict[str, Any]) -> int:
        """Persist a content-addressed, coverage-only reconciliation audit run."""
        if not isinstance(payload, dict) or payload.get("venue") != "hyperliquid":
            raise ValueError("invalid Hyperliquid reconciliation payload")
        account = str(payload.get("account") or "").strip().lower()
        if len(account) != 42 or not account.startswith("0x"):
            raise ValueError("invalid Hyperliquid reconciliation account")
        if payload.get("schema_version") != "1" or payload.get("classification") != "coverage_only_unverified":
            raise ValueError("unsupported Hyperliquid reconciliation payload schema")
        if payload.get("verified_return_available") is not False or payload.get("ranking_eligible") is not False:
            raise ValueError("Hyperliquid reconciliation runs cannot enable verified returns or ranking")
        report = payload.get("report")
        refs = payload.get("source_snapshot_refs")
        report_account = report.get("account") if isinstance(report, dict) else None
        if not isinstance(report_account, str) or report_account.lower() != account:
            raise ValueError("reconciliation report account mismatch")
        if report.get("verified_return_available") is not False or report.get("ranking_eligible") is not False:
            raise ValueError("reconciliation report cannot enable verified returns or ranking")
        required_refs = {
            "account_family", "fills", "funding", "non_funding_ledger", "portfolio", "vault_discovery"
        }
        if not isinstance(refs, dict) or set(refs) != required_refs:
            raise ValueError("reconciliation source references are incomplete")
        for key, value in refs.items():
            if value is not None and (
                isinstance(value, bool) or not isinstance(value, int) or value <= 0
            ):
                raise ValueError(f"invalid source reference: {key}")
        generated_at = datetime.fromisoformat(str(payload.get("generated_at", "")).replace("Z", "+00:00"))
        if generated_at.tzinfo is None or generated_at.utcoffset() is None:
            raise ValueError("reconciliation generated_at must be timezone-aware")
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        report_hash = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        async with self.sessions() as session:
            async with session.begin():
                for source_key, snapshot_id in refs.items():
                    if snapshot_id is None:
                        continue
                    snapshot = await session.get(
                        HyperliquidCollectionSourceSnapshot, snapshot_id
                    )
                    if (
                        snapshot is None
                        or snapshot.venue != "hyperliquid"
                        or snapshot.account != account
                        or snapshot.source_key != source_key
                    ):
                        raise ValueError(
                            f"reconciliation reference does not identify this account's {source_key} snapshot"
                        )
                existing = await session.scalar(
                    select(HyperliquidReconciliationRun).where(
                        HyperliquidReconciliationRun.venue == "hyperliquid",
                        HyperliquidReconciliationRun.account == account,
                        HyperliquidReconciliationRun.report_hash == report_hash,
                    )
                )
                if existing is not None:
                    return int(existing.id)
                row = HyperliquidReconciliationRun(
                    venue="hyperliquid", account=account,
                    generated_at=_utc(generated_at), report_hash=report_hash,
                    source_snapshot_refs=refs, report_payload=payload,
                    verified_return_available=False, ranking_eligible=False,
                )
                session.add(row)
                await session.flush()
                return int(row.id)

    async def get_hyperliquid_reconciliation_runs(
        self, account: str, *, limit: int = 100
    ) -> list[HyperliquidReconciliationRun]:
        account = str(account or "").strip().lower()
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        async with self.sessions() as session:
            result = await session.scalars(
                select(HyperliquidReconciliationRun)
                .where(
                    HyperliquidReconciliationRun.venue == "hyperliquid",
                    HyperliquidReconciliationRun.account == account,
                )
                .order_by(HyperliquidReconciliationRun.generated_at.desc())
                .limit(limit)
            )
            return list(result.all())

    async def begin_hyperliquid_collection_cycle(
        self, cycle_id: str, root_account: str, *, started_at: datetime
    ) -> str:
        """Create a running root-account cycle before attempting upstream collection."""
        try:
            normalized_cycle_id = str(uuid.UUID(str(cycle_id)))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("cycle_id must be a valid UUID") from exc
        root_account = str(root_account or "").strip().lower()
        if len(root_account) != 42 or not root_account.startswith("0x") or any(
            char not in "0123456789abcdef" for char in root_account[2:]
        ):
            raise ValueError("A normalized Hyperliquid root account is required")
        if not isinstance(started_at, datetime) or started_at.tzinfo is None or started_at.utcoffset() is None:
            raise ValueError("collection cycle started_at must be timezone-aware")
        row = HyperliquidCollectionCycle(
            cycle_id=normalized_cycle_id,
            venue="hyperliquid",
            root_account=root_account,
            started_at=_utc(started_at),
            finished_at=None,
            status="running",
            cycle_payload=None,
        )
        async with self.sessions() as session:
            async with session.begin():
                if await session.get(HyperliquidCollectionCycle, normalized_cycle_id) is not None:
                    raise ValueError("Hyperliquid collection cycle already exists")
                session.add(row)
        return normalized_cycle_id

    async def finish_hyperliquid_collection_cycle(
        self, cycle_id: str, *, status: str, finished_at: datetime,
        cycle_payload: dict[str, Any],
    ) -> str:
        """Finalize a running cycle exactly once with account/source provenance."""
        try:
            normalized_cycle_id = str(uuid.UUID(str(cycle_id)))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValueError("cycle_id must be a valid UUID") from exc
        if not isinstance(status, str) or status not in {"completed", "partial", "failed"}:
            raise ValueError("invalid Hyperliquid collection cycle status")
        if not isinstance(finished_at, datetime) or finished_at.tzinfo is None or finished_at.utcoffset() is None:
            raise ValueError("collection cycle finished_at must be timezone-aware")
        if not isinstance(cycle_payload, dict) or cycle_payload.get("schema_version") != "1":
            raise ValueError("invalid Hyperliquid collection cycle payload")
        accounts = cycle_payload.get("accounts")
        errors = cycle_payload.get("errors")
        summary = cycle_payload.get("summary")
        if not isinstance(accounts, list) or not isinstance(errors, list) or not isinstance(summary, dict):
            raise ValueError("collection cycle accounts, errors and summary are required")
        required_sources = {
            "account_family", "fills", "funding", "non_funding_ledger",
            "portfolio", "vault_discovery",
        }
        seen_accounts: set[str] = set()
        for item in accounts:
            if not isinstance(item, dict):
                raise ValueError("collection cycle account entries must be objects")
            account = str(item.get("account") or "").strip().lower()
            if len(account) != 42 or not account.startswith("0x") or any(
                char not in "0123456789abcdef" for char in account[2:]
            ) or account in seen_accounts:
                raise ValueError("invalid or duplicate collection cycle account")
            seen_accounts.add(account)
            account_status = item.get("status")
            if not isinstance(account_status, str) or account_status not in {
                "completed", "partial", "failed", "skipped_duplicate"
            }:
                raise ValueError("invalid collection cycle account status")
            refs = item.get("source_snapshot_refs")
            source_status = item.get("source_status")
            if not isinstance(refs, dict) or set(refs) != required_sources:
                raise ValueError("collection cycle source references are incomplete")
            if not isinstance(source_status, dict) or set(source_status) != required_sources:
                raise ValueError("collection cycle source statuses are incomplete")
            for key, snapshot_id in refs.items():
                if snapshot_id is not None and (
                    isinstance(snapshot_id, bool) or not isinstance(snapshot_id, int) or snapshot_id <= 0
                ):
                    raise ValueError(f"invalid collection cycle source reference: {key}")
                if not isinstance(source_status[key], str) or source_status[key] not in {
                    "saved", "failed", "not_attempted"
                }:
                    raise ValueError(f"invalid collection cycle source status: {key}")
                if (
                    (source_status[key] == "saved" and snapshot_id is None)
                    or (source_status[key] != "saved" and snapshot_id is not None)
                ):
                    raise ValueError(f"collection cycle source status/reference mismatch: {key}")
            if item["status"] == "completed" and any(
                refs[key] is None or source_status[key] != "saved"
                for key in required_sources
            ):
                raise ValueError("completed account requires all six saved source snapshots")
            if item["status"] == "completed" and item.get("audit_run_id") is None:
                raise ValueError("completed account requires a reconciliation audit")
            if item["status"] == "skipped_duplicate" and (
                any(value is not None for value in refs.values())
                or any(value != "not_attempted" for value in source_status.values())
                or item.get("audit_run_id") is not None
            ):
                raise ValueError("duplicate-skipped account cannot claim collected sources")
            audit_id = item.get("audit_run_id")
            if audit_id is not None and (
                isinstance(audit_id, bool) or not isinstance(audit_id, int) or audit_id <= 0
            ):
                raise ValueError("invalid collection cycle audit_run_id")
            flags = item.get("coverage_flags")
            if not isinstance(flags, list) or any(not isinstance(flag, str) for flag in flags):
                raise ValueError("collection cycle coverage_flags must be a string list")
        for error in errors:
            if not isinstance(error, dict) or not isinstance(error.get("scope"), str) or not isinstance(error.get("code"), str):
                raise ValueError("collection cycle errors require scope and code")
        for key, value in summary.items():
            if not isinstance(key, str) or isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError("collection cycle summary counters must be non-negative integers")
        try:
            canonical_payload = json.dumps(
                cycle_payload, sort_keys=True, separators=(",", ":"),
                ensure_ascii=False, allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("collection cycle payload must contain strict JSON values") from exc
        if len(canonical_payload.encode("utf-8")) > 1_000_000:
            raise ValueError("collection cycle payload exceeds the 1 MB limit")
        async with self.sessions() as session:
            async with session.begin():
                row = await session.scalar(
                    select(HyperliquidCollectionCycle)
                    .where(HyperliquidCollectionCycle.cycle_id == normalized_cycle_id)
                    .with_for_update()
                )
                if row is None:
                    raise ValueError("Hyperliquid collection cycle does not exist")
                if accounts and row.root_account not in seen_accounts:
                    raise ValueError("collection cycle account list must include its configured root")
                if row.status != "running":
                    if row.status == status and row.cycle_payload == cycle_payload:
                        return normalized_cycle_id
                    raise ValueError("Hyperliquid collection cycle is already finalized")
                if not accounts and status != "failed":
                    raise ValueError("a collection cycle without accounts must be failed")
                if status == "completed" and (
                    errors or any(item["status"] in {"partial", "failed"} for item in accounts)
                ):
                    raise ValueError("completed collection cycle cannot contain failed or partial work")
                for item in accounts:
                    account = item["account"].lower()
                    for source_key, snapshot_id in item["source_snapshot_refs"].items():
                        if snapshot_id is None:
                            continue
                        snapshot = await session.get(
                            HyperliquidCollectionSourceSnapshot, snapshot_id
                        )
                        if (
                            snapshot is None or snapshot.venue != "hyperliquid"
                            or snapshot.account != account or snapshot.source_key != source_key
                        ):
                            raise ValueError(
                                f"collection cycle reference does not identify this account's {source_key} snapshot"
                            )
                    audit_id = item.get("audit_run_id")
                    if audit_id is not None:
                        audit = await session.get(HyperliquidReconciliationRun, audit_id)
                        if (
                            audit is None or audit.venue != "hyperliquid"
                            or audit.account != account
                        ):
                            raise ValueError("collection cycle audit reference belongs to another account")
                        if audit.source_snapshot_refs != item["source_snapshot_refs"]:
                            raise ValueError("collection cycle audit reference/source snapshot mismatch")
                row.status = status
                row.finished_at = _utc(finished_at)
                row.cycle_payload = cycle_payload
        return normalized_cycle_id

    async def get_hyperliquid_collection_cycles(
        self, root_account: str | None = None, *, limit: int = 100
    ) -> list[HyperliquidCollectionCycle]:
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        async with self.sessions() as session:
            statement = select(HyperliquidCollectionCycle).where(
                HyperliquidCollectionCycle.venue == "hyperliquid"
            )
            if root_account is not None:
                normalized = str(root_account).strip().lower()
                statement = statement.where(
                    HyperliquidCollectionCycle.root_account == normalized
                )
            result = await session.scalars(
                statement.order_by(
                    HyperliquidCollectionCycle.started_at.desc(),
                    HyperliquidCollectionCycle.cycle_id.desc(),
                ).limit(limit)
            )
            return list(result.all())

    async def get_hyperliquid_vault_discovery_ingestions(
        self, account: str, *, limit: int = 100
    ) -> list[HyperliquidVaultDiscoveryIngestion]:
        account = str(account or "").strip().lower()
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        async with self.sessions() as session:
            result = await session.scalars(
                select(HyperliquidVaultDiscoveryIngestion)
                .where(
                    HyperliquidVaultDiscoveryIngestion.venue == "hyperliquid",
                    HyperliquidVaultDiscoveryIngestion.account == account,
                )
                .order_by(HyperliquidVaultDiscoveryIngestion.fetched_at.desc())
                .limit(limit)
            )
            return list(result.all())

    async def record_risk_event(
        self,
        *,
        event_key: str,
        state: str,
        payload: dict[str, Any],
        profile_version: str | None = None,
        created_at: datetime | None = None,
    ) -> int:
        """Persist a risk decision once; replays are idempotent, key reuse is checked."""
        key = str(event_key or "").strip()
        normalized_state = str(state or "").strip().upper()
        if not key or len(key) > 64:
            raise ValueError("event_key must contain 1 to 64 characters")
        if normalized_state not in {"NORMAL", "DEFENSIVE", "PROTECT", "EMERGENCY", "BLOCKED"}:
            raise ValueError("unsupported risk state")
        if not isinstance(payload, dict):
            raise ValueError("risk event payload must be an object")
        if profile_version is not None and len(profile_version) > 40:
            raise ValueError("profile_version cannot exceed 40 characters")
        try:
            json.dumps(
                payload, sort_keys=True, separators=(",", ":"), allow_nan=False
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("risk event payload must be finite JSON data") from exc
        canonical_identity = json.dumps(
            {"state": normalized_state, "profile_version": profile_version, "payload": payload},
            sort_keys=True, separators=(",", ":"), allow_nan=False,
        )
        payload_hash = hashlib.sha256(canonical_identity.encode("utf-8")).hexdigest()
        timestamp = _utc(created_at or datetime.now(UTC))
        async with self.sessions() as session:
            async with session.begin():
                existing = await session.scalar(
                    select(RiskAuditEvent).where(RiskAuditEvent.event_key == key)
                )
                if existing is not None:
                    if existing.payload_hash != payload_hash or existing.state != normalized_state:
                        raise ValueError("event_key already exists with different risk event content")
                    return existing.id
                record = RiskAuditEvent(
                    event_key=key,
                    state=normalized_state,
                    profile_version=profile_version,
                    created_at=timestamp,
                    payload_hash=payload_hash,
                    payload=payload,
                )
                session.add(record)
                await session.flush()
                return record.id

    async def get_risk_events(self, *, limit: int = 100) -> list[RiskAuditEvent]:
        """Return newest immutable risk decisions for the risk console."""
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        async with self.sessions() as session:
            result = await session.scalars(
                select(RiskAuditEvent)
                .order_by(RiskAuditEvent.created_at.desc(), RiskAuditEvent.id.desc())
                .limit(limit)
            )
            return list(result.all())


    @staticmethod
    def _paper_amount(value: Any, *, allow_zero: bool = False) -> Decimal:
        try:
            amount = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError("paper ledger amounts must be valid decimals") from exc
        if not amount.is_finite() or amount.adjusted() > 17:
            raise ValueError("paper ledger amount is non-finite or exceeds storage precision")
        if max(0, -amount.as_tuple().exponent) > 10:
            raise ValueError("paper ledger amounts support at most 10 decimal places")
        if amount < 0 or (amount == 0 and not allow_zero):
            raise ValueError("paper ledger amount must be positive")
        return amount

    @staticmethod
    def _paper_signed_amount(value: Decimal) -> Decimal:
        try:
            with localcontext() as context:
                context.prec = 80
                rounded = value.quantize(
                    Decimal("0.0000000001"), rounding=ROUND_HALF_EVEN
                )
        except InvalidOperation as exc:
            raise ValueError("paper ledger result exceeds supported precision") from exc
        if not rounded.is_finite() or (rounded != 0 and rounded.adjusted() > 17):
            raise ValueError("paper ledger result exceeds supported precision")
        return rounded

    @staticmethod
    def _paper_unit_amount(value: Any, *, allow_zero: bool = False) -> Decimal:
        try:
            amount = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError("paper unit amounts must be valid decimals") from exc
        if not amount.is_finite() or amount.adjusted() > 19:
            raise ValueError("paper unit amount is non-finite or exceeds storage precision")
        if max(0, -amount.as_tuple().exponent) > 18:
            raise ValueError("paper unit amounts support at most 18 decimal places")
        if amount < 0 or (amount == 0 and not allow_zero):
            raise ValueError("paper unit amount must be positive")
        return amount

    @staticmethod
    def _paper_unit_signed_amount(value: Decimal) -> Decimal:
        try:
            with localcontext() as context:
                context.prec = 80
                rounded = value.quantize(
                    Decimal("0.000000000000000001"), rounding=ROUND_HALF_EVEN
                )
        except InvalidOperation as exc:
            raise ValueError("paper unit result exceeds supported precision") from exc
        if not rounded.is_finite() or (rounded != 0 and rounded.adjusted() > 19):
            raise ValueError("paper unit result exceeds supported precision")
        return rounded

    @classmethod
    def _paper_notional(cls, quantity: Decimal, price: Decimal) -> Decimal:
        with localcontext() as context:
            context.prec = 80
            value = quantity * price
        rounded = cls._paper_signed_amount(value)
        if rounded <= 0:
            raise ValueError("paper notional is below supported quote-currency precision")
        return rounded

    @staticmethod
    def _paper_decimal_string(value: Decimal) -> str:
        text_value = format(value, "f")
        if "." in text_value:
            text_value = text_value.rstrip("0").rstrip(".")
        return text_value or "0"

    @staticmethod
    def _paper_exact_product(left: Decimal, right: Decimal) -> Decimal:
        with localcontext() as context:
            context.prec = 80
            return left * right

    @staticmethod
    def _paper_event_hash(payload: dict[str, Any]) -> str:
        canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    async def open_paper_portfolio(
        self,
        *,
        strategy_id: str,
        initial_cash: Decimal | str | int,
        event_key: str,
        base_currency: str = "USD",
        created_at: datetime | None = None,
    ) -> int:
        """Create a virtual single-quote-currency portfolio and opening-deposit event."""
        strategy = str(strategy_id or "").strip()
        key = str(event_key or "").strip()
        cash = self._paper_amount(initial_cash)
        currency = str(base_currency or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9]{3}", currency):
            raise ValueError("base_currency must be a 3-character currency code")
        if not strategy or len(strategy) > 80:
            raise ValueError("strategy_id must contain 1 to 80 characters")
        if not key or len(key) > 64:
            raise ValueError("event_key must contain 1 to 64 characters")
        timestamp = _utc(created_at or datetime.now(UTC))
        payload = {
            "event_type": "INITIAL_DEPOSIT",
            "strategy_id": strategy,
            "base_currency": currency,
            "initial_cash": self._paper_decimal_string(cash),
        }
        payload_hash = self._paper_event_hash(payload)
        try:
            async with self.sessions() as session:
                async with session.begin():
                    # Serialize initializers for the same strategy on PostgreSQL.
                    # Without this transaction-scoped lock, a concurrent request can
                    # observe the portfolio row after the winner commits while its
                    # earlier event lookup still saw no opening-deposit event.
                    bind = session.get_bind()
                    if bind.dialect.name == "postgresql":
                        await session.execute(
                            select(func.pg_advisory_xact_lock(func.hashtextextended(strategy, 0)))
                        )
                    existing_event = await session.scalar(
                        select(PaperLedgerEvent).where(PaperLedgerEvent.event_key == key)
                    )
                    if existing_event is not None:
                        if (
                            existing_event.event_type != "INITIAL_DEPOSIT"
                            or existing_event.strategy_id != strategy
                            or existing_event.asset != currency
                            or existing_event.side != "DEPOSIT"
                            or Decimal(str(existing_event.quantity)) != cash
                            or Decimal(str(existing_event.price)) != Decimal("1")
                            or Decimal(str(existing_event.fee)) != Decimal("0")
                            or Decimal(str(existing_event.cash_delta)) != cash
                            or Decimal(str(existing_event.realized_pnl)) != Decimal("0")
                            or not isinstance(existing_event.payload, dict)
                            or existing_event.payload != payload
                            or existing_event.payload_hash != payload_hash
                            or self._paper_event_hash(existing_event.payload) != existing_event.payload_hash
                        ):
                            raise ValueError("stored paper deposit replay integrity check failed")
                        existing_portfolio = await session.get(PaperPortfolio, strategy)
                        if (
                            existing_portfolio is None
                            or existing_portfolio.base_currency != currency
                            or Decimal(str(existing_portfolio.initial_cash)) != cash
                            or _utc(existing_portfolio.created_at) != _utc(existing_event.occurred_at)
                        ):
                            raise ValueError(
                                "stored paper deposit replay integrity check failed: "
                                "portfolio opening identity is missing or inconsistent"
                            )
                        return existing_event.id
                    existing_portfolio = await session.get(PaperPortfolio, strategy)
                    if existing_portfolio is not None:
                        raise ValueError("paper portfolio already exists for this strategy")
                    session.add(PaperPortfolio(
                        strategy_id=strategy,
                        base_currency=currency,
                        initial_cash=cash,
                        cash_balance=cash,
                        status="ACTIVE",
                        created_at=timestamp,
                        updated_at=timestamp,
                    ))
                    event = PaperLedgerEvent(
                        event_key=key,
                        strategy_id=strategy,
                        event_type="INITIAL_DEPOSIT",
                        occurred_at=timestamp,
                        asset=currency,
                        side="DEPOSIT",
                        quantity=cash,
                        price=Decimal("1"),
                        fee=Decimal("0"),
                        cash_delta=cash,
                        realized_pnl=Decimal("0"),
                        payload_hash=payload_hash,
                        payload=payload,
                    )
                    session.add(event)
                    await session.flush()
                    return event.id
        except IntegrityError:
            # Concurrent initializers can both observe an empty strategy. The
            # primary key and global event-key constraint choose one winner;
            # only an exact persisted winner is an idempotent replay.
            async with self.sessions() as session:
                existing_event = await session.scalar(
                    select(PaperLedgerEvent).where(PaperLedgerEvent.event_key == key)
                )
                if existing_event is not None:
                    if (
                        existing_event.event_type != "INITIAL_DEPOSIT"
                        or existing_event.strategy_id != strategy
                        or existing_event.asset != currency
                        or existing_event.side != "DEPOSIT"
                        or Decimal(str(existing_event.quantity)) != cash
                        or Decimal(str(existing_event.price)) != Decimal("1")
                        or Decimal(str(existing_event.fee)) != Decimal("0")
                        or Decimal(str(existing_event.cash_delta)) != cash
                        or Decimal(str(existing_event.realized_pnl)) != Decimal("0")
                        or not isinstance(existing_event.payload, dict)
                        or existing_event.payload != payload
                        or existing_event.payload_hash != payload_hash
                        or self._paper_event_hash(existing_event.payload) != existing_event.payload_hash
                    ):
                        raise ValueError("paper deposit event_key already exists with different content")
                    existing_portfolio = await session.get(PaperPortfolio, strategy)
                    if (
                        existing_portfolio is None
                        or existing_portfolio.base_currency != currency
                        or Decimal(str(existing_portfolio.initial_cash)) != cash
                        or _utc(existing_portfolio.created_at) != _utc(existing_event.occurred_at)
                    ):
                        raise ValueError("stored paper deposit replay integrity check failed")
                    return existing_event.id
                existing_portfolio = await session.get(PaperPortfolio, strategy)
                if existing_portfolio is not None:
                    raise ValueError("paper portfolio already exists for this strategy")
            raise

    async def record_paper_fill(
        self,
        *,
        strategy_id: str,
        event_key: str,
        risk_event_key: str,
        risk_event_id: int,
        intent_fingerprint: str,
        asset: str,
        side: str,
        quantity: Decimal | str,
        price: Decimal | str,
        fee: Decimal | str = Decimal("0"),
        quote_currency: str = "USD",
        occurred_at: datetime | None = None,
    ) -> int:
        if self.is_sqlite:
            async with self._paper_fill_lock:
                return await self._record_paper_fill_unlocked(
                    strategy_id=strategy_id,
                    event_key=event_key,
                    risk_event_key=risk_event_key,
                    risk_event_id=risk_event_id,
                    intent_fingerprint=intent_fingerprint,
                    asset=asset,
                    side=side,
                    quantity=quantity,
                    price=price,
                    fee=fee,
                    quote_currency=quote_currency,
                    occurred_at=occurred_at,
                )
        return await self._record_paper_fill_unlocked(
            strategy_id=strategy_id,
            event_key=event_key,
            risk_event_key=risk_event_key,
            risk_event_id=risk_event_id,
            intent_fingerprint=intent_fingerprint,
            asset=asset,
            side=side,
            quantity=quantity,
            price=price,
            fee=fee,
            quote_currency=quote_currency,
            occurred_at=occurred_at,
        )

    async def _record_paper_fill_unlocked(
        self,
        *,
        strategy_id: str,
        event_key: str,
        risk_event_key: str,
        risk_event_id: int,
        intent_fingerprint: str,
        asset: str,
        side: str,
        quantity: Decimal | str,
        price: Decimal | str,
        fee: Decimal | str = Decimal("0"),
        quote_currency: str = "USD",
        occurred_at: datetime | None = None,
    ) -> int:
        """Atomically journal a risk-authorized virtual fill and update cash/position."""
        strategy = str(strategy_id or "").strip()
        key = str(event_key or "").strip()
        risk_key = str(risk_event_key or "").strip()
        symbol = str(asset or "").strip().upper()
        quote = str(quote_currency or "").strip().upper()
        direction = str(side or "").strip().upper()
        qty = self._paper_unit_amount(quantity)
        fill_price = self._paper_unit_amount(price)
        fill_fee = self._paper_amount(fee, allow_zero=True)
        if not strategy or len(strategy) > 80:
            raise ValueError("strategy_id must contain 1 to 80 characters")
        if not key or len(key) > 64 or not risk_key or len(risk_key) > 64:
            raise ValueError("paper and risk event keys must contain 1 to 64 characters")
        if not symbol or len(symbol) > 40 or direction not in {"BUY", "SELL"}:
            raise ValueError("invalid paper asset or side")
        if not re.fullmatch(r"[A-Z0-9]{3,5}", quote):
            raise ValueError("invalid paper quote currency")
        if isinstance(risk_event_id, bool) or not isinstance(risk_event_id, int) or risk_event_id <= 0:
            raise ValueError("risk_event_id must be a positive integer")
        if (
            not isinstance(intent_fingerprint, str)
            or len(intent_fingerprint) != 64
            or any(char not in "0123456789abcdef" for char in intent_fingerprint)
        ):
            raise ValueError("a lowercase SHA-256 paper intent fingerprint is required")
        notional = self._paper_notional(qty, fill_price)
        timestamp = _utc(occurred_at or datetime.now(UTC))
        payload = {
            "event_type": "FILL",
            "strategy_id": strategy,
            "asset": symbol,
            "quote_currency": quote,
            "side": direction,
            "quantity": self._paper_decimal_string(qty),
            "price": self._paper_decimal_string(fill_price),
            "fee": self._paper_decimal_string(fill_fee),
            "accounting_version": 2,
            "risk_event_key": risk_key,
            "risk_event_id": risk_event_id,
            "intent_fingerprint": intent_fingerprint,
        }
        payload_hash = self._paper_event_hash(payload)
        try:
            async with self.sessions() as session:
                async with session.begin():
                    existing_event = await session.scalar(
                        select(PaperLedgerEvent).where(PaperLedgerEvent.event_key == key)
                    )
                    if existing_event is not None:
                        if (
                            existing_event.event_type != "FILL"
                            or existing_event.strategy_id != strategy
                            or existing_event.asset != symbol
                            or existing_event.side != direction
                            or Decimal(str(existing_event.quantity)) != qty
                            or Decimal(str(existing_event.price)) != fill_price
                            or Decimal(str(existing_event.fee)) != fill_fee
                            or existing_event.risk_event_id != risk_event_id
                            or existing_event.risk_event_key != risk_key
                            or not isinstance(existing_event.payload, dict)
                            or existing_event.payload != payload
                            or existing_event.payload_hash != payload_hash
                            or self._paper_event_hash(existing_event.payload) != existing_event.payload_hash
                        ):
                            raise ValueError("paper event_key already exists with different content; stored paper fill replay integrity check failed")
                        return existing_event.id
    
                    risk_event = await session.scalar(
                        select(RiskAuditEvent).where(
                            RiskAuditEvent.id == risk_event_id,
                            RiskAuditEvent.event_key == risk_key,
                        )
                    )
                    if (
                        risk_event is None
                        or risk_event.state != "NORMAL"
                        or risk_event.payload.get("strategy_id") != strategy
                        or risk_event.payload.get("decision", {}).get("state") != "NORMAL"
                        or risk_event.payload.get("decision", {}).get("allow_new_simulated_entries") is not True
                        or risk_event.payload.get("decision", {}).get("stop_strategy") is not False
                        or risk_event.payload.get("decision", {}).get("require_human_review") is not False
                    ):
                        raise ValueError("matching persisted NORMAL risk authorization is required")
                    # Storage is the final accounting boundary. Do not accept a
                    # permissive-looking event whose own persisted health evidence
                    # says that any prerequisite was missing or degraded.
                    health = risk_event.payload.get("health")
                    evidence = health.get("market_data_evidence") if isinstance(health, dict) else None
                    if (
                        not isinstance(health, dict)
                        or health.get("market_data_fresh") is not True
                        or health.get("market_observation_binding_valid") is not True
                        or health.get("risk_gateway_healthy") is not True
                        or health.get("event_journal_healthy") is not True
                        or health.get("accounting_reconciled") is not True
                        or not isinstance(evidence, dict)
                        or evidence.get("status") != "healthy"
                        or evidence.get("execution_authorized") is not False
                    ):
                        raise ValueError("persisted risk authorization health evidence is not fully healthy")
    
                    # Defer the consumed-authorization check until after the
                    # portfolio row lock and exact event-key replay check. Otherwise
                    # a concurrent retry can observe the first commit here and be
                    # rejected before it gets a chance to return the existing fill.
    
                    authorized_intent = risk_event.payload.get("intent_payload")
                    authorized_fingerprint = risk_event.payload.get("intent_fingerprint")
                    if not isinstance(authorized_intent, dict):
                        raise ValueError("persisted risk authorization has no canonical intent payload")
                    if authorized_fingerprint != intent_fingerprint:
                        raise ValueError("paper fill intent fingerprint differs from persisted authorization")
                    if fingerprint_paper_intent(authorized_intent) != intent_fingerprint:
                        raise ValueError("persisted paper intent payload fingerprint is invalid")
    
                    # Serialize all fills for one strategy. Without a row lock,
                    # concurrent, separately authorized buys can both observe the
                    # same cash balance and overwrite each other's updates.
                    portfolio = await session.scalar(
                        select(PaperPortfolio)
                        .where(PaperPortfolio.strategy_id == strategy)
                        .with_for_update()
                    )
                    if portfolio is None or portfolio.status != "ACTIVE":
                        raise ValueError("active paper portfolio is required")
                    if quote != portfolio.base_currency:
                        raise ValueError("paper fill quote currency must match portfolio base currency")
    
                    # A concurrent retry may have passed the first idempotency
                    # lookup before another worker committed the same fill. The
                    # portfolio row lock serializes same-strategy writers, so
                    # recheck the global event key after acquiring it and before
                    # touching balances or positions.
                    locked_existing_event = await session.scalar(
                        select(PaperLedgerEvent).where(PaperLedgerEvent.event_key == key)
                    )
                    if locked_existing_event is not None:
                        if (
                            locked_existing_event.event_type != "FILL"
                            or locked_existing_event.strategy_id != strategy
                            or locked_existing_event.asset != symbol
                            or locked_existing_event.side != direction
                            or Decimal(str(locked_existing_event.quantity)) != qty
                            or Decimal(str(locked_existing_event.price)) != fill_price
                            or Decimal(str(locked_existing_event.fee)) != fill_fee
                            or locked_existing_event.risk_event_id != risk_event_id
                            or locked_existing_event.risk_event_key != risk_key
                            or not isinstance(locked_existing_event.payload, dict)
                            or locked_existing_event.payload != payload
                            or locked_existing_event.payload_hash != payload_hash
                            or self._paper_event_hash(locked_existing_event.payload)
                            != locked_existing_event.payload_hash
                        ):
                            raise ValueError(
                                "paper event_key already exists with different content; "
                                "stored paper fill replay integrity check failed"
                            )
                        return locked_existing_event.id
                    # Risk authorization is single-use. The earlier lookup occurs
                    # before the portfolio lock, so another writer may consume the
                    # same authorization while this transaction waits for the lock.
                    # Recheck under the lock before changing cash or positions.
                    locked_consumed_risk_event = await session.scalar(
                        select(PaperLedgerEvent.id).where(
                            PaperLedgerEvent.risk_event_id == risk_event_id
                        )
                    )
                    if locked_consumed_risk_event is not None:
                        raise ValueError(
                            "risk authorization has already been consumed by a paper fill"
                        )

                    # A different fill key cannot consume the same authorization.
                    # Check single-use first so a replay under a substituted key is
                    # reported as consumed; the exact intent is still validated
                    # before any portfolio mutation.
                    intent_mismatches = paper_intent_fill_mismatches(
                        authorized_intent,
                        strategy_id=strategy,
                        event_key=key,
                        risk_event_key=risk_key,
                        asset=symbol,
                        quote_currency=quote,
                        side=direction,
                        quantity=qty,
                        price=fill_price,
                        fee=fill_fee,
                    )
                    if intent_mismatches:
                        raise ValueError(
                            "paper fill does not match the persisted authorized intent: "
                            + ",".join(intent_mismatches)
                        )
    
    
                    position = await session.scalar(
                        select(PaperPosition)
                        .where(
                            PaperPosition.strategy_id == strategy,
                            PaperPosition.asset == symbol,
                        )
                        .with_for_update()
                    )
                    realized_pnl = Decimal("0")
                    if direction == "BUY":
                        total_cost = notional + fill_fee
                        if portfolio.cash_balance < total_cost:
                            raise ValueError("insufficient virtual cash for paper buy")
                        with localcontext() as context:
                            context.prec = 80
                            old_qty = position.quantity if position is not None else Decimal("0")
                            old_cost = (
                                old_qty * position.average_cost
                                if position is not None else Decimal("0")
                            )
                            new_qty = self._paper_unit_amount(old_qty + qty)
                            average_cost = self._paper_unit_signed_amount(
                                (old_cost + total_cost) / new_qty
                            )
                        if average_cost <= 0:
                            raise ValueError("paper average cost must remain positive")
                        if position is None:
                            session.add(PaperPosition(
                                strategy_id=strategy,
                                asset=symbol,
                                quantity=new_qty,
                                average_cost=average_cost,
                                updated_at=timestamp,
                            ))
                        else:
                            position.quantity = new_qty
                            position.average_cost = average_cost
                            position.updated_at = timestamp
                        cash_delta = -total_cost
                    else:
                        if position is None or position.quantity < qty:
                            raise ValueError("paper sell exceeds available virtual position")
                        if fill_fee > notional:
                            raise ValueError("paper sell fee cannot exceed proceeds")
                        with localcontext() as context:
                            context.prec = 80
                            realized_pnl = self._paper_signed_amount(
                                notional - position.average_cost * qty - fill_fee
                            )
                            remaining = self._paper_unit_amount(
                                position.quantity - qty, allow_zero=True
                            )
                        cash_delta = notional - fill_fee
                        if remaining == 0:
                            await session.delete(position)
                        else:
                            position.quantity = remaining
                            position.updated_at = timestamp
    
                    portfolio.cash_balance += cash_delta
                    if portfolio.cash_balance < 0:
                        raise ValueError("paper portfolio cash balance cannot be negative")
                    portfolio.updated_at = timestamp
                    event = PaperLedgerEvent(
                        event_key=key,
                        strategy_id=strategy,
                        event_type="FILL",
                        occurred_at=timestamp,
                        asset=symbol,
                        side=direction,
                        quantity=qty,
                        price=fill_price,
                        fee=fill_fee,
                        cash_delta=cash_delta,
                        realized_pnl=realized_pnl,
                        risk_event_id=risk_event_id,
                        risk_event_key=risk_key,
                        payload_hash=payload_hash,
                        payload=payload,
                    )
                    session.add(event)
                    await session.flush()
                    return event.id
        except IntegrityError:
            # A concurrent retry can pass the pre-insert reads in SQLite, where
            # SELECT FOR UPDATE is not a row lock. The unique risk-event index
            # remains the final single-use guard. After rollback, accept only an
            # exact persisted fill with this same event key and full payload.
            async with self.sessions() as replay_session:
                existing_event = await replay_session.scalar(
                    select(PaperLedgerEvent).where(PaperLedgerEvent.event_key == key)
                )
                if existing_event is not None:
                    if (
                        existing_event.event_type != "FILL"
                        or existing_event.strategy_id != strategy
                        or existing_event.asset != symbol
                        or existing_event.side != direction
                        or Decimal(str(existing_event.quantity)) != qty
                        or Decimal(str(existing_event.price)) != fill_price
                        or Decimal(str(existing_event.fee)) != fill_fee
                        or existing_event.risk_event_id != risk_event_id
                        or existing_event.risk_event_key != risk_key
                        or not isinstance(existing_event.payload, dict)
                        or existing_event.payload != payload
                        or existing_event.payload_hash != payload_hash
                        or self._paper_event_hash(existing_event.payload) != existing_event.payload_hash
                    ):
                        raise ValueError(
                            "paper event_key already exists with different content; "
                            "stored paper fill replay integrity check failed"
                        ) from None
                    return existing_event.id
                consumed = await replay_session.scalar(
                    select(PaperLedgerEvent.id).where(
                        PaperLedgerEvent.risk_event_id == risk_event_id
                    )
                )
                if consumed is not None:
                    raise ValueError(
                        "risk authorization has already been consumed by a paper fill"
                    ) from None
            raise

    async def get_paper_portfolio(self, strategy_id: str, *, event_limit: int = 100) -> dict[str, Any] | None:
        """Return virtual cash, open average-cost positions and recent immutable events."""
        if not 1 <= event_limit <= 500:
            raise ValueError("event_limit must be between 1 and 500")
        strategy = str(strategy_id or "").strip()
        async with self.sessions() as session:
            portfolio = await session.get(PaperPortfolio, strategy)
            if portfolio is None:
                return None
            positions = await session.scalars(
                select(PaperPosition)
                .where(PaperPosition.strategy_id == strategy)
                .order_by(PaperPosition.asset.asc())
            )
            events = await session.scalars(
                select(PaperLedgerEvent)
                .where(PaperLedgerEvent.strategy_id == strategy)
                .order_by(PaperLedgerEvent.occurred_at.desc(), PaperLedgerEvent.id.desc())
                .limit(event_limit)
            )
            return {
                "strategy_id": portfolio.strategy_id,
                "base_currency": portfolio.base_currency,
                "initial_cash": str(portfolio.initial_cash),
                "cash_balance": str(portfolio.cash_balance),
                "status": portfolio.status,
                "created_at": _utc(portfolio.created_at).isoformat(),
                "updated_at": _utc(portfolio.updated_at).isoformat(),
                "positions": [
                    {
                        "asset": item.asset,
                        "quantity": str(item.quantity),
                        "average_cost": str(item.average_cost),
                        "cost_basis": str(self._paper_exact_product(item.quantity, item.average_cost)),
                    }
                    for item in positions
                ],
                "events": [
                    {
                        "id": item.id,
                        "event_key": item.event_key,
                        "event_type": item.event_type,
                        "occurred_at": _utc(item.occurred_at).isoformat(),
                        "asset": item.asset,
                        "quote_currency": item.payload.get("quote_currency", portfolio.base_currency),
                        "side": item.side,
                        "quantity": str(item.quantity) if item.quantity is not None else None,
                        "price": str(item.price) if item.price is not None else None,
                        "fee": str(item.fee),
                        "cash_delta": str(item.cash_delta),
                        "realized_pnl": str(item.realized_pnl),
                        "risk_event_id": item.risk_event_id,
                        "risk_event_key": item.risk_event_key,
                        "accounting_version": item.payload.get("accounting_version", 1),
                    }
                    for item in events
                ],
                "accounting_method": "weighted_average_cost",
                "live_execution_enabled": False,
            }


    async def _validate_btc_position_valuation_in_session(
        self, *, session, strategy: str, observed_at: datetime,
        valuation: dict[str, Any], values: dict[str, Decimal], portfolio=None,
    ) -> dict[str, Any]:
        """Validate BTC ledger, quorum and source evidence in the caller transaction.

        The caller must hold the portfolio row lock when passing portfolio.
        This method validates only; snapshot rows and policy pins belong to the writer.
        """
        currency = "BTC"
        valued_positions = valuation.get("valued_positions")
        position_count = valuation.get("position_count")
        persisted_positions = None
        if currency == "BTC":
            # The submitted valuation must describe the actual paper ledger,
            # not merely a self-consistent caller-supplied position list.
            if portfolio is None:
                portfolio = await session.scalar(
                    select(PaperPortfolio).where(
                        PaperPortfolio.strategy_id == strategy,
                    ).with_for_update()
                )
            if portfolio is None:
                raise ValueError("paper portfolio does not exist")
            if portfolio.status != "ACTIVE" or portfolio.base_currency != "BTC":
                raise ValueError("BTC valuation base currency does not match an active BTC paper portfolio")
            if Decimal(str(portfolio.cash_balance)) != values["cash_balance"]:
                raise ValueError("BTC valuation cash balance does not match paper portfolio ledger")
            persisted_positions = list((await session.scalars(
                select(PaperPosition).where(
                    PaperPosition.strategy_id == strategy,
                ).order_by(PaperPosition.asset)
            )).all())
            ledger_by_asset = {}
            for ledger_position in persisted_positions:
                asset = str(ledger_position.asset or "").strip().upper()
                quantity = Decimal(str(ledger_position.quantity))
                average_cost = Decimal(str(ledger_position.average_cost))
                if (
                    not asset or asset in ledger_by_asset
                    or not quantity.is_finite() or quantity <= 0
                    or not average_cost.is_finite() or average_cost <= 0
                ):
                    raise ValueError("BTC paper portfolio ledger contains an invalid position")
                ledger_by_asset[asset] = (quantity, quantity * average_cost)
            if not isinstance(valued_positions, list):
                raise ValueError("BTC valuation positions must be a list")
            submitted_by_asset = {
                str(item.get("asset") or "").strip().upper(): item
                for item in valued_positions if isinstance(item, dict)
            }
            if (
                len(submitted_by_asset) != len(valued_positions)
                or set(submitted_by_asset) != set(ledger_by_asset)
            ):
                raise ValueError("BTC valuation positions do not match paper portfolio ledger")
            for asset, (ledger_quantity, ledger_cost_basis) in ledger_by_asset.items():
                item = submitted_by_asset[asset]
                try:
                    submitted_quantity = Decimal(str(item["quantity"]))
                    submitted_cost_basis = Decimal(str(item["cost_basis_btc"]))
                except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
                    raise ValueError("BTC valuation position does not match paper portfolio ledger") from exc
                if (
                    not submitted_quantity.is_finite()
                    or not submitted_cost_basis.is_finite()
                    or submitted_quantity != ledger_quantity
                    or submitted_cost_basis != ledger_cost_basis
                ):
                    raise ValueError("BTC valuation position does not match paper portfolio ledger")
        has_positions = (
            bool(persisted_positions) if currency == "BTC"
            else (
                type(position_count) is int and position_count > 0
                or isinstance(valued_positions, list) and bool(valued_positions)
                or values["market_value"] > 0
            )
        )
        if currency == "BTC" and not has_positions:
            # An empty ledger is a cash-only portfolio, not permission to
            # accept caller-supplied market value or unrealized P&L.
            if (
                type(position_count) is not int
                or position_count != 0
                or type(valuation.get("valued_position_count")) is not int
                or valuation["valued_position_count"] != 0
                or not isinstance(valued_positions, list)
                or valued_positions
                or values["market_value"] != 0
                or values["unrealized_pnl"] != 0
            ):
                raise ValueError(
                    "cash-only BTC valuation must have zero positions, market value, and unrealized P&L"
                )
        risk_policy_ref = None
        risk_policy = None
        if currency == "BTC" and has_positions:
            from bot.btc_quorum_policy_storage import BtcQuorumRiskPolicyStore

            risk_policy_ref = valuation.get("btc_quorum_policy")
            expected_policy_fields = {
                "policy_id", "policy_version", "policy_sha256", "policy_scope",
                "required_sources", "max_quote_age_seconds",
                "max_future_skew_seconds", "max_deviation_bps",
            }
            if (
                not isinstance(risk_policy_ref, dict)
                or set(risk_policy_ref) != expected_policy_fields
                or risk_policy_ref.get("policy_scope") != "production"
                or type(risk_policy_ref.get("policy_version")) is not int
                or type(risk_policy_ref.get("required_sources")) is not int
                or type(risk_policy_ref.get("max_quote_age_seconds")) is not int
                or type(risk_policy_ref.get("max_future_skew_seconds")) is not int
                or not isinstance(risk_policy_ref.get("policy_id"), str)
                or not isinstance(risk_policy_ref.get("policy_sha256"), str)
                or not isinstance(risk_policy_ref.get("max_deviation_bps"), str)
            ):
                raise ValueError("BTC position valuation lacks an exact approved quorum policy reference")
            risk_policy = await BtcQuorumRiskPolicyStore.verify_policy_in_session(
                session,
                policy_id=risk_policy_ref["policy_id"],
                policy_version=risk_policy_ref["policy_version"],
                policy_sha256=risk_policy_ref["policy_sha256"],
                require_production=True,
                deployment_environment=os.getenv("BTC_POLICY_DEPLOYMENT_ENV", ""),
            )
            if (
                risk_policy is None
                or risk_policy.policy_scope != risk_policy_ref["policy_scope"]
                or risk_policy.required_sources != risk_policy_ref["required_sources"]
                or risk_policy.max_quote_age_seconds != risk_policy_ref["max_quote_age_seconds"]
                or risk_policy.max_future_skew_seconds != risk_policy_ref["max_future_skew_seconds"]
                or risk_policy.max_deviation_bps != risk_policy_ref["max_deviation_bps"]
                or valuation.get("max_quote_age_seconds") != risk_policy.max_quote_age_seconds
                or valuation.get("max_future_skew_seconds") != risk_policy.max_future_skew_seconds
            ):
                raise ValueError("BTC valuation risk policy is missing, unapproved, or inconsistent")
            max_quote_age_seconds = risk_policy.max_quote_age_seconds
            # Final guard: pin verification and snapshot insertion share this
            # transaction. FOR UPDATE locks the pin/source/registry rows on
            # databases that support row locks, closing the collector-level
            # check-to-write window.
            from bot.canonical_registry_storage import CanonicalRegistryStore
            from bot.market_research_storage import MarketResearchStore

            if (
                not isinstance(valued_positions, list)
                or type(position_count) is not int
                or position_count != len(valued_positions)
                or valuation.get("valued_position_count") != len(valued_positions)
            ):
                raise ValueError("BTC position valuation position metadata is inconsistent")
            if (
                type(valuation.get("valued_position_count")) is not int
                or valuation["valued_position_count"] != len(valued_positions)
            ):
                raise ValueError("BTC valuation valued_position_count is inconsistent")
            # Recompute the position ledger independently at the persistence
            # boundary; do not trust aggregate totals supplied by the caller.
            recomputed_market_value = Decimal("0")
            recomputed_unrealized_pnl = Decimal("0")
            recomputed_assets: set[str] = set()
            with localcontext() as accounting_context:
                accounting_context.prec = 80
                for item in valued_positions:
                    if not isinstance(item, dict):
                        raise ValueError("BTC valued position is malformed")
                    asset = str(item.get("asset") or "").strip().upper()
                    if not asset or asset in recomputed_assets:
                        raise ValueError("BTC valued position assets are empty or duplicated")
                    recomputed_assets.add(asset)
                    try:
                        quantity = Decimal(str(item["quantity"]))
                        price = Decimal(str(item["price_btc"]))
                        market_value_item = Decimal(str(item["market_value_btc"]))
                        cost_basis = Decimal(str(item["cost_basis_btc"]))
                        pnl_item = Decimal(str(item["unrealized_pnl_btc"]))
                    except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
                        raise ValueError("BTC valued position accounting fields are invalid") from exc
                    if any(not amount.is_finite() for amount in (
                        quantity, price, market_value_item, cost_basis, pnl_item
                    )) or min(quantity, price, market_value_item, cost_basis) <= 0:
                        raise ValueError("BTC valued position amounts must be finite and positive")
                    if quantity * price != market_value_item:
                        raise ValueError("BTC valued position market value does not reconcile")
                    if market_value_item - cost_basis != pnl_item:
                        raise ValueError("BTC valued position unrealized P&L does not reconcile")
                    recomputed_market_value += market_value_item
                    recomputed_unrealized_pnl += pnl_item
            if (
                recomputed_market_value != values["market_value"]
                or recomputed_unrealized_pnl != values["unrealized_pnl"]
                or recomputed_market_value + values["cash_balance"] != values["equity"]
            ):
                raise ValueError("BTC portfolio totals do not reconcile with valued positions")
            market_evidence = valuation.get("market_evidence")
            reports = market_evidence.get("reports") if isinstance(market_evidence, dict) else None
            if not isinstance(reports, dict) or not reports:
                raise ValueError("BTC position valuation is missing canonical market evidence")
            expected_assets = {
                str(item.get("asset") or "").strip().upper()
                for item in valued_positions if isinstance(item, dict)
            }
            if (
                len(expected_assets) != len(valued_positions)
                or not expected_assets
                or set(reports) != expected_assets
            ):
                raise ValueError("BTC position valuation assets do not match market evidence")
            expected_pins: dict[tuple[str, int], dict[str, Any]] = {}
            expected_observations: dict[str, dict[str, Any]] = {}
            positions_by_asset = {
                str(item.get("asset") or "").strip().upper(): item
                for item in valued_positions if isinstance(item, dict)
            }
            for asset, report in reports.items():
                selected = report.get("selected_evidence") if isinstance(report, dict) else None
                position = positions_by_asset.get(asset)
                if (
                    not isinstance(selected, list) or not selected
                    or position is None
                    or position.get("quorum_evidence") != selected
                ):
                    raise ValueError("BTC position and selected source evidence do not match")

                # Recompute the quorum price at the persistence boundary.
                # A caller must not be able to keep valid source evidence
                # while changing the mark price and balancing the totals.
                source_ids = [
                    item.get("source_id") for item in selected
                    if isinstance(item, dict)
                ]
                if (
                    report.get("required_sources") != risk_policy.required_sources
                    or report.get("max_quote_age_seconds") != risk_policy.max_quote_age_seconds
                    or report.get("max_future_skew_seconds") != risk_policy.max_future_skew_seconds
                    or report.get("max_allowed_deviation_bps") != risk_policy.max_deviation_bps
                    or len(source_ids) != len(selected)
                    or any(not isinstance(item, str) or not item for item in source_ids)
                    or len(set(source_ids)) != len(source_ids)
                    or report.get("status") != "eligible"
                    or not isinstance(report.get("selected_source_ids"), list)
                    or len(report["selected_source_ids"]) != len(source_ids)
                    or set(report["selected_source_ids"]) != set(source_ids)
                    or type(report.get("independent_source_count")) is not int
                    or report["independent_source_count"] != len(selected)
                    or type(report.get("required_sources")) is not int
                    or report["required_sources"] < 1
                    or len(selected) < report["required_sources"]
                ):
                    raise ValueError("BTC quorum report source counts or identities are inconsistent")
                try:
                    selected_prices = sorted(
                        Decimal(str(item["price_btc"])) for item in selected
                    )
                    if any(not price.is_finite() or price <= 0 for price in selected_prices):
                        raise ValueError("selected source price must be positive and finite")
                    middle = len(selected_prices) // 2
                    median_price = (
                        selected_prices[middle] if len(selected_prices) % 2
                        else (selected_prices[middle - 1] + selected_prices[middle]) / Decimal("2")
                    )
                    reported_median = Decimal(str(report["median_price_btc"]))
                    reported_deviation = Decimal(str(report["max_deviation_bps"]))
                    allowed_deviation = Decimal(str(report["max_allowed_deviation_bps"]))
                    calculated_deviation = max(
                        abs(price - median_price) / median_price * Decimal("10000")
                        for price in selected_prices
                    )
                    position_price = Decimal(str(position["price_btc"]))
                except (KeyError, TypeError, ValueError, InvalidOperation, ZeroDivisionError) as exc:
                    raise ValueError("BTC quorum price evidence is invalid") from exc
                if (
                    not reported_median.is_finite() or reported_median <= 0
                    or not reported_deviation.is_finite() or reported_deviation < 0
                    or not allowed_deviation.is_finite() or allowed_deviation <= 0
                    or allowed_deviation > Decimal("10000")
                    or reported_median != median_price
                    or reported_deviation != calculated_deviation
                    or calculated_deviation > allowed_deviation
                    or position_price != median_price
                ):
                    raise ValueError(
                        "BTC position price does not match the independently evidenced quorum median"
                    )
                for item in selected:
                    if not isinstance(item, dict):
                        raise ValueError("BTC source evidence is malformed")
                    source_id = item.get("source_id")
                    source_version = item.get("source_version")
                    if not isinstance(source_id, str) or not source_id or type(source_version) is not int or source_version < 1:
                        raise ValueError("BTC source evidence identity is invalid")
                    pin_key = (source_id, source_version)
                    pin_fields = {
                        name: item.get(name) for name in (
                            "canonical_source_version_pin_sha256",
                            "canonical_root_registry_version",
                            "canonical_root_registry_sha256",
                            "declared_upstream_ids",
                            "upstream_ids",
                        )
                    }
                    prior = expected_pins.get(pin_key)
                    if prior is not None and prior != pin_fields:
                        raise ValueError("BTC source pin evidence conflicts across assets")
                    expected_pins[pin_key] = pin_fields

                    event_key = item.get("event_key")
                    instrument = item.get("instrument")
                    payload_sha256 = item.get("payload_sha256")
                    event_time_raw = item.get("event_time")
                    price_btc = item.get("price_btc")
                    if (
                        not isinstance(event_key, str)
                        or not re.fullmatch(r"[0-9a-f]{64}", event_key)
                        or instrument != f"{asset}/BTC"
                        or not isinstance(payload_sha256, str)
                        or not re.fullmatch(r"[0-9a-f]{64}", payload_sha256)
                        or not isinstance(event_time_raw, str)
                        or not isinstance(price_btc, str)
                    ):
                        raise ValueError("BTC source observation evidence identity is invalid")
                    try:
                        event_time = datetime.fromisoformat(event_time_raw.replace("Z", "+00:00"))
                        if event_time.tzinfo is None or event_time.utcoffset() is None:
                            raise ValueError("event_time must be timezone-aware")
                        event_time = _utc(event_time)
                        _validate_btc_quote_event_time(
                            event_time, observed_at, max_quote_age_seconds,
                            risk_policy.max_future_skew_seconds,
                        )
                        event_time_iso = event_time.isoformat()
                        observation_price = Decimal(price_btc)
                        if not observation_price.is_finite() or observation_price <= 0:
                            raise ValueError("price_btc must be positive and finite")
                    except (TypeError, ValueError, InvalidOperation) as exc:
                        raise ValueError("BTC source observation evidence values are invalid") from exc
                    observation_fields = {
                        "source_id": source_id,
                        "source_version": source_version,
                        "instrument": instrument,
                        "event_time": event_time_iso,
                        "price": format(observation_price, "f"),
                        "payload_sha256": payload_sha256,
                    }
                    prior_observation = expected_observations.get(event_key)
                    if prior_observation is not None and prior_observation != observation_fields:
                        raise ValueError("BTC source observation conflicts across assets")
                    expected_observations[event_key] = observation_fields
            if not expected_pins or not expected_observations:
                raise ValueError("BTC position valuation contains no pinned source observations")
            for (source_id, source_version), expected in expected_pins.items():
                pin = await CanonicalRegistryStore.verify_source_version_pin_in_session(
                    session, source_id=source_id, source_version=source_version,
                )
                if (
                    pin is None
                    or pin.get("pin_sha256") != expected.get("canonical_source_version_pin_sha256")
                    or pin.get("registry_version") != expected.get("canonical_root_registry_version")
                    or pin.get("registry_sha256") != expected.get("canonical_root_registry_sha256")
                    or pin.get("declared_roots") != expected.get("declared_upstream_ids")
                    or pin.get("canonical_roots") != expected.get("upstream_ids")
                ):
                    raise ValueError("BTC source pin changed or failed verification at snapshot transaction boundary")
            for event_key, expected in expected_observations.items():
                observation = await MarketResearchStore.verify_spot_observation_in_session(
                    session, event_key=event_key,
                )
                if observation is None or any(
                    observation.get(field) != value
                    for field, value in expected.items()
                ):
                    raise ValueError(
                        "BTC source observation changed or failed verification at snapshot transaction boundary"
                    )

        # Validate the append-only journal after caller-supplied
        # valuation and source evidence have passed their own boundary
        # checks. This preserves precise rejection reasons for malformed
        # snapshots while still requiring a reconciled ledger before any
        # replay acceptance or persistence.
        if currency == "BTC":
            from bot.paper_reconciliation import reconcile_paper_portfolio
            ledger_reconciliation = await reconcile_paper_portfolio(
                self, strategy, session=session,
            )
            if ledger_reconciliation.get("status") != "RECONCILED":
                issues = ",".join(ledger_reconciliation.get("issues", []))
                raise ValueError(
                    "BTC paper ledger reconciliation failed: " + issues
                )

        return {
            "has_positions": has_positions,
            "risk_policy_ref": risk_policy_ref,
            "risk_policy": risk_policy,
            "portfolio": portfolio,
        }

    async def record_paper_portfolio_valuation_snapshot(
        self, *, strategy_id: str, snapshot_key: str, valuation: dict[str, Any]
    ) -> dict[str, Any]:
        """Persist a complete immutable valuation in the portfolio's own base currency."""
        strategy = str(strategy_id or "").strip()
        key = str(snapshot_key or "").strip()
        currency = str(valuation.get("base_currency") or "").strip().upper()
        if not strategy or len(strategy) > 80 or not key or len(key) > 64:
            raise ValueError("strategy_id and snapshot_key must contain 1 to 64/80 characters")
        if not re.fullmatch(r"[A-Z]{3}", currency):
            raise ValueError("valuation base_currency must be a three-letter code")
        if valuation.get("status") != "complete" or valuation.get("live_execution_enabled") is not False:
            raise ValueError("only complete paper-only valuations can be persisted")
        observed_at = _utc(datetime.fromisoformat(str(valuation["observed_at"]).replace("Z", "+00:00")))
        values: dict[str, Decimal] = {}
        for field in ("equity", "cash_balance", "market_value", "unrealized_pnl"):
            amount = Decimal(str(valuation[field]))
            if not amount.is_finite():
                raise ValueError("valuation amounts must be finite")
            if field != "unrealized_pnl" and amount < 0:
                raise ValueError("equity, cash and market value cannot be negative")
            values[field] = amount
        if values["equity"] != values["cash_balance"] + values["market_value"]:
            raise ValueError("equity must equal cash plus market value")
        payload = {
            "strategy_id": strategy, "snapshot_key": key, "base_currency": currency,
            "observed_at": observed_at.isoformat(),
            **{name: self._paper_decimal_string(value) for name, value in values.items()},
            "valuation": valuation,
        }
        payload_hash = self._paper_event_hash(payload)
        async with self.sessions() as session:
            async with session.begin():
                if self.engine.dialect.name == "sqlite":
                    # SQLite ignores FOR UPDATE; reserve the writer before
                    # reading ledger/positions so a fill cannot race this commit.
                    await session.execute(text("BEGIN IMMEDIATE"))
                elif self.engine.dialect.name != "postgresql":
                    raise RuntimeError(
                        f"BTC valuation persistence is unsupported for {self.engine.dialect.name!r}"
                    )
                if currency == "BTC":
                    validation = await self._validate_btc_position_valuation_in_session(
                        session=session, strategy=strategy, observed_at=observed_at,
                        valuation=valuation, values=values,
                    )
                    has_positions = validation["has_positions"]
                    risk_policy_ref = validation["risk_policy_ref"]
                else:
                    valued_positions = valuation.get("valued_positions")
                    position_count = valuation.get("position_count")
                    has_positions = (
                        type(position_count) is int and position_count > 0
                        or isinstance(valued_positions, list) and bool(valued_positions)
                        or values["market_value"] > 0
                    )
                    risk_policy_ref = None
                portfolio = await session.get(PaperPortfolio, strategy)
                if portfolio is None:
                    raise ValueError("paper portfolio does not exist")
                if portfolio.base_currency != currency:
                    raise ValueError("valuation currency does not match portfolio base_currency")
                existing = await session.scalar(select(PaperPortfolioValuationSnapshot).where(
                    PaperPortfolioValuationSnapshot.snapshot_key == key
                ))
                if existing is not None:
                    if existing.payload_hash != payload_hash:
                        raise ValueError("snapshot_key already exists with different content")
                    # A matching digest column alone is not sufficient: verify the
                    # persisted payload and every indexed accounting field before
                    # accepting an idempotent replay.
                    replay_integrity_failures = []
                    if existing.strategy_id != strategy:
                        replay_integrity_failures.append("strategy_id")
                    if existing.snapshot_key != key:
                        replay_integrity_failures.append("snapshot_key")
                    if existing.base_currency != currency:
                        replay_integrity_failures.append("base_currency")
                    if _utc(existing.observed_at) != observed_at:
                        replay_integrity_failures.append("observed_at")
                    if not isinstance(existing.payload, dict):
                        replay_integrity_failures.append("payload_type")
                    elif existing.payload != payload:
                        replay_integrity_failures.append("payload_content")
                    if not isinstance(existing.payload_hash, str) or not re.fullmatch(
                        r"[0-9a-f]{64}", existing.payload_hash
                    ):
                        replay_integrity_failures.append("payload_hash_format")
                    elif isinstance(existing.payload, dict) and (
                        self._paper_event_hash(existing.payload) != existing.payload_hash
                    ):
                        replay_integrity_failures.append("payload_hash_content")
                    indexed_value_mismatches = {}
                    for field in ("equity", "cash_balance", "market_value", "unrealized_pnl"):
                        stored_value = Decimal(str(getattr(existing, field)))
                        if stored_value != values[field]:
                            replay_integrity_failures.append(field)
                            indexed_value_mismatches[field] = {
                                "stored": str(stored_value),
                                "expected": str(values[field]),
                            }
                    if replay_integrity_failures:
                        raise ValueError(
                            "stored BTC valuation snapshot replay integrity check failed: "
                            + ",".join(replay_integrity_failures)
                            + "; indexed_values="
                            + json.dumps(indexed_value_mismatches, sort_keys=True)
                        )
                    if currency == "BTC" and has_positions:
                        from bot.btc_quorum_policy_storage import BtcQuorumRiskPolicyStore
                        verified_pin = await BtcQuorumRiskPolicyStore.verify_policy_pin_in_session(
                            session,
                            snapshot_key=key,
                            expected_policy_id=risk_policy_ref["policy_id"],
                            expected_policy_version=risk_policy_ref["policy_version"],
                            expected_policy_sha256=risk_policy_ref["policy_sha256"],
                            deployment_environment=os.getenv("BTC_POLICY_DEPLOYMENT_ENV", ""),
                        )
                        if verified_pin is None:
                            raise ValueError("BTC valuation policy pin is missing or invalid on snapshot replay")
                    return {"id": existing.id, "snapshot_key": key, "replayed": True}
                record = PaperPortfolioValuationSnapshot(
                    snapshot_key=key, strategy_id=strategy, base_currency=currency,
                    observed_at=observed_at, equity=values["equity"],
                    cash_balance=values["cash_balance"], market_value=values["market_value"],
                    unrealized_pnl=values["unrealized_pnl"], payload_hash=payload_hash,
                    payload=payload,
                )
                session.add(record)
                await session.flush()
                if currency == "BTC" and has_positions:
                    from bot.btc_quorum_policy_storage import BtcQuorumRiskPolicyStore
                    policy_pin = await BtcQuorumRiskPolicyStore.pin_policy_in_session(
                        session,
                        snapshot_key=key,
                        policy_id=risk_policy_ref["policy_id"],
                        policy_version=risk_policy_ref["policy_version"],
                        policy_sha256=risk_policy_ref["policy_sha256"],
                        pinned_at=observed_at,
                        deployment_environment=os.getenv("BTC_POLICY_DEPLOYMENT_ENV", ""),
                    )
                    if policy_pin is None:
                        raise ValueError("BTC quorum risk policy could not be pinned atomically to valuation")
                return {"id": record.id, "snapshot_key": key, "replayed": False}

    async def record_paper_btc_run_observation_atomic(
        self,
        *,
        run_id: str,
        observation_key: str,
        strategy_id: str,
        observed_at: datetime,
        status: str,
        reconciliation_status: str,
        payload_hash: str,
        payload: dict[str, Any],
        snapshot_key: str | None = None,
        valuation: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Atomically append a BTC valuation snapshot and its observer cycle."""
        run_key = str(run_id or "").strip()
        key = str(observation_key or "").strip()
        strategy = str(strategy_id or "").strip()
        if not run_key or len(run_key) > 64 or not key or len(key) > 64:
            raise ValueError("run_id and observation_key must contain 1 to 64 characters")
        if not strategy or len(strategy) > 80:
            raise ValueError("strategy_id must contain 1 to 80 characters")
        if status not in {"COMPLETE", "BLOCKED"} or reconciliation_status not in {"RECONCILED", "BLOCKED"}:
            raise ValueError("BTC observation status is invalid")
        if not re.fullmatch(r"[0-9a-f]{64}", str(payload_hash or "")) or not isinstance(payload, dict):
            raise ValueError("BTC observation payload hash or payload is invalid")
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("BTC observation timestamp must be timezone-aware")
        timestamp = _utc(observed_at)
        if (
            payload.get("run_id") != run_key
            or payload.get("observation_key") != key
            or payload.get("strategy_id") != strategy
            or payload.get("observed_at") != timestamp.isoformat()
            or payload.get("status") != status
            or self._paper_event_hash(payload) != payload_hash
        ):
            raise ValueError("BTC observation payload identity or hash is invalid")
        if status == "COMPLETE":
            if reconciliation_status != "RECONCILED":
                raise ValueError("complete BTC observations require reconciled accounting")
            if not snapshot_key or len(snapshot_key) > 64 or not isinstance(valuation, dict):
                raise ValueError("complete BTC observations require a valuation snapshot")
            if valuation.get("status") != "complete" or valuation.get("base_currency") != "BTC":
                raise ValueError("BTC observation requires a complete BTC valuation")
            if valuation.get("live_execution_enabled") is not False:
                raise ValueError("BTC paper valuation must keep live execution disabled")
            if payload.get("valuation") != valuation:
                raise ValueError("BTC observation payload valuation does not match snapshot")
        elif snapshot_key is not None or valuation is not None:
            raise ValueError("blocked BTC observations cannot persist a valuation snapshot")

        snapshot_values: dict[str, Decimal] = {}
        snapshot_payload: dict[str, Any] | None = None
        snapshot_hash: str | None = None
        if valuation is not None:
            valuation_time = _utc(datetime.fromisoformat(
                str(valuation["observed_at"]).replace("Z", "+00:00")
            ))
            if valuation_time != timestamp:
                raise ValueError("BTC valuation timestamp must match observation timestamp")
            for field in ("equity", "cash_balance", "market_value", "unrealized_pnl"):
                amount = Decimal(str(valuation[field]))
                if not amount.is_finite() or (field != "unrealized_pnl" and amount < 0):
                    raise ValueError("BTC valuation contains invalid amounts")
                snapshot_values[field] = amount
            if snapshot_values["equity"] != snapshot_values["cash_balance"] + snapshot_values["market_value"]:
                raise ValueError("BTC valuation equity must equal cash plus market value")
            snapshot_payload = {
                "strategy_id": strategy, "snapshot_key": snapshot_key, "base_currency": "BTC",
                "observed_at": timestamp.isoformat(),
                **{name: self._paper_decimal_string(value) for name, value in snapshot_values.items()},
                "valuation": valuation,
            }
            snapshot_hash = self._paper_event_hash(snapshot_payload)
        async with self.sessions() as session:
            async with session.begin():
                if self.engine.dialect.name == "sqlite":
                    # SQLite ignores FOR UPDATE. Reserve the writer before
                    # reading the run/portfolio so fills and observer cycles serialize.
                    await session.execute(text("BEGIN IMMEDIATE"))
                elif self.engine.dialect.name != "postgresql":
                    raise RuntimeError(
                        f"BTC observer persistence is unsupported for {self.engine.dialect.name!r}"
                    )
                # Serialize observer cycles for one run on databases that support
                # row-level locks. Without this lock, concurrent calls can both pass
                # the monotonic timestamp check and commit out of order.
                run = await session.scalar(
                    select(PaperTradingRun)
                    .where(PaperTradingRun.run_id == run_key)
                    .with_for_update()
                )
                if run is None or run.strategy_id != strategy:
                    raise ValueError("BTC observation run identity does not match")
                duplicate = await session.scalar(select(PaperRunObservation).where(
                    PaperRunObservation.run_id == run_key,
                    PaperRunObservation.observation_key == key,
                ))
                if duplicate is not None:
                    # Idempotent replay is still a trust boundary: do not let a
                    # matching stored digest field bypass verification of the
                    # persisted payload or its linked valuation snapshot.
                    if (
                        duplicate.payload_hash != payload_hash
                        or not isinstance(duplicate.payload, dict)
                        or self._paper_event_hash(duplicate.payload) != duplicate.payload_hash
                        or duplicate.strategy_id != strategy
                        or _utc(duplicate.observed_at) != timestamp
                        or duplicate.status != status
                        or duplicate.reconciliation_status != reconciliation_status
                        or duplicate.equity_snapshot_key is not None
                        or duplicate.payload != payload
                    ):
                        raise ValueError("stored BTC observation replay integrity check failed")
                    if snapshot_payload is None:
                        if duplicate.btc_valuation_snapshot_key is not None:
                            raise ValueError("stored BTC blocked observation unexpectedly references a valuation")
                    else:
                        if duplicate.btc_valuation_snapshot_key != snapshot_key:
                            raise ValueError("stored BTC observation valuation reference changed")
                        linked_snapshot = await session.scalar(
                            select(PaperPortfolioValuationSnapshot).where(
                                PaperPortfolioValuationSnapshot.snapshot_key == snapshot_key
                            )
                        )
                        if (
                            linked_snapshot is None
                            or linked_snapshot.strategy_id != strategy
                            or linked_snapshot.snapshot_key != snapshot_key
                            or linked_snapshot.base_currency != "BTC"
                            or _utc(linked_snapshot.observed_at) != timestamp
                            or linked_snapshot.payload != snapshot_payload
                            or linked_snapshot.payload_hash != snapshot_hash
                            or not isinstance(linked_snapshot.payload, dict)
                            or self._paper_event_hash(linked_snapshot.payload) != linked_snapshot.payload_hash
                            or Decimal(str(linked_snapshot.equity)) != snapshot_values["equity"]
                            or Decimal(str(linked_snapshot.cash_balance)) != snapshot_values["cash_balance"]
                            or Decimal(str(linked_snapshot.market_value)) != snapshot_values["market_value"]
                            or Decimal(str(linked_snapshot.unrealized_pnl)) != snapshot_values["unrealized_pnl"]
                        ):
                            raise ValueError("stored BTC observation valuation replay integrity check failed")
                        replay_has_positions = bool(
                            valuation.get("valued_positions")
                            or type(valuation.get("position_count")) is int
                            and valuation.get("position_count") > 0
                            or snapshot_values["market_value"] > 0
                        )
                        if replay_has_positions:
                            from bot.btc_quorum_policy_storage import BtcQuorumRiskPolicyStore
                            policy_ref = valuation.get("btc_quorum_policy")
                            if not isinstance(policy_ref, dict):
                                raise ValueError("BTC observation replay is missing its quorum policy reference")
                            verified_pin = await BtcQuorumRiskPolicyStore.verify_policy_pin_in_session(
                                session,
                                snapshot_key=snapshot_key,
                                expected_policy_id=policy_ref["policy_id"],
                                expected_policy_version=policy_ref["policy_version"],
                                expected_policy_sha256=policy_ref["policy_sha256"],
                                deployment_environment=os.getenv("BTC_POLICY_DEPLOYMENT_ENV", ""),
                            )
                            if verified_pin is None:
                                raise ValueError("BTC observation valuation policy pin is missing or invalid on replay")
                    return {
                        "run_id": run_key, "observation_key": key,
                        "status": duplicate.status, "replayed": True,
                        "payload_hash": duplicate.payload_hash,
                    }
                if run.status != "RUNNING":
                    raise ValueError("BTC paper run is not active")
                # Serialize BTC observer snapshots against paper fills. A
                # pre-transaction reconciliation is not sufficient: a fill could
                # otherwise land between reconciliation and this commit.
                portfolio = await session.scalar(
                    select(PaperPortfolio)
                    .where(PaperPortfolio.strategy_id == strategy)
                    .with_for_update()
                )
                if portfolio is None or portfolio.status != "ACTIVE" or portfolio.base_currency != "BTC":
                    raise ValueError("an active BTC-denominated paper portfolio is required")
                validation = None
                if snapshot_payload is not None:
                    # Reuse the standalone snapshot writer's complete ledger,
                    # quorum, canonical-pin and raw-observation validation while
                    # holding this transaction's run and portfolio locks.
                    validation = await self._validate_btc_position_valuation_in_session(
                        session=session,
                        strategy=strategy,
                        observed_at=timestamp,
                        valuation=valuation,
                        values=snapshot_values,
                        portfolio=portfolio,
                    )
                if timestamp < _utc(run.started_at):
                    raise ValueError("observation timestamp precedes run start")
                if run.last_observed_at is not None and timestamp <= _utc(run.last_observed_at):
                    raise ValueError("new observation timestamps must be strictly increasing")
                if snapshot_payload is not None:
                    existing_snapshot = await session.scalar(select(PaperPortfolioValuationSnapshot).where(
                        PaperPortfolioValuationSnapshot.snapshot_key == snapshot_key
                    ))
                    if existing_snapshot is None:
                        session.add(PaperPortfolioValuationSnapshot(
                            snapshot_key=snapshot_key, strategy_id=strategy, base_currency="BTC",
                            observed_at=timestamp, equity=snapshot_values["equity"],
                            cash_balance=snapshot_values["cash_balance"],
                            market_value=snapshot_values["market_value"],
                            unrealized_pnl=snapshot_values["unrealized_pnl"],
                            payload_hash=snapshot_hash, payload=snapshot_payload,
                        ))
                        await session.flush()
                        if validation["has_positions"]:
                            from bot.btc_quorum_policy_storage import BtcQuorumRiskPolicyStore
                            policy_ref = validation["risk_policy_ref"]
                            policy_pin = await BtcQuorumRiskPolicyStore.pin_policy_in_session(
                                session,
                                snapshot_key=snapshot_key,
                                policy_id=policy_ref["policy_id"],
                                policy_version=policy_ref["policy_version"],
                                policy_sha256=policy_ref["policy_sha256"],
                                pinned_at=timestamp,
                                deployment_environment=os.getenv("BTC_POLICY_DEPLOYMENT_ENV", ""),
                            )
                            if policy_pin is None:
                                raise ValueError("BTC quorum risk policy could not be pinned atomically to observer valuation")
                    elif (
                        existing_snapshot.payload_hash != snapshot_hash
                        or existing_snapshot.strategy_id != strategy
                        or existing_snapshot.snapshot_key != snapshot_key
                        or existing_snapshot.base_currency != "BTC"
                        or _utc(existing_snapshot.observed_at) != timestamp
                        or existing_snapshot.payload != snapshot_payload
                        or not isinstance(existing_snapshot.payload, dict)
                        or self._paper_event_hash(existing_snapshot.payload)
                        != existing_snapshot.payload_hash
                        or Decimal(str(existing_snapshot.equity)) != snapshot_values["equity"]
                        or Decimal(str(existing_snapshot.cash_balance)) != snapshot_values["cash_balance"]
                        or Decimal(str(existing_snapshot.market_value)) != snapshot_values["market_value"]
                        or Decimal(str(existing_snapshot.unrealized_pnl)) != snapshot_values["unrealized_pnl"]
                    ):
                        raise ValueError(
                            "BTC valuation snapshot key already exists with different or invalid content"
                        )
                    elif validation["has_positions"]:
                        from bot.btc_quorum_policy_storage import BtcQuorumRiskPolicyStore
                        policy_ref = validation["risk_policy_ref"]
                        verified_pin = await BtcQuorumRiskPolicyStore.verify_policy_pin_in_session(
                            session,
                            snapshot_key=snapshot_key,
                            expected_policy_id=policy_ref["policy_id"],
                            expected_policy_version=policy_ref["policy_version"],
                            expected_policy_sha256=policy_ref["policy_sha256"],
                            deployment_environment=os.getenv("BTC_POLICY_DEPLOYMENT_ENV", ""),
                        )
                        if verified_pin is None:
                            raise ValueError("BTC valuation policy pin is missing or invalid for existing snapshot")
                session.add(PaperRunObservation(
                    run_id=run_key, observation_key=key, strategy_id=strategy,
                    observed_at=timestamp, status=status,
                    reconciliation_status=reconciliation_status,
                    equity_snapshot_key=None,
                    btc_valuation_snapshot_key=snapshot_key if snapshot_payload is not None else None,
                    payload_hash=payload_hash, payload=payload,
                ))
                run.observations_count += 1
                if status != "COMPLETE":
                    run.blocked_count += 1
                run.last_observed_at = timestamp
                run.last_reconciliation_status = reconciliation_status
                await session.flush()
        return {
            "run_id": run_key, "observation_key": key, "status": status,
            "replayed": False, "payload_hash": payload_hash,
            "btc_valuation_snapshot_key": snapshot_key if valuation is not None else None,
            "live_execution_enabled": False,
        }

    async def get_paper_portfolio_valuation_history(
        self, strategy_id: str, *, limit: int = 500
    ) -> dict[str, Any] | None:
        """Return a currency-homogeneous valuation curve and peak-to-trough drawdown."""
        if not 1 <= limit <= 5000:
            raise ValueError("limit must be between 1 and 5000")
        strategy = str(strategy_id or "").strip()
        async with self.sessions() as session:
            portfolio = await session.get(PaperPortfolio, strategy)
            if portfolio is None:
                return None
            rows = list(await session.scalars(
                select(PaperPortfolioValuationSnapshot)
                .where(PaperPortfolioValuationSnapshot.strategy_id == strategy)
                .order_by(PaperPortfolioValuationSnapshot.observed_at.asc(),
                          PaperPortfolioValuationSnapshot.id.asc())
            ))
        peak = Decimal("0")
        max_drawdown = Decimal("0")
        # Drawdown is a lifetime metric: retain only the requested tail for
        # presentation, but keep the running peak across the complete history.
        points = deque(maxlen=limit)
        for row in rows:
            if row.base_currency != portfolio.base_currency:
                raise ValueError("stored valuation currency no longer matches portfolio")
            # History is a read path, not a trust boundary. Recheck the immutable
            # payload digest and its binding to the indexed columns before using
            # any value in equity/drawdown calculations.
            payload = row.payload
            if (
                not isinstance(payload, dict)
                or not isinstance(row.payload_hash, str)
                or not re.fullmatch(r"[0-9a-f]{64}", row.payload_hash)
                or self._paper_event_hash(payload) != row.payload_hash
            ):
                raise ValueError("stored valuation snapshot payload integrity check failed")
            row_observed_at = _utc(row.observed_at).isoformat()
            if (
                payload.get("strategy_id") != row.strategy_id
                or payload.get("snapshot_key") != row.snapshot_key
                or payload.get("base_currency") != row.base_currency
                or payload.get("observed_at") != row_observed_at
            ):
                raise ValueError("stored valuation snapshot identity does not match its database row")
            valuation_payload = payload.get("valuation")
            if (
                not isinstance(valuation_payload, dict)
                or valuation_payload.get("status") != "complete"
                or valuation_payload.get("base_currency") != row.base_currency
                or valuation_payload.get("live_execution_enabled") is not False
                or valuation_payload.get("observed_at") != row_observed_at
            ):
                raise ValueError("stored valuation snapshot detail is incomplete or inconsistent")
            try:
                # SQLite NUMERIC affinity may round high-precision decimals
                # through binary float. Canonical decimal strings in the
                # integrity-checked JSON payload remain the accounting source.
                equity = Decimal(payload["equity"])
                cash_balance = Decimal(payload["cash_balance"])
                market_value = Decimal(payload["market_value"])
                unrealized_pnl = Decimal(payload["unrealized_pnl"])
                detail_values = {
                    field: Decimal(str(valuation_payload[field]))
                    for field in ("equity", "cash_balance", "market_value", "unrealized_pnl")
                }
                indexed_values = {
                    field: Decimal(str(getattr(row, field))).quantize(Decimal("0.000000000000000001"))
                    for field in ("equity", "cash_balance", "market_value", "unrealized_pnl")
                }
                payload_index_values = {
                    field: value.quantize(Decimal("0.000000000000000001"))
                    for field, value in {
                        "equity": equity, "cash_balance": cash_balance,
                        "market_value": market_value, "unrealized_pnl": unrealized_pnl,
                    }.items()
                }
            except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
                raise ValueError("stored valuation snapshot contains invalid accounting values") from exc
            if (
                any(not value.is_finite() for value in (
                    equity, cash_balance, market_value, unrealized_pnl, *detail_values.values()
                ))
                or equity < 0 or cash_balance < 0 or market_value < 0
                or equity != cash_balance + market_value
                or detail_values != {
                    "equity": equity, "cash_balance": cash_balance,
                    "market_value": market_value, "unrealized_pnl": unrealized_pnl,
                }
                or any(
                    abs(indexed_values[field] - payload_index_values[field])
                    > max(Decimal("1e-18"), abs(payload_index_values[field]) * Decimal("1e-12"))
                    for field in payload_index_values
                )
            ):
                raise ValueError("stored valuation snapshot accounting reconciliation failed")
            if row.base_currency == "BTC":
                market_evidence = valuation_payload.get("market_evidence")
                reports = market_evidence.get("reports") if isinstance(market_evidence, dict) else None
                if not isinstance(reports, dict):
                    raise ValueError("stored BTC valuation source evidence is missing")
                valued_positions = valuation_payload.get("valued_positions")
                if not isinstance(valued_positions, list):
                    raise ValueError("stored BTC valuation positions are malformed")
                if valued_positions:
                    from bot.btc_quorum_policy_storage import BtcQuorumRiskPolicyStore
                    policy_ref = valuation_payload.get("btc_quorum_policy")
                    expected_policy_fields = {
                        "policy_id", "policy_version", "policy_sha256", "policy_scope",
                        "required_sources", "max_quote_age_seconds",
                        "max_future_skew_seconds", "max_deviation_bps",
                    }
                    if (
                        not isinstance(policy_ref, dict)
                        or set(policy_ref) != expected_policy_fields
                        or policy_ref.get("policy_scope") != "production"
                        or type(policy_ref.get("policy_version")) is not int
                        or type(policy_ref.get("required_sources")) is not int
                        or type(policy_ref.get("max_quote_age_seconds")) is not int
                        or type(policy_ref.get("max_future_skew_seconds")) is not int
                        or valuation_payload.get("max_quote_age_seconds") != policy_ref.get("max_quote_age_seconds")
                        or valuation_payload.get("max_future_skew_seconds") != policy_ref.get("max_future_skew_seconds")
                    ):
                        raise ValueError("stored BTC valuation risk policy attestation is missing or malformed")
                    max_quote_age_seconds = policy_ref["max_quote_age_seconds"]
                    snapshot_observed_at = _utc(row.observed_at)
                    from bot.canonical_registry_storage import CanonicalRegistryStore
                    from bot.market_research_storage import MarketResearchStore

                    positions_by_asset = {
                        str(item.get("asset") or "").strip().upper(): item
                        for item in valued_positions if isinstance(item, dict)
                    }
                    if len(positions_by_asset) != len(valued_positions) or set(positions_by_asset) != set(reports):
                        raise ValueError("stored BTC valuation evidence assets do not match positions")
                    expected_pins: dict[tuple[str, int], dict[str, Any]] = {}
                    expected_observations: dict[str, dict[str, Any]] = {}
                    for asset, report in reports.items():
                        selected = report.get("selected_evidence") if isinstance(report, dict) else None
                        position = positions_by_asset.get(asset)
                        if (
                            not isinstance(selected, list) or not selected
                            or position is None or position.get("quorum_evidence") != selected
                            or report.get("status") != "eligible"
                            or report.get("required_sources") != policy_ref["required_sources"]
                            or report.get("max_quote_age_seconds") != policy_ref["max_quote_age_seconds"]
                            or report.get("max_future_skew_seconds") != policy_ref["max_future_skew_seconds"]
                            or report.get("max_allowed_deviation_bps") != policy_ref["max_deviation_bps"]
                        ):
                            raise ValueError("stored BTC valuation selected evidence is inconsistent")
                        source_ids = [item.get("source_id") for item in selected if isinstance(item, dict)]
                        if (
                            len(source_ids) != len(selected)
                            or any(not isinstance(item, str) or not item for item in source_ids)
                            or len(set(source_ids)) != len(source_ids)
                            or set(report.get("selected_source_ids", [])) != set(source_ids)
                            or type(report.get("required_sources")) is not int
                            or report["required_sources"] < 1
                            or len(selected) < report["required_sources"]
                            or report.get("independent_source_count") != len(selected)
                        ):
                            raise ValueError("stored BTC valuation quorum source identity is invalid")
                        try:
                            prices = sorted(Decimal(str(item["price_btc"])) for item in selected)
                            if any(not value.is_finite() or value <= 0 for value in prices):
                                raise ValueError("invalid selected quote price")
                            middle = len(prices) // 2
                            median = prices[middle] if len(prices) % 2 else (
                                prices[middle - 1] + prices[middle]
                            ) / Decimal("2")
                            deviation = max(abs(value - median) / median * Decimal("10000") for value in prices)
                            reported_median = Decimal(str(report["median_price_btc"]))
                            reported_deviation = Decimal(str(report["max_deviation_bps"]))
                            allowed_deviation = Decimal(str(report["max_allowed_deviation_bps"]))
                            position_price = Decimal(str(position["price_btc"]))
                        except (KeyError, TypeError, ValueError, InvalidOperation, ZeroDivisionError) as exc:
                            raise ValueError("stored BTC valuation quorum prices are invalid") from exc
                        if (
                            reported_median != median or position_price != median
                            or reported_deviation != deviation
                            or not allowed_deviation.is_finite() or allowed_deviation <= 0
                            or allowed_deviation > Decimal("10000")
                            or deviation > allowed_deviation
                        ):
                            raise ValueError("stored BTC valuation quorum median or dispersion changed")
                        seen_roots: set[str] = set()
                        registry_identity: tuple[int, str] | None = None
                        for item in selected:
                            roots = item.get("upstream_ids")
                            registry_version = item.get("canonical_root_registry_version")
                            registry_digest = item.get("canonical_root_registry_sha256")
                            if (
                                not isinstance(roots, list) or not roots
                                or any(not isinstance(root, str) or not root for root in roots)
                                or len(set(roots)) != len(roots)
                                or not seen_roots.isdisjoint(roots)
                                or type(registry_version) is not int or registry_version < 1
                                or not isinstance(registry_digest, str)
                                or re.fullmatch(r"[0-9a-f]{64}", registry_digest) is None
                            ):
                                raise ValueError("stored BTC valuation source independence evidence is invalid")
                            current_registry = (registry_version, registry_digest)
                            if registry_identity is not None and registry_identity != current_registry:
                                raise ValueError("stored BTC valuation mixes canonical registry snapshots")
                            registry_identity = current_registry
                            seen_roots.update(roots)
                            source_id = item.get("source_id")
                            source_version = item.get("source_version")
                            event_key = item.get("event_key")
                            event_time_raw = item.get("event_time")
                            instrument = item.get("instrument")
                            payload_hash = item.get("payload_sha256")
                            if (
                                not isinstance(source_id, str) or not source_id
                                or type(source_version) is not int or source_version < 1
                                or not isinstance(event_key, str) or not re.fullmatch(r"[0-9a-f]{64}", event_key)
                                or instrument != f"{asset}/BTC"
                                or not isinstance(payload_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", payload_hash)
                                or not isinstance(event_time_raw, str)
                            ):
                                raise ValueError("stored BTC valuation source observation identity is invalid")
                            try:
                                event_time = _utc(datetime.fromisoformat(event_time_raw.replace("Z", "+00:00")))
                                _validate_btc_quote_event_time(
                                    event_time, snapshot_observed_at, max_quote_age_seconds,
                                    policy_ref["max_future_skew_seconds"],
                                )
                                price = Decimal(str(item["price_btc"]))
                            except (TypeError, ValueError, InvalidOperation) as exc:
                                raise ValueError("stored BTC valuation source observation values are invalid") from exc
                            if event_time > _utc(row.observed_at) or not price.is_finite() or price <= 0:
                                raise ValueError("stored BTC valuation source observation timestamp or price is invalid")
                            pin_key = (source_id, source_version)
                            pin_fields = {
                                name: item.get(name) for name in (
                                    "canonical_source_version_pin_sha256",
                                    "canonical_root_registry_version",
                                    "canonical_root_registry_sha256",
                                    "declared_upstream_ids", "upstream_ids",
                                )
                            }
                            if pin_key in expected_pins and expected_pins[pin_key] != pin_fields:
                                raise ValueError("stored BTC valuation source pin evidence conflicts")
                            expected_pins[pin_key] = pin_fields
                            observation_fields = {
                                "source_id": source_id, "source_version": source_version,
                                "instrument": instrument, "event_time": event_time.isoformat(),
                                "price": format(price, "f"), "payload_sha256": payload_hash,
                            }
                            if event_key in expected_observations and expected_observations[event_key] != observation_fields:
                                raise ValueError("stored BTC valuation observation evidence conflicts")
                            expected_observations[event_key] = observation_fields
                    if not expected_pins or not expected_observations:
                        raise ValueError("stored BTC valuation contains no source evidence")
                    async with self.sessions() as evidence_session:
                        async with evidence_session.begin():
                            policy_pin = await BtcQuorumRiskPolicyStore.verify_policy_pin_in_session(
                                evidence_session,
                                snapshot_key=row.snapshot_key,
                                expected_policy_id=policy_ref["policy_id"],
                                expected_policy_version=policy_ref["policy_version"],
                                expected_policy_sha256=policy_ref["policy_sha256"],
                                deployment_environment=os.getenv("BTC_POLICY_DEPLOYMENT_ENV", ""),
                            )
                            if policy_pin is None:
                                raise ValueError("stored BTC valuation risk policy pin no longer verifies")
                            for (source_id, source_version), expected in expected_pins.items():
                                pin = await CanonicalRegistryStore.verify_source_version_pin_in_session(
                                    evidence_session, source_id=source_id, source_version=source_version,
                                )
                                if (
                                    pin is None
                                    or pin.get("pin_sha256") != expected.get("canonical_source_version_pin_sha256")
                                    or pin.get("registry_version") != expected.get("canonical_root_registry_version")
                                    or pin.get("registry_sha256") != expected.get("canonical_root_registry_sha256")
                                    or pin.get("declared_roots") != expected.get("declared_upstream_ids")
                                    or pin.get("canonical_roots") != expected.get("upstream_ids")
                                ):
                                    raise ValueError("stored BTC valuation source pin no longer verifies")
                            for event_key, expected in expected_observations.items():
                                observation = await MarketResearchStore.verify_spot_observation_in_session(
                                    evidence_session, event_key=event_key,
                                )
                                if observation is None or any(
                                    observation.get(field) != value for field, value in expected.items()
                                ):
                                    raise ValueError("stored BTC valuation raw source observation no longer verifies")
            peak = max(peak, equity)
            drawdown = (peak - equity) / peak * Decimal("100") if peak > 0 else Decimal("0")
            max_drawdown = max(max_drawdown, drawdown)
            points.append({
                "id": row.id, "snapshot_key": row.snapshot_key,
                "observed_at": _utc(row.observed_at).isoformat(),
                "base_currency": row.base_currency, "equity": str(equity),
                "cash_balance": str(cash_balance), "market_value": str(market_value),
                "unrealized_pnl": str(unrealized_pnl),
                "peak_equity": str(peak), "drawdown_pct": str(drawdown),
            })
        return {
            "strategy_id": strategy, "base_currency": portfolio.base_currency,
            "snapshot_count": len(points), "max_drawdown_pct": str(max_drawdown),
            "points": list(points), "live_execution_enabled": False,
        }

    async def record_paper_equity_snapshot(
        self,
        *,
        strategy_id: str,
        snapshot_key: str,
        valuation: dict[str, Any],
    ) -> dict[str, Any]:
        """Persist only complete, finite, identity-validated valuation snapshots.

        A repeated key with identical content is idempotent; changed content is rejected.
        Snapshots are append-only and never overwrite prior equity history.
        """
        strategy = str(strategy_id or "").strip()
        key = str(snapshot_key or "").strip()
        if not strategy or len(strategy) > 80 or not key or len(key) > 64:
            raise ValueError("strategy_id and snapshot_key must contain 1 to 64/80 characters")
        if valuation.get("status") != "complete" or valuation.get("base_currency") != "USD":
            raise ValueError("only complete USD paper valuations can be persisted")
        if valuation.get("live_execution_enabled") is not False:
            raise ValueError("paper valuation must explicitly keep live execution disabled")
        observed_at = _utc(datetime.fromisoformat(str(valuation["observed_at"]).replace("Z", "+00:00")))
        values = {}
        for field in ("equity_usd", "cash_balance_usd", "market_value_usd", "unrealized_pnl_usd"):
            amount = Decimal(str(valuation[field]))
            if not amount.is_finite():
                raise ValueError("paper equity snapshot amounts must be finite")
            if field in {"equity_usd", "cash_balance_usd", "market_value_usd"} and amount < 0:
                raise ValueError("paper equity and asset values cannot be negative")
            values[field] = amount
        if values["equity_usd"] != values["cash_balance_usd"] + values["market_value_usd"]:
            raise ValueError("equity must equal cash plus market value")
        payload = {
            "strategy_id": strategy,
            "snapshot_key": key,
            "observed_at": observed_at.isoformat(),
            **{name: self._paper_decimal_string(value) for name, value in values.items()},
            "valuation": valuation,
        }
        payload_hash = self._paper_event_hash(payload)
        async with self.sessions() as session:
            async with session.begin():
                existing = await session.scalar(
                    select(PaperEquitySnapshot).where(PaperEquitySnapshot.snapshot_key == key)
                )
                if existing is not None:
                    if existing.payload_hash != payload_hash:
                        raise ValueError("snapshot_key already exists with different content")
                    return {"id": existing.id, "snapshot_key": key, "replayed": True}
                if await session.get(PaperPortfolio, strategy) is None:
                    raise ValueError("paper portfolio does not exist")
                record = PaperEquitySnapshot(
                    snapshot_key=key,
                    strategy_id=strategy,
                    observed_at=observed_at,
                    equity_usd=values["equity_usd"],
                    cash_balance_usd=values["cash_balance_usd"],
                    market_value_usd=values["market_value_usd"],
                    unrealized_pnl_usd=values["unrealized_pnl_usd"],
                    payload_hash=payload_hash,
                    payload=payload,
                )
                session.add(record)
                await session.flush()
                return {"id": record.id, "snapshot_key": key, "replayed": False}

    async def get_paper_equity_history(
        self, strategy_id: str, *, limit: int = 500
    ) -> dict[str, Any] | None:
        """Return persisted equity curve and peak-to-trough drawdown statistics."""
        if not 1 <= limit <= 5000:
            raise ValueError("limit must be between 1 and 5000")
        strategy = str(strategy_id or "").strip()
        async with self.sessions() as session:
            if await session.get(PaperPortfolio, strategy) is None:
                return None
            # Select the newest bounded window, then restore chronological order
            # before calculating peak equity and drawdown.
            rows = list(await session.scalars(
                select(PaperEquitySnapshot)
                .where(PaperEquitySnapshot.strategy_id == strategy)
                .order_by(PaperEquitySnapshot.observed_at.desc(), PaperEquitySnapshot.id.desc())
                .limit(limit)
            ))
            rows.reverse()
        peak = Decimal("0")
        max_drawdown = Decimal("0")
        points = []
        for row in rows:
            equity = Decimal(row.equity_usd)
            peak = max(peak, equity)
            drawdown = (peak - equity) / peak * Decimal("100") if peak > 0 else Decimal("0")
            max_drawdown = max(max_drawdown, drawdown)
            points.append({
                "id": row.id,
                "snapshot_key": row.snapshot_key,
                "observed_at": _utc(row.observed_at).isoformat(),
                "equity_usd": str(equity),
                "cash_balance_usd": str(row.cash_balance_usd),
                "market_value_usd": str(row.market_value_usd),
                "unrealized_pnl_usd": str(row.unrealized_pnl_usd),
                "peak_equity_usd": str(peak),
                "drawdown_pct": str(drawdown),
            })
        return {
            "strategy_id": strategy,
            "snapshot_count": len(points),
            "max_drawdown_pct": str(max_drawdown),
            "points": points,
            "live_execution_enabled": False,
        }

    async def get_paper_portfolios(self, *, limit: int = 100) -> list[dict[str, Any]]:
        if not 1 <= limit <= 500:
            raise ValueError("limit must be between 1 and 500")
        async with self.sessions() as session:
            rows = await session.scalars(
                select(PaperPortfolio)
                .order_by(PaperPortfolio.created_at.desc(), PaperPortfolio.strategy_id.asc())
                .limit(limit)
            )
            return [
                {
                    "strategy_id": item.strategy_id,
                    "base_currency": item.base_currency,
                    "initial_cash": str(item.initial_cash),
                    "cash_balance": str(item.cash_balance),
                    "status": item.status,
                    "created_at": _utc(item.created_at).isoformat(),
                    "updated_at": _utc(item.updated_at).isoformat(),
                    "live_execution_enabled": False,
                }
                for item in rows
            ]

