"""Provider-neutral, fail-closed contracts for venue-local Spot market data.

This module validates normalized samples before collector orchestration. It does
not open sockets, persist data, select a venue, or authorize execution.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Mapping


_PROVIDER_LINEAGE = {
    "binance": ("binance_spot_l2", "binance_spot_trades", "exchange:binance"),
    "okx_spot": ("okx_spot_l2", "okx_spot_trades", "exchange:okx"),
    "bybit_spot": ("bybit_spot_l2", "bybit_spot_trades", "exchange:bybit"),
    "coinbase_exchange": ("coinbase_exchange_spot_l2", "coinbase_exchange_spot_trades", "exchange:coinbase"),
    "kraken_spot": ("kraken_spot_l2", "kraken_spot_trades", "exchange:kraken"),
}
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _require_aware(value: datetime, field: str) -> None:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be a timezone-aware datetime")


def _require_digest(value: str, field: str) -> None:
    if not isinstance(value, str) or _SHA256.fullmatch(value) is None:
        raise ValueError(f"{field} must be a lowercase SHA-256 digest")


def _decimal(value: Decimal | str | int, field: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"{field} must be a decimal") from exc
    if not result.is_finite() or result <= 0:
        raise ValueError(f"{field} must be positive and finite")
    return result


@dataclass(frozen=True, slots=True)
class VenueMarketIdentity:
    """Exact venue + Spot market identity; quote assets are never interchangeable."""

    provider_id: str
    instrument: str
    base_asset: str
    quote_asset: str
    market_type: str
    endpoint_id: str
    upstream_ids: tuple[str, ...]

    def __post_init__(self) -> None:
        if self.provider_id not in _PROVIDER_LINEAGE:
            raise ValueError("unsupported venue provider")
        for field in ("instrument", "base_asset", "quote_asset"):
            value = getattr(self, field)
            if (
                not isinstance(value, str)
                or not value
                or value != value.strip().upper()
            ):
                raise ValueError(f"{field} is invalid")
        if (
            not isinstance(self.endpoint_id, str)
            or not self.endpoint_id
            or self.endpoint_id != self.endpoint_id.strip()
        ):
            raise ValueError("endpoint_id is invalid")
        if self.market_type != "spot":
            raise ValueError("only Spot market identity is supported")
        if self.base_asset == self.quote_asset:
            raise ValueError("base and quote assets must differ")
        if self.instrument not in {
            self.base_asset + self.quote_asset,
            f"{self.base_asset}-{self.quote_asset}",
            f"{self.base_asset}/{self.quote_asset}",
        }:
            raise ValueError("instrument does not exactly match base/quote assets")
        expected_root = _PROVIDER_LINEAGE[self.provider_id][2]
        if self.upstream_ids != (expected_root,):
            raise ValueError("venue upstream lineage is inconsistent")


@dataclass(frozen=True, slots=True)
class VenueL2Sample:
    """One venue-local, already-normalized L2 observation."""

    identity: VenueMarketIdentity
    source_id: str
    event_time: datetime
    received_at: datetime
    persisted_at: datetime
    persistence_receipt_id: int
    raw_payload_sha256: str
    normalized_book_sha256: str
    sequence_id: str | None
    sequence_semantics: str
    sequence_metadata: Mapping[str, object]

    def __post_init__(self) -> None:
        if not isinstance(self.identity, VenueMarketIdentity):
            raise ValueError("identity must be VenueMarketIdentity")
        if self.source_id != _PROVIDER_LINEAGE[self.identity.provider_id][0]:
            raise ValueError("L2 source ID does not match provider")
        if not isinstance(self.sequence_semantics, str) or not self.sequence_semantics.strip():
            raise ValueError("sequence semantics are required")
        if not isinstance(self.sequence_metadata, Mapping):
            raise ValueError("sequence metadata must be a mapping")
        for field in ("event_time", "received_at", "persisted_at"):
            _require_aware(getattr(self, field), field)
        if not self.event_time <= self.received_at <= self.persisted_at:
            raise ValueError("L2 timestamps must be event <= receive <= persist")
        if type(self.persistence_receipt_id) is not int or self.persistence_receipt_id <= 0:
            raise ValueError("L2 persistence receipt ID must be a positive database row ID")
        _require_digest(self.raw_payload_sha256, "raw_payload_sha256")
        _require_digest(self.normalized_book_sha256, "normalized_book_sha256")
        provider = self.identity.provider_id
        if provider == "bybit_spot":
            if (
                self.sequence_semantics != "bybit_update_id_and_cross_sequence"
                or type(self.sequence_metadata.get("update_id")) is not int
                or type(self.sequence_metadata.get("cross_sequence")) is not int
                or self.sequence_id != str(self.sequence_metadata["update_id"])
            ):
                raise ValueError("Bybit update/cross-sequence evidence is invalid")
        elif provider == "okx_spot":
            if (
                self.sequence_semantics != "okx_seq_id_prev_seq_id"
                or type(self.sequence_metadata.get("seq_id")) is not int
                or type(self.sequence_metadata.get("prev_seq_id")) is not int
                or self.sequence_id != str(self.sequence_metadata["seq_id"])
            ):
                raise ValueError("OKX seqId/prevSeqId evidence is invalid")
        elif provider == "coinbase_exchange":
            if self.sequence_id is not None or self.sequence_metadata.get("sequence_valid") is not True:
                raise ValueError("Coinbase sequence continuity must be validated")
        elif provider == "kraken_spot":
            if self.sequence_id is not None or self.sequence_metadata.get("checksum_valid") is not True:
                raise ValueError("Kraken CRC32 checksum must be validated")
        elif provider == "binance":
            if (
                self.sequence_id is None or not self.sequence_id.isascii()
                or not self.sequence_id.isdigit()
            ):
                raise ValueError("Binance native update ID is required")


@dataclass(frozen=True, slots=True)
class VenueTradeSample:
    """One venue-local Spot trade; venue trade IDs are not globally unique."""

    identity: VenueMarketIdentity
    source_id: str
    venue_trade_id: str
    side: str
    price: Decimal
    base_quantity: Decimal
    event_time: datetime
    received_at: datetime
    persisted_at: datetime
    persistence_receipt_id: int
    raw_payload_sha256: str
    normalized_payload_sha256: str

    def __post_init__(self) -> None:
        if not isinstance(self.identity, VenueMarketIdentity):
            raise ValueError("identity must be VenueMarketIdentity")
        if self.source_id != _PROVIDER_LINEAGE[self.identity.provider_id][1]:
            raise ValueError("trade source ID does not match provider")
        if not isinstance(self.venue_trade_id, str) or not self.venue_trade_id or len(self.venue_trade_id) > 160:
            raise ValueError("venue trade ID is invalid")
        if self.side not in {"buy", "sell"}:
            raise ValueError("trade side must be buy or sell")
        object.__setattr__(self, "price", _decimal(self.price, "price"))
        object.__setattr__(self, "base_quantity", _decimal(self.base_quantity, "base_quantity"))
        for field in ("event_time", "received_at", "persisted_at"):
            _require_aware(getattr(self, field), field)
        if not self.event_time <= self.received_at <= self.persisted_at:
            raise ValueError("trade timestamps must be event <= receive <= persist")
        if type(self.persistence_receipt_id) is not int or self.persistence_receipt_id <= 0:
            raise ValueError("trade persistence receipt ID must be a positive database row ID")
        _require_digest(self.raw_payload_sha256, "raw_payload_sha256")
        _require_digest(self.normalized_payload_sha256, "normalized_payload_sha256")



@dataclass(frozen=True, slots=True)
class VenueMarketDataBundle:
    """One venue's fresh, persisted book+trade pair; never a cross-venue composite.

    persistence_receipt_id must be the actual positive row ID returned by the
    corresponding storage save method. This bundle validates the receipt marker,
    identity and freshness; it does not independently query the database.
    """

    book: VenueL2Sample
    trade: VenueTradeSample
    checked_at: datetime
    max_book_age_seconds: int = 15
    max_trade_age_seconds: int = 30

    def __post_init__(self) -> None:
        if not isinstance(self.book, VenueL2Sample) or not isinstance(self.trade, VenueTradeSample):
            raise ValueError("bundle requires one L2 sample and one trade sample")
        if self.book.identity != self.trade.identity:
            raise ValueError("book and trade must have the exact same venue and Spot market identity")
        _require_aware(self.checked_at, "checked_at")
        for field in ("max_book_age_seconds", "max_trade_age_seconds"):
            value = getattr(self, field)
            if type(value) is not int or value <= 0:
                raise ValueError(f"{field} must be a positive integer")
        if self.book.persisted_at > self.checked_at or self.trade.persisted_at > self.checked_at:
            raise ValueError("persisted market evidence cannot be from the future")
        book_age = (self.checked_at - self.book.received_at).total_seconds()
        trade_age = (self.checked_at - self.trade.received_at).total_seconds()
        if book_age < 0 or book_age > self.max_book_age_seconds:
            raise ValueError("venue L2 evidence is stale or future-dated")
        if trade_age < 0 or trade_age > self.max_trade_age_seconds:
            raise ValueError("venue trade evidence is stale or future-dated")
