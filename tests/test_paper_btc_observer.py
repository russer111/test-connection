from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from sqlalchemy import event, select

import bot.paper_btc_observer as btc_observer
from bot.paper_btc_observer import (
    get_paper_btc_run_status,
    record_paper_btc_observation,
    start_paper_btc_run,
)
from bot.storage import (
    MarketStore,
    PaperLedgerEvent,
    PaperPortfolio,
    PaperPortfolioValuationSnapshot,
    PaperRunObservation,
)


@pytest.mark.asyncio
async def test_btc_observer_records_btc_only_snapshot_and_idempotent_cycle():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-cash-only"
    at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy,
        initial_cash="1.25",
        event_key="btc-observer-opening",
        base_currency="BTC",
        created_at=at,
    )
    started = await start_paper_btc_run(
        store,
        run_id="btc-observer-run",
        strategy_id=strategy,
        config={"interval_seconds": 60},
        started_at=at,
    )
    assert started["status"] == "RUNNING"

    class EmptyResearchStore:
        async def get_recent_spot_observations(self, *args, **kwargs):
            return []

    cycle_time = datetime.now(UTC)
    result = await record_paper_btc_observation(
        store,
        research_store=EmptyResearchStore(),
        run_id="btc-observer-run",
        observation_key="btc-cycle-1",
        observed_at=cycle_time,
        approved_source_ids=set(),
    )
    assert result["status"] == "COMPLETE"
    assert Decimal(result["equity_btc"]) == Decimal("1.25")
    replay = await record_paper_btc_observation(
        store,
        research_store=EmptyResearchStore(),
        run_id="btc-observer-run",
        observation_key="btc-cycle-1",
        observed_at=cycle_time,
        approved_source_ids=set(),
    )
    assert replay["replayed"] is True

    status = await get_paper_btc_run_status(store, run_id="btc-observer-run")
    assert status["btc_valuation_snapshot_count"] == 1
    assert Decimal(status["latest_equity_btc"]) == Decimal("1.25")
    assert "latest_equity_usd" not in status
    async with store.sessions() as session:
        observations = list((await session.scalars(
            select(PaperRunObservation).where(
                PaperRunObservation.run_id == "btc-observer-run"
            )
        )).all())
        snapshots = list((await session.scalars(
            select(PaperPortfolioValuationSnapshot).where(
                PaperPortfolioValuationSnapshot.strategy_id == strategy
            )
        )).all())
    assert len(observations) == 1
    assert observations[0].equity_snapshot_key is None
    assert observations[0].btc_valuation_snapshot_key == snapshots[0].snapshot_key
    assert snapshots[0].base_currency == "BTC"
    await store.close()


@pytest.mark.asyncio
async def test_btc_observer_rejects_usd_portfolio_and_usd_run():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id="usd-observer-isolation",
        initial_cash="100",
        event_key="usd-observer-opening",
        base_currency="USD",
        created_at=at,
    )
    with pytest.raises(ValueError, match="BTC base currency"):
        await start_paper_btc_run(
            store,
            run_id="wrong-currency-btc-run",
            strategy_id="usd-observer-isolation",
            config={},
            started_at=at,
        )
    await store.close()


