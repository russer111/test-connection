"""Provider-neutral immutable evidence contracts for executable market data.

These envelopes describe evidence; they do not establish that a source is approved,
independent, fresh enough for execution, or safe to trade. Those decisions remain in
separate quality and policy gates.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any, TypeAlias

from bot.market_data_sources import SourceLineage

BookLevel: TypeAlias = tuple[Decimal, Decimal]


def _aware(value: datetime, field: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")


def _digest(value: str, field: str) -> None:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(char not in "0123456789abcdef" for char in value)
    ):
        raise ValueError(f"{field} must be a lowercase SHA-256 digest")


def canonical_payload_sha256(payload: object) -> str:
    """Hash a JSON-compatible payload deterministically."""
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _levels(
    value: tuple[BookLevel, ...], field: str, *, allow_zero: bool
) -> tuple[BookLevel, ...]:
    if not isinstance(value, tuple) or not value:
        raise ValueError(f"{field} must be a non-empty tuple")
    normalized: list[BookLevel] = []
    previous: Decimal | None = None
    for level in value:
        if not isinstance(level, tuple) or len(level) != 2:
            raise ValueError(f"{field} contains an invalid level")
        try:
            price, quantity = (Decimal(str(part)) for part in level)
        except (ArithmeticError, TypeError, ValueError) as exc:
            raise ValueError(f"{field} contains an invalid decimal level") from exc
        if (
            not price.is_finite()
            or not quantity.is_finite()
            or price <= 0
            or (quantity < 0 if allow_zero else quantity <= 0)
        ):
            raise ValueError(f"{field} contains a non-positive or non-finite level")
        if previous is not None:
            if (field == "bids" and price >= previous) or (
                field == "asks" and price <= previous
            ):
                raise ValueError(f"{field} must be strictly price sorted")
        normalized.append((price, quantity))
        previous = price
    return tuple(normalized)


@dataclass(frozen=True, slots=True)
class L2BookObservation:
    """Immutable L2 image; raw_payload_sha256 identifies its latest raw event,\n    while evidence_sha256 may identify a multi-message reconstruction bundle.\n    """

    source_id: str
    lineage: SourceLineage
    instrument: str
    base_asset: str
    quote_asset: str
    event_time: datetime
    received_at: datetime
    sequence_id: str | None
    bids: tuple[BookLevel, ...]
    asks: tuple[BookLevel, ...]
    raw_payload_sha256: str
    sequence_semantics: str | None = None
    snapshot_payload_sha256: str | None = None
    snapshot_received_at: datetime | None = None
    applied_event_count: int | None = None
    provider_metadata: tuple[tuple[str, str], ...] = ()
    previous_evidence_sha256: str | None = None
    evidence_sha256: str | None = None
    evidence_hash_semantics: str | None = None
    persisted_at: datetime | None = None
    normalized_book_sha256: str | None = None

    def __post_init__(self) -> None:
        for name in ("source_id", "instrument", "base_asset", "quote_asset"):
            value = getattr(self, name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{name} must be non-empty")
        if self.sequence_id is not None and (
            not isinstance(self.sequence_id, str) or not self.sequence_id.strip()
        ):
            raise ValueError("sequence_id must be non-empty when supplied")
        if self.sequence_id is None and (
            not isinstance(self.sequence_semantics, str) or not self.sequence_semantics.strip()
        ):
            raise ValueError("sequence-less venue observations require explicit sequence_semantics")
        if self.sequence_semantics is not None and (
            not isinstance(self.sequence_semantics, str) or not self.sequence_semantics.strip()
        ):
            raise ValueError("sequence_semantics must be non-empty when supplied")
        if not isinstance(self.lineage, SourceLineage):
            raise ValueError("lineage must be SourceLineage")
        _aware(self.event_time, "event_time")
        _aware(self.received_at, "received_at")
        if self.snapshot_received_at is not None:
            _aware(self.snapshot_received_at, "snapshot_received_at")
            if self.snapshot_received_at > self.received_at:
                raise ValueError("snapshot_received_at cannot follow received_at")
        if self.sequence_id is None:
            if self.snapshot_payload_sha256 is None or self.snapshot_received_at is None:
                raise ValueError("sequence-less venue observations require snapshot evidence")
            if type(self.applied_event_count) is not int or self.applied_event_count < 0:
                raise ValueError("sequence-less venue observations require a non-negative applied_event_count")
        elif self.applied_event_count is not None and (
            type(self.applied_event_count) is not int or self.applied_event_count < 0
        ):
            raise ValueError("applied_event_count must be a non-negative integer")
        if self.persisted_at is not None:
            _aware(self.persisted_at, "persisted_at")
            if self.persisted_at < self.received_at:
                raise ValueError("persisted_at cannot precede received_at")
        if self.received_at < self.event_time:
            raise ValueError("received_at cannot precede event_time")
        bids = _levels(self.bids, "bids", allow_zero=False)
        asks = _levels(self.asks, "asks", allow_zero=False)
        object.__setattr__(self, "bids", bids)
        object.__setattr__(self, "asks", asks)
        if bids[0][0] >= asks[0][0]:
            raise ValueError("L2 book must not be crossed")
        _digest(self.raw_payload_sha256, "raw_payload_sha256")
        if self.snapshot_payload_sha256 is not None:
            _digest(self.snapshot_payload_sha256, "snapshot_payload_sha256")
        if self.previous_evidence_sha256 is not None:
            _digest(self.previous_evidence_sha256, "previous_evidence_sha256")
        if not isinstance(self.provider_metadata, tuple):
            raise ValueError("provider_metadata must be an immutable tuple")
        metadata_keys: set[str] = set()
        for item in self.provider_metadata:
            if (
                not isinstance(item, tuple) or len(item) != 2
                or not isinstance(item[0], str) or not item[0].strip()
                or not isinstance(item[1], str)
            ):
                raise ValueError("provider_metadata entries must be (non-empty key, string value) tuples")
            if item[0] in metadata_keys:
                raise ValueError("provider_metadata keys must be unique")
            metadata_keys.add(item[0])
        if self.evidence_sha256 is not None:
            _digest(self.evidence_sha256, "evidence_sha256")
        if self.normalized_book_sha256 is not None:
            _digest(self.normalized_book_sha256, "normalized_book_sha256")
        if (self.evidence_sha256 is None) != (self.evidence_hash_semantics is None):
            raise ValueError("evidence hash and semantics must be provided together")
        if self.evidence_hash_semantics is not None and not self.evidence_hash_semantics.strip():
            raise ValueError("evidence_hash_semantics must be non-empty")
        if self.sequence_id is None:
            if self.evidence_sha256 is None or self.evidence_hash_semantics is None:
                raise ValueError("sequence-less venue observations require an evidence chain")
            seed = hashlib.sha256(
                f"{self.lineage.provider_id}-spot-l2-snapshot-v1:".encode("ascii")
                + bytes.fromhex(self.snapshot_payload_sha256)
            ).hexdigest()
            if self.applied_event_count == 0:
                if self.previous_evidence_sha256 is not None:
                    raise ValueError("snapshot checkpoint cannot have a previous evidence hash")
                if self.raw_payload_sha256 != self.snapshot_payload_sha256:
                    raise ValueError("snapshot checkpoint raw digest must match snapshot digest")
                chain = seed
            else:
                if self.previous_evidence_sha256 is None:
                    raise ValueError("update checkpoint requires previous evidence hash")
                if self.applied_event_count == 1 and self.previous_evidence_sha256 != seed:
                    raise ValueError("first update checkpoint must link to snapshot seed")
                chain = hashlib.sha256(
                    f"{self.lineage.provider_id}-spot-l2-update-v1:".encode("ascii")
                    + bytes.fromhex(self.previous_evidence_sha256)
                    + bytes.fromhex(self.raw_payload_sha256)
                ).hexdigest()
            if chain != self.evidence_sha256:
                raise ValueError("evidence chain does not match previous checkpoint and raw event")
        if self.lineage.instrument != self.instrument or self.lineage.market_type != "spot":
            raise ValueError("lineage instrument/market_type mismatch")
        if self.lineage.endpoint == "":
            raise ValueError("lineage endpoint must be present")


@dataclass(frozen=True, slots=True)
class AggregateTradeObservation:
    """One provider trade message without pretending aggregated matches are individual fills."""

    source_id: str
    lineage: SourceLineage
    instrument: str
    trade_id: str
    event_time: datetime
    received_at: datetime
    price: Decimal
    quantity: Decimal
    taker_side: str
    aggregation_count: int
    aggregation_semantics: str
    raw_payload_sha256: str
    provider_metadata: tuple[tuple[str, str], ...] = ()
    persisted_at: datetime | None = None
    raw_payload: dict[str, Any] | None = None

    def __post_init__(self) -> None:
        for name in ("source_id", "instrument", "trade_id"):
            if not isinstance(getattr(self, name), str) or not getattr(self, name).strip():
                raise ValueError(f"{name} must be non-empty")
        if not isinstance(self.lineage, SourceLineage):
            raise ValueError("lineage must be SourceLineage")
        if self.lineage.instrument != self.instrument or self.lineage.market_type != "spot":
            raise ValueError("lineage instrument/market_type mismatch")
        _aware(self.event_time, "event_time")
        _aware(self.received_at, "received_at")
        if self.received_at < self.event_time:
            raise ValueError("received_at cannot precede event_time")
        if self.persisted_at is not None:
            _aware(self.persisted_at, "persisted_at")
            if self.persisted_at < self.received_at:
                raise ValueError("persisted_at cannot precede received_at")
        price, quantity = Decimal(str(self.price)), Decimal(str(self.quantity))
        if not price.is_finite() or not quantity.is_finite() or price <= 0 or quantity <= 0:
            raise ValueError("trade price and quantity must be positive finite decimals")
        object.__setattr__(self, "price", price)
        object.__setattr__(self, "quantity", quantity)
        if self.taker_side not in {"buy", "sell"}:
            raise ValueError("taker_side must be buy or sell")
        if not isinstance(self.provider_metadata, tuple):
            raise ValueError("provider_metadata must be an immutable tuple")
        metadata_keys: set[str] = set()
        for item in self.provider_metadata:
            if (
                not isinstance(item, tuple) or len(item) != 2
                or not isinstance(item[0], str) or not item[0].strip()
                or not isinstance(item[1], str)
            ):
                raise ValueError("provider_metadata entries must be (non-empty key, string value) tuples")
            if item[0] in metadata_keys:
                raise ValueError("provider_metadata keys must be unique")
            metadata_keys.add(item[0])
        if type(self.aggregation_count) is not int or self.aggregation_count < 1:
            raise ValueError("aggregation_count must be a positive integer")
        if not isinstance(self.aggregation_semantics, str) or not self.aggregation_semantics:
            raise ValueError("aggregation_semantics must be explicit")
        _digest(self.raw_payload_sha256, "raw_payload_sha256")
