"""Append-only persistence for canonical lineage registry snapshots and source pins."""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKeyConstraint, Integer, JSON, String,
    UniqueConstraint, select,
)
from sqlalchemy.orm import Mapped, mapped_column

from bot.storage import Base
from bot.market_research_storage import MarketSourceVersion, _digest, _source_version_payload
from bot.canonical_source_registry import (
    CanonicalRootAlias, CanonicalRootRegistry, SourceVersionRootBinding,
)


def registry_payload(registry: CanonicalRootRegistry) -> dict[str, Any]:
    return {
        "registry_version": registry.registry_version,
        "canonical_roots": sorted(registry.canonical_roots),
        "aliases": [{
            "alias_id": a.alias_id, "provider_id": a.provider_id,
            "declared_root": a.declared_root, "canonical_root": a.canonical_root,
            "status": a.status, "reviewer": a.reviewer,
            "reviewed_at": a.reviewed_at.isoformat() if a.reviewed_at else None,
            "evidence_refs": list(a.evidence_refs),
        } for a in sorted(registry.aliases, key=lambda item: item.alias_id)],
        "bindings": [{
            "source_id": b.source_id, "source_version": b.source_version,
            "provider_id": b.provider_id, "declared_root": b.declared_root,
            "canonical_root": b.canonical_root, "alias_id": b.alias_id,
        } for b in sorted(
            registry.bindings,
            key=lambda item: (item.source_id, item.source_version, item.declared_root),
        )],
    }


def registry_from_payload(payload: Any) -> CanonicalRootRegistry:
    if not isinstance(payload, dict) or set(payload) != {
        "registry_version", "canonical_roots", "aliases", "bindings"
    }:
        raise ValueError("registry snapshot payload has an invalid schema")
    try:
        aliases = tuple(CanonicalRootAlias(
            alias_id=a["alias_id"], provider_id=a["provider_id"],
            declared_root=a["declared_root"], canonical_root=a["canonical_root"],
            status=a["status"], reviewer=a["reviewer"],
            reviewed_at=datetime.fromisoformat(a["reviewed_at"]) if a["reviewed_at"] else None,
            evidence_refs=tuple(a["evidence_refs"]),
        ) for a in payload["aliases"])
        bindings = tuple(SourceVersionRootBinding(**b) for b in payload["bindings"])
        registry = CanonicalRootRegistry(
            registry_version=payload["registry_version"],
            canonical_roots=tuple(payload["canonical_roots"]),
            aliases=aliases, bindings=bindings,
        )
    except (KeyError, TypeError) as exc:
        raise ValueError("registry snapshot payload is malformed") from exc
    if registry_payload(registry) != payload:
        raise ValueError("registry snapshot payload is not canonical")
    return registry


class CanonicalRootRegistrySnapshot(Base):
    __tablename__ = "canonical_root_registry_snapshots"
    __table_args__ = (
        UniqueConstraint("registry_version", "registry_sha256", name="uq_root_registry_version_digest"),
        CheckConstraint("registry_version >= 1", name="ck_root_registry_positive_version"),
    )
    registry_version: Mapped[int] = mapped_column(Integer, primary_key=True)
    registry_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    snapshot_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by: Mapped[str] = mapped_column(String(120), nullable=False)


class CanonicalSourceVersionPin(Base):
    __tablename__ = "canonical_source_version_pins"
    __table_args__ = (
        ForeignKeyConstraint(
            ["source_id", "source_version"],
            ["market_source_versions.source_id", "market_source_versions.version"],
            ondelete="RESTRICT", name="fk_root_pin_source_version",
        ),
        ForeignKeyConstraint(
            ["registry_version", "registry_sha256"],
            ["canonical_root_registry_snapshots.registry_version",
             "canonical_root_registry_snapshots.registry_sha256"],
            ondelete="RESTRICT", name="fk_root_pin_registry_snapshot",
        ),
        UniqueConstraint("source_id", "source_version", name="uq_root_pin_source_version"),
        CheckConstraint("source_version >= 1", name="ck_root_pin_positive_source_version"),
    )
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_id: Mapped[str] = mapped_column(String(100), nullable=False)
    source_version: Mapped[int] = mapped_column(Integer, nullable=False)
    source_entry_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    registry_version: Mapped[int] = mapped_column(Integer, nullable=False)
    registry_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    declared_roots: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    canonical_roots: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    pin_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    pinned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    pinned_by: Mapped[str] = mapped_column(String(120), nullable=False)