@pytest.mark.asyncio
async def test_btc_observation_snapshot_rolls_back_if_observation_insert_fails():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-atomic-rollback"
    at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy,
        initial_cash="2",
        event_key="btc-observer-rollback-opening",
        base_currency="BTC",
        created_at=at,
    )
    await start_paper_btc_run(
        store,
        run_id="btc-observer-rollback-run",
        strategy_id=strategy,
        config={},
        started_at=at,
    )

    class EmptyResearchStore:
        async def get_recent_spot_observations(self, *args, **kwargs):
            return []

    def fail_insert(mapper, connection, target):
        raise RuntimeError("simulated observation insert failure")

    event.listen(PaperRunObservation, "before_insert", fail_insert)
    try:
        with pytest.raises(RuntimeError, match="simulated observation insert failure"):
            await record_paper_btc_observation(
                store,
                research_store=EmptyResearchStore(),
                run_id="btc-observer-rollback-run",
                observation_key="btc-cycle-rollback",
                observed_at=datetime.now(UTC),
                approved_source_ids=set(),
            )
    finally:
        event.remove(PaperRunObservation, "before_insert", fail_insert)

    async with store.sessions() as session:
        snapshot_count = await session.scalar(
            select(PaperPortfolioValuationSnapshot.id).where(
                PaperPortfolioValuationSnapshot.strategy_id == strategy
            )
        )
        observation_count = await session.scalar(
            select(PaperRunObservation.id).where(
                PaperRunObservation.run_id == "btc-observer-rollback-run"
            )
        )
    assert snapshot_count is None
    assert observation_count is None
    await store.close()


@pytest.mark.asyncio
async def test_btc_observer_distinguishes_live_cycle_from_blocked_valuation(monkeypatch):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-blocked-health"
    at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy,
        initial_cash="0.5",
        event_key="btc-observer-blocked-opening",
        base_currency="BTC",
        created_at=at,
    )
    await start_paper_btc_run(
        store,
        run_id="btc-observer-blocked-run",
        strategy_id=strategy,
        config={"interval_seconds": 60},
        started_at=at,
    )

    async def incomplete_valuation(**kwargs):
        return {
            "prepared": False,
            "persisted": False,
            "reason": "btc_quote_quorum_incomplete",
            "live_execution_enabled": False,
        }

    monkeypatch.setattr(
        "bot.paper_btc_observer.collect_paper_btc_valuation_snapshot",
        incomplete_valuation,
    )
    result = await record_paper_btc_observation(
        store,
        research_store=object(),
        run_id="btc-observer-blocked-run",
        observation_key="btc-cycle-blocked",
        observed_at=datetime.now(UTC),
        approved_source_ids={"source-a", "source-b"},
    )
    assert result["status"] == "BLOCKED"
    status = await get_paper_btc_run_status(
        store, run_id="btc-observer-blocked-run"
    )
    assert status["scheduler_health"]["status"] == "healthy"
    assert status["valuation_health"]["status"] == "blocked"
    assert status["valuation_health"]["latest_cycle_status"] == "BLOCKED"
    assert status["valuation_health"]["last_valuation_observed_at"] is None
    assert status["latest_equity_btc"] is None
    await store.close()


@pytest.mark.asyncio
async def test_observer_atomic_writer_rejects_position_valuation_without_policy_pin():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    observed_at = datetime.now(UTC)
    valuation = {
        "status": "complete",
        "base_currency": "BTC",
        "observed_at": observed_at.isoformat(),
        "cash_balance": "0.1",
        "market_value": "0.02",
        "unrealized_pnl": "0.01",
        "equity": "0.12",
        "live_execution_enabled": False,
        "position_count": 1,
        "valued_position_count": 1,
        "valued_positions": [{"asset": "ETH"}],
    }
    payload = {
        "run_id": "policy-bypass-run",
        "observation_key": "policy-bypass-cycle",
        "strategy_id": "policy-bypass-strategy",
        "observed_at": observed_at.isoformat(),
        "status": "COMPLETE",
        "valuation": valuation,
    }
    with pytest.raises(ValueError, match="position-bearing BTC observer snapshots are disabled"):
        await store.record_paper_btc_run_observation_atomic(
            run_id="policy-bypass-run",
            observation_key="policy-bypass-cycle",
            strategy_id="policy-bypass-strategy",
            observed_at=observed_at,
            status="COMPLETE",
            reconciliation_status="RECONCILED",
            payload_hash=store._paper_event_hash(payload),
            payload=payload,
            snapshot_key="a" * 64,
            valuation=valuation,
        )
    await store.close()


