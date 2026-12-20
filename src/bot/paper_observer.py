"""Durable, paper-only observation runs with fail-closed mark-to-market accounting."""

from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Sequence, Awaitable, Callable

from sqlalchemy import func, select

from bot.paper_reconciliation import reconcile_paper_portfolio
from bot.storage import (
    MarketStore,
    PaperEquitySnapshot,
    PaperPortfolio,
    PaperRunObservation,
    PaperTradingRun,
)


ZERO = Decimal("0")


@dataclass(frozen=True, slots=True)
class PaperMarketMark:
    """One explicit, timestamped USD mark supplied by a named read-only source."""

    asset: str
    source: str
    venue: str
    symbol: str
    observed_at: datetime
    mark_price: Decimal
    price_type: str = "last"


def _utc(value: datetime) -> datetime:
    # SQLite may deserialize timezone-aware columns as naive UTC values.
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _input_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        raise ValueError("input timestamps must be timezone-aware")
    return value.astimezone(UTC)


def _decimal(value: object, field: str) -> Decimal:
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"invalid_{field}") from exc
    if not amount.is_finite():
        raise ValueError(f"non_finite_{field}")
    return amount


def _canonical_hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _mark_payload(mark: PaperMarketMark) -> dict[str, str]:
    return {
        "asset": mark.asset.strip().upper(),
        "source": mark.source.strip(),
        "venue": mark.venue.strip(),
        "symbol": mark.symbol.strip(),
        "observed_at": _utc(mark.observed_at).isoformat(),
        "mark_price": str(_decimal(mark.mark_price, "mark_price")),
        "price_type": mark.price_type.strip(),
    }


async def start_paper_run(
    store: MarketStore,
    *,
    run_id: str,
    strategy_id: str,
    config: dict[str, Any],
    started_at: datetime | None = None,
) -> dict[str, Any]:
    """Create or idempotently recover a run only after independent ledger reconciliation."""
    run_key = str(run_id or "").strip()
    strategy = str(strategy_id or "").strip()
    if not run_key or len(run_key) > 64 or not strategy or len(strategy) > 80:
        raise ValueError("run_id and strategy_id are required and must fit storage limits")
    if not isinstance(config, dict):
        raise ValueError("run config must be a JSON object")
    config_payload = json.loads(json.dumps(config, sort_keys=True, allow_nan=False))
    config_hash = _canonical_hash(config_payload)
    timestamp = _input_utc(started_at or datetime.now(UTC))
    if timestamp > datetime.now(UTC):
        raise ValueError("paper run start timestamp cannot be in the future")
    reconciliation = await reconcile_paper_portfolio(store, strategy)
    if reconciliation.get("status") != "RECONCILED":
        raise ValueError("paper run cannot start while accounting is unreconciled")

    async with store.sessions() as session:
        async with session.begin():
            portfolio = await session.get(PaperPortfolio, strategy)
            if portfolio is None or portfolio.status != "ACTIVE":
                raise ValueError("an active paper portfolio is required")
            if portfolio.base_currency != "USD":
                raise ValueError("paper observer currently requires USD base currency; BTC valuation is not implemented")
            existing = await session.get(PaperTradingRun, run_key)
            if existing is not None:
                if existing.strategy_id != strategy or existing.config_hash != config_hash:
                    raise ValueError("run_id already exists with different identity or config")
                return {
                    "run_id": existing.run_id,
                    "strategy_id": existing.strategy_id,
                    "status": existing.status,
                    "replayed": True,
                    "live_execution_enabled": False,
                }
            session.add(PaperTradingRun(
                run_id=run_key,
                strategy_id=strategy,
                status="RUNNING",
                started_at=timestamp,
                config_hash=config_hash,
                config=config_payload,
                observations_count=0,
                blocked_count=0,
                last_reconciliation_status="RECONCILED",
            ))
            await session.flush()
    return {
        "run_id": run_key,
        "strategy_id": strategy,
        "status": "RUNNING",
        "replayed": False,
        "live_execution_enabled": False,
    }


