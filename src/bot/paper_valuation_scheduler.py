"""Opt-in, fail-closed scheduler for paper portfolio equity snapshots."""
from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Any, Mapping

from bot.paper_valuation_collector import collect_paper_equity_snapshot

logger = logging.getLogger(__name__)
_SYMBOL_RE = re.compile(r"^[A-Z0-9]{2,20}$")
_PROVIDER_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,63}$")


@dataclass(frozen=True)
class PaperValuationSettings:
    enabled: bool = False
    strategy_id: str = ""
    asset_ids: Mapping[str, str] | None = None
    interval_seconds: int = 300
    quote_max_age_seconds: int = 180

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "PaperValuationSettings":
        env = os.environ if environ is None else environ
        raw_enabled = env.get("PAPER_VALUATION_ENABLED", "false").strip().lower()
        if raw_enabled not in {"true", "false"}:
            raise ValueError("PAPER_VALUATION_ENABLED must be true or false")
        if raw_enabled == "false":
            return cls()

        strategy_id = env.get("PAPER_VALUATION_STRATEGY_ID", "").strip()
        if not strategy_id or len(strategy_id) > 128:
            raise ValueError("PAPER_VALUATION_STRATEGY_ID is required when valuation is enabled")
        try:
            raw_mapping = json.loads(env.get("PAPER_ASSET_IDS", "{}"))
        except json.JSONDecodeError as exc:
            raise ValueError("PAPER_ASSET_IDS must be valid JSON") from exc
        if not isinstance(raw_mapping, dict) or not raw_mapping:
            raise ValueError("PAPER_ASSET_IDS must be a non-empty JSON object")

        mapping: dict[str, str] = {}
        for raw_symbol, raw_provider_id in raw_mapping.items():
            if not isinstance(raw_symbol, str) or not isinstance(raw_provider_id, str):
                raise ValueError("PAPER_ASSET_IDS keys and values must be strings")
            symbol = raw_symbol.strip().upper()
            provider_id = raw_provider_id.strip()
            if (
                not _SYMBOL_RE.fullmatch(symbol)
                or not _PROVIDER_ID_RE.fullmatch(provider_id)
                or provider_id != provider_id.lower()
            ):
                raise ValueError("PAPER_ASSET_IDS contains an invalid symbol or provider ID")
            if symbol in mapping:
                raise ValueError("PAPER_ASSET_IDS contains duplicate normalized symbols")
            mapping[symbol] = provider_id
        if len(set(mapping.values())) != len(mapping):
            raise ValueError("PAPER_ASSET_IDS provider IDs must be unique")

        try:
            interval = int(env.get("PAPER_VALUATION_INTERVAL_SECONDS", "300"))
            max_age = int(env.get("PAPER_QUOTE_MAX_AGE_SECONDS", "180"))
        except (TypeError, ValueError) as exc:
            raise ValueError("paper valuation intervals must be integers") from exc
        if not 60 <= interval <= 86400:
            raise ValueError("PAPER_VALUATION_INTERVAL_SECONDS must be between 60 and 86400")
        if not 15 <= max_age <= 600:
            raise ValueError("PAPER_QUOTE_MAX_AGE_SECONDS must be between 15 and 600")

        return cls(
            enabled=True,
            strategy_id=strategy_id,
            asset_ids=mapping,
            interval_seconds=interval,
            quote_max_age_seconds=max_age,
        )


async def run_paper_valuation_scheduler(
    *,
    store: Any,
    quote_client: Any,
    settings: PaperValuationSettings,
    collector=collect_paper_equity_snapshot,
    sleep=asyncio.sleep,
) -> None:
    """Run sequential collection cycles; cancellation always propagates."""
    if not settings.enabled:
        return
    while True:
        try:
            result = await collector(
                store=store,
                quote_client=quote_client,
                strategy_id=settings.strategy_id,
                asset_ids=dict(settings.asset_ids or {}),
                max_quote_age_seconds=settings.quote_max_age_seconds,
            )
            if result.get("persisted") is True:
                logger.info("Paper equity snapshot persisted for strategy %s", settings.strategy_id)
            else:
                logger.warning(
                    "Paper equity snapshot not persisted for strategy %s: %s",
                    settings.strategy_id,
                    result.get("reason", "unknown"),
                )
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Paper equity valuation cycle failed for strategy %s", settings.strategy_id)
        await sleep(settings.interval_seconds)