@pytest.mark.asyncio
async def test_btc_observer_atomic_writer_rejects_cash_only_balance_not_in_ledger(monkeypatch):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-ledger-boundary"
    at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy,
        initial_cash="1.25",
        event_key="btc-observer-ledger-opening",
        base_currency="BTC",
        created_at=at,
    )
    await start_paper_btc_run(
        store,
        run_id="btc-observer-ledger-run",
        strategy_id=strategy,
        config={},
        started_at=at,
    )
    cycle_time = datetime.now(UTC)
    forged_valuation = {
        "status": "complete",
        "base_currency": "BTC",
        "observed_at": cycle_time.isoformat(),
        "cash_balance": "1.5",
        "market_value": "0",
        "unrealized_pnl": "0",
        "equity": "1.5",
        "position_count": 0,
        "valued_position_count": 0,
        "valued_positions": [],
        "live_execution_enabled": False,
    }

    async def forged_cash_only_valuation(**kwargs):
        return {
            "prepared": True,
            "persisted": False,
            "snapshot_key": "b" * 64,
            "valuation": forged_valuation,
            "evidence": {"status": "complete", "reports": {}},
            "live_execution_enabled": False,
        }

    monkeypatch.setattr(
        "bot.paper_btc_observer.collect_paper_btc_valuation_snapshot",
        forged_cash_only_valuation,
    )
    with pytest.raises(
        ValueError,
        match="cash-only BTC observer valuation does not match the opening ledger",
    ):
        await record_paper_btc_observation(
            store,
            research_store=object(),
            run_id="btc-observer-ledger-run",
            observation_key="btc-ledger-forged-cycle",
            observed_at=cycle_time,
            approved_source_ids=set(),
        )

    async with store.sessions() as session:
        snapshot_count = await session.scalar(
            select(PaperPortfolioValuationSnapshot.id).where(
                PaperPortfolioValuationSnapshot.strategy_id == strategy
            )
        )
        observation_count = await session.scalar(
            select(PaperRunObservation.id).where(
                PaperRunObservation.run_id == "btc-observer-ledger-run"
            )
        )
    assert snapshot_count is None
    assert observation_count is None
    await store.close()


@pytest.mark.asyncio
async def test_btc_observer_atomic_writer_reconciles_full_ledger_in_transaction():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-ledger-reconciliation"
    started_at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy, initial_cash="1.25",
        event_key="btc-observer-ledger-reconciliation-opening",
        base_currency="BTC", created_at=started_at,
    )
    await start_paper_btc_run(
        store, run_id="btc-observer-ledger-reconciliation-run",
        strategy_id=strategy, config={}, started_at=started_at,
    )
    async with store.sessions() as session:
        event = await session.scalar(
            select(PaperLedgerEvent).where(
                PaperLedgerEvent.event_key == "btc-observer-ledger-reconciliation-opening"
            )
        )
        event.payload = {**event.payload, "initial_cash": "9"}
        await session.commit()

    observed_at = datetime.now(UTC)
    valuation = {
        "status": "complete", "base_currency": "BTC",
        "observed_at": observed_at.isoformat(),
        "cash_balance": "1.25", "market_value": "0",
        "unrealized_pnl": "0", "equity": "1.25",
        "live_execution_enabled": False,
        "position_count": 0, "valued_position_count": 0, "valued_positions": [],
    }
    payload = {
        "run_id": "btc-observer-ledger-reconciliation-run",
        "observation_key": "btc-observer-ledger-reconciliation-cycle",
        "strategy_id": strategy, "observed_at": observed_at.isoformat(),
        "status": "COMPLETE", "valuation": valuation,
    }
    with pytest.raises(ValueError, match="BTC paper ledger reconciliation failed"):
        await store.record_paper_btc_run_observation_atomic(
            run_id=payload["run_id"],
            observation_key=payload["observation_key"],
            strategy_id=strategy, observed_at=observed_at,
            status="COMPLETE", reconciliation_status="RECONCILED",
            payload_hash=store._paper_event_hash(payload), payload=payload,
            snapshot_key="c" * 64, valuation=valuation,
        )
    async with store.sessions() as session:
        snapshot = await session.scalar(
            select(PaperPortfolioValuationSnapshot.id).where(
                PaperPortfolioValuationSnapshot.strategy_id == strategy
            )
        )
        observation = await session.scalar(
            select(PaperRunObservation.id).where(
                PaperRunObservation.run_id == "btc-observer-ledger-reconciliation-run"
            )
        )
    assert snapshot is None
    assert observation is None
    await store.close()


