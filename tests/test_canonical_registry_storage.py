import base64
import hashlib
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from sqlalchemy import select

from market_data_fixtures import TestOnlyTrustedMarketDataReport, bind_test_market_observation

from bot.btc_policy_approval import SignedPolicyApproval, canonical_approval_bytes, evidence_manifest_sha256
from bot.btc_policy_approval_storage import BtcPolicyApprovalRegistry
from bot.btc_quorum_policy import BtcQuorumRiskPolicy
from bot.btc_quorum_policy_storage import BtcQuorumRiskPolicyStore
from bot.canonical_registry_storage import CanonicalRegistryStore, CanonicalSourceVersionPin
from bot.canonical_source_registry import CanonicalRootRegistry, SourceVersionRootBinding
from bot.market_research_storage import MarketResearchStore, RawSpotObservation
from bot.models import MarketObservation
from bot.paper_controller import (
    DeterministicMockPaperEngine,
    PaperExecutionController,
    PaperRiskContext,
)
from bot.risk_policy import RiskProfile
from bot.storage import MarketStore, PaperPosition, PaperPortfolioValuationSnapshot
from bot.strategy_performance import EquityPoint


NOW = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)



async def _attach_test_risk_policy(store, valuation, monkeypatch):
    monkeypatch.setenv("BTC_POLICY_DEPLOYMENT_ENV", "test")
    approval_time = datetime.now(UTC)
    policy = BtcQuorumRiskPolicy(
        policy_id="btc.quorum.storage-test",
        policy_version=1,
        policy_scope="production",
        required_sources=1,
        max_quote_age_seconds=180,
        max_future_skew_seconds=2,
        max_deviation_bps="50",
        approval_status="approved",
        created_by="test-fixture",
        created_at=approval_time,
        approved_by="test-reviewer",
        approved_at=approval_time,
        approval_evidence_refs=("test-only:storage-boundary",),
    )
    private_key = Ed25519PrivateKey.generate()
    public_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    public_b64 = base64.b64encode(public_bytes).decode("ascii")
    approval_registry = BtcPolicyApprovalRegistry(
        store.sessions, deployment_environment="test"
    )
    await approval_registry.register_reviewer_key(
        principal_id="test-reviewer", key_version="test-key-v1",
        public_key_b64=public_b64, roles=("btc_policy_reviewer",),
        valid_from=approval_time - timedelta(days=1), valid_until=None,
        actor_principal_id="test-security-admin",
        evidence_ref="test:key-registration", event_id="test-key-register",
        registered_at=approval_time - timedelta(minutes=2),
    )
    await approval_registry.append_key_event(
        principal_id="test-reviewer", key_version="test-key-v1",
        event_type="activated", actor_principal_id="test-security-admin",
        evidence_ref="test:key-activation", event_id="test-key-activate",
        event_at=approval_time - timedelta(minutes=1),
    )
    payload = {
        "approval_schema_version": 1,
        "decision_id": "test-canonical-storage-policy-approval",
        "policy_id": policy.policy_id,
        "policy_version": policy.policy_version,
        "policy_sha256": policy.sha256,
        "policy_scope": policy.policy_scope,
        "deployment_environment": "test",
        "decision": "approve",
        "reviewer_principal_id": "test-reviewer",
        "reviewer_key_fingerprint": hashlib.sha256(public_bytes).hexdigest(),
        "reviewer_key_version": "test-key-v1",
        "created_by": policy.created_by,
        "issued_at": approval_time.isoformat(),
        "expires_at": (approval_time + timedelta(minutes=5)).isoformat(),
        "nonce": "test-canonical-storage-policy-nonce",
        "evidence_manifest_sha256": evidence_manifest_sha256(
            policy.approval_evidence_refs
        ),
    }
    signature = base64.b64encode(
        private_key.sign(canonical_approval_bytes(payload))
    ).decode("ascii")
    approval = SignedPolicyApproval(payload=payload, signature_b64=signature)
    await BtcQuorumRiskPolicyStore(
        store.sessions, deployment_environment="test"
    ).persist_policy(
        policy, persisted_by="test-fixture", persisted_at=approval_time, approval=approval,
    )
    valuation["max_quote_age_seconds"] = 180
    valuation["max_future_skew_seconds"] = 2
    valuation["btc_quorum_policy"] = {
        "policy_id": policy.policy_id,
        "policy_version": policy.policy_version,
        "policy_sha256": policy.sha256,
        "policy_scope": policy.policy_scope,
        "required_sources": policy.required_sources,
        "max_quote_age_seconds": policy.max_quote_age_seconds,
        "max_future_skew_seconds": policy.max_future_skew_seconds,
        "max_deviation_bps": policy.max_deviation_bps,
    }
    evidence = valuation.get("market_evidence")
    reports = evidence.get("reports") if isinstance(evidence, dict) else None
    if isinstance(reports, dict):
        for report in reports.values():
            if isinstance(report, dict):
                report["required_sources"] = policy.required_sources
                report["max_quote_age_seconds"] = policy.max_quote_age_seconds
                report["max_future_skew_seconds"] = policy.max_future_skew_seconds
                report["max_allowed_deviation_bps"] = policy.max_deviation_bps


