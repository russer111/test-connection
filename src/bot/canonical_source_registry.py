"""Versioned, fail-closed canonicalization of declared market-data roots.

This module is deliberately isolated from collectors, persistence and quorum callers.
A registry entry is a reviewed declaration, not proof that a provider is truthful or
that two services are economically independent.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Literal


_ROOT_RE = re.compile(r"^[a-z][a-z0-9_-]*:[a-z0-9][a-z0-9._-]{0,62}$")
_STATUS = frozenset({"approved", "pending", "rejected"})


def _nonempty(value: str, field: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    normalized = value.strip()
    if normalized != value:
        raise ValueError(f"{field} must not contain surrounding whitespace")
    return value


def _aware(value: datetime, field: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")


@dataclass(frozen=True, slots=True)
class CanonicalRootAlias:
    """Provider-scoped alias mapping with an explicit human-review record."""

    alias_id: str
    provider_id: str
    declared_root: str
    canonical_root: str
    status: Literal["approved", "pending", "rejected"]
    reviewer: str | None = None
    reviewed_at: datetime | None = None
    evidence_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in ("alias_id", "provider_id", "declared_root", "canonical_root"):
            _nonempty(getattr(self, name), name)
        if self.status not in _STATUS:
            raise ValueError("alias status must be approved, pending or rejected")
        if _ROOT_RE.fullmatch(self.canonical_root) is None:
            raise ValueError("canonical_root must use a namespaced canonical identifier")
        if self.declared_root == self.canonical_root:
            raise ValueError("an alias must differ from its canonical root")
        if not isinstance(self.evidence_refs, tuple) or any(
            not isinstance(item, str) or not item.strip() for item in self.evidence_refs
        ):
            raise ValueError("evidence_refs must be a tuple of non-empty strings")
        if len(set(self.evidence_refs)) != len(self.evidence_refs):
            raise ValueError("evidence_refs must be unique")
        if self.status == "approved":
            _nonempty(self.reviewer or "", "reviewer")
            if self.reviewed_at is None:
                raise ValueError("approved alias requires reviewed_at")
            _aware(self.reviewed_at, "reviewed_at")
            if not self.evidence_refs:
                raise ValueError("approved alias requires evidence_refs")
        elif self.reviewed_at is not None:
            _aware(self.reviewed_at, "reviewed_at")


@dataclass(frozen=True, slots=True)
class SourceVersionRootBinding:
    """Pins one immutable source-version declaration to one canonical root."""

    source_id: str
    source_version: int
    provider_id: str
    declared_root: str
    canonical_root: str
    alias_id: str | None = None

    def __post_init__(self) -> None:
        for name in ("source_id", "provider_id", "declared_root", "canonical_root"):
            _nonempty(getattr(self, name), name)
        if type(self.source_version) is not int or self.source_version < 1:
            raise ValueError("source_version must be a positive integer")
        if _ROOT_RE.fullmatch(self.canonical_root) is None:
            raise ValueError("canonical_root must use a namespaced canonical identifier")
        if self.alias_id is not None:
            _nonempty(self.alias_id, "alias_id")
        elif self.declared_root != self.canonical_root:
            raise ValueError("non-canonical declared_root requires an explicit alias_id")


@dataclass(frozen=True, slots=True)
class CanonicalLineageResolution:
    registry_version: int
    registry_sha256: str
    source_id: str
    source_version: int
    provider_id: str
    declared_roots: tuple[str, ...]
    canonical_roots: tuple[str, ...]


class UnknownOrUnreviewedRootError(ValueError):
    """Raised when a source-version root has no approved, exact registry binding."""


@dataclass(frozen=True, slots=True)
class CanonicalRootRegistry:
    """Immutable registry snapshot; only approved exact bindings can be resolved."""

    registry_version: int
    canonical_roots: tuple[str, ...]
    aliases: tuple[CanonicalRootAlias, ...]
    bindings: tuple[SourceVersionRootBinding, ...]

    def __post_init__(self) -> None:
        if type(self.registry_version) is not int or self.registry_version < 1:
            raise ValueError("registry_version must be a positive integer")
        if not isinstance(self.canonical_roots, tuple) or not self.canonical_roots:
            raise ValueError("canonical_roots must be a non-empty tuple")
        if any(not isinstance(root, str) or _ROOT_RE.fullmatch(root) is None for root in self.canonical_roots):
            raise ValueError("every canonical root must use a namespaced identifier")
        if len(set(self.canonical_roots)) != len(self.canonical_roots):
            raise ValueError("canonical_roots must be unique")
        if not isinstance(self.aliases, tuple) or not isinstance(self.bindings, tuple):
            raise ValueError("aliases and bindings must be tuples")

        alias_by_id: dict[str, CanonicalRootAlias] = {}
        alias_keys: set[tuple[str, str]] = set()
        for alias in self.aliases:
            if not isinstance(alias, CanonicalRootAlias):
                raise ValueError("aliases must contain CanonicalRootAlias values")
            if alias.alias_id in alias_by_id:
                raise ValueError("alias_id values must be unique")
            key = (alias.provider_id, alias.declared_root)
            if key in alias_keys:
                raise ValueError("provider-scoped alias declarations must be unique")
            if alias.canonical_root not in self.canonical_roots:
                raise ValueError("alias target is not a registered canonical root")
            if alias.declared_root in self.canonical_roots:
                raise ValueError("alias declaration cannot shadow a canonical root")
            alias_by_id[alias.alias_id] = alias
            alias_keys.add(key)

        binding_keys: set[tuple[str, int, str]] = set()
        for binding in self.bindings:
            if not isinstance(binding, SourceVersionRootBinding):
                raise ValueError("bindings must contain SourceVersionRootBinding values")
            key = (binding.source_id, binding.source_version, binding.declared_root)
            if key in binding_keys:
                raise ValueError("source-version root bindings must be unique")
            binding_keys.add(key)
            if binding.canonical_root not in self.canonical_roots:
                raise ValueError("binding target is not a registered canonical root")
            if binding.alias_id is None:
                if binding.declared_root != binding.canonical_root:
                    raise ValueError("direct binding must preserve canonical root")
            else:
                alias = alias_by_id.get(binding.alias_id)
                if alias is None:
                    raise ValueError("binding references an unknown alias_id")
                if (
                    alias.provider_id != binding.provider_id
                    or alias.declared_root != binding.declared_root
                    or alias.canonical_root != binding.canonical_root
                ):
                    raise ValueError("binding does not exactly match its provider-scoped alias")

    @property
    def sha256(self) -> str:
        """Stable digest of the complete registry snapshot and review metadata."""
        payload = {
            "registry_version": self.registry_version,
            "canonical_roots": sorted(self.canonical_roots),
            "aliases": [
                {
                    "alias_id": item.alias_id,
                    "provider_id": item.provider_id,
                    "declared_root": item.declared_root,
                    "canonical_root": item.canonical_root,
                    "status": item.status,
                    "reviewer": item.reviewer,
                    "reviewed_at": item.reviewed_at.isoformat() if item.reviewed_at else None,
                    "evidence_refs": list(item.evidence_refs),
                }
                for item in sorted(self.aliases, key=lambda value: value.alias_id)
            ],
            "bindings": [
                {
                    "source_id": item.source_id,
                    "source_version": item.source_version,
                    "provider_id": item.provider_id,
                    "declared_root": item.declared_root,
                    "canonical_root": item.canonical_root,
                    "alias_id": item.alias_id,
                }
                for item in sorted(
                    self.bindings,
                    key=lambda value: (value.source_id, value.source_version, value.declared_root),
                )
            ],
        }
        encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()

    def resolve(
        self,
        *,
        source_id: str,
        source_version: int,
        provider_id: str,
        declared_roots: tuple[str, ...],
    ) -> CanonicalLineageResolution:
        """Resolve exact source-version declarations; unknowns never pass through."""
        _nonempty(source_id, "source_id")
        _nonempty(provider_id, "provider_id")
        if type(source_version) is not int or source_version < 1:
            raise ValueError("source_version must be a positive integer")
        if not isinstance(declared_roots, tuple) or not declared_roots:
            raise UnknownOrUnreviewedRootError("declared lineage is empty or malformed")
        if any(not isinstance(root, str) or not root.strip() for root in declared_roots):
            raise UnknownOrUnreviewedRootError("declared lineage contains an invalid root")
        normalized = tuple(sorted(set(declared_roots)))
        if len(normalized) != len(declared_roots):
            raise UnknownOrUnreviewedRootError("declared lineage contains duplicate roots")

        resolved: set[str] = set()
        for declared_root in normalized:
            binding = next(
                (
                    item for item in self.bindings
                    if item.source_id == source_id
                    and item.source_version == source_version
                    and item.provider_id == provider_id
                    and item.declared_root == declared_root
                ),
                None,
            )
            if binding is None:
                raise UnknownOrUnreviewedRootError(
                    f"no exact registry binding for {source_id} v{source_version}: {declared_root}"
                )
            if binding.alias_id is not None:
                alias = next(item for item in self.aliases if item.alias_id == binding.alias_id)
                if alias.status != "approved":
                    raise UnknownOrUnreviewedRootError(
                        f"alias {alias.alias_id} is {alias.status}, not approved"
                    )
            resolved.add(binding.canonical_root)

        return CanonicalLineageResolution(
            registry_version=self.registry_version,
            registry_sha256=self.sha256,
            source_id=source_id,
            source_version=source_version,
            provider_id=provider_id,
            declared_roots=normalized,
            canonical_roots=tuple(sorted(resolved)),
        )