@pytest.mark.asyncio
async def test_btc_observer_status_rejects_tampered_snapshot_payload():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-status-snapshot-tamper"
    at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy,
        initial_cash="1.25",
        event_key="btc-observer-status-snapshot-opening",
        base_currency="BTC",
        created_at=at,
    )
    await start_paper_btc_run(
        store,
        run_id="btc-observer-status-snapshot-run",
        strategy_id=strategy,
        config={},
        started_at=at,
    )

    class EmptyResearchStore:
        async def get_recent_spot_observations(self, *args, **kwargs):
            return []

    await record_paper_btc_observation(
        store,
        research_store=EmptyResearchStore(),
        run_id="btc-observer-status-snapshot-run",
        observation_key="btc-status-snapshot-cycle",
        observed_at=datetime.now(UTC),
        approved_source_ids=set(),
    )
    async with store.sessions() as session:
        snapshot = await session.scalar(select(PaperPortfolioValuationSnapshot))
        forged_payload = dict(snapshot.payload)
        forged_payload["equity"] = "999"
        snapshot.payload = forged_payload
        await session.commit()

    with pytest.raises(ValueError, match="valuation snapshot payload integrity"):
        await get_paper_btc_run_status(
            store, run_id="btc-observer-status-snapshot-run"
        )
    await store.close()


@pytest.mark.asyncio
async def test_btc_observer_status_rejects_tampered_observation_payload():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-status-observation-tamper"
    at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy,
        initial_cash="0.75",
        event_key="btc-observer-status-observation-opening",
        base_currency="BTC",
        created_at=at,
    )
    await start_paper_btc_run(
        store,
        run_id="btc-observer-status-observation-run",
        strategy_id=strategy,
        config={},
        started_at=at,
    )

    class EmptyResearchStore:
        async def get_recent_spot_observations(self, *args, **kwargs):
            return []

    await record_paper_btc_observation(
        store,
        research_store=EmptyResearchStore(),
        run_id="btc-observer-status-observation-run",
        observation_key="btc-status-observation-cycle",
        observed_at=datetime.now(UTC),
        approved_source_ids=set(),
    )
    async with store.sessions() as session:
        observation = await session.scalar(select(PaperRunObservation))
        forged_payload = dict(observation.payload)
        forged_payload["valuation"] = {"equity": "12345"}
        observation.payload = forged_payload
        await session.commit()

    with pytest.raises(ValueError, match="observation payload integrity"):
        await get_paper_btc_run_status(
            store, run_id="btc-observer-status-observation-run"
        )
    await store.close()