async def _seed_paper_position(store, strategy_id, asset, quantity, average_cost):
    async with store.sessions() as session:
        async with session.begin():
            session.add(PaperPosition(
                strategy_id=strategy_id, asset=asset, quantity=Decimal(quantity),
                average_cost=Decimal(average_cost), updated_at=NOW,
            ))


@pytest.mark.asyncio
async def test_registry_snapshot_and_source_pin_are_immutable_and_verifiable():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    registry_store = CanonicalRegistryStore(store.sessions)
    source = {
        "source_id": "venue-a", "version": 1, "provider_id": "venue-a",
        "upstream_ids": ["exchange:venue-a"], "instrument_scope": ["BTC/USDT"],
        "endpoint": "wss://venue-a.example.test/spot", "licence_class": "review-only",
        "declared_at": NOW,
    }
    await research.record_source_version(**source)
    registry = CanonicalRootRegistry(
        registry_version=1, canonical_roots=("exchange:venue-a",),
        aliases=(), bindings=(SourceVersionRootBinding(
            source_id="venue-a", source_version=1, provider_id="venue-a",
            declared_root="exchange:venue-a", canonical_root="exchange:venue-a",
        ),),
    )
    snapshot = await registry_store.persist_snapshot(registry, created_by="operator", created_at=NOW)
    replay = await registry_store.persist_snapshot(registry, created_by="operator", created_at=NOW)
    assert snapshot["replayed"] is False
    assert replay["replayed"] is True
    pin = await registry_store.pin_source_version(
        source_id="venue-a", source_version=1, registry_version=1,
        registry_sha256=registry.sha256, pinned_by="operator", pinned_at=NOW,
    )
    assert pin["replayed"] is False
    assert (await registry_store.pin_source_version(
        source_id="venue-a", source_version=1, registry_version=1,
        registry_sha256=registry.sha256, pinned_by="operator", pinned_at=NOW,
    ))["replayed"] is True
    verified = await registry_store.verify_source_version_pin(source_id="venue-a", source_version=1)
    assert verified and verified["valid"] is True
    await store.close()


@pytest.mark.asyncio
async def test_registry_snapshot_and_pin_reject_version_conflicts_and_missing_pin():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    registry_store = CanonicalRegistryStore(store.sessions)
    source = {
        "source_id": "venue-b", "version": 1, "provider_id": "venue-b",
        "upstream_ids": ["exchange:venue-b"], "instrument_scope": ["BTC/USDT"],
        "endpoint": "wss://venue-b.example.test/spot", "licence_class": "review-only",
        "declared_at": NOW,
    }
    await research.record_source_version(**source)
    registry = CanonicalRootRegistry(
        registry_version=1, canonical_roots=("exchange:venue-b",),
        aliases=(), bindings=(SourceVersionRootBinding(
            source_id="venue-b", source_version=1, provider_id="venue-b",
            declared_root="exchange:venue-b", canonical_root="exchange:venue-b",
        ),),
    )
    await registry_store.persist_snapshot(registry, created_by="operator", created_at=NOW)
    # A different but internally valid snapshot must still be rejected for the
    # already-persisted registry version.
    changed = CanonicalRootRegistry(
        registry_version=1, canonical_roots=("exchange:other",),
        aliases=(), bindings=(SourceVersionRootBinding(
            source_id="other-source", source_version=1, provider_id="other-provider",
            declared_root="exchange:other", canonical_root="exchange:other",
        ),),
    )
    with pytest.raises(ValueError, match="different content"):
        await registry_store.persist_snapshot(changed, created_by="operator", created_at=NOW)
    with pytest.raises(ValueError, match="exact registry snapshot"):
        await registry_store.pin_source_version(
            source_id="venue-b", source_version=1, registry_version=1,
            registry_sha256="0" * 64, pinned_by="operator", pinned_at=NOW,
        )
    assert await registry_store.verify_source_version_pin(
        source_id="venue-b", source_version=1,
    ) is None
    await store.close()



