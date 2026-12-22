"""Opt-in, read-only soak checks for existing BTC market-data evidence endpoints.

This module deliberately has no paper-execution, ledger, strategy, or exchange-account
dependencies. Network access is supplied through injected fetch functions; the optional
CLI uses only the existing read-only API endpoints.
"""
from __future__ import annotations

import asyncio
import logging
import math
import os
import re
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from bot.market_data_quality import MarketDataEvidenceProvider

logger = logging.getLogger("bot.market_data_soak")

FetchSystemStatus = Callable[[], Awaitable[Mapping[str, Any]]]
FetchFlowAnalytics = Callable[[str], Awaitable[Mapping[str, Any]]]


@dataclass(frozen=True, slots=True)
class SoakCycle:
    """Small, bounded health result; never retains provider payloads."""

    cycle: int
    status: str
    checked_at: datetime
    duration_ms: int
    reason_codes: tuple[str, ...]
    source_ages_seconds: tuple[tuple[str, float | None], ...] = ()
    source_metrics: tuple[tuple[str, int | float | bool | str], ...] = ()


@dataclass(frozen=True, slots=True)
class SoakSummary:
    """Aggregate result for a finite soak run."""

    cycles: tuple[SoakCycle, ...]
    cancelled: bool = False

    @property
    def healthy_count(self) -> int:
        return sum(item.status == "healthy" for item in self.cycles)

    @property
    def degraded_count(self) -> int:
        return sum(item.status == "degraded" for item in self.cycles)

    @property
    def blocked_count(self) -> int:
        return sum(item.status == "blocked" for item in self.cycles)

    def to_payload(self) -> dict[str, Any]:
        return {
            "completed_cycles": len(self.cycles),
            "healthy": self.healthy_count,
            "degraded": self.degraded_count,
            "blocked": self.blocked_count,
            "cancelled": self.cancelled,
            "cycles": [
                {
                    "cycle": item.cycle,
                    "status": item.status,
                    "checked_at": item.checked_at.astimezone(UTC).isoformat(),
                    "duration_ms": item.duration_ms,
                    "reason_codes": list(item.reason_codes),
                    "source_ages_seconds": dict(item.source_ages_seconds),
                    "source_metrics": dict(item.source_metrics),
                }
                for item in self.cycles
            ],
        }


def _validate_limits(cycles: int, interval_seconds: float, request_timeout_seconds: float) -> None:
    if type(cycles) is not int or not 1 <= cycles <= 1000:
        raise ValueError("cycles must be an integer between 1 and 1000")
    if isinstance(interval_seconds, bool) or not isinstance(interval_seconds, (int, float)):
        raise ValueError("interval_seconds must be numeric")
    if not math.isfinite(interval_seconds) or not 0 <= interval_seconds <= 3600:
        raise ValueError("interval_seconds must be finite and between 0 and 3600")
    if isinstance(request_timeout_seconds, bool) or not isinstance(request_timeout_seconds, (int, float)):
        raise ValueError("request_timeout_seconds must be numeric")
    if not math.isfinite(request_timeout_seconds) or not 0.1 <= request_timeout_seconds <= 30:
        raise ValueError("request_timeout_seconds must be finite and between 0.1 and 30")


def _cycle_status(reasons: tuple[str, ...]) -> str:
    if not reasons:
        return "healthy"
    if any(reason.endswith("_fetch_failed") or reason == "soak_cycle_failed" for reason in reasons):
        return "blocked"
    return "degraded"