@pytest.mark.asyncio
async def test_btc_observer_atomic_replay_rejects_tampered_stored_observation():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-replay-integrity"
    at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy,
        initial_cash="0.9",
        event_key="btc-observer-replay-opening",
        base_currency="BTC",
        created_at=at,
    )
    await start_paper_btc_run(
        store,
        run_id="btc-observer-replay-run",
        strategy_id=strategy,
        config={},
        started_at=at,
    )

    class EmptyResearchStore:
        async def get_recent_spot_observations(self, *args, **kwargs):
            return []

    cycle_time = datetime.now(UTC)
    await record_paper_btc_observation(
        store,
        research_store=EmptyResearchStore(),
        run_id="btc-observer-replay-run",
        observation_key="btc-replay-cycle",
        observed_at=cycle_time,
        approved_source_ids=set(),
    )
    async with store.sessions() as session:
        observation = await session.scalar(select(PaperRunObservation))
        original_payload = dict(observation.payload)
        original_hash = observation.payload_hash
        original_key = observation.observation_key
        original_valuation = dict(original_payload["valuation"])
        original_snapshot_key = observation.btc_valuation_snapshot_key
        forged_payload = dict(observation.payload)
        forged_payload["status"] = "BLOCKED"
        observation.payload = forged_payload
        await session.commit()

    with pytest.raises(ValueError, match="stored BTC observation replay integrity"):
        await store.record_paper_btc_run_observation_atomic(
            run_id="btc-observer-replay-run",
            observation_key=original_key,
            strategy_id=strategy,
            observed_at=cycle_time,
            status="COMPLETE",
            reconciliation_status="RECONCILED",
            payload_hash=original_hash,
            payload=original_payload,
            snapshot_key=original_snapshot_key,
            valuation=original_valuation,
        )
    await store.close()


@pytest.mark.asyncio
async def test_btc_observer_status_rejects_tampered_snapshot_reference():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-status-snapshot-reference"
    at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy,
        initial_cash="1.25",
        event_key="btc-observer-status-snapshot-reference-opening",
        base_currency="BTC",
        created_at=at,
    )
    await start_paper_btc_run(
        store,
        run_id="btc-observer-status-snapshot-reference-run",
        strategy_id=strategy,
        config={},
        started_at=at,
    )

    class EmptyResearchStore:
        async def get_recent_spot_observations(self, *args, **kwargs):
            return []

    await record_paper_btc_observation(
        store,
        research_store=EmptyResearchStore(),
        run_id="btc-observer-status-snapshot-reference-run",
        observation_key="btc-status-snapshot-reference-cycle",
        observed_at=datetime.now(UTC),
        approved_source_ids=set(),
    )
    async with store.sessions() as session:
        observation = await session.scalar(select(PaperRunObservation))
        assert observation.btc_valuation_snapshot_key is not None
        observation.btc_valuation_snapshot_key = None
        await session.commit()

    with pytest.raises(ValueError, match="observation-to-valuation binding integrity"):
        await get_paper_btc_run_status(
            store, run_id="btc-observer-status-snapshot-reference-run"
        )
    await store.close()


@pytest.mark.asyncio
async def test_btc_observer_atomic_replay_rejects_unexpected_usd_snapshot_reference():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-replay-usd-reference"
    at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy,
        initial_cash="0.9",
        event_key="btc-observer-replay-usd-reference-opening",
        base_currency="BTC",
        created_at=at,
    )
    await start_paper_btc_run(
        store,
        run_id="btc-observer-replay-usd-reference-run",
        strategy_id=strategy,
        config={},
        started_at=at,
    )

    class EmptyResearchStore:
        async def get_recent_spot_observations(self, *args, **kwargs):
            return []

    cycle_time = datetime.now(UTC)
    await record_paper_btc_observation(
        store,
        research_store=EmptyResearchStore(),
        run_id="btc-observer-replay-usd-reference-run",
        observation_key="btc-replay-usd-reference-cycle",
        observed_at=cycle_time,
        approved_source_ids=set(),
    )
    async with store.sessions() as session:
        observation = await session.scalar(select(PaperRunObservation))
        request = {
            "run_id": observation.run_id,
            "observation_key": observation.observation_key,
            "strategy_id": observation.strategy_id,
            "observed_at": cycle_time,
            "status": observation.status,
            "reconciliation_status": observation.reconciliation_status,
            "payload_hash": observation.payload_hash,
            "payload": dict(observation.payload),
            "snapshot_key": observation.btc_valuation_snapshot_key,
            "valuation": dict(observation.payload["valuation"]),
        }
        observation.equity_snapshot_key = "f" * 64
        await session.commit()

    with pytest.raises(ValueError, match="stored BTC observation replay integrity"):
        await store.record_paper_btc_run_observation_atomic(**request)
    await store.close()