@pytest.mark.asyncio
async def test_btc_snapshot_rejects_pin_mutation_inside_snapshot_transaction(monkeypatch):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        strategy_id = "btc-pin-transaction-boundary"
        await store.open_paper_portfolio(
            strategy_id=strategy_id,
            initial_cash="0.1",
            base_currency="BTC",
            event_key="btc-pin-transaction-boundary-open",
            created_at=NOW,
        )
        await _seed_paper_position(store, strategy_id, "ETH", "1", "0.015")
        await _seed_paper_position(store, strategy_id, "SOL", "1", "0.025")
        research = MarketResearchStore(store.sessions)
        registry_store = CanonicalRegistryStore(store.sessions)
        await research.record_source_version(
            source_id="venue-tx", version=1, provider_id="venue-tx",
            upstream_ids=["exchange:venue-tx"], instrument_scope=["ETH/BTC", "SOL/BTC"],
            endpoint="https://venue-tx.example.test/spot", licence_class="review-only",
            declared_at=NOW,
        )
        observations = {}
        for asset, price in (("ETH", "0.02"), ("SOL", "0.03")):
            observations[asset] = await research.append_spot_observation(
                source_id="venue-tx", source_version=1, instrument=f"{asset}/BTC",
                event_time=NOW, received_at=NOW, price=price,
                raw_payload={"instrument": f"{asset}/BTC", "price": price},
            )
        registry = CanonicalRootRegistry(
            registry_version=1, canonical_roots=("exchange:venue-tx",),
            aliases=(), bindings=(SourceVersionRootBinding(
                source_id="venue-tx", source_version=1, provider_id="venue-tx",
                declared_root="exchange:venue-tx", canonical_root="exchange:venue-tx",
            ),),
        )
        await registry_store.persist_snapshot(registry, created_by="test", created_at=NOW)
        pin = await registry_store.pin_source_version(
            source_id="venue-tx", source_version=1, registry_version=1,
            registry_sha256=registry.sha256, pinned_by="test", pinned_at=NOW,
        )
        async with store.sessions() as session:
            async with session.begin():
                row = await session.scalar(select(CanonicalSourceVersionPin).where(
                    CanonicalSourceVersionPin.source_id == "venue-tx",
                    CanonicalSourceVersionPin.source_version == 1,
                ))
                row.pin_sha256 = "0" * 64

        def selected_evidence(asset, price):
            observation = observations[asset]
            return {
                "source_id": "venue-tx", "source_version": 1,
                "canonical_source_version_pin_sha256": pin["pin_sha256"],
                "canonical_root_registry_version": 1,
                "canonical_root_registry_sha256": registry.sha256,
                "declared_upstream_ids": ["exchange:venue-tx"],
                "upstream_ids": ["exchange:venue-tx"],
                "event_key": observation["event_key"],
                "instrument": f"{asset}/BTC",
                "event_time": NOW.isoformat(),
                "payload_sha256": observation["payload_hash"],
                "price_btc": price,
            }

        eth_evidence = selected_evidence("ETH", "0.02")
        sol_evidence = selected_evidence("SOL", "0.03")
        valuation = {
            "status": "complete", "base_currency": "BTC", "max_quote_age_seconds": 180,
            "observed_at": NOW.isoformat(), "cash_balance": "0.1",
            "market_value": "0.05", "unrealized_pnl": "0.01",
            "equity": "0.15", "live_execution_enabled": False,
            "position_count": 2, "valued_position_count": 2,
            "valued_positions": [
                {
                    "asset": "ETH", "quantity": "1", "price_btc": "0.02",
                    "market_value_btc": "0.02", "cost_basis_btc": "0.015",
                    "unrealized_pnl_btc": "0.005", "quorum_evidence": [eth_evidence],
                },
                {
                    "asset": "SOL", "quantity": "1", "price_btc": "0.03",
                    "market_value_btc": "0.03", "cost_basis_btc": "0.025",
                    "unrealized_pnl_btc": "0.005", "quorum_evidence": [sol_evidence],
                },
            ],
            "market_evidence": {"reports": {
                "ETH": {
                    "status": "eligible", "required_sources": 1,
                    "independent_source_count": 1, "selected_source_ids": ["venue-tx"],
                    "median_price_btc": "0.02", "max_deviation_bps": "0",
                    "max_allowed_deviation_bps": "50",
                    "selected_evidence": [eth_evidence],
                },
                "SOL": {
                    "status": "eligible", "required_sources": 1,
                    "independent_source_count": 1, "selected_source_ids": ["venue-tx"],
                    "median_price_btc": "0.03", "max_deviation_bps": "0",
                    "max_allowed_deviation_bps": "50",
                    "selected_evidence": [sol_evidence],
                },
            }},
        }
        await _attach_test_risk_policy(store, valuation, monkeypatch)
        with pytest.raises(ValueError, match="transaction boundary"):
            await store.record_paper_portfolio_valuation_snapshot(
                strategy_id=strategy_id, snapshot_key="a" * 64, valuation=valuation,
            )
        history = await store.get_paper_portfolio_valuation_history(strategy_id)
        assert history is None or history["snapshot_count"] == 0
    finally:
        await store.close()



