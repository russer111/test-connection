"""Append-only research evidence storage; no collectors or trading runtime are started here."""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKeyConstraint, Integer, JSON, Numeric,
    String, Text, UniqueConstraint, func, select,
)
from sqlalchemy import ForeignKey
from sqlalchemy.orm import Mapped, mapped_column

from bot.storage import Base


def _aware_utc(value: datetime, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    return value.astimezone(UTC)


def _stored_utc(value: datetime, field: str) -> datetime:
    """Normalize DB-returned timestamps; SQLite drops timezone metadata on storage.

    Writes are validated and normalized to UTC before persistence, so a naive
    SQLite round-trip is interpreted as UTC. Other malformed values fail closed.
    """
    if not isinstance(value, datetime):
        raise ValueError(f"{field} must be a datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _json_text(value: Any) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("value must contain only finite JSON-compatible data") from exc


def _json_copy(value: Any) -> Any:
    return json.loads(_json_text(value))


def _digest(value: Any) -> str:
    return hashlib.sha256(_json_text(value).encode("utf-8")).hexdigest()


def _decimal(value: Any, field: str, *, positive: bool = False) -> Decimal:
    try:
        result = Decimal(str(value))
    except Exception as exc:
        raise ValueError(f"{field} must be a finite decimal") from exc
    if not result.is_finite() or (positive and result <= 0):
        raise ValueError(f"{field} must be a {'positive ' if positive else ''}finite decimal")
    return result


def _source_version_payload(source: Any) -> dict[str, Any]:
    """Rebuild the exact canonical payload protected by a source-version hash."""
    return {
        "source_id": source.source_id,
        "version": source.version,
        "provider_id": source.provider_id,
        "market_type": source.market_type,
        "upstream_ids": sorted(str(item).strip().lower() for item in source.upstream_ids),
        "instrument_scope": sorted(str(item).strip().upper() for item in source.instrument_scope),
        "endpoint": source.endpoint,
        "methodology_url": source.methodology_url,
        "terms_url": source.terms_url,
        "licence_class": source.licence_class,
        "declared_at": _stored_utc(source.declared_at, "declared_at").isoformat(),
        "details": _json_copy(source.details),
    }


def _spot_observation_integrity_valid(observation: Any) -> bool:
    """Verify raw payload digest and deterministic observation identity."""
    try:
        instrument = str(observation.instrument).strip().upper()
        parts = instrument.split("/")
        if (
            len(parts) != 2 or not all(parts)
            or observation.market_type != "spot"
            or observation.base_asset != parts[0]
            or observation.quote_asset != parts[1]
        ):
            return False
        raw_payload = _json_copy(observation.raw_payload)
        if not isinstance(raw_payload, (dict, list)):
            return False
        payload_hash = _digest(raw_payload)
        price_exact = str(observation.price_exact)
        _decimal(price_exact, "price_exact", positive=True)
        # Numeric is a query-friendly mirror with fixed scale; price_exact is
        # the authoritative lossless value included in the observation identity.
        _decimal(observation.price, "price", positive=True)
        if payload_hash != observation.payload_hash:
            return False
        if type(observation.source_version) is not int or observation.source_version < 1:
            return False
        if type(observation.revision) is not int or observation.revision < 0:
            return False
        identity = {
            "source_id": observation.source_id,
            "source_version": observation.source_version,
            "instrument": instrument,
            "market_type": "spot",
            "event_time": _stored_utc(observation.event_time, "event_time").isoformat(),
            "sequence_id": observation.sequence_id,
            "trade_id": observation.trade_id,
            "revision": observation.revision,
            "price_exact": price_exact,
            "payload_hash": payload_hash,
        }
        return _digest(identity) == observation.event_key
    except (AttributeError, TypeError, ValueError, ArithmeticError):
        return False


class MarketSourceVersion(Base):
    """Immutable version of a source's declared lineage and access conditions."""
    __tablename__ = "market_source_versions"
    __table_args__ = (
        UniqueConstraint("source_id", "version", name="uq_market_source_versions_source_version"),
        UniqueConstraint("source_id", "entry_hash", name="uq_market_source_versions_source_hash"),
        CheckConstraint("version >= 1", name="ck_market_source_versions_positive_version"),
        CheckConstraint("market_type = 'spot'", name="ck_market_source_versions_spot_only"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    provider_id: Mapped[str] = mapped_column(String(120), nullable=False)
    market_type: Mapped[str] = mapped_column(String(24), nullable=False)
    upstream_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    instrument_scope: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    endpoint: Mapped[str] = mapped_column(String(2048), nullable=False)
    methodology_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    terms_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    licence_class: Mapped[str] = mapped_column(String(40), nullable=False)
    declared_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    entry_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class RawSpotObservation(Base):
    """Append-only raw public spot observation with a deterministic idempotency key."""
    __tablename__ = "raw_spot_observations"
    __table_args__ = (
        UniqueConstraint("event_key", name="uq_raw_spot_observations_event_key"),
        ForeignKeyConstraint(
            ["source_id", "source_version"],
            ["market_source_versions.source_id", "market_source_versions.version"],
            ondelete="RESTRICT",
            name="fk_raw_spot_observations_source_version",
        ),
        CheckConstraint("market_type = 'spot'", name="ck_raw_spot_observations_spot_only"),
        CheckConstraint("price > 0", name="ck_raw_spot_observations_positive_price"),
        CheckConstraint("revision >= 0", name="ck_raw_spot_observations_nonnegative_revision"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_key: Mapped[str] = mapped_column(String(64), nullable=False)
    source_id: Mapped[str] = mapped_column(String(100), nullable=False)
    source_version: Mapped[int] = mapped_column(Integer, nullable=False)
    instrument: Mapped[str] = mapped_column(String(40), nullable=False)
    market_type: Mapped[str] = mapped_column(String(24), nullable=False)
    base_asset: Mapped[str] = mapped_column(String(20), nullable=False)
    quote_asset: Mapped[str] = mapped_column(String(20), nullable=False)
    event_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    persisted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(38, 18), nullable=False)
    price_exact: Mapped[str] = mapped_column(String(80), nullable=False)
    sequence_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    trade_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_payload: Mapped[Any] = mapped_column(JSON, nullable=False)


class MarketCollectionAttempt(Base):
    """Append-only record of one source request/collection attempt, including failures."""
    __tablename__ = "market_collection_attempts"
    __table_args__ = (
        UniqueConstraint("attempt_key", name="uq_market_collection_attempts_attempt_key"),
        ForeignKeyConstraint(
            ["source_id", "source_version"],
            ["market_source_versions.source_id", "market_source_versions.version"],
            ondelete="RESTRICT",
            name="fk_market_collection_attempts_source_version",
        ),
        CheckConstraint(
            "status IN ('success', 'partial', 'error', 'timeout', 'skipped')",
            name="ck_market_collection_attempts_status",
        ),
        CheckConstraint("received_items >= 0", name="ck_market_collection_attempts_items_nonnegative"),
        CheckConstraint("gap_count >= 0", name="ck_market_collection_attempts_gaps_nonnegative"),
        CheckConstraint("reconnect_count >= 0", name="ck_market_collection_attempts_reconnects_nonnegative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    attempt_key: Mapped[str] = mapped_column(String(64), nullable=False)
    attempt_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    source_id: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    source_version: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    request_started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    completed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    request_window_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    request_window_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    received_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gap_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    reconnect_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


class MarketAnomalyEvent(Base):
    """Immutable anomaly observation; it records an indicator, not proven misconduct."""
    __tablename__ = "market_anomaly_events"
    __table_args__ = (
        UniqueConstraint("event_key", name="uq_market_anomaly_events_event_key"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_key: Mapped[str] = mapped_column(String(64), nullable=False)
    anomaly_type: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    instrument: Mapped[str] = mapped_column(String(40), nullable=True, index=True)
    source_ids: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    evidence_refs: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)


class MarketAnomalyReview(Base):
    """Append-only human/research review of an anomaly; prior verdicts are retained."""
    __tablename__ = "market_anomaly_reviews"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    anomaly_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("market_anomaly_events.id", ondelete="RESTRICT"),
        nullable=False, index=True,
    )
    verdict: Mapped[str] = mapped_column(String(20), nullable=False)
    reviewed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    reviewer: Mapped[str] = mapped_column(String(80), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_refs: Mapped[list[str]] = mapped_column(JSON, nullable=False)


class ResearchEvidenceRecord(Base):
    """Versioned research claim with sources, counterarguments and explicit status."""
    __tablename__ = "research_evidence_records"
    __table_args__ = (
        UniqueConstraint("record_key", "version", name="uq_research_evidence_record_version"),
        CheckConstraint("version >= 1", name="ck_research_evidence_positive_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    record_key: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    topic: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    claim: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_grade: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(String(24), nullable=False)
    conclusion: Mapped[str] = mapped_column(Text, nullable=False)
    source_refs: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    counterarguments: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    entry_hash: Mapped[str] = mapped_column(String(64), nullable=False)


class MarketResearchStore:
    """Persistence facade using the existing MarketStore async session factory."""

    def __init__(self, sessions: Any) -> None:
        self.sessions = sessions

    async def record_source_version(
        self, *, source_id: str, version: int, provider_id: str, upstream_ids: list[str],
        instrument_scope: list[str], endpoint: str, licence_class: str,
        declared_at: datetime, methodology_url: str | None = None,
        terms_url: str | None = None, details: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        source_id = str(source_id).strip()
        provider_id = str(provider_id).strip()
        endpoint = str(endpoint).strip()
        licence_class = str(licence_class).strip()
        if not source_id or len(source_id) > 100 or not provider_id or len(provider_id) > 120:
            raise ValueError("source_id/provider_id is missing or too long")
        if type(version) is not int or version < 1:
            raise ValueError("version must be a positive integer")
        if not endpoint.startswith(("https://", "wss://")) or not licence_class:
            raise ValueError("endpoint must be HTTPS/WSS and licence_class must be explicit")
        for url in (methodology_url, terms_url):
            if url is not None and not url.startswith("https://"):
                raise ValueError("methodology and terms references must use HTTPS")
        roots = sorted(set(str(item).strip().lower() for item in upstream_ids if str(item).strip()))
        scope = sorted(set(str(item).strip().upper() for item in instrument_scope if str(item).strip()))
        if not roots or not scope or any("/" not in item for item in scope):
            raise ValueError("known upstream lineage and BASE/QUOTE instrument scope are required")
        declared = _aware_utc(declared_at, "declared_at")
        safe_details = _json_copy(details or {})
        payload = {
            "source_id": source_id, "version": version, "provider_id": provider_id,
            "market_type": "spot", "upstream_ids": roots, "instrument_scope": scope,
            "endpoint": endpoint, "methodology_url": methodology_url, "terms_url": terms_url,
            "licence_class": licence_class, "declared_at": declared.isoformat(), "details": safe_details,
        }
        entry_hash = _digest(payload)
        async with self.sessions() as session:
            async with session.begin():
                existing = await session.scalar(select(MarketSourceVersion).where(
                    MarketSourceVersion.source_id == source_id,
                    MarketSourceVersion.version == version,
                ))
                if existing is not None:
                    if existing.entry_hash != entry_hash:
                        raise ValueError("source version already exists with different content")
                    return {"source_id": source_id, "version": version, "entry_hash": entry_hash, "replayed": True}
                row = MarketSourceVersion(
                    **{k: v for k, v in payload.items() if k != "declared_at"},
                    declared_at=declared, entry_hash=entry_hash,
                )
                session.add(row)
                await session.flush()
                return {"source_id": source_id, "version": version, "entry_hash": entry_hash, "replayed": False}

    async def append_spot_observation(
        self, *, source_id: str, source_version: int, instrument: str,
        event_time: datetime, received_at: datetime, price: Any,
        raw_payload: dict[str, Any] | list[Any], sequence_id: str | None = None,
        trade_id: str | None = None, revision: int = 0,
    ) -> dict[str, Any]:
        source_id = str(source_id).strip()
        instrument = str(instrument).strip().upper()
        parts = instrument.split("/")
        if len(parts) != 2 or not all(parts) or any(len(part) > 20 for part in parts):
            raise ValueError("instrument must be BASE/QUOTE")
        if type(source_version) is not int or source_version < 1 or type(revision) is not int or revision < 0:
            raise ValueError("source_version/revision is invalid")
        event = _aware_utc(event_time, "event_time")
        received = _aware_utc(received_at, "received_at")
        amount = _decimal(price, "price", positive=True)
        if not isinstance(raw_payload, (dict, list)):
            raise ValueError("raw_payload must be a JSON object or array")
        safe_payload = _json_copy(raw_payload)
        payload_hash = _digest(safe_payload)
        identity = {
            "source_id": source_id, "source_version": source_version, "instrument": instrument,
            "market_type": "spot", "event_time": event.isoformat(), "sequence_id": sequence_id,
            "trade_id": trade_id, "revision": revision, "price_exact": format(amount, "f"),
            "payload_hash": payload_hash,
        }
        event_key = _digest(identity)
        async with self.sessions() as session:
            async with session.begin():
                source = await session.scalar(select(MarketSourceVersion).where(
                    MarketSourceVersion.source_id == source_id,
                    MarketSourceVersion.version == source_version,
                ))
                if source is None:
                    raise ValueError("observation source version is not registered")
                if instrument not in source.instrument_scope:
                    raise ValueError("instrument is outside the registered source scope")
                existing = await session.scalar(select(RawSpotObservation).where(
                    RawSpotObservation.event_key == event_key
                ))
                if existing is not None:
                    return {"id": existing.id, "event_key": event_key, "payload_hash": payload_hash, "replayed": True}
                row = RawSpotObservation(
                    event_key=event_key, source_id=source_id, source_version=source_version,
                    instrument=instrument, market_type="spot", base_asset=parts[0], quote_asset=parts[1],
                    event_time=event, received_at=received, persisted_at=datetime.now(UTC),
                    price=amount, price_exact=format(amount, "f"), sequence_id=sequence_id, trade_id=trade_id, revision=revision,
                    payload_hash=payload_hash, raw_payload=safe_payload,
                )
                session.add(row)
                await session.flush()
                return {"id": row.id, "event_key": event_key, "payload_hash": payload_hash, "replayed": False}

    async def get_recent_spot_observations(
        self, instruments: list[str], *, since: datetime, limit: int = 1000,
    ) -> list[dict[str, Any]]:
        """Read bounded raw spot evidence with its immutable source-version lineage.

        Results are ordered oldest-first within the selected newest window. The
        method never promotes provider labels to independent sources; callers
        must assess the returned upstream_ids before using a quorum.
        """
        normalized = sorted(set(str(item).strip().upper() for item in instruments if str(item).strip()))
        if not normalized or any(
            len(item.split("/")) != 2 or not all(item.split("/")) for item in normalized
        ):
            raise ValueError("instruments must contain BASE/QUOTE pairs")
        if type(limit) is not int or not 1 <= limit <= 10000:
            raise ValueError("limit must be between 1 and 10000")
        cutoff = _aware_utc(since, "since")
        async with self.sessions() as session:
            rows = (await session.execute(
                select(RawSpotObservation, MarketSourceVersion)
                .join(
                    MarketSourceVersion,
                    (MarketSourceVersion.source_id == RawSpotObservation.source_id)
                    & (MarketSourceVersion.version == RawSpotObservation.source_version),
                )
                .where(
                    RawSpotObservation.instrument.in_(normalized),
                    RawSpotObservation.market_type == "spot",
                    RawSpotObservation.event_time >= cutoff,
                )
                .order_by(RawSpotObservation.event_time.desc(), RawSpotObservation.id.desc())
                .limit(limit)
            )).all()
        results: list[dict[str, Any]] = []
        for observation, source in reversed(rows):
            # The stored entry hash is an integrity check, not proof that the
            # original provider declaration was truthful. It does detect
            # later edits to lineage metadata before it can affect quorum.
            lineage_integrity_valid = _digest(_source_version_payload(source)) == source.entry_hash
            observation_integrity_valid = _spot_observation_integrity_valid(observation)
            results.append({
                "id": observation.id,
                "event_key": observation.event_key,
                "source_id": observation.source_id,
                "source_version": observation.source_version,
                "provider_id": source.provider_id,
                "lineage_integrity_valid": lineage_integrity_valid,
                "observation_integrity_valid": observation_integrity_valid,
                "source_entry_hash": source.entry_hash,
                "instrument": observation.instrument,
                "market_type": observation.market_type,
                "base_asset": observation.base_asset,
                "quote_asset": observation.quote_asset,
                "event_time": _stored_utc(observation.event_time, "event_time"),
                "received_at": _stored_utc(observation.received_at, "received_at"),
                "persisted_at": _stored_utc(observation.persisted_at, "persisted_at"),
                "price": observation.price_exact,
                "upstream_ids": list(source.upstream_ids),
                "instrument_scope": list(source.instrument_scope),
                "endpoint": source.endpoint,
                "licence_class": source.licence_class,
                "payload_hash": observation.payload_hash,
                "raw_payload": _json_copy(observation.raw_payload),
                "sequence_id": observation.sequence_id,
                "trade_id": observation.trade_id,
                "revision": observation.revision,
            })
        return results

    @staticmethod
    async def verify_spot_observation_in_session(
        session: Any, *, event_key: str,
    ) -> dict[str, Any] | None:
        """Lock and re-verify one raw spot observation in its caller's transaction."""
        key = str(event_key or "").strip()
        if len(key) != 64 or any(char not in "0123456789abcdef" for char in key):
            return None
        observation = await session.scalar(
            select(RawSpotObservation)
            .where(RawSpotObservation.event_key == key)
            .with_for_update()
        )
        if observation is None or not _spot_observation_integrity_valid(observation):
            return None
        return {
            "event_key": observation.event_key,
            "source_id": observation.source_id,
            "source_version": observation.source_version,
            "instrument": observation.instrument,
            "event_time": _stored_utc(observation.event_time, "event_time").isoformat(),
            "price": str(observation.price_exact),
            "payload_sha256": observation.payload_hash,
        }

    async def record_collection_attempt(
        self, *, source_id: str, source_version: int, status: str,
        request_started_at: datetime, completed_at: datetime,
        received_items: int = 0, gap_count: int = 0, reconnect_count: int = 0,
        request_window_start: datetime | None = None,
        request_window_end: datetime | None = None,
        http_status: int | None = None, error_code: str | None = None,
        details: dict[str, Any] | None = None, attempt_key: str | None = None,
    ) -> dict[str, Any]:
        """Persist one attempt regardless of outcome; never infer uptime from observations alone."""
        source_id = str(source_id).strip()
        status = str(status).strip().lower()
        if not source_id or type(source_version) is not int or source_version < 1:
            raise ValueError("registered source identity is required")
        if status not in {"success", "partial", "error", "timeout", "skipped"}:
            raise ValueError("invalid collection attempt status")
        for name, value in (("received_items", received_items), ("gap_count", gap_count), ("reconnect_count", reconnect_count)):
            if type(value) is not int or value < 0:
                raise ValueError(f"{name} must be a non-negative integer")
        if http_status is not None and (type(http_status) is not int or not 100 <= http_status <= 599):
            raise ValueError("http_status must be a valid HTTP status")
        started = _aware_utc(request_started_at, "request_started_at")
        completed = _aware_utc(completed_at, "completed_at")
        if completed < started:
            raise ValueError("completed_at cannot precede request_started_at")
        window_start = _aware_utc(request_window_start, "request_window_start") if request_window_start else None
        window_end = _aware_utc(request_window_end, "request_window_end") if request_window_end else None
        if (window_start is None) != (window_end is None) or (window_start and window_end and window_end < window_start):
            raise ValueError("request window must have ordered start and end timestamps")
        safe_details = _json_copy(details or {})
        identity = {
            "source_id": source_id, "source_version": source_version, "status": status,
            "request_started_at": started.isoformat(), "completed_at": completed.isoformat(),
            "request_window_start": window_start.isoformat() if window_start else None,
            "request_window_end": window_end.isoformat() if window_end else None,
            "received_items": received_items, "gap_count": gap_count,
            "reconnect_count": reconnect_count, "http_status": http_status,
            "error_code": str(error_code).strip() if error_code else None,
            "details": safe_details,
        }
        attempt_hash = _digest(identity)
        key = str(attempt_key).strip() if attempt_key is not None else attempt_hash
        if not key or len(key) > 64:
            raise ValueError("attempt_key must contain 1 to 64 characters")
        async with self.sessions() as session:
            async with session.begin():
                source = await session.scalar(select(MarketSourceVersion).where(
                    MarketSourceVersion.source_id == source_id,
                    MarketSourceVersion.version == source_version,
                ))
                if source is None:
                    raise ValueError("collection attempt source version is not registered")
                existing = await session.scalar(select(MarketCollectionAttempt).where(
                    MarketCollectionAttempt.attempt_key == key
                ))
                if existing is not None:
                    if existing.source_id != source_id or existing.source_version != source_version:
                        raise ValueError("attempt_key already belongs to another source")
                    if existing.attempt_hash != attempt_hash:
                        raise ValueError("attempt_key already exists with different attempt content")
                    return {"id": existing.id, "attempt_key": key, "replayed": True}
                row = MarketCollectionAttempt(
                    attempt_key=key, attempt_hash=attempt_hash,
                    source_id=source_id, source_version=source_version,
                    status=status, request_started_at=started, completed_at=completed,
                    request_window_start=window_start, request_window_end=window_end,
                    received_items=received_items, gap_count=gap_count,
                    reconnect_count=reconnect_count, http_status=http_status,
                    error_code=identity["error_code"], details=safe_details,
                )
                session.add(row)
                await session.flush()
                return {"id": row.id, "attempt_key": key, "replayed": False}

    async def get_collection_statistics(
        self, source_id: str, *, since: datetime | None = None, sample_limit: int = 10000,
    ) -> dict[str, Any]:
        """Return attempt-based health metrics; bounded samples are labelled explicitly."""
        if type(sample_limit) is not int or not 1 <= sample_limit <= 10000:
            raise ValueError("sample_limit must be an integer between 1 and 10000")
        conditions = [MarketCollectionAttempt.source_id == source_id]
        if since is not None:
            conditions.append(MarketCollectionAttempt.request_started_at >= _aware_utc(since, "since"))
        async with self.sessions() as session:
            count = await session.scalar(
                select(func.count(MarketCollectionAttempt.id)).where(*conditions)
            ) or 0
            result = await session.execute(
                select(
                    MarketCollectionAttempt.status, MarketCollectionAttempt.request_started_at,
                    MarketCollectionAttempt.completed_at, MarketCollectionAttempt.received_items,
                    MarketCollectionAttempt.gap_count, MarketCollectionAttempt.reconnect_count,
                ).where(*conditions)
                .order_by(MarketCollectionAttempt.request_started_at.desc(), MarketCollectionAttempt.id.desc())
                .limit(sample_limit)
            )
            rows = list(result.all())
        durations = sorted(
            Decimal(str((completed - started).total_seconds())) * Decimal("1000")
            for _, started, completed, _, _, _ in rows
        )
        p95 = durations[max(0, (len(durations) * 95 + 99) // 100 - 1)] if durations else None
        status_counts = {name: sum(1 for row in rows if row[0] == name)
                         for name in ("success", "partial", "error", "timeout", "skipped")}
        return {
            "source_id": source_id, "attempt_count": int(count), "sample_size": len(rows),
            "sample_limit": sample_limit, "status_counts": status_counts,
            "received_items": sum(row[3] for row in rows),
            "gap_count": sum(row[4] for row in rows),
            "reconnect_count": sum(row[5] for row in rows),
            "empty_success_count": sum(1 for row in rows if row[0] == "success" and row[3] == 0),
            "average_duration_ms": str(sum(durations, Decimal("0")) / len(durations)) if durations else None,
            "p95_duration_ms": str(p95) if p95 is not None else None,
            "sample_is_bounded": count > len(rows),
            "live_execution_enabled": False,
        }

    async def append_anomaly(
        self, *, anomaly_type: str, severity: str, observed_at: datetime,
        source_ids: list[str], evidence_refs: list[str], metrics: dict[str, Any],
        description: str, instrument: str | None = None,
    ) -> dict[str, Any]:
        anomaly_type = str(anomaly_type).strip()
        severity = str(severity).strip().lower()
        if not anomaly_type or severity not in {"info", "low", "medium", "high", "critical"}:
            raise ValueError("anomaly_type and a recognized severity are required")
        observed = _aware_utc(observed_at, "observed_at")
        sources = sorted(set(str(item).strip() for item in source_ids if str(item).strip()))
        refs = sorted(set(str(item).strip() for item in evidence_refs if str(item).strip()))
        safe_metrics = _json_copy(metrics)
        if not sources or not refs:
            raise ValueError("anomaly must link source IDs and evidence references")
        normalized_instrument = instrument.strip().upper() if instrument else None
        payload = {
            "anomaly_type": anomaly_type, "severity": severity, "observed_at": observed.isoformat(),
            "source_ids": sources, "evidence_refs": refs, "metrics": safe_metrics,
            "description": str(description).strip(), "instrument": normalized_instrument,
        }
        if not payload["description"]:
            raise ValueError("description is required")
        event_key = _digest(payload)
        async with self.sessions() as session:
            async with session.begin():
                existing = await session.scalar(select(MarketAnomalyEvent).where(
                    MarketAnomalyEvent.event_key == event_key
                ))
                if existing is not None:
                    return {"id": existing.id, "event_key": event_key, "replayed": True}
                row = MarketAnomalyEvent(
                    event_key=event_key, anomaly_type=anomaly_type, severity=severity,
                    observed_at=observed, instrument=normalized_instrument, source_ids=sources,
                    evidence_refs=refs, metrics=safe_metrics, description=payload["description"],
                )
                session.add(row)
                await session.flush()
                return {"id": row.id, "event_key": event_key, "replayed": False}

    async def review_anomaly(
        self, *, anomaly_id: int, verdict: str, reviewer: str,
        rationale: str, reviewed_at: datetime, evidence_refs: list[str],
    ) -> int:
        verdict = str(verdict).strip().lower()
        reviewer = str(reviewer).strip()
        rationale = str(rationale).strip()
        if verdict not in {"confirmed", "rejected", "inconclusive"} or not reviewer or not rationale:
            raise ValueError("review requires a valid verdict, reviewer and rationale")
        reviewed = _aware_utc(reviewed_at, "reviewed_at")
        refs = sorted(set(str(item).strip() for item in evidence_refs if str(item).strip()))
        async with self.sessions() as session:
            async with session.begin():
                if await session.get(MarketAnomalyEvent, anomaly_id) is None:
                    raise ValueError("anomaly does not exist")
                row = MarketAnomalyReview(
                    anomaly_id=anomaly_id, verdict=verdict, reviewer=reviewer,
                    rationale=rationale, reviewed_at=reviewed, evidence_refs=refs,
                )
                session.add(row)
                await session.flush()
                return row.id

    async def record_research_entry(
        self, *, record_key: str, version: int, topic: str, claim: str,
        evidence_grade: str, status: str, conclusion: str, source_refs: list[str],
        counterarguments: list[str], created_at: datetime,
    ) -> dict[str, Any]:
        record_key, topic, claim = str(record_key).strip(), str(topic).strip(), str(claim).strip()
        evidence_grade = str(evidence_grade).strip()
        evidence_grade = "unknown" if evidence_grade.lower() == "unknown" else evidence_grade.upper()
        status = str(status).strip().lower()
        if not record_key or not topic or not claim or type(version) is not int or version < 1:
            raise ValueError("research identity, claim and positive version are required")
        if evidence_grade not in {"A", "B", "C", "D", "unknown"}:
            raise ValueError("evidence_grade must be A/B/C/D/unknown")
        if status not in {"hypothesis", "supported", "refuted", "inconclusive", "deprecated"}:
            raise ValueError("invalid research status")
        created = _aware_utc(created_at, "created_at")
        sources = sorted(set(str(item).strip() for item in source_refs if str(item).strip()))
        counter = [str(item).strip() for item in counterarguments if str(item).strip()]
        if not sources or not str(conclusion).strip():
            raise ValueError("research entries require source references and a conclusion")
        payload = {
            "record_key": record_key, "version": version, "topic": topic, "claim": claim,
            "evidence_grade": evidence_grade, "status": status, "conclusion": str(conclusion).strip(),
            "source_refs": sources, "counterarguments": counter, "created_at": created.isoformat(),
        }
        entry_hash = _digest(payload)
        async with self.sessions() as session:
            async with session.begin():
                existing = await session.scalar(select(ResearchEvidenceRecord).where(
                    ResearchEvidenceRecord.record_key == record_key,
                    ResearchEvidenceRecord.version == version,
                ))
                if existing is not None:
                    if existing.entry_hash != entry_hash:
                        raise ValueError("research version already exists with different content")
                    return {"record_key": record_key, "version": version, "replayed": True}
                row = ResearchEvidenceRecord(
                    **{k: v for k, v in payload.items() if k != "created_at"},
                    created_at=created, entry_hash=entry_hash,
                )
                session.add(row)
                await session.flush()
                return {"record_key": record_key, "version": version, "entry_hash": entry_hash, "replayed": False}

    async def get_source_statistics(
        self, source_id: str, *, since: datetime | None = None, sample_limit: int = 10000,
    ) -> dict[str, Any]:
        if type(sample_limit) is not int or not 1 <= sample_limit <= 10000:
            raise ValueError("sample_limit must be an integer between 1 and 10000")
        conditions = [RawSpotObservation.source_id == source_id]
        if since is not None:
            conditions.append(RawSpotObservation.event_time >= _aware_utc(since, "since"))
        async with self.sessions() as session:
            count = await session.scalar(
                select(func.count(RawSpotObservation.id)).where(*conditions)
            ) or 0
            result = await session.execute(
                select(RawSpotObservation.event_time, RawSpotObservation.received_at)
                .where(*conditions)
                .order_by(RawSpotObservation.received_at.desc(), RawSpotObservation.id.desc())
                .limit(sample_limit)
            )
            rows = list(result.all())
        latencies = sorted(
            Decimal(str((received - event).total_seconds())) * Decimal("1000")
            for event, received in rows
        )
        avg = sum(latencies, Decimal("0")) / len(latencies) if latencies else None
        p95 = latencies[min(len(latencies) - 1, int((len(latencies) - 1) * 0.95))] if latencies else None
        return {
            "source_id": source_id, "observation_count": int(count),
            "sample_size": len(latencies), "sample_limit": sample_limit,
            "average_receive_latency_ms": str(avg) if avg is not None else None,
            "p95_receive_latency_ms": str(p95) if p95 is not None else None,
            "negative_latency_count": sum(1 for value in latencies if value < 0),
            "latency_sample_is_bounded": count > len(latencies),
            "live_execution_enabled": False,
        }