@pytest.mark.asyncio
async def test_btc_observer_status_checks_history_older_than_presentation_limit():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-full-history-integrity"
    at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy,
        initial_cash="0.8",
        event_key="btc-observer-full-history-opening",
        base_currency="BTC",
        created_at=at,
    )
    await start_paper_btc_run(
        store,
        run_id="btc-observer-full-history-run",
        strategy_id=strategy,
        config={},
        started_at=at,
    )

    class EmptyResearchStore:
        async def get_recent_spot_observations(self, *args, **kwargs):
            return []

    first_time = datetime.now(UTC)
    await record_paper_btc_observation(
        store,
        research_store=EmptyResearchStore(),
        run_id="btc-observer-full-history-run",
        observation_key="btc-full-history-cycle-1",
        observed_at=first_time,
        approved_source_ids=set(),
    )
    await record_paper_btc_observation(
        store,
        research_store=EmptyResearchStore(),
        run_id="btc-observer-full-history-run",
        observation_key="btc-full-history-cycle-2",
        observed_at=first_time + timedelta(seconds=1),
        approved_source_ids=set(),
    )
    async with store.sessions() as session:
        first = await session.scalar(
            select(PaperRunObservation).where(
                PaperRunObservation.observation_key == "btc-full-history-cycle-1"
            )
        )
        forged_payload = dict(first.payload)
        forged_payload["tampered_marker"] = True
        first.payload = forged_payload
        await session.commit()

    with pytest.raises(ValueError, match="BTC run observation payload integrity"):
        await get_paper_btc_run_status(
            store,
            run_id="btc-observer-full-history-run",
            recent_observation_limit=1,
        )
    await store.close()


@pytest.mark.asyncio
async def test_btc_observer_writer_rejects_reused_snapshot_key_with_tampered_payload():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-snapshot-key-reuse-integrity"
    at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy,
        initial_cash="1.1",
        event_key="btc-observer-snapshot-key-reuse-opening",
        base_currency="BTC",
        created_at=at,
    )
    await start_paper_btc_run(
        store,
        run_id="btc-observer-snapshot-key-reuse-run",
        strategy_id=strategy,
        config={},
        started_at=at,
    )

    class EmptyResearchStore:
        async def get_recent_spot_observations(self, *args, **kwargs):
            return []

    first_time = datetime.now(UTC)
    await record_paper_btc_observation(
        store,
        research_store=EmptyResearchStore(),
        run_id="btc-observer-snapshot-key-reuse-run",
        observation_key="btc-snapshot-key-reuse-first",
        observed_at=first_time,
        approved_source_ids=set(),
    )
    second_time = first_time + timedelta(seconds=1)
    async with store.sessions() as session:
        first = await session.scalar(
            select(PaperRunObservation).where(
                PaperRunObservation.observation_key == "btc-snapshot-key-reuse-first"
            )
        )
        snapshot = await session.scalar(
            select(PaperPortfolioValuationSnapshot).where(
                PaperPortfolioValuationSnapshot.snapshot_key
                == first.btc_valuation_snapshot_key
            )
        )
        snapshot_key = snapshot.snapshot_key
        valuation = dict(first.payload["valuation"])
        valuation["observed_at"] = second_time.isoformat()
        expected_snapshot_payload = {
            "strategy_id": strategy,
            "snapshot_key": snapshot_key,
            "base_currency": "BTC",
            "observed_at": second_time.isoformat(),
            "equity": valuation["equity"],
            "cash_balance": valuation["cash_balance"],
            "market_value": valuation["market_value"],
            "unrealized_pnl": valuation["unrealized_pnl"],
            "valuation": valuation,
        }
        # Simulate coordinated tampering: the digest column is changed to the
        # digest expected by the incoming cycle, but the persisted payload and
        # indexed valuation columns are left untouched.
        snapshot.payload_hash = store._paper_event_hash(expected_snapshot_payload)
        await session.commit()

    payload = {
        "run_id": "btc-observer-snapshot-key-reuse-run",
        "observation_key": "btc-snapshot-key-reuse-second",
        "strategy_id": strategy,
        "observed_at": second_time.isoformat(),
        "status": "COMPLETE",
        "valuation": valuation,
    }
    with pytest.raises(ValueError, match="different or invalid content"):
        await store.record_paper_btc_run_observation_atomic(
            run_id=payload["run_id"],
            observation_key=payload["observation_key"],
            strategy_id=strategy,
            observed_at=second_time,
            status="COMPLETE",
            reconciliation_status="RECONCILED",
            payload_hash=store._paper_event_hash(payload),
            payload=payload,
            snapshot_key=snapshot_key,
            valuation=valuation,
        )
    async with store.sessions() as session:
        second = await session.scalar(
            select(PaperRunObservation).where(
                PaperRunObservation.observation_key == "btc-snapshot-key-reuse-second"
            )
        )
        assert second is None
    await store.close()