@pytest.mark.asyncio
async def test_btc_snapshot_rejects_cash_only_report_when_ledger_has_positions():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        strategy_id = "btc-cash-only-ledger-mismatch"
        await store.open_paper_portfolio(
            strategy_id=strategy_id, initial_cash="0.1", base_currency="BTC",
            event_key="btc-cash-only-ledger-mismatch-open", created_at=NOW,
        )
        await _seed_paper_position(store, strategy_id, "ETH", "1", "0.01")
        valuation = {
            "status": "complete", "base_currency": "BTC", "max_quote_age_seconds": 180,
            "observed_at": NOW.isoformat(), "cash_balance": "0.1",
            "market_value": "0", "unrealized_pnl": "0", "equity": "0.1",
            "live_execution_enabled": False, "position_count": 0,
            "valued_position_count": 0, "valued_positions": [],
        }
        with pytest.raises(ValueError, match="do not match paper portfolio ledger"):
            await store.record_paper_portfolio_valuation_snapshot(
                strategy_id=strategy_id, snapshot_key="d" * 64, valuation=valuation,
            )
        history = await store.get_paper_portfolio_valuation_history(strategy_id)
        assert history is None or history["snapshot_count"] == 0
    finally:
        await store.close()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("market_value", "unrealized_pnl", "position_count", "valued_position_count"),
    [
        ("0.01", "0", 0, 0),
        ("0", "0.001", 0, 0),
        ("0", "0", 1, 0),
    ],
)
async def test_btc_cash_only_snapshot_rejects_non_cash_values(
    market_value, unrealized_pnl, position_count, valued_position_count,
):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        strategy_id = "btc-cash-only-value-mismatch"
        await store.open_paper_portfolio(
            strategy_id=strategy_id, initial_cash="0.1", base_currency="BTC",
            event_key="btc-cash-only-value-mismatch-open", created_at=NOW,
        )
        valuation = {
            "status": "complete", "base_currency": "BTC", "max_quote_age_seconds": 180,
            "observed_at": NOW.isoformat(), "cash_balance": "0.1",
            "market_value": market_value, "unrealized_pnl": unrealized_pnl,
            "equity": str(Decimal("0.1") + Decimal(market_value)),
            "live_execution_enabled": False, "position_count": position_count,
            "valued_position_count": valued_position_count, "valued_positions": [],
        }
        with pytest.raises(ValueError, match="cash-only BTC valuation"):
            await store.record_paper_portfolio_valuation_snapshot(
                strategy_id=strategy_id, snapshot_key="e" * 64, valuation=valuation,
            )
        history = await store.get_paper_portfolio_valuation_history(strategy_id)
        assert history is None or history["snapshot_count"] == 0
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_database_readiness_requires_canonical_registry_tables():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        async with store.engine.begin() as connection:
            await connection.exec_driver_sql("DROP TABLE canonical_source_version_pins")
            await connection.exec_driver_sql("DROP TABLE canonical_root_registry_snapshots")
        with pytest.raises(RuntimeError, match="Database schema is incomplete") as exc:
            await store.check_ready()
        message = str(exc.value)
        assert "canonical_root_registry_snapshots" in message
        assert "canonical_source_version_pins" in message
    finally:
        await store.close()



