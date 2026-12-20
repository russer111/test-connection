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
    sequence_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    trade_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    raw_payload: Mapped[Any] = mapped_column(JSON, nullable=False)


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
            "trade_id": trade_id, "revision": revision, "payload_hash": payload_hash,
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
                    price=amount, sequence_id=sequence_id, trade_id=trade_id, revision=revision,
                    payload_hash=payload_hash, raw_payload=safe_payload,
                )
                session.add(row)
                await session.flush()
                return {"id": row.id, "event_key": event_key, "payload_hash": payload_hash, "replayed": False}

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
        evidence_grade = str(evidence_grade).strip()\n        evidence_grade = "unknown" if evidence_grade.lower() == "unknown" else evidence_grade.upper()\n        status = str(status).strip().lower()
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
        if not 1 <= sample_limit <= 10000:
            raise ValueError("sample_limit must be between 1 and 10000")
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
