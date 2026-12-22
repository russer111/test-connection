import asyncio
import hashlib
import json
import os
import subprocess
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from sqlalchemy import select

from bot.paper_btc_observer import start_paper_btc_run
from bot.storage import MarketStore, PaperLedgerEvent, PaperPortfolio, PaperRunObservation, PaperTradingRun


@pytest.mark.asyncio
async def test_postgres_btc_observer_concurrent_cycles_never_regress_timestamp():
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")

    subprocess.run(
        ["alembic", "upgrade", "head"],
        check=True,
        env={**os.environ, "DATABASE_URL": database_url},
    )
    store = MarketStore(database_url)
    await store.check_ready()
    suffix = uuid4().hex[:12]
    strategy_id = f"pg-btc-observer-{suffix}"
    run_id = f"pg-btc-observer-run-{suffix}"
    started_at = datetime.now(UTC)
    try:
        await store.open_paper_portfolio(
            strategy_id=strategy_id,
            initial_cash="1",
            event_key=f"pg-btc-observer-opening-{suffix}",
            base_currency="BTC",
            created_at=started_at,
        )
        await start_paper_btc_run(
            store,
            run_id=run_id,
            strategy_id=strategy_id,
            config={},
            started_at=started_at,
        )

        async def submit_cycle(offset_seconds: int):
            observed_at = started_at + timedelta(seconds=offset_seconds)
            observation_key = f"concurrent-cycle-{offset_seconds}"
            valuation = {
                "status": "complete",
                "base_currency": "BTC",
                "observed_at": observed_at.isoformat(),
                "equity": "1",
                "cash_balance": "1",
                "market_value": "0",
                "unrealized_pnl": "0",
                "position_count": 0,
                "valued_position_count": 0,
                "valued_positions": [],
                "live_execution_enabled": False,
            }
            payload = {
                "run_id": run_id,
                "observation_key": observation_key,
                "strategy_id": strategy_id,
                "observed_at": observed_at.isoformat(),
                "status": "COMPLETE",
                "valuation": valuation,
            }
            payload_hash = store._paper_event_hash(payload)
            snapshot_key = hashlib.sha256(
                json.dumps(
                    {"run_id": run_id, "observation_key": observation_key},
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")
            ).hexdigest()
            return await store.record_paper_btc_run_observation_atomic(
                run_id=run_id,
                observation_key=observation_key,
                strategy_id=strategy_id,
                observed_at=observed_at,
                status="COMPLETE",
                reconciliation_status="RECONCILED",
                payload_hash=payload_hash,
                payload=payload,
                snapshot_key=snapshot_key,
                valuation=valuation,
            )

        outcomes = await asyncio.gather(
            submit_cycle(1),
            submit_cycle(2),
            return_exceptions=True,
        )
        successful = [item for item in outcomes if isinstance(item, dict)]
        rejected = [item for item in outcomes if isinstance(item, ValueError)]
        assert len(successful) >= 1
        assert len(successful) + len(rejected) == 2

        async with store.sessions() as session:
            run = await session.get(PaperTradingRun, run_id)
            observations = list(
                (
                    await session.scalars(
                        select(PaperRunObservation).where(
                            PaperRunObservation.run_id == run_id
                        )
                    )
                ).all()
            )
        assert run is not None
        assert run.last_observed_at.replace(tzinfo=UTC) == started_at + timedelta(seconds=2)
        assert run.observations_count == len(observations) == len(successful)
        assert all(
            row.observed_at.replace(tzinfo=UTC) <= run.last_observed_at
            for row in observations
        )
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_postgres_btc_observer_concurrent_same_run_start_is_idempotent():
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")

    subprocess.run(
        ["alembic", "upgrade", "head"],
        check=True,
        env={**os.environ, "DATABASE_URL": database_url},
    )
    store = MarketStore(database_url)
    await store.check_ready()
    suffix = uuid4().hex[:12]
    strategy_id = f"pg-btc-start-{suffix}"
    run_id = f"pg-btc-start-run-{suffix}"
    started_at = datetime.now(UTC)
    try:
        await store.open_paper_portfolio(
            strategy_id=strategy_id,
            initial_cash="1",
            event_key=f"pg-btc-start-opening-{suffix}",
            base_currency="BTC",
            created_at=started_at,
        )

        async def start_once():
            return await start_paper_btc_run(
                store,
                run_id=run_id,
                strategy_id=strategy_id,
                config={"interval_seconds": 60},
                started_at=started_at,
            )

        outcomes = await asyncio.gather(start_once(), start_once())
        assert len(outcomes) == 2
        assert all(item["run_id"] == run_id for item in outcomes)
        assert all(item["status"] == "RUNNING" for item in outcomes)
        assert sorted(item["replayed"] for item in outcomes) == [False, True]

        async with store.sessions() as session:
            rows = list(
                (
                    await session.scalars(
                        select(PaperTradingRun).where(
                            PaperTradingRun.run_id == run_id
                        )
                    )
                ).all()
            )
        assert len(rows) == 1
        assert rows[0].config_hash == store._paper_event_hash(
            {"interval_seconds": 60, "observer_base_currency": "BTC"}
        )
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_postgres_concurrent_paper_portfolio_creation_is_idempotent():
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")

    subprocess.run(
        ["alembic", "upgrade", "head"],
        check=True,
        env={**os.environ, "DATABASE_URL": database_url},
    )
    store = MarketStore(database_url)
    await store.check_ready()
    suffix = uuid4().hex[:12]
    strategy_id = f"pg-paper-create-{suffix}"
    event_key = f"pg-paper-deposit-{suffix}"
    created_at = datetime.now(UTC)
    try:
        async def create_once():
            return await store.open_paper_portfolio(
                strategy_id=strategy_id,
                initial_cash="1000",
                event_key=event_key,
                base_currency="USD",
                created_at=created_at,
            )

        outcomes = await asyncio.gather(create_once(), create_once())
        assert len(outcomes) == 2
        assert outcomes[0] == outcomes[1]

        async with store.sessions() as session:
            portfolio = await session.get(PaperPortfolio, strategy_id)
            events = list(
                (
                    await session.scalars(
                        select(PaperLedgerEvent).where(
                            PaperLedgerEvent.strategy_id == strategy_id
                        )
                    )
                ).all()
            )
        assert portfolio is not None
        assert portfolio.initial_cash == Decimal("1000")
        assert portfolio.cash_balance == Decimal("1000")
        assert len(events) == 1
        assert events[0].event_key == event_key
        assert events[0].event_type == "INITIAL_DEPOSIT"
    finally:
        await store.close()
