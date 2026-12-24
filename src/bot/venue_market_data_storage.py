"""Provider-neutral append-only Spot market-data evidence tables.

These tables define storage only. Provider-specific validation and collector
eligibility remain explicit gates in their respective adapters/services.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, DateTime, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from bot.storage import Base


class VenueSpotL2Evidence(Base):
    """One immutable, venue-scoped checkpoint in an L2 evidence chain."""

    __tablename__ = "venue_spot_l2_evidence"
    __table_args__ = (
        UniqueConstraint(
            "provider_id", "instrument", "evidence_sha256",
            name="uq_venue_spot_l2_provider_instrument_evidence",
        ),
        Index(
            "ix_venue_spot_l2_provider_instrument_event",
            "provider_id", "instrument", "event_time",
        ),
        Index("ix_venue_spot_l2_instrument_persisted", "instrument", "persisted_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider_id: Mapped[str] = mapped_column(String(40), nullable=False)
    source_id: Mapped[str] = mapped_column(String(80), nullable=False)
    instrument: Mapped[str] = mapped_column(String(40), nullable=False)
    base_asset: Mapped[str] = mapped_column(String(20), nullable=False)
    quote_asset: Mapped[str] = mapped_column(String(20), nullable=False)
    market_type: Mapped[str] = mapped_column(String(20), nullable=False)
    endpoint_id: Mapped[str] = mapped_column(String(160), nullable=False)
    upstream_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    sequence_semantics: Mapped[str] = mapped_column(String(120), nullable=False)
    sequence_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sequence_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    snapshot_received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    persisted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    snapshot_payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    normalized_book_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_evidence_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    evidence_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    evidence_hash_semantics: Mapped[str] = mapped_column(String(120), nullable=False)
    applied_event_count: Mapped[int] = mapped_column(Integer, nullable=False)
    observation_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


class VenueSpotTradeEvidence(Base):
    """Immutable venue-scoped Spot trade; venue IDs are never globally assumed."""

    __tablename__ = "venue_spot_trade_evidence"
    __table_args__ = (
        UniqueConstraint(
            "provider_id", "instrument", "market_type", "venue_trade_id",
            name="uq_venue_spot_trade_provider_instrument_id",
        ),
        Index(
            "ix_venue_spot_trade_provider_instrument_event",
            "provider_id", "instrument", "event_time",
        ),
        Index("ix_venue_spot_trade_instrument_persisted", "instrument", "persisted_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider_id: Mapped[str] = mapped_column(String(40), nullable=False)
    source_id: Mapped[str] = mapped_column(String(80), nullable=False)
    instrument: Mapped[str] = mapped_column(String(40), nullable=False)
    base_asset: Mapped[str] = mapped_column(String(20), nullable=False)
    quote_asset: Mapped[str] = mapped_column(String(20), nullable=False)
    market_type: Mapped[str] = mapped_column(String(20), nullable=False)
    endpoint_id: Mapped[str] = mapped_column(String(160), nullable=False)
    upstream_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    venue_trade_id: Mapped[str] = mapped_column(String(160), nullable=False)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    persisted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    side: Mapped[str] = mapped_column(String(8), nullable=False)
    price: Mapped[str] = mapped_column(String(80), nullable=False)
    base_quantity: Mapped[str] = mapped_column(String(80), nullable=False)
    quote_quantity: Mapped[str | None] = mapped_column(String(80), nullable=True)
    raw_payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    normalized_payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    trade_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


class VenueSpotStreamCheckpoint(Base):
    """Immutable provider-native stream heartbeat/cursor checkpoint."""

    __tablename__ = "venue_spot_stream_checkpoint"
    __table_args__ = (
        UniqueConstraint(
            "provider_id", "instrument", "market_type", "sequence",
            name="uq_venue_spot_stream_checkpoint_sequence",
        ),
        Index(
            "ix_venue_spot_stream_checkpoint_latest",
            "provider_id", "instrument", "received_at",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    provider_id: Mapped[str] = mapped_column(String(40), nullable=False)
    instrument: Mapped[str] = mapped_column(String(40), nullable=False)
    market_type: Mapped[str] = mapped_column(String(20), nullable=False)
    endpoint_id: Mapped[str] = mapped_column(String(160), nullable=False)
    sequence: Mapped[int] = mapped_column(BigInteger, nullable=False)
    last_trade_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    observed_trade_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    cursor_confirmed: Mapped[bool] = mapped_column(nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    persisted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    raw_payload_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    previous_evidence_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True)
    evidence_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    heartbeat_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
