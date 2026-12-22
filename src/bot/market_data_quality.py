"""Fail-closed evidence contract joining live stream health and flow analytics."""
from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
import math
from typing import Any

from bot.models import MarketObservation


_HEARTBEAT_MAX_AGE_SECONDS = 30
_SAMPLE_MAX_AGE_SECONDS = 30
_CANDLE_MAX_AGE_SECONDS = 180


def _mapping(value: Any) -> Mapping[str, Any]:
    return value if isinstance(value, Mapping) else {}


def _age(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    numeric = float(value)
    if not math.isfinite(numeric) or numeric < 0:
        return None
    return numeric


def _timestamp(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        return None
    return timestamp.astimezone(UTC)


def _timestamp_age(value: Any, now: datetime) -> float | None:
    timestamp = _timestamp(value)
    if timestamp is None:
        return None
    raw_age = (now - timestamp).total_seconds()
    if raw_age < -1:
        return None
    return max(0.0, raw_age)


@dataclass(frozen=True, slots=True)
class MarketDataQualityReport:
    """Immutable evidence summary; healthy means every required BTC source passed."""

    symbol: str
    checked_at: datetime
    status: str
    reasons: tuple[str, ...]
    candle_status: str
    aggregate_trade_stream_status: str
    orderbook_stream_status: str
    flow_trade_status: str
    flow_orderbook_status: str
    trade_coverage: str
    trade_age_seconds: float | None
    trade_heartbeat_age_seconds: float | None
    book_sample_age_seconds: float | None
    book_heartbeat_age_seconds: float | None
    book_sample_observed_at: datetime | None = None
    book_best_bid: str | None = None
    book_best_ask: str | None = None
    book_sample_update_id: int | None = None
    book_sample_symbol: str | None = None
    book_sample_venue: str | None = None
    book_sample_source: str | None = None
    book_sample_source_id: str | None = None
    book_sample_provider: str | None = None
    book_sample_market_type: str | None = None
    book_sample_endpoint_id: str | None = None
    book_sample_upstream_roots: tuple[str, ...] = ()
    book_sample_payload_sha256: str | None = None
    book_sample_provenance_sha256: str | None = None
    book_sample_sequence_id: str | None = None
    book_sample_received_at: datetime | None = None
    book_exchange_event_time: datetime | None = None
    candle_history_status: str = "unknown"
    candle_history_count: int = 0
    candle_history_gap_count: int = 0
    candle_history_future_dated: bool = False
    trade_source_id: str | None = None
    trade_provider: str | None = None
    trade_market_type: str | None = None
    trade_endpoint_ids: tuple[str, ...] = ()
    trade_upstream_roots: tuple[str, ...] = ()
    trade_payload_sha256: str | None = None
    trade_ingested_at: datetime | None = None
    market_observation: MarketObservation | None = None
    market_observation_fingerprint: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.checked_at, datetime) or self.checked_at.tzinfo is None or self.checked_at.utcoffset() is None:
            raise ValueError("checked_at must be timezone-aware")
        if not self.symbol or not self.symbol.isalnum() or len(self.symbol) > 20:
            raise ValueError("symbol must be a valid normalized market symbol")
        if self.status not in {"healthy", "blocked"}:
            raise ValueError("market-data quality status must be healthy or blocked")
        if not isinstance(self.reasons, tuple) or any(not isinstance(item, str) or not item for item in self.reasons):
            raise ValueError("market-data quality reasons must be a tuple of non-empty codes")
        ages = (
            self.trade_age_seconds,
            self.trade_heartbeat_age_seconds,
            self.book_sample_age_seconds,
            self.book_heartbeat_age_seconds,
        )
        if any(value is not None and _age(value) is None for value in ages):
            raise ValueError("market-data quality ages must be finite non-negative numbers")
        if type(self.candle_history_count) is not int or self.candle_history_count < 0:
            raise ValueError("candle history count must be a non-negative integer")
        if type(self.candle_history_gap_count) is not int or self.candle_history_gap_count < 0:
            raise ValueError("candle history gap count must be a non-negative integer")
        if self.status == "healthy":
            if self.reasons:
                raise ValueError("healthy market-data evidence cannot contain block reasons")
            if (
                self.candle_status != "healthy"
                or self.candle_history_status != "healthy"
                or self.candle_history_count < 2
                or self.candle_history_gap_count != 0
                or self.candle_history_future_dated
                or self.aggregate_trade_stream_status != "healthy"
                or self.orderbook_stream_status != "healthy"
                or self.flow_trade_status != "fresh"
                or self.flow_orderbook_status != "healthy"
                or self.trade_coverage != "contiguous_in_sample"
                or any(value is None for value in ages)
                or self.trade_age_seconds > _SAMPLE_MAX_AGE_SECONDS
                or self.trade_heartbeat_age_seconds > _HEARTBEAT_MAX_AGE_SECONDS
                or self.book_sample_age_seconds > _SAMPLE_MAX_AGE_SECONDS
                or self.book_heartbeat_age_seconds > _HEARTBEAT_MAX_AGE_SECONDS
                or self.book_sample_source_id != "binance_spot_l2"
                or self.book_sample_provider != "binance"
                or self.book_sample_market_type != "spot"
                or self.book_sample_endpoint_id != "binance_spot_ws_diff_depth+rest_depth_snapshot"
                or self.book_sample_upstream_roots != ("binance.com",)
                or not isinstance(self.book_sample_payload_sha256, str)
                or len(self.book_sample_payload_sha256) != 64
                or any(ch not in "0123456789abcdef" for ch in self.book_sample_payload_sha256)
                or not isinstance(self.book_sample_provenance_sha256, str)
                or len(self.book_sample_provenance_sha256) != 64
                or any(ch not in "0123456789abcdef" for ch in self.book_sample_provenance_sha256)
                or self.book_sample_sequence_id != str(self.book_sample_update_id)
                or not isinstance(self.book_sample_received_at, datetime)
                or self.book_sample_received_at.tzinfo is None
                or self.book_sample_received_at.utcoffset() is None
                or (self.checked_at - self.book_sample_received_at).total_seconds() < -1
                or (self.checked_at - self.book_sample_received_at).total_seconds() > _SAMPLE_MAX_AGE_SECONDS
                or self.trade_source_id != "binance_spot_aggtrade"
                or self.trade_provider != "binance"
                or self.trade_market_type != "spot"
                or not self.trade_endpoint_ids
                or any(not isinstance(item, str) or item not in {"binance_spot_ws_aggtrade", "binance_spot_rest_aggtrades"} for item in self.trade_endpoint_ids)
                or self.trade_upstream_roots != ("binance.com",)
                or not isinstance(self.trade_payload_sha256, str)
                or len(self.trade_payload_sha256) != 64
                or any(ch not in "0123456789abcdef" for ch in self.trade_payload_sha256)
                or not isinstance(self.trade_ingested_at, datetime)
                or self.trade_ingested_at.tzinfo is None
                or self.trade_ingested_at.utcoffset() is None
                or (self.checked_at - self.trade_ingested_at).total_seconds() < -1
                or (self.checked_at - self.trade_ingested_at).total_seconds() > _SAMPLE_MAX_AGE_SECONDS
            ):
                raise ValueError("healthy market-data evidence is incomplete or outside freshness limits")
        elif not self.reasons:
            raise ValueError("blocked market-data evidence requires at least one reason")

    @property
    def is_healthy(self) -> bool:
        return self.status == "healthy" and not self.reasons

    @staticmethod
    def _observation_fingerprint(market: MarketObservation) -> str:
        import hashlib
        import json

        payload = {
            "venue": market.venue,
            "symbol": market.symbol,
            "observed_at": market.observed_at.astimezone(UTC).isoformat(),
            "bid": str(market.bid) if market.bid is not None else None,
            "ask": str(market.ask) if market.ask is not None else None,
            "last": str(market.last) if market.last is not None else None,
            "metadata": dict(sorted(market.metadata.items())),
        }
        raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def _matches_quality_checked_quote(self, market: MarketObservation) -> bool:
        """Validate the source quote and both clocks before accepting its identity."""
        sample_time = self.book_sample_observed_at
        exchange_time = self.book_exchange_event_time
        if (
            not self.is_healthy
            or self.symbol != "BTCUSDT"
            or sample_time is None
            or exchange_time is None
            or not isinstance(market.observed_at, datetime)
            or market.observed_at.tzinfo is None
            or market.observed_at.utcoffset() is None
            or self.book_best_bid is None
            or self.book_best_ask is None
            or type(self.book_sample_update_id) is not int
            or self.book_sample_update_id < 0
            or self.book_sample_symbol != "BTCUSDT"
            or self.book_sample_venue != "binance"
            or self.book_sample_source != "binance_spot_diff_depth"
            or self.book_sample_source_id != "binance_spot_l2"
            or self.book_sample_provider != "binance"
            or self.book_sample_market_type != "spot"
            or self.book_sample_endpoint_id != "binance_spot_ws_diff_depth+rest_depth_snapshot"
            or self.book_sample_upstream_roots != ("binance.com",)
            or not isinstance(self.book_sample_payload_sha256, str)
            or len(self.book_sample_payload_sha256) != 64
            or not isinstance(self.book_sample_provenance_sha256, str)
            or len(self.book_sample_provenance_sha256) != 64
            or self.book_sample_sequence_id != str(self.book_sample_update_id)
            or self.book_sample_received_at is None
        ):
            return False
        sample_age = (self.checked_at.astimezone(UTC) - sample_time.astimezone(UTC)).total_seconds()
        exchange_age = (self.checked_at.astimezone(UTC) - exchange_time.astimezone(UTC)).total_seconds()
        received_age = (self.checked_at.astimezone(UTC) - self.book_sample_received_at.astimezone(UTC)).total_seconds()
        if sample_age < -1 or sample_age > _SAMPLE_MAX_AGE_SECONDS:
            return False
        if exchange_age < -1 or exchange_age > _SAMPLE_MAX_AGE_SECONDS:
            return False
        if received_age < -1 or received_age > _SAMPLE_MAX_AGE_SECONDS:
            return False
        try:
            return (
                market.venue.strip().lower() == "paper"
                and market.symbol.strip().upper() == "BTC/USDT"
                and market.metadata.get("source_venue") == self.book_sample_venue
                and market.observed_at.astimezone(UTC) == sample_time.astimezone(UTC)
                and market.bid is not None
                and market.ask is not None
                and market.bid == Decimal(self.book_best_bid)
                and market.ask == Decimal(self.book_best_ask)
                and market.metadata.get("source") == self.book_sample_source
                and market.metadata.get("source_id") == self.book_sample_source_id
                and market.metadata.get("source_provider") == self.book_sample_provider
                and market.metadata.get("source_market_type") == self.book_sample_market_type
                and market.metadata.get("source_endpoint_id") == self.book_sample_endpoint_id
                and market.metadata.get("source_upstream_roots") == ",".join(self.book_sample_upstream_roots)
                and market.metadata.get("source_payload_sha256") == self.book_sample_payload_sha256
                and market.metadata.get("source_provenance_sha256") == self.book_sample_provenance_sha256
                and market.metadata.get("source_sequence_id") == self.book_sample_sequence_id
                and market.metadata.get("source_received_at") == self.book_sample_received_at.astimezone(UTC).isoformat()
                and market.metadata.get("source_symbol") == self.book_sample_symbol
                and market.metadata.get("quote_currency") == "USDT"
                and market.metadata.get("source_update_id") == str(self.book_sample_update_id)
                and market.metadata.get("exchange_event_time")
                == exchange_time.astimezone(UTC).isoformat()
            )
        except (AttributeError, InvalidOperation, TypeError, ValueError):
            return False

    def bind_market_observation(self, market: MarketObservation) -> "MarketDataQualityReport":
        """Bind healthy evidence to one exact, fresh Binance L2 observation."""
        if not isinstance(market, MarketObservation) or not self._matches_quality_checked_quote(market):
            raise ValueError("market observation does not match the quality-checked Binance book sample")
        return replace(
            self,
            market_observation=market,
            market_observation_fingerprint=self._observation_fingerprint(market),
        )

    def is_bound_to(self, market: MarketObservation | None) -> bool:
        if not isinstance(market, MarketObservation) or self.market_observation is None:
            return False
        try:
            return (
                self.market_observation_fingerprint is not None
                and self._matches_quality_checked_quote(market)
                and self._observation_fingerprint(market) == self.market_observation_fingerprint
                and self._observation_fingerprint(self.market_observation) == self.market_observation_fingerprint
            )
        except (AttributeError, TypeError, ValueError):
            return False

    def to_payload(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "checked_at": self.checked_at.astimezone(UTC).isoformat(),
            "status": self.status,
            "reasons": list(self.reasons),
            "candle_status": self.candle_status,
            "candle_history_status": self.candle_history_status,
            "candle_history_count": self.candle_history_count,
            "candle_history_gap_count": self.candle_history_gap_count,
            "candle_history_future_dated": self.candle_history_future_dated,
            "aggregate_trade_stream_status": self.aggregate_trade_stream_status,
            "orderbook_stream_status": self.orderbook_stream_status,
            "flow_trade_status": self.flow_trade_status,
            "flow_orderbook_status": self.flow_orderbook_status,
            "trade_coverage": self.trade_coverage,
            "trade_source_id": self.trade_source_id,
            "trade_provider": self.trade_provider,
            "trade_market_type": self.trade_market_type,
            "trade_endpoint_ids": list(self.trade_endpoint_ids),
            "trade_upstream_roots": list(self.trade_upstream_roots),
            "trade_payload_sha256": self.trade_payload_sha256,
            "trade_ingested_at": self.trade_ingested_at.astimezone(UTC).isoformat() if self.trade_ingested_at else None,
            "trade_age_seconds": self.trade_age_seconds,
            "trade_heartbeat_age_seconds": self.trade_heartbeat_age_seconds,
            "book_sample_age_seconds": self.book_sample_age_seconds,
            "book_heartbeat_age_seconds": self.book_heartbeat_age_seconds,
            "book_sample_observed_at": self.book_sample_observed_at.astimezone(UTC).isoformat() if self.book_sample_observed_at else None,
            "book_best_bid": self.book_best_bid,
            "book_best_ask": self.book_best_ask,
            "book_sample_update_id": self.book_sample_update_id,
            "book_sample_symbol": self.book_sample_symbol,
            "book_sample_venue": self.book_sample_venue,
            "book_sample_source": self.book_sample_source,
            "book_sample_source_id": self.book_sample_source_id,
            "book_sample_provider": self.book_sample_provider,
            "book_sample_market_type": self.book_sample_market_type,
            "book_sample_endpoint_id": self.book_sample_endpoint_id,
            "book_sample_upstream_roots": list(self.book_sample_upstream_roots),
            "book_sample_payload_sha256": self.book_sample_payload_sha256,
            "book_sample_provenance_sha256": self.book_sample_provenance_sha256,
            "book_sample_sequence_id": self.book_sample_sequence_id,
            "book_sample_received_at": self.book_sample_received_at.astimezone(UTC).isoformat() if self.book_sample_received_at else None,
            "book_exchange_event_time": self.book_exchange_event_time.astimezone(UTC).isoformat() if self.book_exchange_event_time else None,
            "market_observation_fingerprint": self.market_observation_fingerprint,
            "market_observation": ({
                "venue": self.market_observation.venue,
                "symbol": self.market_observation.symbol,
                "observed_at": self.market_observation.observed_at.astimezone(UTC).isoformat(),
                "bid": str(self.market_observation.bid) if self.market_observation.bid is not None else None,
                "ask": str(self.market_observation.ask) if self.market_observation.ask is not None else None,
                "metadata": dict(self.market_observation.metadata),
            } if self.market_observation is not None else None),
            "execution_authorized": False,
        }

    @classmethod
    def from_payload(
        cls,
        system_status: Mapping[str, Any] | None,
        flow_response: Mapping[str, Any] | None,
        *,
        symbol: str = "BTCUSDT",
        now: datetime | None = None,
    ) -> "MarketDataQualityReport":
        """Parse the system-status and flow-analytics API responses; missing evidence blocks."""
        checked_at = now or datetime.now(UTC)
        if checked_at.tzinfo is None or checked_at.utcoffset() is None:
            raise ValueError("now must be timezone-aware")
        checked_at = checked_at.astimezone(UTC)
        normalized = str(symbol or "").strip().upper()
        reasons: list[str] = []

        def fail(reason: str) -> None:
            if reason not in reasons:
                reasons.append(reason)

        if normalized != "BTCUSDT":
            fail("unsupported_quality_gate_symbol")

        system = _mapping(system_status)
        if system.get("storage") != "ready":
            fail("storage_not_ready")
        if system.get("live_execution_enabled") is not False:
            fail("live_execution_mode_unexpected")

        market_data = _mapping(system.get("market_data"))
        candle = _mapping(market_data.get("bitcoin_1m"))
        candle_status = str(candle.get("status") or "unknown")
        candle_age = _age(candle.get("age_seconds"))
        candle_history_status = str(candle.get("history_status") or "unknown")
        raw_candle_history_count = candle.get("history_count")
        candle_history_count = (
            raw_candle_history_count
            if type(raw_candle_history_count) is int and raw_candle_history_count >= 0
            else 0
        )
        raw_candle_gap_count = candle.get("history_gap_count")
        candle_history_gap_count = (
            raw_candle_gap_count
            if type(raw_candle_gap_count) is int and raw_candle_gap_count >= 0
            else -1
        )
        candle_history_future_dated = candle.get("history_future_dated") is not False
        if candle_history_status != "healthy":
            fail("bitcoin_candle_history_not_contiguous")
        if candle_history_count < 2:
            fail("bitcoin_candle_history_insufficient")
        if candle_history_gap_count != 0:
            fail("bitcoin_candle_history_gap_count_invalid_or_nonzero")
        if candle_history_future_dated:
            fail("bitcoin_candle_history_future_or_unknown")
        if candle_status != "healthy":
            fail("bitcoin_candle_not_healthy")
        if candle.get("future_dated") is not False:
            fail("bitcoin_candle_future_or_unknown")
        if candle_age is None or candle_age > _CANDLE_MAX_AGE_SECONDS:
            fail("bitcoin_candle_age_invalid_or_stale")

        stream_health = _mapping(system.get("stream_health"))

        def check_stream(key: str, reason_prefix: str) -> tuple[str, float | None, str, float | None]:
            stream = _mapping(stream_health.get(key))
            status = str(stream.get("status") or "unknown")
            if status != "healthy":
                fail(f"{reason_prefix}_stream_not_healthy")
            heartbeat = _mapping(stream.get("heartbeat"))
            heartbeat_status = str(heartbeat.get("status") or "unknown")
            heartbeat_age = _age(heartbeat.get("age_seconds"))
            if heartbeat_status != "healthy":
                fail(f"{reason_prefix}_heartbeat_not_healthy")
            if heartbeat.get("future_dated") is not False:
                fail(f"{reason_prefix}_heartbeat_future_or_unknown")
            if heartbeat_age is None or heartbeat_age > _HEARTBEAT_MAX_AGE_SECONDS:
                fail(f"{reason_prefix}_heartbeat_age_invalid_or_stale")
            sample = _mapping(stream.get("sample"))
            sample_status = str(sample.get("status") or "unknown")
            sample_age = _age(sample.get("age_seconds"))
            if sample_status != "healthy":
                fail(f"{reason_prefix}_sample_not_healthy")
            if sample.get("future_dated") is not False:
                fail(f"{reason_prefix}_sample_future_or_unknown")
            if sample_age is None or sample_age > _SAMPLE_MAX_AGE_SECONDS:
                fail(f"{reason_prefix}_sample_age_invalid_or_stale")
            return status, heartbeat_age, sample_status, sample_age

        trade_stream_status, trade_heartbeat_age, _, trade_stream_sample_age = check_stream(
            "aggtrade_" + normalized.lower(), "aggregate_trade"
        )
        orderbook_stream_status, book_heartbeat_age, _, _ = check_stream(
            "orderbook_" + normalized.lower(), "orderbook"
        )

        flow_envelope = _mapping(flow_response)
        if str(flow_envelope.get("symbol") or "").upper() != normalized:
            fail("flow_symbol_missing_or_mismatched")
        flow = _mapping(flow_envelope.get("data"))
        if not flow:
            fail("flow_analytics_missing")

        coverage = str(flow.get("trade_coverage") or "unknown")
        if coverage != "contiguous_in_sample":
            fail("trade_coverage_not_contiguous")
        if flow.get("trades_truncated") is not False:
            fail("trade_history_truncated_or_unknown")
        for key, reason in (
            ("trade_id_gap_count", "trade_id_gaps_detected"),
            ("duplicate_trade_id_count", "duplicate_trade_ids_detected"),
            ("future_dated_trade_count", "future_dated_trades_detected"),
        ):
            value = flow.get(key)
            if isinstance(value, bool) or not isinstance(value, int) or value != 0:
                fail(reason)

        source_health = _mapping(flow.get("source_health"))
        trade_source = _mapping(source_health.get("aggregate_trades"))
        trade_source_id = trade_source.get("source_id")
        trade_provider = trade_source.get("provider")
        trade_market_type = trade_source.get("market_type")
        trade_endpoints_raw = trade_source.get("endpoint_ids")
        trade_endpoints = (
            tuple(trade_endpoints_raw)
            if isinstance(trade_endpoints_raw, list)
            and all(isinstance(item, str) and item in {"binance_spot_ws_aggtrade", "binance_spot_rest_aggtrades"} for item in trade_endpoints_raw)
            and trade_endpoints_raw
            else ()
        )
        trade_roots = trade_source.get("upstream_roots")
        trade_payload_hash = trade_source.get("payload_sha256")
        trade_ingested_at = _timestamp(trade_source.get("ingested_at"))
        trade_ingested_age = _timestamp_age(trade_source.get("ingested_at"), checked_at)
        if (
            trade_source_id != "binance_spot_aggtrade"
            or trade_provider != "binance"
            or trade_market_type != "spot"
            or not trade_endpoints
            or trade_roots != ["binance.com"]
            or not isinstance(trade_payload_hash, str)
            or len(trade_payload_hash) != 64
            or any(ch not in "0123456789abcdef" for ch in trade_payload_hash)
            or trade_source.get("provenance_valid") is not True
            or trade_ingested_at is None
            or trade_ingested_age is None
            or trade_ingested_age > _SAMPLE_MAX_AGE_SECONDS
        ):
            fail("flow_trade_provenance_missing_invalid_or_untrusted")
        flow_trade_status = str(trade_source.get("status") or "unknown")
        if flow_trade_status != "fresh" or trade_source.get("trade_freshness") != "fresh":
            fail("flow_trade_source_not_fresh")
        if trade_source.get("heartbeat_future_dated") is not False:
            fail("flow_trade_heartbeat_future_or_unknown")
        flow_trade_heartbeat_age = _age(trade_source.get("heartbeat_age_seconds"))
        if flow_trade_heartbeat_age is None or flow_trade_heartbeat_age > _HEARTBEAT_MAX_AGE_SECONDS:
            fail("flow_trade_heartbeat_age_invalid_or_stale")
        trade_age = _age(trade_source.get("trade_age_seconds"))
        if trade_age is None or trade_age > _SAMPLE_MAX_AGE_SECONDS:
            fail("flow_trade_age_invalid_or_stale")
        last_trade_time = _timestamp(trade_source.get("last_trade_time"))
        if last_trade_time is None or _timestamp_age(trade_source.get("last_trade_time"), checked_at) is None:
            fail("flow_last_trade_timestamp_invalid_or_future")

        # Cross-feed consistency: a fresh trade cannot be newer than the close
        # boundary of the latest candle returned by the candle provider.
        candle_close_time = _timestamp(candle.get("last_candle_close_time"))
        if candle_close_time is None:
            fail("bitcoin_candle_close_timestamp_missing_or_invalid")
        elif last_trade_time is not None and last_trade_time > candle_close_time + timedelta(seconds=1):
            fail("bitcoin_candle_lags_latest_trade")

        book_source = _mapping(source_health.get("orderbook"))
        flow_orderbook_status = str(book_source.get("status") or "unknown")
        if flow_orderbook_status != "healthy" or book_source.get("collector_heartbeat") != "healthy":
            fail("flow_orderbook_source_not_healthy")
        if book_source.get("heartbeat_future_dated") is not False:
            fail("flow_orderbook_heartbeat_future_or_unknown")
        flow_book_heartbeat_age = _age(book_source.get("heartbeat_age_seconds"))
        if flow_book_heartbeat_age is None or flow_book_heartbeat_age > _HEARTBEAT_MAX_AGE_SECONDS:
            fail("flow_orderbook_heartbeat_age_invalid_or_stale")
        book_sample = _mapping(book_source.get("sample"))
        if book_sample.get("status") != "healthy":
            fail("flow_orderbook_sample_not_healthy")
        if _age(book_sample.get("age_seconds")) is None or _age(book_sample.get("age_seconds")) > _SAMPLE_MAX_AGE_SECONDS:
            fail("flow_orderbook_sample_age_invalid_or_stale")
        book_sample_age = _timestamp_age(book_sample.get("last_observed_at"), checked_at)
        book_sample_observed_at = None
        if isinstance(book_sample.get("last_observed_at"), str):
            try:
                parsed_sample_time = datetime.fromisoformat(book_sample["last_observed_at"].replace("Z", "+00:00"))
                if parsed_sample_time.tzinfo is not None and parsed_sample_time.utcoffset() is not None:
                    book_sample_observed_at = parsed_sample_time.astimezone(UTC)
            except ValueError:
                pass
        if book_sample_age is None or book_sample_age > _SAMPLE_MAX_AGE_SECONDS or book_sample_observed_at is None:
            fail("flow_orderbook_sample_timestamp_invalid_or_stale")
        sample_symbol = str(book_sample.get("symbol") or "").upper()
        sample_venue = str(book_sample.get("venue") or "").lower()
        sample_source = str(book_sample.get("source") or "")
        source_id = book_sample.get("source_id")
        source_provider = book_sample.get("provider")
        market_type = book_sample.get("market_type")
        endpoint_id = book_sample.get("endpoint_id")
        upstream_roots_raw = book_sample.get("upstream_roots")
        upstream_roots = (
            tuple(upstream_roots_raw)
            if isinstance(upstream_roots_raw, list)
            and all(isinstance(item, str) and item for item in upstream_roots_raw)
            else ()
        )
        payload_sha256 = book_sample.get("payload_sha256")
        provenance_sha256 = book_sample.get("provenance_sha256")
        sequence_id = book_sample.get("sequence_id")
        raw_update_id = book_sample.get("last_update_id")
        book_sample_update_id = raw_update_id if type(raw_update_id) is int and raw_update_id >= 0 else None
        received_at = _timestamp(book_sample.get("received_at"))
        received_age = _timestamp_age(book_sample.get("received_at"), checked_at)
        if received_age is None or received_age > _SAMPLE_MAX_AGE_SECONDS:
            fail("flow_orderbook_receive_timestamp_invalid_or_stale")
        if sample_symbol != normalized:
            fail("flow_orderbook_quote_symbol_mismatch")
        if book_sample.get("quote_currency") != "USDT":
            fail("flow_orderbook_quote_currency_mismatch")
        if sample_venue != "binance" or sample_source != "binance_spot_diff_depth":
            fail("flow_orderbook_quote_source_untrusted")
        elif (
            source_id != "binance_spot_l2"
            or source_provider != "binance"
            or market_type != "spot"
            or endpoint_id != "binance_spot_ws_diff_depth+rest_depth_snapshot"
            or upstream_roots != ("binance.com",)
            or not isinstance(payload_sha256, str)
            or len(payload_sha256) != 64
            or any(ch not in "0123456789abcdef" for ch in payload_sha256)
            or not isinstance(provenance_sha256, str)
            or len(provenance_sha256) != 64
            or any(ch not in "0123456789abcdef" for ch in provenance_sha256)
            or not isinstance(sequence_id, str)
            or book_sample_update_id is None
            or sequence_id != str(book_sample_update_id)
            or book_sample.get("provenance_valid") is not True
        ):
            fail("flow_orderbook_provenance_missing_invalid_or_untrusted")

        def quote_decimal(value: Any) -> str | None:
            try:
                amount = Decimal(str(value))
            except (InvalidOperation, TypeError, ValueError):
                return None
            return str(amount) if amount.is_finite() and amount > 0 else None

        book_best_bid = quote_decimal(book_sample.get("best_bid"))
        book_best_ask = quote_decimal(book_sample.get("best_ask"))
        if book_sample_update_id is None:
            fail("flow_orderbook_update_identity_missing_or_invalid")
        if book_best_bid is None or book_best_ask is None or Decimal(book_best_bid) >= Decimal(book_best_ask):
            fail("flow_orderbook_quote_invalid_or_crossed")
        exchange_event_time = None
        exchange_raw = book_sample.get("exchange_event_time")
        if isinstance(exchange_raw, str):
            try:
                parsed_exchange_time = datetime.fromisoformat(exchange_raw.replace("Z", "+00:00"))
                if parsed_exchange_time.tzinfo is not None and parsed_exchange_time.utcoffset() is not None:
                    exchange_event_time = parsed_exchange_time.astimezone(UTC)
            except ValueError:
                pass
        exchange_age = (checked_at - exchange_event_time).total_seconds() if exchange_event_time else None
        if exchange_age is None or exchange_age < -1 or exchange_age > _SAMPLE_MAX_AGE_SECONDS:
            fail("flow_orderbook_exchange_timestamp_invalid_or_stale")

        buckets = flow.get("data")
        if not isinstance(buckets, list) or not buckets:
            fail("flow_buckets_missing")
        else:
            latest_bucket = _mapping(buckets[-1])
            book_context = _mapping(latest_bucket.get("orderbook_context"))
            if book_context.get("status") != "fresh":
                fail("latest_bucket_orderbook_context_not_fresh")
            if book_context.get("data_status") != "sequence_synchronised":
                fail("latest_bucket_orderbook_data_status_not_synchronised")
            if book_context.get("quote_currency") != "USDT":
                fail("latest_bucket_orderbook_quote_currency_mismatch")
            try:
                spread_value = Decimal(str(book_context.get("spread_bps")))
            except (InvalidOperation, TypeError, ValueError):
                spread_value = None
            if spread_value is None or not spread_value.is_finite() or spread_value < 0:
                fail("latest_bucket_orderbook_spread_missing_or_invalid")
            try:
                depth_imbalance_value = Decimal(str(book_context.get("depth_imbalance")))
            except (InvalidOperation, TypeError, ValueError):
                depth_imbalance_value = None
            if (
                depth_imbalance_value is None
                or not depth_imbalance_value.is_finite()
                or not Decimal("-1") <= depth_imbalance_value <= Decimal("1")
            ):
                fail("latest_bucket_orderbook_depth_missing_or_invalid")

        status = "healthy" if not reasons else "blocked"
        return cls(
            symbol=normalized,
            checked_at=checked_at,
            status=status,
            reasons=tuple(reasons),
            candle_status=candle_status,
            candle_history_status=candle_history_status,
            candle_history_count=candle_history_count,
            candle_history_gap_count=max(0, candle_history_gap_count),
            candle_history_future_dated=candle_history_future_dated,
            aggregate_trade_stream_status=trade_stream_status,
            orderbook_stream_status=orderbook_stream_status,
            flow_trade_status=flow_trade_status,
            flow_orderbook_status=flow_orderbook_status,
            trade_coverage=coverage,
            trade_source_id=trade_source_id if isinstance(trade_source_id, str) else None,
            trade_provider=trade_provider if isinstance(trade_provider, str) else None,
            trade_market_type=trade_market_type if isinstance(trade_market_type, str) else None,
            trade_endpoint_ids=trade_endpoints,
            trade_upstream_roots=tuple(trade_roots) if isinstance(trade_roots, list) and all(isinstance(item, str) for item in trade_roots) else (),
            trade_payload_sha256=trade_payload_hash if isinstance(trade_payload_hash, str) else None,
            trade_ingested_at=trade_ingested_at,
            trade_age_seconds=trade_age if trade_age is not None else trade_stream_sample_age,
            trade_heartbeat_age_seconds=trade_heartbeat_age,
            book_sample_age_seconds=book_sample_age,
            book_heartbeat_age_seconds=book_heartbeat_age,
            book_sample_observed_at=book_sample_observed_at,
            book_best_bid=book_best_bid,
            book_best_ask=book_best_ask,
            book_sample_update_id=book_sample_update_id,
            book_sample_symbol=sample_symbol,
            book_sample_venue=sample_venue,
            book_sample_source=sample_source,
            book_sample_source_id=source_id if isinstance(source_id, str) else None,
            book_sample_provider=source_provider if isinstance(source_provider, str) else None,
            book_sample_market_type=market_type if isinstance(market_type, str) else None,
            book_sample_endpoint_id=endpoint_id if isinstance(endpoint_id, str) else None,
            book_sample_upstream_roots=upstream_roots,
            book_sample_payload_sha256=payload_sha256 if isinstance(payload_sha256, str) else None,
            book_sample_provenance_sha256=provenance_sha256 if isinstance(provenance_sha256, str) else None,
            book_sample_sequence_id=sequence_id if isinstance(sequence_id, str) else None,
            book_sample_received_at=received_at,
            book_exchange_event_time=exchange_event_time,
        )



class MarketDataEvidenceProvider:
    """Read-only adapter that gathers both API payloads and creates one fail-closed report.

    Fetchers are injected so callers can use an authenticated internal API client or
    in-process API adapter without this module owning credentials or network access.
    """

    def __init__(
        self,
        *,
        fetch_system_status: Callable[[], Awaitable[Mapping[str, Any]]],
        fetch_flow_analytics: Callable[[str], Awaitable[Mapping[str, Any]]],
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._fetch_system_status = fetch_system_status
        self._fetch_flow_analytics = fetch_flow_analytics
        self._clock = clock or (lambda: datetime.now(UTC))

    async def collect(self, *, symbol: str = "BTCUSDT") -> MarketDataQualityReport:
        system_status: Mapping[str, Any] | None = None
        flow_analytics: Mapping[str, Any] | None = None
        fetch_errors: list[str] = []

        try:
            system_status = await self._fetch_system_status()
        except Exception:
            fetch_errors.append("system_status_fetch_failed")

        try:
            flow_analytics = await self._fetch_flow_analytics(symbol)
        except Exception:
            fetch_errors.append("flow_analytics_fetch_failed")

        report = MarketDataQualityReport.from_payload(
            system_status,
            flow_analytics,
            symbol=symbol,
            now=self._clock(),
        )
        if not fetch_errors and report.is_healthy:
            try:
                assert report.book_sample_observed_at is not None
                assert report.book_exchange_event_time is not None
                observation = MarketObservation(
                    venue="paper",
                    symbol="BTC/USDT",
                    observed_at=report.book_sample_observed_at,
                    bid=Decimal(report.book_best_bid),
                    ask=Decimal(report.book_best_ask),
                    metadata={
                        "source": report.book_sample_source or "",
                        "source_id": report.book_sample_source_id or "",
                        "source_provider": report.book_sample_provider or "",
                        "source_market_type": report.book_sample_market_type or "",
                        "source_endpoint_id": report.book_sample_endpoint_id or "",
                        "source_upstream_roots": ",".join(report.book_sample_upstream_roots),
                        "source_payload_sha256": report.book_sample_payload_sha256 or "",
                        "source_provenance_sha256": report.book_sample_provenance_sha256 or "",
                        "source_sequence_id": report.book_sample_sequence_id or "",
                        "source_received_at": report.book_sample_received_at.isoformat() if report.book_sample_received_at else "",
                        "source_venue": report.book_sample_venue or "",
                        "source_symbol": report.book_sample_symbol or "",
                        "quote_currency": "USDT",
                        "source_update_id": str(report.book_sample_update_id),
                        "exchange_event_time": report.book_exchange_event_time.isoformat(),
                    },
                )
                return report.bind_market_observation(observation)
            except (AssertionError, InvalidOperation, TypeError, ValueError):
                fetch_errors.append("market_observation_binding_failed")
        reasons = tuple(dict.fromkeys((*report.reasons, *fetch_errors)))
        return replace(report, status="blocked", reasons=reasons)