@pytest.mark.asyncio
async def test_btc_snapshot_rejects_observation_mutation_inside_snapshot_transaction(monkeypatch):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        strategy_id = "btc-observation-transaction-boundary"
        await store.open_paper_portfolio(
            strategy_id=strategy_id, initial_cash="0.1", base_currency="BTC",
            event_key="btc-observation-transaction-boundary-open", created_at=NOW,
        )
        await _seed_paper_position(store, strategy_id, "ETH", "1", "0.01")
        research = MarketResearchStore(store.sessions)
        await research.record_source_version(
            source_id="venue-observation-tx", version=1,
            provider_id="venue-observation-tx",
            upstream_ids=["exchange:venue-observation-tx"],
            instrument_scope=["ETH/BTC"],
            endpoint="https://venue-observation-tx.example.test/spot",
            licence_class="review-only", declared_at=NOW,
        )
        observation = await research.append_spot_observation(
            source_id="venue-observation-tx", source_version=1,
            instrument="ETH/BTC", event_time=NOW, received_at=NOW,
            price="0.02", raw_payload={"instrument": "ETH/BTC", "price": "0.02"},
        )
        registry = CanonicalRootRegistry(
            registry_version=1, canonical_roots=("exchange:venue-observation-tx",),
            aliases=(), bindings=(SourceVersionRootBinding(
                source_id="venue-observation-tx", source_version=1,
                provider_id="venue-observation-tx",
                declared_root="exchange:venue-observation-tx",
                canonical_root="exchange:venue-observation-tx",
            ),),
        )
        registry_store = CanonicalRegistryStore(store.sessions)
        await registry_store.persist_snapshot(registry, created_by="test", created_at=NOW)
        pin = await registry_store.pin_source_version(
            source_id="venue-observation-tx", source_version=1,
            registry_version=1, registry_sha256=registry.sha256,
            pinned_by="test", pinned_at=NOW,
        )
        selected = {
            "source_id": "venue-observation-tx", "source_version": 1,
            "canonical_source_version_pin_sha256": pin["pin_sha256"],
            "canonical_root_registry_version": 1,
            "canonical_root_registry_sha256": registry.sha256,
            "declared_upstream_ids": ["exchange:venue-observation-tx"],
            "upstream_ids": ["exchange:venue-observation-tx"],
            "event_key": observation["event_key"],
            "instrument": "ETH/BTC",
            "event_time": NOW.isoformat(),
            "payload_sha256": observation["payload_hash"],
            "price_btc": "0.02",
        }
        async with store.sessions() as session:
            async with session.begin():
                row = await session.scalar(select(RawSpotObservation).where(
                    RawSpotObservation.event_key == observation["event_key"]
                ))
                row.raw_payload = {"instrument": "ETH/BTC", "price": "0.99"}

        valuation = {
            "status": "complete", "base_currency": "BTC", "max_quote_age_seconds": 180,
            "observed_at": NOW.isoformat(), "cash_balance": "0.1",
            "market_value": "0.02", "unrealized_pnl": "0.01",
            "equity": "0.12", "live_execution_enabled": False,
            "position_count": 1, "valued_position_count": 1,
            "valued_positions": [{
                "asset": "ETH", "quantity": "1", "price_btc": "0.02",
                "market_value_btc": "0.02", "cost_basis_btc": "0.01",
                "unrealized_pnl_btc": "0.01", "quorum_evidence": [selected],
            }],
            "market_evidence": {"reports": {
                "ETH": {
                    "status": "eligible", "required_sources": 1,
                    "independent_source_count": 1,
                    "selected_source_ids": ["venue-observation-tx"],
                    "median_price_btc": "0.02", "max_deviation_bps": "0",
                    "max_allowed_deviation_bps": "50",
                    "selected_evidence": [selected],
                },
            }},
        }
        await _attach_test_risk_policy(store, valuation, monkeypatch)
        with pytest.raises(ValueError, match="source observation changed"):
            await store.record_paper_portfolio_valuation_snapshot(
                strategy_id=strategy_id, snapshot_key="b" * 64, valuation=valuation,
            )
        history = await store.get_paper_portfolio_valuation_history(strategy_id)
        assert history is None or history["snapshot_count"] == 0
    finally:
        await store.close()



