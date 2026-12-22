"""Opt-in scheduler for BTC-denominated paper valuation snapshots.

This worker only reads persisted source observations and writes valuation
snapshots. It never submits orders or enables live execution.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

from bot.paper_btc_valuation_collector import collect_paper_btc_valuation_snapshot

logger = logging.getLogger(__name__)
_SOURCE_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,99}$")


@dataclass(frozen=True)
class PaperBtcValuationSettings:
    enabled: bool = False
    strategy_id: str = ""
    approved_source_ids: frozenset[str] = frozenset()
    interval_seconds: int = 300
    max_quote_age_seconds: int = 180
    required_sources: int = 3
    max_deviation_bps: str = "50"

    def __post_init__(self) -> None:
        if not self.enabled:
            return
        if not isinstance(self.strategy_id, str) or not self.strategy_id.strip() or len(self.strategy_id) > 128:
            raise ValueError("enabled BTC valuation requires a valid strategy_id")
        if not isinstance(self.approved_source_ids, frozenset) or not self.approved_source_ids:
            raise ValueError("enabled BTC valuation requires a non-empty frozenset of approved source IDs")
        if any(
            not isinstance(source_id, str) or not _SOURCE_ID_RE.fullmatch(source_id)
            for source_id in self.approved_source_ids
        ):
            raise ValueError("approved source IDs must be normalized identifiers")
        if type(self.interval_seconds) is not int or not 60 <= self.interval_seconds <= 86400:
            raise ValueError("interval_seconds must be between 60 and 86400")
        if type(self.max_quote_age_seconds) is not int or not 15 <= self.max_quote_age_seconds <= 600:
            raise ValueError("max_quote_age_seconds must be between 15 and 600")
        if (
            type(self.required_sources) is not int
            or not 2 <= self.required_sources <= len(self.approved_source_ids)
        ):
            raise ValueError("required_sources must fit the approved source set")
        try:
            deviation = Decimal(self.max_deviation_bps)
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise ValueError("max_deviation_bps must be a positive finite decimal") from exc
        if not deviation.is_finite() or deviation <= 0 or deviation > Decimal("10000"):
            raise ValueError("max_deviation_bps must be > 0 and <= 10000")

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "PaperBtcValuationSettings":
        env = os.environ if environ is None else environ
        raw_enabled = env.get("PAPER_BTC_VALUATION_ENABLED", "false").strip().lower()
        if raw_enabled not in {"true", "false"}:
            raise ValueError("PAPER_BTC_VALUATION_ENABLED must be true or false")
        if raw_enabled == "false":
            return cls()

        strategy_id = env.get("PAPER_BTC_VALUATION_STRATEGY_ID", "").strip()
        if not strategy_id or len(strategy_id) > 128:
            raise ValueError("PAPER_BTC_VALUATION_STRATEGY_ID is required and must fit storage limits")
        try:
            raw_sources = json.loads(env.get("PAPER_BTC_VALUATION_APPROVED_SOURCE_IDS", "[]"))
        except json.JSONDecodeError as exc:
            raise ValueError("PAPER_BTC_VALUATION_APPROVED_SOURCE_IDS must be valid JSON") from exc
        if not isinstance(raw_sources, list) or not raw_sources:
            raise ValueError("PAPER_BTC_VALUATION_APPROVED_SOURCE_IDS must be a non-empty JSON array")
        sources: list[str] = []
        for raw_source in raw_sources:
            if not isinstance(raw_source, str):
                raise ValueError("approved source IDs must be strings")
            source_id = raw_source.strip().lower()
            if not _SOURCE_ID_RE.fullmatch(source_id) or source_id in sources:
                raise ValueError("approved source IDs must be unique normalized identifiers")
            sources.append(source_id)

        try:
            interval = int(env.get("PAPER_BTC_VALUATION_INTERVAL_SECONDS", "300"))
            max_age = int(env.get("PAPER_BTC_VALUATION_MAX_QUOTE_AGE_SECONDS", "180"))
            required = int(env.get("PAPER_BTC_VALUATION_REQUIRED_SOURCES", "3"))
        except (TypeError, ValueError) as exc:
            raise ValueError("BTC valuation scheduler limits must be integers") from exc
        if not 60 <= interval <= 86400:
            raise ValueError("PAPER_BTC_VALUATION_INTERVAL_SECONDS must be between 60 and 86400")
        if not 15 <= max_age <= 600:
            raise ValueError("PAPER_BTC_VALUATION_MAX_QUOTE_AGE_SECONDS must be between 15 and 600")
        if not 2 <= required <= len(sources):
            raise ValueError("PAPER_BTC_VALUATION_REQUIRED_SOURCES must fit the approved source set")

        raw_deviation = env.get("PAPER_BTC_VALUATION_MAX_DEVIATION_BPS", "50").strip()
        try:
            deviation = Decimal(raw_deviation)
        except (InvalidOperation, ValueError) as exc:
            raise ValueError("PAPER_BTC_VALUATION_MAX_DEVIATION_BPS must be a positive finite decimal") from exc
        if not deviation.is_finite() or deviation <= 0 or deviation > Decimal("10000"):
            raise ValueError("PAPER_BTC_VALUATION_MAX_DEVIATION_BPS must be > 0 and <= 10000")

        return cls(
            enabled=True,
            strategy_id=strategy_id,
            approved_source_ids=frozenset(sources),
            interval_seconds=interval,
            max_quote_age_seconds=max_age,
            required_sources=required,
            max_deviation_bps=str(deviation),
        )


async def run_paper_btc_valuation_scheduler(
    *,
    store: Any,
    research_store: Any,
    settings: PaperBtcValuationSettings,
    collector=collect_paper_btc_valuation_snapshot,
    sleep=asyncio.sleep,
) -> None:
    """Run sequential valuation cycles; cancellation always propagates."""
    if not settings.enabled:
        return
    while True:
        try:
            result = await collector(
                store=store,
                research_store=research_store,
                strategy_id=settings.strategy_id,
                approved_source_ids=set(settings.approved_source_ids),
                max_quote_age_seconds=settings.max_quote_age_seconds,
                required_sources=settings.required_sources,
                max_deviation_bps=settings.max_deviation_bps,
            )
            if result.get("persisted") is True:
                logger.info("BTC paper valuation snapshot persisted for strategy %s", settings.strategy_id)
            else:
                logger.warning(
                    "BTC paper valuation snapshot not persisted for strategy %s: %s",
                    settings.strategy_id,
                    result.get("reason", "unknown"),
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("BTC paper valuation cycle failed for strategy %s", settings.strategy_id)
        await sleep(settings.interval_seconds)