@pytest.mark.asyncio
async def test_btc_observer_status_starts_explicit_sqlite_read_snapshot():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-status-read-snapshot"
    at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy,
        initial_cash="1",
        event_key="btc-observer-status-read-snapshot-opening",
        base_currency="BTC",
        created_at=at,
    )
    await start_paper_btc_run(
        store,
        run_id="btc-observer-status-read-snapshot-run",
        strategy_id=strategy,
        config={},
        started_at=at,
    )

    statements = []

    def capture_statement(
        connection, cursor, statement, parameters, context, executemany
    ):
        if statement.strip().upper() == "BEGIN":
            statements.append(statement)

    event.listen(
        store.engine.sync_engine, "before_cursor_execute", capture_statement
    )
    try:
        status = await get_paper_btc_run_status(
            store, run_id="btc-observer-status-read-snapshot-run"
        )
    finally:
        event.remove(
            store.engine.sync_engine, "before_cursor_execute", capture_statement
        )

    assert status is not None
    assert status["observations_count"] == 0
    assert statements == ["BEGIN"]
    await store.close()



@pytest.mark.asyncio
async def test_btc_observer_replays_existing_cycle_without_refetching_market_data():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-replay-before-fetch"
    started_at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy,
        initial_cash="1",
        event_key="btc-observer-replay-before-fetch-opening",
        base_currency="BTC",
        created_at=started_at,
    )
    await start_paper_btc_run(
        store,
        run_id="btc-observer-replay-before-fetch-run",
        strategy_id=strategy,
        config={},
        started_at=started_at,
    )

    class EmptyResearchStore:
        async def get_recent_spot_observations(self, *args, **kwargs):
            return []

    cycle_time = datetime.now(UTC)
    first = await record_paper_btc_observation(
        store,
        research_store=EmptyResearchStore(),
        run_id="btc-observer-replay-before-fetch-run",
        observation_key="btc-replay-before-fetch-cycle",
        observed_at=cycle_time,
        approved_source_ids=set(),
    )
    assert first["replayed"] is False

    class UnavailableResearchStore:
        async def get_recent_spot_observations(self, *args, **kwargs):
            raise AssertionError("a persisted retry must not fetch market data")

    replay = await record_paper_btc_observation(
        store,
        research_store=UnavailableResearchStore(),
        run_id="btc-observer-replay-before-fetch-run",
        observation_key="btc-replay-before-fetch-cycle",
        observed_at=cycle_time,
        approved_source_ids=set(),
    )
    assert replay["replayed"] is True
    assert replay["payload_hash"] == first["payload_hash"]
    assert replay["status"] == first["status"]
    await store.close()