def _pin_payload(*, source_id: str, source_version: int, source_entry_hash: str,
                 registry_version: int, registry_sha256: str,
                 declared_roots: list[str], canonical_roots: list[str]) -> dict[str, Any]:
    return {
        "source_id": source_id, "source_version": source_version,
        "source_entry_hash": source_entry_hash,
        "registry_version": registry_version, "registry_sha256": registry_sha256,
        "declared_roots": declared_roots, "canonical_roots": canonical_roots,
    }


class CanonicalRegistryStore:
    """Explicit snapshot persistence and immutable source-version pinning."""

    def __init__(self, sessions: Any):
        self.sessions = sessions

    async def persist_snapshot(
        self, registry: CanonicalRootRegistry, *, created_by: str,
        created_at: datetime | None = None,
    ) -> dict[str, Any]:
        if not isinstance(registry, CanonicalRootRegistry):
            raise TypeError("registry must be a CanonicalRootRegistry")
        if not isinstance(created_by, str) or not created_by.strip():
            raise ValueError("created_by must be explicit")
        payload = registry_payload(registry)
        rebuilt = registry_from_payload(payload)
        digest = rebuilt.sha256
        now = created_at or datetime.now(UTC)
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("created_at must be timezone-aware")
        async with self.sessions() as session:
            async with session.begin():
                existing = await session.get(CanonicalRootRegistrySnapshot, registry.registry_version)
                if existing:
                    if existing.registry_sha256 != digest or existing.snapshot_payload != payload:
                        raise ValueError("registry version already exists with different content")
                    return {"registry_version": registry.registry_version,
                            "registry_sha256": digest, "replayed": True}
                collision = await session.scalar(select(CanonicalRootRegistrySnapshot).where(
                    CanonicalRootRegistrySnapshot.registry_sha256 == digest))
                if collision is not None:
                    raise ValueError("registry digest is already assigned to another version")
                session.add(CanonicalRootRegistrySnapshot(
                    registry_version=registry.registry_version, registry_sha256=digest,
                    snapshot_payload=payload, created_at=now.astimezone(UTC),
                    created_by=created_by.strip(),
                ))
                await session.flush()
        return {"registry_version": registry.registry_version,
                "registry_sha256": digest, "replayed": False}

    async def pin_source_version(
        self, *, source_id: str, source_version: int,
        registry_version: int, registry_sha256: str, pinned_by: str,
        pinned_at: datetime | None = None,
    ) -> dict[str, Any]:
        if not isinstance(pinned_by, str) or not pinned_by.strip():
            raise ValueError("pinned_by must be explicit")
        if type(source_version) is not int or source_version < 1:
            raise ValueError("source_version must be positive")
        if type(registry_version) is not int or registry_version < 1:
            raise ValueError("registry_version must be positive")
        now = pinned_at or datetime.now(UTC)
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("pinned_at must be timezone-aware")
        async with self.sessions() as session:
            async with session.begin():
                source = await session.scalar(select(MarketSourceVersion).where(
                    MarketSourceVersion.source_id == source_id,
                    MarketSourceVersion.version == source_version,
                ))
                if source is None:
                    raise ValueError("source version is not registered")
                if _digest(_source_version_payload(source)) != source.entry_hash:
                    raise ValueError("source version entry hash integrity check failed")
                snapshot = await session.get(CanonicalRootRegistrySnapshot, registry_version)
                if snapshot is None or snapshot.registry_sha256 != registry_sha256:
                    raise ValueError("exact registry snapshot is not persisted")
                registry = registry_from_payload(snapshot.snapshot_payload)
                if registry.sha256 != snapshot.registry_sha256:
                    raise ValueError("persisted registry snapshot digest mismatch")
                resolution = registry.resolve(
                    source_id=source.source_id, source_version=source.version,
                    provider_id=source.provider_id,
                    declared_roots=tuple(source.upstream_ids),
                )
                declared = list(resolution.declared_roots)
                canonical = list(resolution.canonical_roots)
                data = _pin_payload(
                    source_id=source.source_id, source_version=source.version,
                    source_entry_hash=source.entry_hash,
                    registry_version=registry.registry_version,
                    registry_sha256=registry.sha256,
                    declared_roots=declared, canonical_roots=canonical,
                )
                pin_hash = _digest(data)
                existing = await session.scalar(select(CanonicalSourceVersionPin).where(
                    CanonicalSourceVersionPin.source_id == source_id,
                    CanonicalSourceVersionPin.source_version == source_version,
                ))
                if existing is not None:
                    if existing.pin_sha256 != pin_hash:
                        raise ValueError("source version already has a different immutable registry pin")
                    return {"source_id": source_id, "source_version": source_version,
                            "pin_sha256": pin_hash, "replayed": True}
                session.add(CanonicalSourceVersionPin(
                    **data, pin_sha256=pin_hash, pinned_at=now.astimezone(UTC),
                    pinned_by=pinned_by.strip(),
                ))
                await session.flush()
        return {"source_id": source_id, "source_version": source_version,
                "pin_sha256": pin_hash, "replayed": False}

    @staticmethod
    async def verify_source_version_pin_in_session(
        session: Any, *, source_id: str, source_version: int,
    ) -> dict[str, Any] | None:
        """Verify and lock one pin using the caller's active database transaction."""
        if not isinstance(source_id, str) or not source_id:
            return None
        if type(source_version) is not int or source_version < 1:
            return None
        try:
            row = await session.scalar(select(CanonicalSourceVersionPin).where(
                CanonicalSourceVersionPin.source_id == source_id,
                CanonicalSourceVersionPin.source_version == source_version,
            ).with_for_update())
            if row is None:
                return None
            source = await session.scalar(select(MarketSourceVersion).where(
                MarketSourceVersion.source_id == source_id,
                MarketSourceVersion.version == source_version,
            ).with_for_update())
            snapshot = await session.scalar(select(CanonicalRootRegistrySnapshot).where(
                CanonicalRootRegistrySnapshot.registry_version == row.registry_version,
            ).with_for_update())
            if source is None or snapshot is None:
                return None
            if _digest(_source_version_payload(source)) != source.entry_hash or source.entry_hash != row.source_entry_hash:
                return None
            if snapshot.registry_sha256 != row.registry_sha256:
                return None
            registry = registry_from_payload(snapshot.snapshot_payload)
            resolution = registry.resolve(
                source_id=source.source_id, source_version=source.version,
                provider_id=source.provider_id, declared_roots=tuple(source.upstream_ids),
            )
            data = _pin_payload(
                source_id=source_id, source_version=source_version,
                source_entry_hash=source.entry_hash,
                registry_version=row.registry_version, registry_sha256=row.registry_sha256,
                declared_roots=list(resolution.declared_roots),
                canonical_roots=list(resolution.canonical_roots),
            )
            if (registry.sha256 != row.registry_sha256
                or data["declared_roots"] != row.declared_roots
                or data["canonical_roots"] != row.canonical_roots
                or _digest(data) != row.pin_sha256):
                return None
            return {**data, "pin_sha256": row.pin_sha256, "valid": True}
        except Exception:
            # Corrupt persisted JSON, malformed lineage or digest failures never
            # escape as usable evidence. The transaction owner decides to abort.
            return None

    async def verify_source_version_pin(self, *, source_id: str, source_version: int) -> dict[str, Any] | None:
        async with self.sessions() as session:
            return await self.verify_source_version_pin_in_session(
                session, source_id=source_id, source_version=source_version,
            )
