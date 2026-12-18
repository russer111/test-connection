"""Orchestrate read-only paper mark-to-market and immutable snapshot persistence."""
from __future__ import annotations

import hashlib
from datetime import UTC, datetime
from typing import Any, Mapping

from bot.paper_valuation import value_paper_positions


async def collect_paper_equity_snapshot(
    *,
    store: Any,
    quote_client: Any,
    strategy_id: str,
    asset_ids: Mapping[str, str],
    observed_at: datetime | None = None,
    max_quote_age_seconds: int = 180,
) -> dict[str, Any]:
    """Collect and persist one snapshot only when every position has a fresh quote.

    Provider identity must be explicitly configured by the caller. A stale
    provider cache, missing mapping, partial portfolio valuation, or malformed
    response never produces an equity snapshot.
    """
    now = observed_at or datetime.now(UTC)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("observed_at must be timezone-aware")
    now = now.astimezone(UTC)
    portfolio = await store.get_paper_portfolio(strategy_id, event_limit=1)
    if portfolio is None:
        raise ValueError("paper portfolio does not exist")
    if portfolio.get("live_execution_enabled") is not False:
        raise ValueError("paper portfolio must explicitly keep live execution disabled")
    if portfolio.get("base_currency") != "USD":
        raise ValueError("only USD paper portfolios are supported")

    positions = portfolio.get("positions")
    if not isinstance(positions, list):
        raise ValueError("paper portfolio positions are malformed")
    pinned_ids: dict[str, str] = {}
    for position in positions:
        asset = str(position.get("asset") or "").strip().upper()
        provider_id = str(asset_ids.get(asset) or "").strip().lower()
        if asset and provider_id:
            pinned_ids[asset] = provider_id

    required_assets = {str(item.get("asset") or "").strip().upper() for item in positions}
    missing_mappings = sorted(asset for asset in required_assets if not asset or asset not in pinned_ids)
    quotes: list[dict[str, Any]] = []
    provider_meta: dict[str, Any] = {
        "source": "CoinGecko public API pinned asset IDs",
        "status": "not_requested",
        "stale": False,
    }
    if not missing_mappings and pinned_ids:
        response = await quote_client.get_assets_by_ids(list(pinned_ids.values()))
        if not isinstance(response, dict) or not isinstance(response.get("data"), list):
            raise ValueError("quote provider returned an invalid response")
        provider_meta = {
            "source": response.get("source"),
            "status": response.get("status"),
            "stale": response.get("stale"),
            "age_seconds": response.get("age_seconds"),
            "observed_at": response.get("observed_at"),
        }
        if response.get("stale") is not True and response.get("status") in {"fresh", "cached"}:
            quotes = response["data"]

    valuation = value_paper_positions(
        cash_balance=portfolio.get("cash_balance"),
        positions=positions,
        quotes=quotes,
        asset_ids=asset_ids,
        observed_at=now,
        max_quote_age_seconds=max_quote_age_seconds,
    )
    valuation["provider"] = provider_meta
    valuation["unmapped_assets"] = missing_mappings

    if valuation["status"] != "complete":
        return {
            "persisted": False,
            "reason": "valuation_incomplete",
            "unmapped_assets": missing_mappings,
            "valuation": valuation,
            "live_execution_enabled": False,
        }

    # Hash the canonical valuation payload and timestamp into an idempotency key.
    canonical = repr((
        strategy_id,
        valuation["observed_at"],
        valuation["cash_balance_usd"],
        valuation["market_value_usd"],
        valuation["unrealized_pnl_usd"],
        tuple(
            (item["provider_asset_id"], item["quantity"], item["price_usd"], item["quote_timestamp"])
            for item in valuation["valued_positions"]
        ),
    )).encode("utf-8")
    snapshot_key = hashlib.sha256(canonical).hexdigest()
    saved = await store.record_paper_equity_snapshot(
        strategy_id=strategy_id,
        snapshot_key=snapshot_key,
        valuation=valuation,
    )
    return {
        "persisted": True,
        "snapshot": saved,
        "valuation": valuation,
        "live_execution_enabled": False,
    }