@pytest.mark.asyncio
async def test_btc_observer_replay_rejects_same_key_with_different_timestamp():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-replay-timestamp"
    started_at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy,
        initial_cash="1",
        event_key="btc-observer-replay-timestamp-opening",
        base_currency="BTC",
        created_at=started_at,
    )
    await start_paper_btc_run(
        store,
        run_id="btc-observer-replay-timestamp-run",
        strategy_id=strategy,
        config={},
        started_at=started_at,
    )

    class EmptyResearchStore:
        async def get_recent_spot_observations(self, *args, **kwargs):
            return []

    cycle_time = datetime.now(UTC)
    await record_paper_btc_observation(
        store,
        research_store=EmptyResearchStore(),
        run_id="btc-observer-replay-timestamp-run",
        observation_key="btc-replay-timestamp-cycle",
        observed_at=cycle_time,
        approved_source_ids=set(),
    )
    with pytest.raises(ValueError, match="different timestamp"):
        await record_paper_btc_observation(
            store,
            research_store=EmptyResearchStore(),
            run_id="btc-observer-replay-timestamp-run",
            observation_key="btc-replay-timestamp-cycle",
            observed_at=cycle_time + timedelta(seconds=1),
            approved_source_ids=set(),
        )
    await store.close()

@pytest.mark.asyncio
async def test_btc_observer_read_paths_reject_tampered_indexed_snapshot_values():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-indexed-snapshot-tamper"
    started_at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy,
        initial_cash="1.25",
        event_key="btc-observer-indexed-snapshot-opening",
        base_currency="BTC",
        created_at=started_at,
    )
    await start_paper_btc_run(
        store,
        run_id="btc-observer-indexed-snapshot-run",
        strategy_id=strategy,
        config={},
        started_at=started_at,
    )

    class EmptyResearchStore:
        async def get_recent_spot_observations(self, *args, **kwargs):
            return []

    await record_paper_btc_observation(
        store,
        research_store=EmptyResearchStore(),
        run_id="btc-observer-indexed-snapshot-run",
        observation_key="btc-indexed-snapshot-cycle",
        observed_at=datetime.now(UTC),
        approved_source_ids=set(),
    )
    async with store.sessions() as session:
        snapshot = await session.scalar(select(PaperPortfolioValuationSnapshot))
        snapshot.equity = Decimal("999")
        await session.commit()

    with pytest.raises(ValueError, match="accounting integrity"):
        await get_paper_btc_run_status(
            store, run_id="btc-observer-indexed-snapshot-run"
        )
    with pytest.raises(ValueError, match="accounting reconciliation"):
        await store.get_paper_portfolio_valuation_history(strategy)
    await store.close()


@pytest.mark.asyncio
async def test_btc_observer_reconciles_inside_portfolio_lock_transaction(monkeypatch):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    strategy = "btc-observer-locked-reconciliation"
    started_at = datetime.now(UTC)
    await store.open_paper_portfolio(
        strategy_id=strategy,
        initial_cash="1",
        event_key="btc-observer-locked-reconciliation-opening",
        base_currency="BTC",
        created_at=started_at,
    )
    observed = {}

    async def reconcile_in_transaction(store_arg, strategy_id, *, session=None):
        assert store_arg is store
        assert strategy_id == strategy
        assert session is not None
        assert session.in_transaction()
        portfolio = await session.get(PaperPortfolio, strategy_id)
        assert portfolio is not None
        observed["session"] = session
        observed["portfolio_status"] = portfolio.status
        return {"status": "RECONCILED", "issues": []}

    monkeypatch.setattr(
        btc_observer, "reconcile_paper_portfolio", reconcile_in_transaction
    )
    result = await start_paper_btc_run(
        store,
        run_id="btc-observer-locked-reconciliation-run",
        strategy_id=strategy,
        config={},
        started_at=started_at,
    )
    assert result["status"] == "RUNNING"
    assert observed["portfolio_status"] == "ACTIVE"
    assert "session" in observed
    await store.close()