async def record_paper_observation(
    store: MarketStore,
    *,
    run_id: str,
    observation_key: str,
    marks: Sequence[PaperMarketMark],
    observed_at: datetime,
    max_mark_age_seconds: int = 30,
    source_error: str | None = None,
) -> dict[str, Any]:
    """Persist one complete cycle; incomplete, stale or untrusted marks block valuation."""
    run_key = str(run_id or "").strip()
    key = str(observation_key or "").strip()
    if not run_key or len(run_key) > 64 or not key or len(key) > 64:
        raise ValueError("run_id and observation_key must contain 1 to 64 characters")
    if isinstance(max_mark_age_seconds, bool) or not isinstance(max_mark_age_seconds, int) or not 1 <= max_mark_age_seconds <= 3600:
        raise ValueError("max_mark_age_seconds must be between 1 and 3600")
    cycle_time = _input_utc(observed_at)
    async with store.sessions() as session:
        run = await session.get(PaperTradingRun, run_key)
        if run is None:
            raise ValueError("paper run does not exist")
        if run.status != "RUNNING":
            raise ValueError("paper run is not active")
        strategy = run.strategy_id
    reconciliation = await reconcile_paper_portfolio(store, strategy)
    portfolio_data = await store.get_paper_portfolio(strategy, event_limit=500)
    if portfolio_data is None:
        raise ValueError("paper portfolio disappeared during observation")
    if portfolio_data.get("base_currency") != "USD":
        raise ValueError(
            "USD paper observer cannot value a non-USD portfolio; use the currency-specific observer"
        )
    if portfolio_data.get("status") != "ACTIVE":
        reasons = ["paper_portfolio_not_active"]
    else:
        reasons = []
    provider_error = str(source_error or "").strip()
    if provider_error:
        if len(provider_error) > 80 or not all(char.isalnum() or char in "._-" for char in provider_error):
            raise ValueError("source_error must be a short exception-type identifier")
        reasons.append(f"market_data_provider_failed:{provider_error}")
    positions = {
        item["asset"]: {
            "quantity": _decimal(item["quantity"], "position_quantity"),
            "cost_basis": _decimal(item["cost_basis"], "position_cost_basis"),
        }
        for item in portfolio_data["positions"]
    }

    if reconciliation.get("status") != "RECONCILED":
        reasons.append("accounting_unreconciled")
    normalized_marks: dict[str, dict[str, str]] = {}
    for mark in marks:
        if not isinstance(mark, PaperMarketMark):
            reasons.append("invalid_mark_contract")
            continue
        try:
            item = _mark_payload(mark)
            asset = item["asset"]
            if not asset or not item["source"] or not item["venue"] or not item["symbol"] or not item["price_type"]:
                raise ValueError("missing_mark_provenance")
            price = _decimal(item["mark_price"], "mark_price")
            if price <= ZERO:
                raise ValueError("non_positive_mark_price")
            mark_time = _input_utc(mark.observed_at)
            age = (cycle_time - mark_time).total_seconds()
            if age < 0:
                raise ValueError("future_dated_mark")
            if age > max_mark_age_seconds:
                raise ValueError("stale_mark")
            if asset in normalized_marks:
                raise ValueError("duplicate_asset_mark")
            normalized_marks[asset] = item
        except ValueError as exc:
            reasons.append(str(exc))

    missing = sorted(set(positions) - set(normalized_marks))
    extra = sorted(set(normalized_marks) - set(positions))
    if missing:
        reasons.append("missing_marks:" + ",".join(missing))
    if extra:
        reasons.append("unexpected_marks:" + ",".join(extra))

    mark_details: list[dict[str, Any]] = []
    market_value = ZERO
    unrealized_pnl = ZERO
    if not reasons:
        for asset, position in sorted(positions.items()):
            mark = normalized_marks[asset]
            price = _decimal(mark["mark_price"], "mark_price")
            value = position["quantity"] * price
            pnl = value - position["cost_basis"]
            market_value += value
            unrealized_pnl += pnl
            mark_details.append({
                **mark,
                "age_seconds": round((cycle_time - _utc(datetime.fromisoformat(mark["observed_at"]))).total_seconds(), 6),
                "quantity": str(position["quantity"]),
                "market_value_usd": str(value),
                "unrealized_pnl_usd": str(pnl),
            })

    cash = _decimal(portfolio_data["cash_balance"], "cash_balance")
    equity = cash + market_value
    snapshot_key = hashlib.sha256(f"{run_key}:{key}".encode("utf-8")).hexdigest()[:64]
    valuation = None
    status = "BLOCKED" if reasons else "COMPLETE"
    if not reasons:
        valuation = {
            "status": "complete",
            "base_currency": "USD",
            "live_execution_enabled": False,
            "observed_at": cycle_time.isoformat(),
            "equity_usd": str(equity),
            "cash_balance_usd": str(cash),
            "market_value_usd": str(market_value),
            "unrealized_pnl_usd": str(unrealized_pnl),
        }
    payload = {
        "run_id": run_key,
        "observation_key": key,
        "strategy_id": strategy,
        "observed_at": cycle_time.isoformat(),
        "status": status,
        "reconciliation": {
            "status": reconciliation.get("status"),
            "events_checked": reconciliation.get("events_checked", 0),
            "issues": reconciliation.get("issues", []),
        },
        "marks": mark_details if not reasons else list(normalized_marks.values()),
        "valuation": valuation,
        "block_reasons": reasons,
        "source_error": provider_error or None,
        "live_execution_enabled": False,
    }
    payload_hash = _canonical_hash(payload)

    async with store.sessions() as session:
        async with session.begin():
            run = await session.get(PaperTradingRun, run_key)
            if run is None or run.status != "RUNNING":
                raise ValueError("paper run is no longer active")
            duplicate = await session.scalar(select(PaperRunObservation).where(
                PaperRunObservation.run_id == run_key,
                PaperRunObservation.observation_key == key,
            ))
            if duplicate is not None:
                if duplicate.payload_hash != payload_hash:
                    raise ValueError("observation key already exists with different content")
                return {
                    "run_id": run_key,
                    "observation_key": key,
                    "status": duplicate.status,
                    "replayed": True,
                    "payload_hash": duplicate.payload_hash,
                    "live_execution_enabled": False,
                }
            if cycle_time < _utc(run.started_at):
                raise ValueError("observation timestamp precedes run start")
            if run.last_observed_at is not None and cycle_time <= _utc(run.last_observed_at):
                raise ValueError("new observation timestamps must be strictly increasing")

            if valuation is not None:
                snapshot_payload = {
                    "strategy_id": strategy,
                    "snapshot_key": snapshot_key,
                    "observed_at": cycle_time.isoformat(),
                    "equity_usd": str(equity.normalize()),
                    "cash_balance_usd": str(cash.normalize()),
                    "market_value_usd": str(market_value.normalize()),
                    "unrealized_pnl_usd": str(unrealized_pnl.normalize()),
                    "valuation": valuation,
                }
                snapshot_hash = _canonical_hash(snapshot_payload)
                existing_snapshot = await session.scalar(select(PaperEquitySnapshot).where(
                    PaperEquitySnapshot.snapshot_key == snapshot_key
                ))
                if existing_snapshot is None:
                    session.add(PaperEquitySnapshot(
                        snapshot_key=snapshot_key,
                        strategy_id=strategy,
                        observed_at=cycle_time,
                        equity_usd=equity,
                        cash_balance_usd=cash,
                        market_value_usd=market_value,
                        unrealized_pnl_usd=unrealized_pnl,
                        payload_hash=snapshot_hash,
                        payload=snapshot_payload,
                    ))
                elif existing_snapshot.payload_hash != snapshot_hash:
                    raise ValueError("equity snapshot key already exists with different content")

            session.add(PaperRunObservation(
                run_id=run_key,
                observation_key=key,
                strategy_id=strategy,
                observed_at=cycle_time,
                status=status,
                reconciliation_status=str(reconciliation.get("status", "BLOCKED")),
                equity_snapshot_key=snapshot_key if valuation is not None else None,
                payload_hash=payload_hash,
                payload=payload,
            ))
            run.observations_count += 1
            if status != "COMPLETE":
                run.blocked_count += 1
            run.last_observed_at = cycle_time
            run.last_reconciliation_status = str(reconciliation.get("status", "BLOCKED"))
            await session.flush()

    return {
        "run_id": run_key,
        "observation_key": key,
        "status": status,
        "block_reasons": reasons,
        "equity_usd": str(equity) if valuation is not None else None,
        "market_value_usd": str(market_value) if valuation is not None else None,
        "unrealized_pnl_usd": str(unrealized_pnl) if valuation is not None else None,
        "payload_hash": payload_hash,
        "replayed": False,
        "live_execution_enabled": False,
    }


