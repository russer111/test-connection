"""Fail-closed evidence contract joining live stream health and flow analytics."""
from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, replace
from datetime import UTC, datetime
import math
from typing import Any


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


def _timestamp_age(value: Any, now: datetime) -> float | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        timestamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if timestamp.tzinfo is None or timestamp.utcoffset() is None:
        return None
    raw_age = (now - timestamp.astimezone(UTC)).total_seconds()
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
        if self.status == "healthy":
            if self.reasons:
                raise ValueError("healthy market-data evidence cannot contain block reasons")
            if (
                self.candle_status != "healthy"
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
            ):
                raise ValueError("healthy market-data evidence is incomplete or outside freshness limits")
        elif not self.reasons:
            raise ValueError("blocked market-data evidence requires at least one reason")

    @property
    def is_healthy(self) -> bool:
        return self.status == "healthy" and not self.reasons

    def to_payload(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "checked_at": self.checked_at.astimezone(UTC).isoformat(),
            "status": self.status,
            "reasons": list(self.reasons),
            "candle_status": self.candle_status,
            "aggregate_trade_stream_status": self.aggregate_trade_stream_status,
            "orderbook_stream_status": self.orderbook_stream_status,
            "flow_trade_status": self.flow_trade_status,
            "flow_orderbook_status": self.flow_orderbook_status,
            "trade_coverage": self.trade_coverage,
            "trade_age_seconds": self.trade_age_seconds,
            "trade_heartbeat_age_seconds": self.trade_heartbeat_age_seconds,
            "book_sample_age_seconds": self.book_sample_age_seconds,
            "book_heartbeat_age_seconds": self.book_heartbeat_age_seconds,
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
        if _timestamp_age(trade_source.get("last_trade_time"), checked_at) is None:
            fail("flow_last_trade_timestamp_invalid_or_future")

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
        if book_sample_age is None or book_sample_age > _SAMPLE_MAX_AGE_SECONDS:
            fail("flow_orderbook_sample_timestamp_invalid_or_stale")

        buckets = flow.get("data")
        if not isinstance(buckets, list) or not buckets:
            fail("flow_buckets_missing")
        else:
            latest_bucket = _mapping(buckets[-1])
            book_context = _mapping(latest_bucket.get("orderbook_context"))
            if book_context.get("status") != "fresh":
                fail("latest_bucket_orderbook_context_not_fresh")

        status = "healthy" if not reasons else "blocked"
        return cls(
            symbol=normalized,
            checked_at=checked_at,
            status=status,
            reasons=tuple(reasons),
            candle_status=candle_status,
            aggregate_trade_stream_status=trade_stream_status,
            orderbook_stream_status=orderbook_stream_status,
            flow_trade_status=flow_trade_status,
            flow_orderbook_status=flow_orderbook_status,
            trade_coverage=coverage,
            trade_age_seconds=trade_age if trade_age is not None else trade_stream_sample_age,
            trade_heartbeat_age_seconds=trade_heartbeat_age,
            book_sample_age_seconds=book_sample_age,
            book_heartbeat_age_seconds=book_heartbeat_age,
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
        if not fetch_errors:
            return report
        reasons = tuple(dict.fromkeys((*report.reasons, *fetch_errors)))
        return replace(report, status="blocked", reasons=reasons)
