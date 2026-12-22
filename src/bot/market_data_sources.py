"""Provider-neutral market-data lineage and conservative quorum evaluation.

This module is deliberately pure: it does not connect to exchanges, start collectors,
or authorize trading. It prevents provider labels from being mistaken for independent
underlying observations.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Iterable


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")


def _aware(value: datetime, field: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")


def _finite_nonnegative_seconds(value: float, field: str, *, allow_zero: bool) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field} must be a finite number of seconds")
    numeric = float(value)
    if not math.isfinite(numeric) or (numeric < 0 if allow_zero else numeric <= 0):
        qualifier = "non-negative" if allow_zero else "positive"
        raise ValueError(f"{field} must be finite and {qualifier}")
    return numeric


@dataclass(frozen=True, slots=True)
class SourceLineage:
    """Declared upstream provenance for one provider observation.

    upstream_ids identify primary data roots, not vendor names. Examples:
    exchange:binance, exchange:coinbase, chain:bitcoin, protocol:thorchain.
    An aggregator must list the roots it actually uses; unknown lineage is not
    eligible to increase independent-source quorum.
    """

    provider_id: str
    upstream_ids: tuple[str, ...]
    instrument: str
    market_type: str
    endpoint: str

    def __post_init__(self) -> None:
        for field_name in ("provider_id", "instrument", "market_type", "endpoint"):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be non-empty")
        if not isinstance(self.upstream_ids, tuple):
            raise ValueError("upstream_ids must be a tuple")
        normalized = tuple(dict.fromkeys(item.strip().lower() for item in self.upstream_ids if isinstance(item, str) and item.strip()))
        if len(normalized) != len(self.upstream_ids):
            raise ValueError("upstream_ids must contain unique non-empty strings")
        object.__setattr__(self, "upstream_ids", normalized)

    @property
    def lineage_known(self) -> bool:
        return bool(self.upstream_ids)


@dataclass(frozen=True, slots=True)
class MarketDataObservation:
    """Immutable observation envelope; raw payload itself is stored separately."""

    source_id: str
    lineage: SourceLineage
    event_time: datetime
    received_at: datetime
    price: Decimal
    raw_payload_sha256: str
    persisted_at: datetime | None = None
    sequence_id: str | None = None
    trade_id: str | None = None
    revision: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.source_id, str) or not self.source_id.strip():
            raise ValueError("source_id must be non-empty")
        if not isinstance(self.lineage, SourceLineage):
            raise ValueError("lineage must be a SourceLineage")
        _aware(self.event_time, "event_time")
        _aware(self.received_at, "received_at")
        if self.persisted_at is not None:
            _aware(self.persisted_at, "persisted_at")
        try:
            price = Decimal(str(self.price))
        except Exception as exc:
            raise ValueError("price must be a positive finite decimal") from exc
        if not price.is_finite() or price <= 0:
            raise ValueError("price must be a positive finite decimal")
        object.__setattr__(self, "price", price)
        if not isinstance(self.raw_payload_sha256, str) or not _SHA256_RE.fullmatch(self.raw_payload_sha256):
            raise ValueError("raw_payload_sha256 must be a lowercase SHA-256 hex digest")
        if type(self.revision) is not int or self.revision < 0:
            raise ValueError("revision must be a non-negative integer")

    @property
    def receive_latency_seconds(self) -> float:
        return (self.received_at - self.event_time).total_seconds()


@dataclass(frozen=True, slots=True)
class QuorumAssessment:
    status: str
    required_sources: int
    independent_source_count: int
    selected_source_ids: tuple[str, ...]
    excluded: tuple[tuple[str, str], ...]
    median_price: Decimal | None
    max_deviation_bps: Decimal | None

    @property
    def eligible(self) -> bool:
        return self.status == "eligible"


def sources_are_independent(left: SourceLineage, right: SourceLineage) -> bool:
    """Return True only when both lineages are known and their roots do not overlap."""
    if not left.lineage_known or not right.lineage_known:
        return False
    return set(left.upstream_ids).isdisjoint(right.upstream_ids)


def _freshness_reason(
    observation: MarketDataObservation,
    now: datetime,
    *,
    max_age_seconds: float,
    max_future_skew_seconds: float,
) -> str | None:
    age = (now - observation.event_time).total_seconds()
    if age < -max_future_skew_seconds:
        return "future_dated"
    if age > max_age_seconds:
        return "stale"

    # Event time alone is not enough: a malformed collector clock or a
    # backdated persistence record must not make an observation look fresh.
    receive_latency = (observation.received_at - observation.event_time).total_seconds()
    if receive_latency < -max_future_skew_seconds:
        return "received_before_event"
    if (observation.received_at - now).total_seconds() > max_future_skew_seconds:
        return "received_in_future"
    if observation.persisted_at is not None:
        persistence_latency = (observation.persisted_at - observation.received_at).total_seconds()
        if persistence_latency < -max_future_skew_seconds:
            return "persisted_before_received"
        if (observation.persisted_at - now).total_seconds() > max_future_skew_seconds:
            return "persisted_in_future"
    if not observation.lineage.lineage_known:
        return "lineage_unknown"
    return None


def assess_independent_quorum(
    observations: Iterable[MarketDataObservation],
    *,
    now: datetime,
    required_sources: int = 3,
    max_age_seconds: float = 5.0,
    max_future_skew_seconds: float = 2.0,
) -> QuorumAssessment:
    """Build a conservative, pairwise-disjoint upstream quorum.

    Selection is deterministic and conservative: smaller upstream dependency sets
    are considered first. Aggregators whose upstream sets overlap direct venues
    cannot add another vote. This is a lineage quorum, not a claim that any source
    is truthful or that the selected prices are executable.
    """
    _aware(now, "now")
    if type(required_sources) is not int or required_sources < 1:
        raise ValueError("required_sources must be a positive integer")
    max_age_seconds = _finite_nonnegative_seconds(
        max_age_seconds, "max_age_seconds", allow_zero=False
    )
    max_future_skew_seconds = _finite_nonnegative_seconds(
        max_future_skew_seconds, "max_future_skew_seconds", allow_zero=True
    )

    unique: dict[str, MarketDataObservation] = {}
    for observation in observations:
        if not isinstance(observation, MarketDataObservation):
            raise ValueError("observations must contain MarketDataObservation values")
        unique.setdefault(observation.source_id, observation)

    candidates: list[MarketDataObservation] = []
    excluded: list[tuple[str, str]] = []
    for observation in unique.values():
        reason = _freshness_reason(
            observation,
            now,
            max_age_seconds=max_age_seconds,
            max_future_skew_seconds=max_future_skew_seconds,
        )
        if reason:
            excluded.append((observation.source_id, reason))
        else:
            candidates.append(observation)

    candidates.sort(key=lambda item: (len(item.lineage.upstream_ids), item.source_id))
    selected: list[MarketDataObservation] = []
    used_roots: set[str] = set()
    for observation in candidates:
        roots = set(observation.lineage.upstream_ids)
        if roots.isdisjoint(used_roots):
            selected.append(observation)
            used_roots.update(roots)
        else:
            excluded.append((observation.source_id, "upstream_overlap"))

    prices = sorted(item.price for item in selected)
    median: Decimal | None = None
    deviation: Decimal | None = None
    if prices:
        middle = len(prices) // 2
        median = prices[middle] if len(prices) % 2 else (prices[middle - 1] + prices[middle]) / Decimal("2")
        if median > 0:
            deviation = max((abs(price - median) / median * Decimal("10000") for price in prices), default=Decimal("0"))

    count = len(selected)
    return QuorumAssessment(
        status="eligible" if count >= required_sources else "blocked",
        required_sources=required_sources,
        independent_source_count=count,
        selected_source_ids=tuple(item.source_id for item in selected),
        excluded=tuple(sorted(excluded)),
        median_price=median,
        max_deviation_bps=deviation,
    )