async def run_market_data_soak(
    *,
    fetch_system_status: FetchSystemStatus,
    fetch_flow_analytics: FetchFlowAnalytics,
    cycles: int = 10,
    interval_seconds: float = 15.0,
    request_timeout_seconds: float = 5.0,
    symbol: str = "BTCUSDT",
    clock: Callable[[], datetime] | None = None,
) -> SoakSummary:
    """Poll only existing read-only endpoints for a finite number of cycles."""
    _validate_limits(cycles, interval_seconds, request_timeout_seconds)
    normalized_symbol = str(symbol).strip().upper()
    if re.fullmatch(r"[A-Z0-9]{5,20}", normalized_symbol) is None:
        raise ValueError("symbol must be a normalized market symbol")
    observed_clock = clock or (lambda: datetime.now(UTC))

    async def bounded_system_status() -> Mapping[str, Any]:
        return await asyncio.wait_for(fetch_system_status(), timeout=request_timeout_seconds)

    async def bounded_flow_analytics(requested_symbol: str) -> Mapping[str, Any]:
        return await asyncio.wait_for(
            fetch_flow_analytics(requested_symbol), timeout=request_timeout_seconds
        )

    provider = MarketDataEvidenceProvider(
        fetch_system_status=bounded_system_status,
        fetch_flow_analytics=bounded_flow_analytics,
        clock=observed_clock,
    )
    results: list[SoakCycle] = []
    cancelled = False

    for cycle_number in range(1, cycles + 1):
        started = time.monotonic()
        try:
            report = await provider.collect(symbol=normalized_symbol)
            reasons = tuple(report.reasons)
            status = _cycle_status(reasons)
            checked_at = report.checked_at
            source_ages_seconds = (
                ("trade", report.trade_age_seconds),
                ("trade_heartbeat", report.trade_heartbeat_age_seconds),
                ("orderbook_sample", report.book_sample_age_seconds),
                ("orderbook_heartbeat", report.book_heartbeat_age_seconds),
            )
            source_metrics = (
                ("candle_history_count", report.candle_history_count),
                ("candle_history_gap_count", report.candle_history_gap_count),
            )
        except asyncio.CancelledError:
            cancelled = True
            break
        except Exception:
            source_ages_seconds = ()
            source_metrics = ()
            reasons = ("soak_cycle_failed",)
            status = "blocked"
            try:
                checked_at = observed_clock()
            except Exception:
                checked_at = datetime.now(UTC)
        duration_ms = max(0, int((time.monotonic() - started) * 1000))
        priority_reasons = tuple(
            reason for reason in reasons
            if reason.endswith("_fetch_failed") or reason == "soak_cycle_failed"
        )
        reason_codes = (*priority_reasons, *(
            reason for reason in reasons
            if not reason.endswith("_fetch_failed") and reason != "soak_cycle_failed"
        ))[:32]
        results.append(
            SoakCycle(
                cycle=cycle_number,
                status=status,
                checked_at=checked_at,
                duration_ms=duration_ms,
                reason_codes=reason_codes,
                source_ages_seconds=source_ages_seconds,
                source_metrics=source_metrics,
            )
        )
        logger.info(
            "Read-only market-data soak cycle=%d status=%s duration_ms=%d reasons=%s",
            cycle_number,
            status,
            duration_ms,
            ",".join(reason_codes[:8]) or "none",
        )
        if cycle_number < cycles:
            try:
                await asyncio.sleep(interval_seconds)
            except asyncio.CancelledError:
                cancelled = True
                break

    summary = SoakSummary(cycles=tuple(results), cancelled=cancelled)
    logger.info(
        "Read-only market-data soak finished cycles=%d healthy=%d degraded=%d blocked=%d cancelled=%s",
        len(results),
        summary.healthy_count,
        summary.degraded_count,
        summary.blocked_count,
        summary.cancelled,
    )
    return summary


def _env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.getenv(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


def _env_float(name: str, default: float, minimum: float, maximum: float) -> float:
    raw = os.getenv(name, str(default))
    try:
        value = float(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be numeric") from exc
    if not math.isfinite(value) or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be finite and between {minimum} and {maximum}")
    return value


async def _run_http_soak() -> int:
    if os.getenv("MARKET_DATA_SOAK_ENABLED", "false").strip().lower() not in {"1", "true", "yes"}:
        logger.info("Read-only market-data soak is disabled; set MARKET_DATA_SOAK_ENABLED=true to opt in")
        return 0

    base_url = os.getenv("MARKET_DATA_API_BASE_URL", "").strip().rstrip("/")
    if not base_url.startswith(("https://", "http://")):
        logger.error("MARKET_DATA_API_BASE_URL must be an explicit HTTP(S) base URL")
        return 2

    try:
        cycles = _env_int("MARKET_DATA_SOAK_MAX_CYCLES", 10, 1, 1000)
        interval = _env_float("MARKET_DATA_SOAK_INTERVAL_SECONDS", 15.0, 0.0, 3600.0)
        timeout = _env_float("MARKET_DATA_SOAK_REQUEST_TIMEOUT_SECONDS", 5.0, 0.1, 30.0)
    except ValueError as exc:
        logger.error("Invalid read-only soak configuration: %s", exc)
        return 2

    async with httpx.AsyncClient(base_url=base_url, timeout=timeout, follow_redirects=False) as client:
        async def get_mapping(path: str) -> Mapping[str, Any]:
            response = await client.get(path)
            response.raise_for_status()
            payload = response.json()
            if not isinstance(payload, Mapping):
                raise ValueError("API response must be a JSON object")
            return payload

        async def fetch_system_status() -> Mapping[str, Any]:
            return await get_mapping("/v1/system/status")

        async def fetch_flow_analytics(symbol: str) -> Mapping[str, Any]:
            return await get_mapping(f"/v1/market/flow-analytics/{symbol}")

        summary = await run_market_data_soak(
            fetch_system_status=fetch_system_status,
            fetch_flow_analytics=fetch_flow_analytics,
            cycles=cycles,
            interval_seconds=interval,
            request_timeout_seconds=timeout,
        )
    return 1 if summary.blocked_count or summary.degraded_count else 0


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    raise SystemExit(asyncio.run(_run_http_soak()))


if __name__ == "__main__":
    main()