async def stop_paper_run(
    store: MarketStore, *, run_id: str, ended_at: datetime | None = None
) -> dict[str, Any]:
    run_key = str(run_id or "").strip()
    timestamp = _input_utc(ended_at or datetime.now(UTC))
    async with store.sessions() as session:
        async with session.begin():
            run = await session.get(PaperTradingRun, run_key)
            if run is None:
                raise ValueError("paper run does not exist")
            if run.status == "RUNNING":
                if timestamp < _utc(run.started_at):
                    raise ValueError("run end timestamp precedes start")
                if run.last_observed_at is not None and timestamp < _utc(run.last_observed_at):
                    raise ValueError("run end timestamp precedes last observation")
                run.status = "STOPPED"
                run.ended_at = timestamp
            return {
                "run_id": run.run_id,
                "strategy_id": run.strategy_id,
                "status": run.status,
                "observations_count": run.observations_count,
                "blocked_count": run.blocked_count,
                "last_observed_at": run.last_observed_at.isoformat() if run.last_observed_at else None,
                "live_execution_enabled": False,
            }


async def get_paper_run_status(
    store: MarketStore,
    *,
    run_id: str,
    recent_observation_limit: int = 50,
) -> dict[str, Any] | None:
    """Return full-run aggregates with only a bounded, chronological observation window."""
    if (
        isinstance(recent_observation_limit, bool)
        or not isinstance(recent_observation_limit, int)
        or not 1 <= recent_observation_limit <= 200
    ):
        raise ValueError("recent_observation_limit must be between 1 and 200")
    async with store.sessions() as session:
        run = await session.get(PaperTradingRun, str(run_id or "").strip())
        if run is None:
            return None
        complete_count = await session.scalar(
            select(func.count()).select_from(PaperRunObservation).where(
                PaperRunObservation.run_id == run.run_id,
                PaperRunObservation.status == "COMPLETE",
            )
        )
        recent_rows = list((await session.scalars(
            select(PaperRunObservation)
            .where(PaperRunObservation.run_id == run.run_id)
            .order_by(PaperRunObservation.observed_at.desc(), PaperRunObservation.id.desc())
            .limit(recent_observation_limit)
        )).all())
        recent_rows.reverse()
        snapshot_count = await session.scalar(
            select(func.count()).select_from(PaperEquitySnapshot).where(
                PaperEquitySnapshot.strategy_id == run.strategy_id,
                PaperEquitySnapshot.snapshot_key.in_(
                    select(PaperRunObservation.equity_snapshot_key).where(
                        PaperRunObservation.run_id == run.run_id,
                        PaperRunObservation.equity_snapshot_key.is_not(None),
                    )
                ),
            )
        )
        # Stream only the equity scalar in chronological order. Drawdown needs the
        # complete history, but materializing ORM snapshot rows makes status polling
        # grow linearly in memory as a DEMO run ages.
        snapshot_equities = await session.stream_scalars(
            select(PaperEquitySnapshot.equity_usd)
            .where(
                PaperEquitySnapshot.snapshot_key.in_(
                    select(PaperRunObservation.equity_snapshot_key).where(
                        PaperRunObservation.run_id == run.run_id,
                        PaperRunObservation.equity_snapshot_key.is_not(None),
                    )
                )
            )
            .order_by(PaperEquitySnapshot.observed_at.asc(), PaperEquitySnapshot.id.asc())
        )
        first_equity = None
        last_equity = None
        peak_equity = ZERO
        max_drawdown = ZERO
        async for equity_value in snapshot_equities:
            equity = Decimal(equity_value)
            if first_equity is None:
                first_equity = equity
            peak_equity = max(peak_equity, equity)
            drawdown = (
                (peak_equity - equity) / peak_equity * Decimal("100")
                if peak_equity > ZERO else ZERO
            )
            max_drawdown = max(max_drawdown, drawdown)
            last_equity = equity
        config = run.config if isinstance(run.config, dict) else {}
        interval_seconds = config.get("interval_seconds", 15)
        if isinstance(interval_seconds, bool) or not isinstance(interval_seconds, int) or not 1 <= interval_seconds <= 3600:
            interval_seconds = 15
        max_mark_age_seconds = config.get("max_mark_age_seconds", 30)
        if isinstance(max_mark_age_seconds, bool) or not isinstance(max_mark_age_seconds, int) or not 1 <= max_mark_age_seconds <= 3600:
            max_mark_age_seconds = 30
        now = datetime.now(UTC)
        last_observed = _utc(run.last_observed_at) if run.last_observed_at else None
        heartbeat_age = max(0, int((now - last_observed).total_seconds())) if last_observed else None
        if run.status != "RUNNING":
            scheduler_status = "stopped"
        elif heartbeat_age is None:
            scheduler_status = "awaiting_first_cycle"
        elif heartbeat_age > interval_seconds * 2:
            scheduler_status = "late"
        else:
            scheduler_status = "healthy"
        latest_complete = next((row for row in reversed(recent_rows) if row.status == "COMPLETE"), None)
        mark_ages = []
        if latest_complete is not None:
            for mark in (latest_complete.payload or {}).get("marks", []):
                age = mark.get("age_seconds") if isinstance(mark, dict) else None
                if isinstance(age, (int, float)) and not isinstance(age, bool):
                    mark_ages.append(float(age))
        quote_freshness = {
            "status": "unknown" if latest_complete is None else (
                "stale" if not mark_ages or max(mark_ages) > max_mark_age_seconds else "fresh"
            ),
            "latest_complete_observation_at": (
                _utc(latest_complete.observed_at).isoformat() if latest_complete else None
            ),
            "max_mark_age_seconds": max(mark_ages) if mark_ages else None,
            "mark_count": len(mark_ages),
            "configured_max_mark_age_seconds": max_mark_age_seconds,
        }
        result = {
            "run_id": run.run_id,
            "strategy_id": run.strategy_id,
            "status": run.status,
            "started_at": _utc(run.started_at).isoformat(),
            "last_observed_at": last_observed.isoformat() if last_observed else None,
            "ended_at": _utc(run.ended_at).isoformat() if run.ended_at else None,
            "observations_count": run.observations_count,
            "blocked_count": run.blocked_count,
            "complete_count": int(complete_count or 0),
            "last_reconciliation_status": run.last_reconciliation_status,
            "recent_observations": [
                {
                    "observation_key": row.observation_key,
                    "observed_at": _utc(row.observed_at).isoformat(),
                    "status": row.status,
                    "reconciliation_status": row.reconciliation_status,
                    "payload_hash": row.payload_hash,
                    "equity_snapshot_key": row.equity_snapshot_key,
                    "block_reasons": (row.payload or {}).get("block_reasons", []),
                }
                for row in recent_rows
            ],
            "recent_observations_limit": recent_observation_limit,
            "equity_snapshot_count": int(snapshot_count or 0),
            "max_drawdown_pct": "0",
            "period_return_pct": None,
            "latest_equity_usd": str(last_equity) if last_equity is not None else None,
            "scheduler_health": {
                "status": scheduler_status,
                "last_cycle_age_seconds": heartbeat_age,
                "expected_interval_seconds": interval_seconds,
                "late_after_seconds": interval_seconds * 2,
            },
            "quote_freshness": quote_freshness,
            "live_execution_enabled": False,
        }
        if first_equity is not None and last_equity is not None:
            result["max_drawdown_pct"] = str(max_drawdown)
            if first_equity > ZERO:
                result["period_return_pct"] = str(
                    (last_equity - first_equity) / first_equity * Decimal("100")
                )
        return result


