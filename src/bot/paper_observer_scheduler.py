"""Opt-in CoinGecko-backed Paper Observer with persistent run recovery."""
from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Mapping

from bot.paper_observer import (
    PaperMarketMark,
    get_paper_run_status,
    run_paper_observer_loop,
    start_paper_run,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PaperObserverSettings:
    enabled: bool = False
    strategy_id: str = ""
    run_id: str = ""
    asset_ids: Mapping[str, str] | None = None
    interval_seconds: int = 60
    max_mark_age_seconds: int = 180

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "PaperObserverSettings":
        env = os.environ if environ is None else environ
        raw_enabled = env.get("PAPER_OBSERVER_ENABLED", "false").strip().lower()
        if raw_enabled not in {"true", "false"}:
            raise ValueError("PAPER_OBSERVER_ENABLED must be true or false")
        if raw_enabled == "false":
            return cls()

        strategy_id = env.get("PAPER_OBSERVER_STRATEGY_ID", "").strip()
        run_id = env.get("PAPER_OBSERVER_RUN_ID", "").strip()
        if not strategy_id or len(strategy_id) > 80:
            raise ValueError("PAPER_OBSERVER_STRATEGY_ID is required and must fit storage limits")
        if not run_id or len(run_id) > 64:
            raise ValueError("PAPER_OBSERVER_RUN_ID is required and must fit storage limits")
        try:
            raw_mapping = json.loads(env.get("PAPER_OBSERVER_ASSET_IDS", "{}"))
        except json.JSONDecodeError as exc:
            raise ValueError("PAPER_OBSERVER_ASSET_IDS must be valid JSON") from exc
        if not isinstance(raw_mapping, dict) or not raw_mapping:
            raise ValueError("PAPER_OBSERVER_ASSET_IDS must be a non-empty JSON object")
        mapping: dict[str, str] = {}
        for raw_asset, raw_id in raw_mapping.items():
            if not isinstance(raw_asset, str) or not isinstance(raw_id, str):
                raise ValueError("observer asset mapping keys and values must be strings")
            asset, provider_id = raw_asset.strip().upper(), raw_id.strip().lower()
            if (
                not asset or len(asset) > 20 or not asset.isalnum()
                or not provider_id or len(provider_id) > 64
                or not all(char.isalnum() or char in "-_" for char in provider_id)
            ):
                raise ValueError("observer asset mapping contains an invalid asset or provider ID")
            if asset in mapping or provider_id in mapping.values():
                raise ValueError("observer asset mapping must be one-to-one")
            mapping[asset] = provider_id
        try:
            interval = int(env.get("PAPER_OBSERVER_INTERVAL_SECONDS", "60"))
            max_age = int(env.get("PAPER_OBSERVER_MAX_MARK_AGE_SECONDS", "180"))
        except (TypeError, ValueError) as exc:
            raise ValueError("observer intervals must be integers") from exc
        if not 15 <= interval <= 3600 or not 15 <= max_age <= 600:
            raise ValueError("observer interval and mark age must be between 15 and 600/3600 seconds")
        return cls(True, strategy_id, run_id, mapping, interval, max_age)


def build_coingecko_mark_provider(*, store: Any, quote_client: Any, asset_ids: Mapping[str, str], max_mark_age_seconds: int):
    """Build strict provider adapter; never infer IDs or accept partial/stale quotes."""
    async def provide(strategy_id: str) -> list[PaperMarketMark]:
        portfolio = await store.get_paper_portfolio(strategy_id, event_limit=1)
        if portfolio is None or portfolio.get("status") != "ACTIVE":
            raise ValueError("paper_portfolio_unavailable")
        positions = portfolio.get("positions")
        if not isinstance(positions, list):
            raise ValueError("paper_positions_invalid")
        assets = sorted({str(item.get("asset") or "").strip().upper() for item in positions})
        if not assets:
            return []
        missing = [asset for asset in assets if not asset or asset not in asset_ids]
        if missing:
            raise ValueError("paper_asset_mapping_missing")
        requested = [asset_ids[asset] for asset in assets]
        response = await quote_client.get_assets_by_ids(requested)
        if (
            not isinstance(response, dict)
            or response.get("stale") is not False
            or response.get("status") not in {"fresh", "cached"}
            or not isinstance(response.get("data"), list)
        ):
            raise ValueError("coingecko_quote_response_untrusted")
        rows = response["data"]
        by_id = {str(row.get("id") or "").lower(): row for row in rows if isinstance(row, dict)}
        if len(by_id) != len(rows) or set(by_id) != set(requested):
            raise ValueError("coingecko_quote_coverage_mismatch")
        marks: list[PaperMarketMark] = []
        now = datetime.now(UTC)
        for asset in assets:
            provider_id = asset_ids[asset]
            row = by_id[provider_id]
            if str(row.get("symbol") or "").strip().upper() != asset:
                raise ValueError("coingecko_symbol_identity_mismatch")
            raw_time = row.get("last_updated")
            try:
                timestamp = datetime.fromisoformat(str(raw_time).replace("Z", "+00:00"))
                if timestamp.tzinfo is None:
                    raise ValueError
                timestamp = timestamp.astimezone(UTC)
                price = Decimal(str(row.get("current_price")))
            except (TypeError, ValueError, InvalidOperation):
                raise ValueError("coingecko_quote_fields_invalid") from None
            if not price.is_finite() or price <= 0:
                raise ValueError("coingecko_price_invalid")
            age = (now - timestamp).total_seconds()
            if age < -1 or age > max_mark_age_seconds:
                raise ValueError("coingecko_quote_timestamp_out_of_range")
            marks.append(PaperMarketMark(
                asset=asset,
                source="coingecko_public_api",
                venue="coingecko",
                symbol=f"{asset}/USD",
                observed_at=timestamp,
                mark_price=price,
                price_type="last",
            ))
        return marks
    return provide


async def validate_observer_portfolio(*, store: Any, strategy_id: str, asset_ids: Mapping[str, str]) -> tuple[str, ...]:
    """Validate the ACTIVE portfolio and exact provider-ID coverage before run creation."""
    portfolio = await store.get_paper_portfolio(strategy_id, event_limit=1)
    if portfolio is None or portfolio.get("status") != "ACTIVE":
        raise ValueError("paper_portfolio_unavailable")
    positions = portfolio.get("positions")
    if not isinstance(positions, list) or any(not isinstance(item, dict) for item in positions):
        raise ValueError("paper_positions_invalid")
    assets = tuple(sorted({str(item.get("asset") or "").strip().upper() for item in positions}))
    if not assets or any(not asset for asset in assets):
        raise ValueError("paper_positions_empty_or_invalid")
    if set(asset_ids) != set(assets):
        raise ValueError("paper_asset_mapping_coverage_mismatch")
    return assets


async def run_paper_observer_scheduler(
    *, store: Any, quote_client: Any, settings: PaperObserverSettings
) -> None:
    """Create or resume one durable run, then supervise sequential read-only cycles."""
    if not settings.enabled:
        return
    existing = await get_paper_run_status(store, run_id=settings.run_id)
    if existing is None:
        # Validate before creating a durable RUNNING run to avoid orphan runs.
        await validate_observer_portfolio(
            store=store,
            strategy_id=settings.strategy_id,
            asset_ids=dict(settings.asset_ids or {}),
        )
        await start_paper_run(
            store,
            run_id=settings.run_id,
            strategy_id=settings.strategy_id,
            config={
                "provider": "coingecko_public_api",
                "asset_ids": dict(settings.asset_ids or {}),
                "interval_seconds": settings.interval_seconds,
                "max_mark_age_seconds": settings.max_mark_age_seconds,
                "live_execution_enabled": False,
            },
        )
    elif existing.get("strategy_id") != settings.strategy_id or existing.get("status") != "RUNNING":
        raise ValueError("configured paper observer run identity mismatch or run is not resumable")
    provider = build_coingecko_mark_provider(
        store=store,
        quote_client=quote_client,
        asset_ids=dict(settings.asset_ids or {}),
        max_mark_age_seconds=settings.max_mark_age_seconds,
    )
    logger.info("Starting read-only Paper Observer run %s", settings.run_id)
    await run_paper_observer_loop(
        store,
        run_id=settings.run_id,
        mark_provider=provider,
        interval_seconds=settings.interval_seconds,
        max_mark_age_seconds=settings.max_mark_age_seconds,
    )
