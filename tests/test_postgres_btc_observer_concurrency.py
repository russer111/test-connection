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


@pytest.mark.asyncio
async def test_postgres_position_bearing_observer_races_independent_paper_fill():
    """A concurrent fill must serialize with the BTC valuation snapshot.

    The observer may commit a valuation from before the fill, or reject a
    stale valuation after the fill wins the portfolio lock. It must never
    commit a snapshot that disagrees with the ledger state it validated.
    """
    from bot.btc_quorum_policy_storage import BtcQuorumRiskPolicyPin, BtcQuorumRiskPolicyStore
    from bot.canonical_registry_storage import CanonicalRegistryStore
    from bot.market_research_storage import MarketResearchStore
    from bot.models import MarketObservation
    from bot.paper_btc_observer import record_paper_btc_observation
    from test_paper_btc_valuation_collector import (
        _signed_policy_approval,
        _test_registry,
        _test_risk_policy,
    )
    from test_paper_ledger import make_authorized_risk_event
    from bot.storage import PaperPortfolioValuationSnapshot

    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        pytest.skip("TEST_DATABASE_URL is not configured")
    subprocess.run(
        ["alembic", "upgrade", "head"],
        check=True,
        env={**os.environ, "DATABASE_URL": database_url},
    )

    suffix = uuid4().hex[:12]
    strategy = "thorchain-btc-accumulator"
    previous_policy_env = os.environ.get("BTC_POLICY_DEPLOYMENT_ENV")
    os.environ["BTC_POLICY_DEPLOYMENT_ENV"] = "test"
    store_observer = MarketStore(database_url)
    store_filler = MarketStore(database_url)
    await store_observer.check_ready()
    await store_filler.check_ready()
    opened_at = datetime.now(UTC) - timedelta(seconds=3)
    run_id = f"pg-position-race-run-{suffix}"
    observation_key = f"pg-position-race-cycle-{suffix}"
    try:
        await store_observer.open_paper_portfolio(
            strategy_id=strategy,
            initial_cash="0.1",
            event_key=f"pg-position-race-opening-{suffix}",
            base_currency="BTC",
            created_at=opened_at,
        )

        first_fill_at = datetime.now(UTC) - timedelta(seconds=2)
        first_market = MarketObservation(
            venue="paper",
            symbol="ETH/BTC",
            observed_at=first_fill_at,
            bid=Decimal("0.01999"),
            ask=Decimal("0.02001"),
            metadata={
                "source": "test_usd_spot_depth",
                "source_venue": "test-btc-venue",
                "source_symbol": "ETHBTC",
                "quote_currency": "BTC",
                "source_update_id": f"first-{suffix}",
                "exchange_event_time": first_fill_at.isoformat(),
            },
        )
        first_risk = await make_authorized_risk_event(
            store_observer,
            event_key=f"pg-position-race-first-risk-{suffix}",
            market=first_market,
            fill_event_key=f"pg-position-race-first-fill-{suffix}",
            asset="ETH",
            quote_currency="BTC",
            quantity="2",
            price="0.02",
            fee="0.0001",
        )
        await store_observer.record_paper_fill(
            strategy_id=strategy,
            event_key=f"pg-position-race-first-fill-{suffix}",
            risk_event_key=first_risk.event_key,
            risk_event_id=first_risk.audit_event_id,
            intent_fingerprint=first_risk.intent_fingerprint,
            asset="ETH",
            side="BUY",
            quantity="2",
            price="0.02",
            fee="0.0001",
            quote_currency="BTC",
            occurred_at=first_fill_at,
        )

        registry = _test_registry()
        registry_store = CanonicalRegistryStore(store_observer.sessions)
        policy = _test_risk_policy()
        policy_store = BtcQuorumRiskPolicyStore(
            store_observer.sessions, deployment_environment="test"
        )
        research = MarketResearchStore(store_observer.sessions)
        cycle_time = datetime.now(UTC)
        await registry_store.persist_snapshot(
            registry, created_by="test", created_at=cycle_time
        )
        approval = await _signed_policy_approval(store_observer, policy)
        await policy_store.persist_policy(
            policy, persisted_by="test", persisted_at=cycle_time, approval=approval
        )
        for source_id, upstream_id, price in (
            ("venue-a", "exchange:a", "0.02500"),
            ("venue-b", "exchange:b", "0.02502"),
            ("venue-c", "exchange:c", "0.02499"),
        ):
            await research.record_source_version(
                source_id=source_id,
                version=1,
                provider_id=source_id,
                upstream_ids=[upstream_id],
                instrument_scope=["ETH/BTC"],
                endpoint=f"https://{source_id}.example.test/spot",
                licence_class="public_api",
                declared_at=cycle_time - timedelta(days=1),
            )
            await registry_store.pin_source_version(
                source_id=source_id,
                source_version=1,
                registry_version=registry.registry_version,
                registry_sha256=registry.sha256,
                pinned_by="test",
                pinned_at=cycle_time,
            )
            await research.append_spot_observation(
                source_id=source_id,
                source_version=1,
                instrument="ETH/BTC",
                event_time=cycle_time - timedelta(seconds=1),
                received_at=cycle_time,
                price=price,
                raw_payload={"price": price},
            )

        await start_paper_btc_run(
            store_observer,
            run_id=run_id,
            strategy_id=strategy,
            config={"interval_seconds": 60},
            started_at=cycle_time,
        )

        second_fill_at = datetime.now(UTC)
        second_market = MarketObservation(
            venue="paper",
            symbol="ETH/BTC",
            observed_at=second_fill_at,
            bid=Decimal("0.01999"),
            ask=Decimal("0.02001"),
            metadata={
                "source": "test_usd_spot_depth",
                "source_venue": "test-btc-venue",
                "source_symbol": "ETHBTC",
                "quote_currency": "BTC",
                "source_update_id": f"second-{suffix}",
                "exchange_event_time": second_fill_at.isoformat(),
            },
        )
        second_fill_key = f"pg-position-race-second-fill-{suffix}"
        second_risk = await make_authorized_risk_event(
            store_filler,
            event_key=f"pg-position-race-second-risk-{suffix}",
            market=second_market,
            fill_event_key=second_fill_key,
            asset="ETH",
            quote_currency="BTC",
            quantity="0.25",
            price="0.02",
            fee="0",
        )
        gate = asyncio.Barrier(2)

        async def observe():
            await gate.wait()
            return await record_paper_btc_observation(
                store_observer,
                research_store=research,
                run_id=run_id,
                observation_key=observation_key,
                observed_at=datetime.now(UTC),
                approved_source_ids={"venue-a", "venue-b", "venue-c"},
                risk_policy=policy,
                risk_policy_store=policy_store,
                canonical_root_registry=registry,
                canonical_registry_store=registry_store,
            )

        async def fill():
            await gate.wait()
            return await store_filler.record_paper_fill(
                strategy_id=strategy,
                event_key=second_fill_key,
                risk_event_key=second_risk.event_key,
                risk_event_id=second_risk.audit_event_id,
                intent_fingerprint=second_risk.intent_fingerprint,
                asset="ETH",
                side="BUY",
                quantity="0.25",
                price="0.02",
                fee="0",
                quote_currency="BTC",
                occurred_at=second_fill_at,
            )

        observer_result, fill_result = await asyncio.gather(
            observe(), fill(), return_exceptions=True
        )
        assert isinstance(fill_result, int), repr(fill_result)
        if isinstance(observer_result, dict):
            assert observer_result["status"] == "COMPLETE"
            assert observer_result["block_reasons"] == []
        else:
            assert isinstance(observer_result, (ValueError, RuntimeError)), repr(observer_result)

        async with store_observer.sessions() as session:
            snapshots = list((await session.scalars(
                select(PaperPortfolioValuationSnapshot).where(
                    PaperPortfolioValuationSnapshot.strategy_id == strategy
                )
            )).all())
            pins = list((await session.scalars(
                select(BtcQuorumRiskPolicyPin)
            )).all())
            observations = list((await session.scalars(
                select(PaperRunObservation).where(PaperRunObservation.run_id == run_id)
            )).all())
        if isinstance(observer_result, dict):
            assert len(snapshots) == len(pins) == len(observations) == 1
            assert pins[0].snapshot_key == snapshots[0].snapshot_key
            assert observations[0].btc_valuation_snapshot_key == snapshots[0].snapshot_key
            assert len(snapshots[0].payload["valuation"]["valued_positions"]) in (1, 2)
        else:
            assert snapshots == []
            assert pins == []
            assert observations == []

        portfolio = await store_observer.get_paper_portfolio(strategy)
        assert Decimal(portfolio["positions"][0]["quantity"]) == Decimal("2.25")
    finally:
        await store_filler.close()
        await store_observer.close()
        if previous_policy_env is None:
            os.environ.pop("BTC_POLICY_DEPLOYMENT_ENV", None)
        else:
            os.environ["BTC_POLICY_DEPLOYMENT_ENV"] = previous_policy_env
