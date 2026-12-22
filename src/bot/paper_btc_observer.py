"""Dedicated BTC-denominated paper observer; never reuses USD marks or snapshots."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from bot.btc_quorum_policy import BtcQuorumRiskPolicy
from bot.btc_quorum_policy_storage import BtcQuorumRiskPolicyStore
from bot.paper_btc_valuation_collector import collect_paper_btc_valuation_snapshot
from bot.paper_reconciliation import reconcile_paper_portfolio
from bot.storage import (
    MarketStore,
    PaperPortfolio,
    PaperPortfolioValuationSnapshot,
    PaperRunObservation,
    PaperTradingRun,
)


ZERO = Decimal("0")


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _input_utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("input timestamps must be timezone-aware")
    return value.astimezone(UTC)


def _canonical_hash(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


async def start_paper_btc_run(
    store: MarketStore,
    *,
    run_id: str,
    strategy_id: str,
    config: dict[str, Any],
    started_at: datetime | None = None,
) -> dict[str, Any]:
    """Start or recover an observer run only for a reconciled active BTC portfolio."""
    run_key = str(run_id or "").strip()
    strategy = str(strategy_id or "").strip()
    if not run_key or len(run_key) > 64 or not strategy or len(strategy) > 80:
        raise ValueError("run_id and strategy_id are required and must fit storage limits")
    if not isinstance(config, dict):
        raise ValueError("run config must be a JSON object")
    config_payload = json.loads(json.dumps(config, sort_keys=True, allow_nan=False))
    configured_currency = config_payload.get("observer_base_currency")
    if configured_currency not in (None, "BTC"):
        raise ValueError("BTC observer config cannot claim another base currency")
    config_payload["observer_base_currency"] = "BTC"
    config_hash = _canonical_hash(config_payload)
    timestamp = _input_utc(started_at or datetime.now(UTC))
    if timestamp > datetime.now(UTC):
        raise ValueError("paper run start timestamp cannot be in the future")
    try:
        async with store.sessions() as session:
            async with session.begin():
                if store.engine.dialect.name == "sqlite":
                    # SQLite ignores FOR UPDATE. Acquire the write reservation
                    # before reading so a fill cannot slip between reconciliation
                    # and the new run record.
                    await session.execute(text("BEGIN IMMEDIATE"))
                elif store.engine.dialect.name != "postgresql":
                    raise RuntimeError(
                        f"BTC paper run start is unsupported for {store.engine.dialect.name!r}"
                    )
                # Lock the portfolio before reconciliation. Paper fills acquire
                # this same row lock, so the journal and materialized balances
                # cannot change between reconciliation and run creation.
                portfolio = await session.scalar(
                    select(PaperPortfolio)
                    .where(PaperPortfolio.strategy_id == strategy)
                    .with_for_update()
                )
                if portfolio is None or portfolio.status != "ACTIVE":
                    raise ValueError("an active paper portfolio is required")
                if portfolio.base_currency != "BTC":
                    raise ValueError("BTC paper observer requires BTC base currency")
                reconciliation = await reconcile_paper_portfolio(
                    store, strategy, session=session
                )
                if reconciliation.get("status") != "RECONCILED":
                    raise ValueError("BTC paper run cannot start while accounting is unreconciled")
                existing = await session.get(PaperTradingRun, run_key)
                if existing is not None:
                    if existing.strategy_id != strategy or existing.config_hash != config_hash:
                        raise ValueError("run_id already exists with different identity or config")
                    return {
                        "run_id": existing.run_id, "strategy_id": existing.strategy_id,
                        "status": existing.status, "replayed": True,
                        "live_execution_enabled": False,
                    }
                session.add(PaperTradingRun(
                    run_id=run_key, strategy_id=strategy, status="RUNNING",
                    started_at=timestamp, config_hash=config_hash, config=config_payload,
                    observations_count=0, blocked_count=0,
                    last_reconciliation_status="RECONCILED",
                ))
                await session.flush()
    except IntegrityError:
        # A concurrent creator may win the primary-key race on databases where
        # row locks cannot lock a not-yet-existing run row (notably SQLite).
        # Re-read only after rollback, and accept solely an exact identity replay.
        async with store.sessions() as session:
            existing = await session.get(PaperTradingRun, run_key)
            if existing is None:
                raise
            if existing.strategy_id != strategy or existing.config_hash != config_hash:
                raise ValueError("run_id already exists with different identity or config")
            return {
                "run_id": existing.run_id, "strategy_id": existing.strategy_id,
                "status": existing.status, "replayed": True,
                "live_execution_enabled": False,
            }
    return {
        "run_id": run_key, "strategy_id": strategy, "status": "RUNNING",
        "replayed": False, "live_execution_enabled": False,
    }


async def _replay_persisted_btc_observation(
    store: MarketStore,
    *,
    run_id: str,
    observation_key: str,
    expected_observed_at: datetime | None = None,
) -> dict[str, Any] | None:
    """Verify and return an existing cycle without refetching market evidence."""
    async with store.sessions() as session:
        existing = await session.scalar(
            select(PaperRunObservation).where(
                PaperRunObservation.run_id == run_id,
                PaperRunObservation.observation_key == observation_key,
            )
        )
        if existing is None:
            return None
        row = {
            "strategy_id": existing.strategy_id,
            "observed_at": existing.observed_at,
            "status": existing.status,
            "reconciliation_status": existing.reconciliation_status,
            "payload_hash": existing.payload_hash,
            "payload": existing.payload,
            "snapshot_key": existing.btc_valuation_snapshot_key,
        }
    if (
        expected_observed_at is not None
        and _utc(row["observed_at"]) != expected_observed_at
    ):
        raise ValueError("observation_key already exists with a different timestamp")
    persisted_payload = row["payload"]
    valuation = (
        persisted_payload.get("valuation")
        if isinstance(persisted_payload, dict) else None
    )
    replay = await store.record_paper_btc_run_observation_atomic(
        run_id=run_id,
        observation_key=observation_key,
        strategy_id=row["strategy_id"],
        observed_at=_utc(row["observed_at"]),
        status=row["status"],
        reconciliation_status=row["reconciliation_status"],
        payload_hash=row["payload_hash"],
        payload=persisted_payload,
        snapshot_key=row["snapshot_key"],
        valuation=valuation,
    )
    return {
        **replay,
        "block_reasons": (
            persisted_payload.get("block_reasons", [])
            if isinstance(persisted_payload, dict) else []
        ),
        "equity_btc": valuation.get("equity") if isinstance(valuation, dict) else None,
        "live_execution_enabled": False,
    }


async def record_paper_btc_observation(
    store: MarketStore,
    *,
    research_store: Any,
    run_id: str,
    observation_key: str,
    observed_at: datetime,
    approved_source_ids: set[str] | frozenset[str],
    risk_policy: BtcQuorumRiskPolicy | None = None,
    risk_policy_store: BtcQuorumRiskPolicyStore | None = None,
    required_sources: int | None = None,
    max_quote_age_seconds: int | None = None,
    max_future_skew_seconds: int | None = None,
    max_deviation_bps: str | None = None,
) -> dict[str, Any]:
    """Record a BTC-only observation; valuation and cycle commit atomically."""
    run_key = str(run_id or "").strip()
    key = str(observation_key or "").strip()
    if not run_key or len(run_key) > 64 or not key or len(key) > 64:
        raise ValueError("run_id and observation_key must contain 1 to 64 characters")
    cycle_time = _input_utc(observed_at)
    async with store.sessions() as session:
        run = await session.get(PaperTradingRun, run_key)
        if run is None:
            raise ValueError("BTC paper run does not exist")
        strategy = run.strategy_id
        run_status = run.status
    # Idempotency keys identify a specific observation instant. A retry of an
    # already committed cycle must verify the stored payload and linked snapshot
    # before doing any network work; it must not depend on fresh market quotes.
    replay = await _replay_persisted_btc_observation(
        store, run_id=run_key, observation_key=key,
        expected_observed_at=cycle_time,
    )
    if replay is not None:
        return replay
    if run_status != "RUNNING":
        raise ValueError("BTC paper run does not exist or is not active")
    reconciliation = await reconcile_paper_portfolio(store, strategy)
    reasons: list[str] = []
    prepared: dict[str, Any] | None = None
    if reconciliation.get("status") != "RECONCILED":
        reasons.append("accounting_unreconciled")
    else:
        try:
            prepared = await collect_paper_btc_valuation_snapshot(
                store=store, research_store=research_store, strategy_id=strategy,
                approved_source_ids=approved_source_ids, observed_at=cycle_time,
                risk_policy=risk_policy, risk_policy_store=risk_policy_store,
                required_sources=required_sources,
                max_quote_age_seconds=max_quote_age_seconds,
                max_future_skew_seconds=max_future_skew_seconds,
                max_deviation_bps=max_deviation_bps,
                persist_snapshot=False,
            )
            if prepared.get("prepared") is not True:
                reasons.append(str(prepared.get("reason") or "btc_valuation_incomplete"))
            elif (
                isinstance(prepared.get("valuation"), dict)
                and prepared["valuation"].get("valued_positions")
            ):
                reasons.append(
                    "position_bearing_btc_observer_requires_atomic_evidence_revalidation"
                )
        except (ValueError, KeyError, TypeError) as exc:
            reasons.append("btc_valuation_invalid:" + type(exc).__name__)

    complete = not reasons and prepared is not None
    valuation = prepared["valuation"] if complete else None
    snapshot_key = prepared["snapshot_key"] if complete else None
    payload = {
        "run_id": run_key,
        "observation_key": key,
        "strategy_id": strategy,
        "observed_at": cycle_time.isoformat(),
        "status": "COMPLETE" if complete else "BLOCKED",
        "base_currency": "BTC",
        "reconciliation": {
            "status": reconciliation.get("status"),
            "events_checked": reconciliation.get("events_checked", 0),
            "issues": reconciliation.get("issues", []),
        },
        "valuation": valuation,
        "market_evidence": (
            prepared.get("evidence") if prepared is not None else None
        ),
        "block_reasons": reasons,
        "live_execution_enabled": False,
    }
    payload_hash = _canonical_hash(payload)
    try:
        result = await store.record_paper_btc_run_observation_atomic(
            run_id=run_key,
            observation_key=key,
            strategy_id=strategy,
            observed_at=cycle_time,
            status="COMPLETE" if complete else "BLOCKED",
            reconciliation_status=(
                "RECONCILED" if reconciliation.get("status") == "RECONCILED" else "BLOCKED"
            ),
            payload_hash=payload_hash,
            payload=payload,
            snapshot_key=snapshot_key,
            valuation=valuation,
        )
    except ValueError as exc:
        # Two workers may both pass the preflight before either commits. If the
        # other worker wins the same key/timestamp, return its verified result.
        if str(exc) != "stored BTC observation replay integrity check failed":
            raise
        replay = await _replay_persisted_btc_observation(
            store, run_id=run_key, observation_key=key,
            expected_observed_at=cycle_time,
        )
        if replay is None:
            raise
        return replay
    return {
        **result,
        "block_reasons": reasons,
        "equity_btc": valuation.get("equity") if valuation else None,
        "live_execution_enabled": False,
    }


async def get_paper_btc_run_status(
    store: MarketStore,
    *,
    run_id: str,
    recent_observation_limit: int = 50,
) -> dict[str, Any] | None:
    """Return BTC-denominated run metrics without exposing USD equity fields."""
    if (
        isinstance(recent_observation_limit, bool)
        or not isinstance(recent_observation_limit, int)
        or not 1 <= recent_observation_limit <= 200
    ):
        raise ValueError("recent_observation_limit must be between 1 and 200")
    async with store.sessions() as session:
        # The run row, observation ledger, and linked snapshots must come from
        # one database snapshot. Under READ COMMITTED, a writer committing
        # between these SELECTs could otherwise make the counters and ledger
        # appear inconsistent even though the atomic writer committed correctly.
        dialect = store.engine.dialect.name
        if dialect == "postgresql":
            await session.connection(
                execution_options={"isolation_level": "REPEATABLE READ"}
            )
        elif dialect == "sqlite":
            connection = await session.connection()
            # SQLite's legacy transaction mode does not BEGIN for SELECT.
            # Explicit BEGIN pins a stable read snapshot for the full audit.
            await connection.exec_driver_sql("BEGIN")
        else:
            raise RuntimeError(
                f"BTC observer status snapshot is unsupported for {dialect!r}"
            )
        run = await session.get(PaperTradingRun, str(run_id or "").strip())
        if run is None:
            return None
        # Validate the complete run ledger, not just the presentation window.
        # Otherwise a tampered older cycle could remain hidden behind the limit.
        rows = list((await session.scalars(
            select(PaperRunObservation)
            .where(PaperRunObservation.run_id == run.run_id)
            .order_by(PaperRunObservation.observed_at.asc(), PaperRunObservation.id.asc())
        )).all())
        snapshots = list((await session.scalars(
            select(PaperPortfolioValuationSnapshot)
            .where(
                PaperPortfolioValuationSnapshot.snapshot_key.in_(
                    select(PaperRunObservation.btc_valuation_snapshot_key).where(
                        PaperRunObservation.run_id == run.run_id,
                        PaperRunObservation.btc_valuation_snapshot_key.is_not(None),
                    )
                )
            )
            .order_by(PaperPortfolioValuationSnapshot.observed_at.asc(),
                      PaperPortfolioValuationSnapshot.id.asc())
        )).all())
        complete_count = sum(
            row.status == "COMPLETE" and row.btc_valuation_snapshot_key is not None
            for row in rows
        )
    recent_rows = rows[-recent_observation_limit:]
    snapshots_by_key = {snapshot.snapshot_key: snapshot for snapshot in snapshots}
    # Status is a public read path: never derive equity or drawdown from
    # persisted JSON until both observation and valuation records pass integrity
    # and row-binding checks. The history endpoint performs its own validation;
    # this run-scoped view must enforce the same minimum trust boundary.
    for row in rows:
        row_payload = row.payload
        if (
            not isinstance(row_payload, dict)
            or not isinstance(row.payload_hash, str)
            or len(row.payload_hash) != 64
            or any(ch not in "0123456789abcdef" for ch in row.payload_hash)
            or _canonical_hash(row_payload) != row.payload_hash
            or row_payload.get("run_id") != run.run_id
            or row_payload.get("observation_key") != row.observation_key
            or row_payload.get("strategy_id") != run.strategy_id
            or row_payload.get("observed_at") != _utc(row.observed_at).isoformat()
            or row_payload.get("status") != row.status
            or row.equity_snapshot_key is not None
        ):
            raise ValueError("BTC run observation payload integrity check failed")
        if row.status == "COMPLETE":
            snapshot_key = row.btc_valuation_snapshot_key
            snapshot = snapshots_by_key.get(snapshot_key) if isinstance(snapshot_key, str) else None
            if (
                row.reconciliation_status != "RECONCILED"
                or snapshot is None
                or not isinstance(row_payload.get("valuation"), dict)
                or not isinstance(snapshot.payload, dict)
                or snapshot.payload.get("valuation") != row_payload["valuation"]
                or snapshot.strategy_id != run.strategy_id
                or _utc(snapshot.observed_at) != _utc(row.observed_at)
            ):
                raise ValueError("BTC run observation-to-valuation binding integrity check failed")
        elif (
            row.status != "BLOCKED"
            or row.btc_valuation_snapshot_key is not None
            or row_payload.get("valuation") is not None
        ):
            raise ValueError("BTC blocked observation unexpectedly references a valuation")
    if (
        run.observations_count != len(rows)
        or run.blocked_count != sum(row.status == "BLOCKED" for row in rows)
        or (rows and _utc(run.last_observed_at) != _utc(rows[-1].observed_at))
        or (not rows and run.last_observed_at is not None)
    ):
        raise ValueError("BTC run counters or last-observed marker do not match observation ledger")

    first_equity: Decimal | None = None
    last_equity: Decimal | None = None
    peak = ZERO
    max_drawdown = ZERO
    for snapshot in snapshots:
        if snapshot.base_currency != "BTC" or snapshot.strategy_id != run.strategy_id:
            raise ValueError("BTC run references a snapshot with mismatched currency or strategy")
        snapshot_payload = snapshot.payload
        if (
            not isinstance(snapshot_payload, dict)
            or not isinstance(snapshot.payload_hash, str)
            or len(snapshot.payload_hash) != 64
            or any(ch not in "0123456789abcdef" for ch in snapshot.payload_hash)
            or _canonical_hash(snapshot_payload) != snapshot.payload_hash
        ):
            raise ValueError("BTC run valuation snapshot payload integrity check failed")
        observed_iso = _utc(snapshot.observed_at).isoformat()
        valuation_payload = snapshot_payload.get("valuation")
        if (
            snapshot_payload.get("strategy_id") != snapshot.strategy_id
            or snapshot_payload.get("snapshot_key") != snapshot.snapshot_key
            or snapshot_payload.get("base_currency") != snapshot.base_currency
            or snapshot_payload.get("observed_at") != observed_iso
            or not isinstance(valuation_payload, dict)
            or valuation_payload.get("status") != "complete"
            or valuation_payload.get("base_currency") != "BTC"
            or valuation_payload.get("live_execution_enabled") is not False
            or valuation_payload.get("observed_at") != observed_iso
        ):
            raise ValueError("BTC run valuation snapshot identity or detail is inconsistent")
        try:
            values = {
                name: Decimal(str(snapshot_payload[name]))
                for name in ("equity", "cash_balance", "market_value", "unrealized_pnl")
            }
            detail_values = {
                name: Decimal(str(valuation_payload[name]))
                for name in ("equity", "cash_balance", "market_value", "unrealized_pnl")
            }
            indexed_values = {
                name: Decimal(str(getattr(snapshot, name))).quantize(Decimal("0.000000000000000001"))
                for name in ("equity", "cash_balance", "market_value", "unrealized_pnl")
            }
            payload_index_values = {
                name: value.quantize(Decimal("0.000000000000000001"))
                for name, value in values.items()
            }
        except (KeyError, TypeError, ValueError, InvalidOperation) as exc:
            raise ValueError("BTC run valuation snapshot contains invalid accounting values") from exc
        if (
            any(not value.is_finite() for value in (*values.values(), *detail_values.values()))
            or values["equity"] < ZERO
            or values["cash_balance"] < ZERO
            or values["market_value"] < ZERO
            or values["equity"] != values["cash_balance"] + values["market_value"]
            or detail_values != values
            or any(
                abs(indexed_values[name] - payload_index_values[name])
                > max(Decimal("1e-18"), abs(payload_index_values[name]) * Decimal("1e-12"))
                for name in payload_index_values
            )
        ):
            raise ValueError("BTC run valuation snapshot accounting integrity check failed")
        equity = values["equity"]
        if first_equity is None:
            first_equity = equity
        last_equity = equity
        peak = max(peak, equity)
        drawdown = (peak - equity) / peak * Decimal("100") if peak > ZERO else ZERO
        max_drawdown = max(max_drawdown, drawdown)
    last_observed = _utc(run.last_observed_at) if run.last_observed_at else None
    config = run.config if isinstance(run.config, dict) else {}
    interval = config.get("interval_seconds", 60)
    if isinstance(interval, bool) or not isinstance(interval, int) or not 1 <= interval <= 86400:
        interval = 60
    age = max(0, int((datetime.now(UTC) - last_observed).total_seconds())) if last_observed else None
    scheduler = (
        "stopped" if run.status != "RUNNING" else
        "awaiting_first_cycle" if age is None else
        "late" if age > interval * 2 else "healthy"
    )
    latest_cycle = recent_rows[-1] if recent_rows else None
    latest_valuation = snapshots[-1] if snapshots else None
    valuation_observed_at = (
        _utc(latest_valuation.observed_at) if latest_valuation is not None else None
    )
    valuation_age = (
        max(0, int((datetime.now(UTC) - valuation_observed_at).total_seconds()))
        if valuation_observed_at is not None else None
    )
    if run.status != "RUNNING":
        valuation_health = "stopped"
    elif latest_cycle is not None and latest_cycle.status == "BLOCKED":
        valuation_health = "blocked"
    elif valuation_age is None:
        valuation_health = "awaiting_first_valuation"
    elif valuation_age > interval * 2:
        valuation_health = "stale"
    else:
        valuation_health = "healthy"
    result = {
        "run_id": run.run_id, "strategy_id": run.strategy_id, "status": run.status,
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
                "btc_valuation_snapshot_key": row.btc_valuation_snapshot_key,
                "block_reasons": (row.payload or {}).get("block_reasons", []),
            }
            for row in recent_rows
        ],
        "recent_observations_limit": recent_observation_limit,
        "btc_valuation_snapshot_count": len(snapshots),
        "max_drawdown_pct": str(max_drawdown),
        "period_return_pct": (
            str((last_equity - first_equity) / first_equity * Decimal("100"))
            if first_equity is not None and last_equity is not None and first_equity > ZERO
            else None
        ),
        "latest_equity_btc": str(last_equity) if last_equity is not None else None,
        "scheduler_health": {
            "status": scheduler, "last_cycle_age_seconds": age,
            "expected_interval_seconds": interval, "late_after_seconds": interval * 2,
        },
        "valuation_health": {
            "status": valuation_health,
            "last_valuation_observed_at": (
                valuation_observed_at.isoformat() if valuation_observed_at else None
            ),
            "last_valuation_age_seconds": valuation_age,
            "latest_cycle_status": latest_cycle.status if latest_cycle is not None else None,
            "stale_after_seconds": interval * 2,
        },
        "live_execution_enabled": False,
    }
    return result