@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("position_market_value", "portfolio_market_value", "position_pnl", "portfolio_pnl", "message"),
    [
        ("0.03", "0.02", "0.01", "0.01", "market value does not reconcile"),
        ("0.02", "0.02", "0.02", "0.01", "unrealized P&L does not reconcile"),
    ],
)
async def test_btc_snapshot_rejects_position_accounting_mismatch(
    position_market_value, portfolio_market_value, position_pnl, portfolio_pnl, message, monkeypatch,
):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        strategy_id = "btc-accounting-boundary"
        await store.open_paper_portfolio(
            strategy_id=strategy_id, initial_cash="0.1", base_currency="BTC",
            event_key="btc-accounting-boundary-open", created_at=NOW,
        )
        await _seed_paper_position(store, strategy_id, "ETH", "1", "0.01")
        valuation = {
            "status": "complete", "base_currency": "BTC", "max_quote_age_seconds": 180,
            "observed_at": NOW.isoformat(), "cash_balance": "0.1",
            "market_value": portfolio_market_value, "unrealized_pnl": portfolio_pnl,
            "equity": str(Decimal("0.1") + Decimal(portfolio_market_value)),
            "live_execution_enabled": False,
            "position_count": 1, "valued_position_count": 1,
            "valued_positions": [{
                "asset": "ETH", "quantity": "1", "price_btc": "0.02",
                "market_value_btc": position_market_value, "cost_basis_btc": "0.01",
                "unrealized_pnl_btc": position_pnl, "quorum_evidence": [],
            }],
        }
        await _attach_test_risk_policy(store, valuation, monkeypatch)
        with pytest.raises(ValueError, match=message):
            await store.record_paper_portfolio_valuation_snapshot(
                strategy_id=strategy_id, snapshot_key="c" * 64, valuation=valuation,
            )
        history = await store.get_paper_portfolio_valuation_history(strategy_id)
        assert history is None or history["snapshot_count"] == 0
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_btc_snapshot_rejects_position_price_that_differs_from_quorum_median(monkeypatch):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        strategy_id = "btc-quorum-median-boundary"
        await store.open_paper_portfolio(
            strategy_id=strategy_id, initial_cash="0.1", base_currency="BTC",
            event_key="btc-quorum-median-boundary-open", created_at=NOW,
        )
        await _seed_paper_position(store, strategy_id, "ETH", "1", "0.01")
        research = MarketResearchStore(store.sessions)
        registry_store = CanonicalRegistryStore(store.sessions)
        await research.record_source_version(
            source_id="venue-price", version=1, provider_id="venue-price",
            upstream_ids=["exchange:venue-price"], instrument_scope=["ETH/BTC"],
            endpoint="https://venue-price.example.test/spot",
            licence_class="review-only", declared_at=NOW,
        )
        observation = await research.append_spot_observation(
            source_id="venue-price", source_version=1, instrument="ETH/BTC",
            event_time=NOW, received_at=NOW, price="0.02",
            raw_payload={"instrument": "ETH/BTC", "price": "0.02"},
        )
        registry = CanonicalRootRegistry(
            registry_version=1, canonical_roots=("exchange:venue-price",),
            aliases=(), bindings=(SourceVersionRootBinding(
                source_id="venue-price", source_version=1, provider_id="venue-price",
                declared_root="exchange:venue-price",
                canonical_root="exchange:venue-price",
            ),),
        )
        await registry_store.persist_snapshot(registry, created_by="test", created_at=NOW)
        pin = await registry_store.pin_source_version(
            source_id="venue-price", source_version=1, registry_version=1,
            registry_sha256=registry.sha256, pinned_by="test", pinned_at=NOW,
        )
        selected = {
            "source_id": "venue-price", "source_version": 1,
            "canonical_source_version_pin_sha256": pin["pin_sha256"],
            "canonical_root_registry_version": 1,
            "canonical_root_registry_sha256": registry.sha256,
            "declared_upstream_ids": ["exchange:venue-price"],
            "upstream_ids": ["exchange:venue-price"],
            "event_key": observation["event_key"],
            "instrument": "ETH/BTC", "event_time": NOW.isoformat(),
            "payload_sha256": observation["payload_hash"], "price_btc": "0.02",
        }
        valuation = {
            "status": "complete", "base_currency": "BTC", "max_quote_age_seconds": 180,
            "observed_at": NOW.isoformat(), "cash_balance": "0.1",
            # These totals are internally consistent with the tampered 0.021
            # position mark, but the only selected source reports 0.02.
            "market_value": "0.021", "unrealized_pnl": "0.011",
            "equity": "0.121", "live_execution_enabled": False,
            "position_count": 1, "valued_position_count": 1,
            "valued_positions": [{
                "asset": "ETH", "quantity": "1", "price_btc": "0.021",
                "market_value_btc": "0.021", "cost_basis_btc": "0.01",
                "unrealized_pnl_btc": "0.011", "quorum_evidence": [selected],
            }],
            "market_evidence": {"reports": {
                "ETH": {
                    "status": "eligible", "required_sources": 1,
                    "independent_source_count": 1,
                    "selected_source_ids": ["venue-price"],
                    "median_price_btc": "0.02", "max_deviation_bps": "0",
                    "max_allowed_deviation_bps": "50",
                    "selected_evidence": [selected],
                },
            }},
        }
        await _attach_test_risk_policy(store, valuation, monkeypatch)
        with pytest.raises(ValueError, match="quorum median"):
            await store.record_paper_portfolio_valuation_snapshot(
                strategy_id=strategy_id, snapshot_key="f" * 64, valuation=valuation,
            )
        history = await store.get_paper_portfolio_valuation_history(strategy_id)
        assert history is None or history["snapshot_count"] == 0
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_btc_valuation_snapshot_replay_rejects_persisted_payload_tampering():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        strategy_id = "btc-snapshot-replay-integrity"
        snapshot_key = "btc-snapshot-replay-integrity-key"
        await store.open_paper_portfolio(
            strategy_id=strategy_id, initial_cash="0.135", base_currency="BTC",
            event_key="btc-snapshot-replay-integrity-open", created_at=NOW,
        )
        valuation = {
            "status": "complete", "base_currency": "BTC", "max_quote_age_seconds": 180,
            "observed_at": NOW.isoformat(), "equity": "0.135",
            "cash_balance": "0.135", "market_value": "0",
            "unrealized_pnl": "0", "live_execution_enabled": False,
            "position_count": 0, "valued_position_count": 0, "valued_positions": [],
        }
        first = await store.record_paper_portfolio_valuation_snapshot(
            strategy_id=strategy_id, snapshot_key=snapshot_key, valuation=valuation,
        )
        assert first["replayed"] is False
        async with store.sessions() as session:
            async with session.begin():
                row = await session.scalar(select(PaperPortfolioValuationSnapshot).where(
                    PaperPortfolioValuationSnapshot.snapshot_key == snapshot_key
                ))
                assert row is not None
                row.payload = {**row.payload, "equity": "9.0"}

        with pytest.raises(ValueError, match="replay integrity"):
            await store.record_paper_portfolio_valuation_snapshot(
                strategy_id=strategy_id, snapshot_key=snapshot_key, valuation=valuation,
            )
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_btc_valuation_history_rejects_payload_tampering():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        strategy_id = "btc-history-integrity"
        await store.open_paper_portfolio(
            strategy_id=strategy_id, initial_cash="0.135", base_currency="BTC",
            event_key="btc-history-integrity-open", created_at=NOW,
        )
        valuation = {
            "status": "complete", "base_currency": "BTC", "max_quote_age_seconds": 180,
            "observed_at": NOW.isoformat(), "equity": "0.135",
            "cash_balance": "0.135", "market_value": "0",
            "unrealized_pnl": "0", "live_execution_enabled": False,
            "position_count": 0, "valued_position_count": 0, "valued_positions": [],
        }
        await store.record_paper_portfolio_valuation_snapshot(
            strategy_id=strategy_id, snapshot_key="btc-history-integrity-snapshot",
            valuation=valuation,
        )
        async with store.sessions() as session:
            async with session.begin():
                row = await session.scalar(select(PaperPortfolioValuationSnapshot).where(
                    PaperPortfolioValuationSnapshot.snapshot_key == "btc-history-integrity-snapshot"
                ))
                assert row is not None
                row.payload = {**row.payload, "equity": "9.0"}

        with pytest.raises(ValueError, match="payload integrity"):
            await store.get_paper_portfolio_valuation_history(strategy_id)
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_btc_valuation_history_rejects_database_row_identity_mismatch():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        strategy_id = "btc-history-row-identity"
        await store.open_paper_portfolio(
            strategy_id=strategy_id, initial_cash="0.135", base_currency="BTC",
            event_key="btc-history-row-identity-open", created_at=NOW,
        )
        valuation = {
            "status": "complete", "base_currency": "BTC", "max_quote_age_seconds": 180,
            "observed_at": NOW.isoformat(), "equity": "0.135",
            "cash_balance": "0.135", "market_value": "0",
            "unrealized_pnl": "0", "live_execution_enabled": False,
            "position_count": 0, "valued_position_count": 0, "valued_positions": [],
        }
        await store.record_paper_portfolio_valuation_snapshot(
            strategy_id=strategy_id, snapshot_key="btc-history-row-identity-snapshot",
            valuation=valuation,
        )
        async with store.sessions() as session:
            async with session.begin():
                row = await session.scalar(select(PaperPortfolioValuationSnapshot).where(
                    PaperPortfolioValuationSnapshot.snapshot_key == "btc-history-row-identity-snapshot"
                ))
                assert row is not None
                row.observed_at = NOW.replace(minute=1)

        with pytest.raises(ValueError, match="identity"):
            await store.get_paper_portfolio_valuation_history(strategy_id)
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_btc_valuation_history_rejects_raw_quote_mutation_after_snapshot(monkeypatch):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        strategy_id = "btc-history-raw-quote"
        market_now = datetime.now(UTC)
        await store.open_paper_portfolio(
            strategy_id=strategy_id, initial_cash="0.1", base_currency="BTC",
            event_key="btc-history-raw-quote-open", created_at=NOW,
        )
        market = MarketObservation(
            venue="paper", symbol="ETH/BTC", observed_at=market_now,
            bid=Decimal("0.019999"), ask=Decimal("0.020001"), last=Decimal("0.02"),
            metadata={
                "source": "test_eth_btc_spot_depth",
                "source_venue": "test-eth-btc-venue",
                "source_symbol": "ETHBTC",
                "quote_currency": "BTC",
                "source_update_id": "12345",
                "exchange_event_time": market_now.isoformat(),
            },
        )
        report = TestOnlyTrustedMarketDataReport(
            symbol="ETHBTC", checked_at=market_now, status="healthy", reasons=(),
            candle_status="healthy", candle_history_status="healthy",
            candle_history_count=5, candle_history_gap_count=0,
            candle_history_future_dated=False,
            aggregate_trade_stream_status="healthy", orderbook_stream_status="healthy",
            flow_trade_status="fresh", flow_orderbook_status="healthy",
            trade_coverage="contiguous_in_sample", trade_age_seconds=1.0,
            trade_heartbeat_age_seconds=1.0, book_sample_age_seconds=1.0,
            book_heartbeat_age_seconds=1.0, book_sample_observed_at=market_now,
            book_best_bid=str(market.bid), book_best_ask=str(market.ask),
            book_sample_update_id=12345,
            book_sample_symbol=market.metadata["source_symbol"],
            book_sample_venue=market.metadata["source_venue"],
            book_sample_source=market.metadata["source"],
            book_exchange_event_time=market_now,
        )
        report = bind_test_market_observation(report, market)
        execution = await PaperExecutionController(store).execute_once(
            adapter=DeterministicMockPaperEngine(
                strategy_id=strategy_id, quantity=Decimal("0.5"),
                estimated_fee=Decimal("0"), estimated_slippage_bps=Decimal("5"),
            ),
            market=market,
            risk_context=PaperRiskContext(
                profile=RiskProfile(3.0, 6.0, 10.0, 4.0, 35.0),
                profile_version="btc-history-test-v1",
                equity_observations=(
                    EquityPoint(NOW - timedelta(hours=1), 0.1),
                    EquityPoint(NOW, 0.1),
                ),
                daily_loss_pct=0.0, max_asset_exposure_pct=10.0,
                market_data_quality=report, risk_gateway_healthy=True,
                accounting_reconciled=True,
            ),
            intent_key="btc-history-raw-quote-risk",
            fill_event_key="btc-history-raw-quote-fill",
        )
        assert execution.status == "filled", execution.rejection_reasons
        research = MarketResearchStore(store.sessions)
        registry_store = CanonicalRegistryStore(store.sessions)
        await research.record_source_version(
            source_id="venue-history", version=1, provider_id="venue-history",
            upstream_ids=["exchange:venue-history"], instrument_scope=["ETH/BTC"],
            endpoint="https://venue-history.example.test/spot",
            licence_class="review-only", declared_at=NOW,
        )
        observation = await research.append_spot_observation(
            source_id="venue-history", source_version=1, instrument="ETH/BTC",
            event_time=NOW, received_at=NOW, price="0.02",
            raw_payload={"instrument": "ETH/BTC", "price": "0.02"},
        )
        registry = CanonicalRootRegistry(
            registry_version=1, canonical_roots=("exchange:venue-history",),
            aliases=(), bindings=(SourceVersionRootBinding(
                source_id="venue-history", source_version=1, provider_id="venue-history",
                declared_root="exchange:venue-history",
                canonical_root="exchange:venue-history",
            ),),
        )
        await registry_store.persist_snapshot(registry, created_by="test", created_at=NOW)
        pin = await registry_store.pin_source_version(
            source_id="venue-history", source_version=1, registry_version=1,
            registry_sha256=registry.sha256, pinned_by="test", pinned_at=NOW,
        )
        selected = {
            "source_id": "venue-history", "source_version": 1,
            "canonical_source_version_pin_sha256": pin["pin_sha256"],
            "canonical_root_registry_version": 1,
            "canonical_root_registry_sha256": registry.sha256,
            "declared_upstream_ids": ["exchange:venue-history"],
            "upstream_ids": ["exchange:venue-history"],
            "event_key": observation["event_key"], "instrument": "ETH/BTC",
            "event_time": NOW.isoformat(), "payload_sha256": observation["payload_hash"],
            "price_btc": "0.02",
        }
        valuation = {
            "status": "complete", "base_currency": "BTC", "max_quote_age_seconds": 180,
            "observed_at": NOW.isoformat(), "cash_balance": "0.09",
            "market_value": "0.01", "unrealized_pnl": "0",
            "equity": "0.1", "live_execution_enabled": False,
            "position_count": 1, "valued_position_count": 1,
            "valued_positions": [{
                "asset": "ETH", "quantity": "0.5", "price_btc": "0.02",
                "market_value_btc": "0.01", "cost_basis_btc": "0.01",
                "unrealized_pnl_btc": "0", "quorum_evidence": [selected],
            }],
            "market_evidence": {"reports": {"ETH": {
                "status": "eligible", "required_sources": 1,
                "independent_source_count": 1, "selected_source_ids": ["venue-history"],
                "median_price_btc": "0.02", "max_deviation_bps": "0",
                "max_allowed_deviation_bps": "50", "selected_evidence": [selected],
            }}},
        }
        await _attach_test_risk_policy(store, valuation, monkeypatch)
        await store.record_paper_portfolio_valuation_snapshot(
            strategy_id=strategy_id, snapshot_key="btc-history-raw-quote-snapshot",
            valuation=valuation,
        )
        async with store.sessions() as session:
            async with session.begin():
                row = await session.scalar(select(RawSpotObservation).where(
                    RawSpotObservation.event_key == observation["event_key"]
                ))
                assert row is not None
                row.raw_payload = {"instrument": "ETH/BTC", "price": "0.99"}

        with pytest.raises(ValueError, match="raw source observation"):
            await store.get_paper_portfolio_valuation_history(strategy_id)
    finally:
        await store.close()