async def run_paper_observer_loop(
    store: MarketStore,
    *,
    run_id: str,
    mark_provider: Callable[[str], Awaitable[Sequence[PaperMarketMark]]],
    interval_seconds: int = 15,
    max_mark_age_seconds: int = 30,
    stop_event: asyncio.Event | None = None,
    max_cycles: int | None = None,
) -> dict[str, Any]:
    """Run scheduled read-only mark cycles; a persisted RUNNING run can resume after restart."""
    if isinstance(interval_seconds, bool) or not isinstance(interval_seconds, int) or not 1 <= interval_seconds <= 3600:
        raise ValueError("interval_seconds must be between 1 and 3600")
    if max_cycles is not None and (
        isinstance(max_cycles, bool) or not isinstance(max_cycles, int) or max_cycles < 1
    ):
        raise ValueError("max_cycles must be a positive integer when supplied")
    run_status = await get_paper_run_status(store, run_id=run_id)
    if run_status is None:
        raise ValueError("paper run does not exist")
    if run_status["status"] != "RUNNING":
        raise ValueError("paper run is not active")
    stopper = stop_event or asyncio.Event()
    cycles = 0
    while not stopper.is_set() and (max_cycles is None or cycles < max_cycles):
        source_error = None
        try:
            marks = await mark_provider(run_status["strategy_id"])
        except Exception as exc:
            marks = ()
            source_error = type(exc).__name__
        cycle_time = datetime.now(UTC)
        observation_key = "cycle-" + cycle_time.strftime("%Y%m%dT%H%M%S%fZ")
        await record_paper_observation(
            store,
            run_id=run_id,
            observation_key=observation_key,
            marks=marks,
            observed_at=cycle_time,
            max_mark_age_seconds=max_mark_age_seconds,
            source_error=source_error,
        )
        cycles += 1
        if stopper.is_set() or (max_cycles is not None and cycles >= max_cycles):
            break
        try:
            await asyncio.wait_for(stopper.wait(), timeout=interval_seconds)
        except TimeoutError:
            pass
    final_status = await get_paper_run_status(store, run_id=run_id)
    return {
        "cycles_this_process": cycles,
        "run": final_status,
        "live_execution_enabled": False,
    }
