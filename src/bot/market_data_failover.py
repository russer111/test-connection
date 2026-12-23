"""Conservative, venue-coherent market-data failover policy.

All configured venues should be collected and monitored concurrently. This module
selects one venue's complete Spot book+trade evidence package for a consumer; it
never merges books or combines trade flow from another venue.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
import math
from typing import Iterable


PROVIDER_PRIORITY = (
    "binance",
    "okx_spot",
    "bybit_spot",
    "coinbase_exchange",
    "kraken_spot",
)

EXPECTED_UPSTREAM = {
    "binance": "exchange:binance",
    "okx_spot": "exchange:okx",
    "bybit_spot": "exchange:bybit",
    "coinbase_exchange": "exchange:coinbase",
    "kraken_spot": "exchange:kraken",
}


@dataclass(frozen=True, slots=True)
class VenueHealth:
    """Latest persisted, provider-native evidence health for one Spot instrument."""

    provider_id: str
    base_asset: str
    quote_asset: str
    market_type: str
    book_status: str
    trade_status: str
    book_event_time: datetime | None
    book_received_at: datetime | None
    trade_event_time: datetime | None
    trade_received_at: datetime | None
    book_integrity_valid: bool
    trade_integrity_valid: bool
    book_persisted: bool
    trade_persisted: bool
    provenance_valid: bool
    upstream_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.provider_id not in EXPECTED_UPSTREAM:
            raise ValueError("unsupported provider_id")
        for field in ("base_asset", "quote_asset"):
            value = getattr(self, field)
            if not isinstance(value, str) or not value or value != value.upper():
                raise ValueError(f"{field} must be a non-empty uppercase asset")
        if self.market_type != "spot":
            raise ValueError("only Spot venue evidence is eligible")
        if self.book_status not in {"healthy", "degraded", "starting", "stopped"}:
            raise ValueError("invalid book_status")
        if self.trade_status not in {"healthy", "degraded", "starting", "stopped"}:
            raise ValueError("invalid trade_status")
        for field in (
            "book_integrity_valid", "trade_integrity_valid",
            "book_persisted", "trade_persisted", "provenance_valid",
        ):
            if type(getattr(self, field)) is not bool:
                raise ValueError(f"{field} must be boolean")
        if not isinstance(self.upstream_ids, tuple):
            raise ValueError("upstream_ids must be an immutable tuple")
        if any(not isinstance(item, str) or not item for item in self.upstream_ids):
            raise ValueError("upstream_ids must contain non-empty strings")
        if len(set(self.upstream_ids)) != len(self.upstream_ids):
            raise ValueError("upstream_ids must be unique")


@dataclass(frozen=True, slots=True)
class VenueSelection:
    """Fail-closed selection and explicit reasons for excluded monitored venues."""

    selected_provider_id: str | None
    selected_instrument: str | None
    reason: str
    excluded: tuple[tuple[str, str], ...]


def _fresh(event_time: datetime | None, received_at: datetime | None, now: datetime,
           *, max_age_seconds: float, max_future_skew_seconds: float) -> str | None:
    if event_time is None or received_at is None:
        return "timestamp_missing"
    for value in (event_time, received_at):
        if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
            return "timestamp_invalid"
    event_age = (now - event_time).total_seconds()
    if event_age < -max_future_skew_seconds:
        return "event_time_in_future"
    if event_age > max_age_seconds:
        return "event_stale"
    receive_age = (now - received_at).total_seconds()
    if receive_age < -max_future_skew_seconds:
        return "receive_time_in_future"
    if receive_age > max_age_seconds:
        return "receive_stale"
    if received_at < event_time:
        return "received_before_event"
    return None


def select_active_venue(
    venues: Iterable[VenueHealth],
    *,
    now: datetime,
    base_asset: str,
    quote_asset: str,
    current_provider_id: str | None = None,
    max_age_seconds: float = 30.0,
    max_future_skew_seconds: float = 2.0,
    priority: tuple[str, ...] = PROVIDER_PRIORITY,
) -> VenueSelection:
    """Select one complete, fresh Spot venue; keep a healthy active venue sticky.

    Collectors remain independent and run concurrently. Selection is only for a
    consumer that requires both a valid L2 book and matching venue trade flow.
    A healthy current fallback is retained to avoid source flapping; automatic
    pre-emption back to a recovered preferred venue is intentionally not implicit.
    """
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if not isinstance(base_asset, str) or not base_asset or base_asset != base_asset.upper():
        raise ValueError("base_asset must be uppercase")
    if not isinstance(quote_asset, str) or not quote_asset or quote_asset != quote_asset.upper():
        raise ValueError("quote_asset must be uppercase")
    for value, name in ((max_age_seconds, "max_age_seconds"),
                        (max_future_skew_seconds, "max_future_skew_seconds")):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
            raise ValueError(f"{name} must be finite")
    if max_age_seconds <= 0 or max_future_skew_seconds < 0:
        raise ValueError("invalid freshness policy")
    if not isinstance(priority, tuple) or not priority or len(set(priority)) != len(priority):
        raise ValueError("priority must be a non-empty tuple of unique provider IDs")
    if any(provider not in EXPECTED_UPSTREAM for provider in priority):
        raise ValueError("priority contains an unsupported provider")
    if current_provider_id is not None and current_provider_id not in EXPECTED_UPSTREAM:
        raise ValueError("current_provider_id is unsupported")

    eligible: dict[str, VenueHealth] = {}
    excluded: list[tuple[str, str]] = []
    seen: set[str] = set()
    for venue in venues:
        if not isinstance(venue, VenueHealth):
            raise ValueError("venues must contain VenueHealth values")
        provider = venue.provider_id
        if provider in seen:
            excluded.append((provider, "duplicate_provider_health_record"))
            continue
        seen.add(provider)
        if venue.base_asset != base_asset or venue.quote_asset != quote_asset:
            excluded.append((provider, "instrument_quote_mismatch"))
            continue
        if venue.upstream_ids != (EXPECTED_UPSTREAM[provider],):
            excluded.append((provider, "upstream_lineage_missing_or_unexpected"))
            continue
        if not venue.provenance_valid:
            excluded.append((provider, "provenance_invalid"))
            continue
        if venue.book_status != "healthy":
            excluded.append((provider, "book_not_healthy"))
            continue
        if venue.trade_status != "healthy":
            excluded.append((provider, "trade_stream_not_healthy"))
            continue
        if not venue.book_integrity_valid or not venue.trade_integrity_valid:
            excluded.append((provider, "protocol_integrity_not_validated"))
            continue
        if not venue.book_persisted or not venue.trade_persisted:
            excluded.append((provider, "evidence_not_persisted"))
            continue
        book_reason = _fresh(
            venue.book_event_time, venue.book_received_at, now,
            max_age_seconds=max_age_seconds,
            max_future_skew_seconds=max_future_skew_seconds,
        )
        if book_reason:
            excluded.append((provider, "book_" + book_reason))
            continue
        trade_reason = _fresh(
            venue.trade_event_time, venue.trade_received_at, now,
            max_age_seconds=max_age_seconds,
            max_future_skew_seconds=max_future_skew_seconds,
        )
        if trade_reason:
            excluded.append((provider, "trade_" + trade_reason))
            continue
        eligible[provider] = venue

    selected = None
    if current_provider_id is not None and current_provider_id in eligible:
        selected = current_provider_id
        reason = "retained_healthy_active_venue"
    else:
        selected = next((provider for provider in priority if provider in eligible), None)
        reason = "preferred_healthy_venue" if selected else "no_eligible_venue"

    instrument = f"{base_asset}/{quote_asset}" if selected else None
    return VenueSelection(
        selected_provider_id=selected,
        selected_instrument=instrument,
        reason=reason,
        excluded=tuple(sorted(excluded)),
    )
