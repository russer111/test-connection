import base64
import hashlib
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import pytest

from bot.canonical_source_registry import CanonicalRootRegistry, SourceVersionRootBinding
from bot.btc_policy_approval import SignedPolicyApproval, canonical_approval_bytes, evidence_manifest_sha256
from bot.btc_policy_approval_storage import BtcPolicyApprovalRegistry
from bot.btc_quorum_policy import BtcQuorumRiskPolicy
from bot.btc_quorum_policy_storage import BtcQuorumRiskPolicyStore
from bot.market_research_storage import MarketResearchStore
from bot.canonical_registry_storage import CanonicalRegistryStore
from bot.paper_btc_valuation_collector import collect_paper_btc_valuation_snapshot
from bot.storage import MarketStore, PaperPosition


NOW = datetime.now(UTC)



def _test_risk_policy():
    return BtcQuorumRiskPolicy(
        policy_id="btc.quorum.test-fixture",
        policy_version=1,
        policy_scope="production",
        required_sources=3,
        max_quote_age_seconds=180,
        max_future_skew_seconds=2,
        max_deviation_bps="50",
        approval_status="approved",
        created_by="test-fixture",
        created_at=NOW,
        approved_by="test-reviewer",
        approved_at=NOW,
        approval_evidence_refs=("test:fixture-only",),
    )


class FakeBtcRiskPolicyStore(BtcQuorumRiskPolicyStore):
    def __init__(self, policy):
        self.policy = policy

    async def verify_policy(self, *, policy_id, policy_version, policy_sha256, require_production=True):
        if (
            self.policy.policy_id != policy_id
            or self.policy.policy_version != policy_version
            or self.policy.sha256 != policy_sha256
            or require_production and not self.policy.approved_for_production
        ):
            return None
        return self.policy


async def _signed_policy_approval(store, policy):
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
        principal_id="test-reviewer",
        key_version="test-key-v1",
        public_key_b64=public_b64,
        roles=("btc_policy_reviewer",),
        valid_from=NOW - timedelta(days=1),
        valid_until=None,
        actor_principal_id="test-security-admin",
        evidence_ref="test:key-registration",
        event_id="test-key-register",
        registered_at=NOW - timedelta(minutes=1),
    )
    await approval_registry.append_key_event(
        principal_id="test-reviewer",
        key_version="test-key-v1",
        event_type="activated",
        actor_principal_id="test-security-admin",
        evidence_ref="test:key-activation",
        event_id="test-key-activate",
        event_at=NOW - timedelta(seconds=30),
    )
    payload = {
        "approval_schema_version": 1,
        "decision_id": "test-policy-approval",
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
        "issued_at": NOW.isoformat(),
        "expires_at": (NOW + timedelta(minutes=5)).isoformat(),
        "nonce": "test-policy-approval-nonce",
        "evidence_manifest_sha256": evidence_manifest_sha256(
            policy.approval_evidence_refs
        ),
    }
    signature = base64.b64encode(
        private_key.sign(canonical_approval_bytes(payload))
    ).decode("ascii")
    return SignedPolicyApproval(payload=payload, signature_b64=signature)

def _test_registry():
    sources = (
        ("venue-a", "exchange:a"),
        ("venue-b", "exchange:b"),
        ("venue-c", "exchange:c"),
    )
    return CanonicalRootRegistry(
        registry_version=1,
        canonical_roots=tuple(root for _, root in sources),
        aliases=(),
        bindings=tuple(
            SourceVersionRootBinding(source, 1, source, root, root)
            for source, root in sources
        ),
    )


class FakeCanonicalRegistryStore(CanonicalRegistryStore):
    def __init__(self, registry):
        self.registry = registry

    async def verify_source_version_pin(self, *, source_id, source_version):
        bindings = [
            item for item in self.registry.bindings
            if item.source_id == source_id and item.source_version == source_version
        ]
        if not bindings:
            return None
        return {
            "source_id": source_id,
            "source_version": source_version,
            "source_entry_hash": "e" * 64,
            "registry_version": self.registry.registry_version,
            "registry_sha256": self.registry.sha256,
            "declared_roots": sorted({item.declared_root for item in bindings}),
            "canonical_roots": sorted({item.canonical_root for item in bindings}),
            "pin_sha256": "f" * 64,
            "valid": True,
        }


class FakeStore:
    def __init__(self, *, positions=None):
        self.portfolio = {
            "strategy_id": "btc-collector-test",
            "base_currency": "BTC",
            "status": "ACTIVE",
            "cash_balance": "0.1",
            "positions": positions if positions is not None else [
                {"asset": "ETH", "quantity": "2", "average_cost": "0.02"}
            ],
            "live_execution_enabled": False,
            "events": [
                {
                    "event_type": "FILL",
                    "asset": position["asset"],
                    "side": "BUY",
                    "quantity": position["quantity"],
                }
                for position in (positions if positions is not None else [
                    {"asset": "ETH", "quantity": "2"}
                ])
            ],
        }
        self.saved = []

    async def get_paper_portfolio(self, strategy_id, *, event_limit=1):
        return self.portfolio if strategy_id == self.portfolio["strategy_id"] else None

    async def record_paper_portfolio_valuation_snapshot(
        self, *, strategy_id, snapshot_key, valuation
    ):
        self.saved.append((strategy_id, snapshot_key, valuation))
        return {"snapshot_key": snapshot_key, "replayed": False}


class FakeResearchStore:
    def __init__(self, count=3):
        self.count = count
        self.requested = []

    async def get_recent_spot_observations(self, instruments, *, since, limit):
        self.requested.append((instruments, since, limit))
        rows = []
        sources = [
            ("venue-a", "exchange:a", "0.02500"),
            ("venue-b", "exchange:b", "0.02502"),
            ("venue-c", "exchange:c", "0.02499"),
        ]
        for index, (source_id, upstream, price) in enumerate(sources[:self.count]):
            rows.append({
                "id": index + 1,
                "source_id": source_id,
                "source_version": 1,
                "provider_id": source_id,
                "instrument": "ETH/BTC",
                "market_type": "spot",
                "event_time": NOW - timedelta(seconds=1),
                "received_at": NOW,
                "persisted_at": NOW,
                "price": price,
                "upstream_ids": [upstream],
                "lineage_integrity_valid": True,
                "observation_integrity_valid": True,
                "event_key": f"{index + 1:064x}",
                "instrument_scope": ["ETH/BTC"],
                "endpoint": f"https://{source_id}.example.test/spot",
                "payload_hash": f"{index + 1:064x}",
                "revision": 0,
            })
        return rows


@pytest.mark.asyncio
async def test_collector_values_and_persists_btc_ledger_from_independent_quorum():
    store = FakeStore()
    research = FakeResearchStore()
    result = await collect_paper_btc_valuation_snapshot(
        store=store,
        research_store=research,
        strategy_id="btc-collector-test",
        canonical_root_registry=_test_registry(),
        canonical_registry_store=FakeCanonicalRegistryStore(_test_registry()),
        risk_policy=_test_risk_policy(),
        risk_policy_store=FakeBtcRiskPolicyStore(_test_risk_policy()),
        approved_source_ids={"venue-a", "venue-b", "venue-c"},
        observed_at=NOW,
    )
    assert result["persisted"] is True
    assert result["evidence"]["status"] == "complete"
    assert result["valuation"]["status"] == "complete"
    assert Decimal(result["valuation"]["market_value"]) == Decimal("0.05000")
    assert Decimal(result["valuation"]["equity"]) == Decimal("0.15000")
    assert len(result["valuation"]["valued_positions"][0]["quorum_evidence"]) == 3
    assert len(store.saved) == 1
    assert result["live_execution_enabled"] is False


@pytest.mark.asyncio
async def test_collector_fails_closed_without_independent_quorum():
    store = FakeStore()
    research = FakeResearchStore(count=2)
    result = await collect_paper_btc_valuation_snapshot(
        store=store,
        research_store=research,
        strategy_id="btc-collector-test",
        canonical_root_registry=_test_registry(),
        canonical_registry_store=FakeCanonicalRegistryStore(_test_registry()),
        risk_policy=_test_risk_policy(),
        risk_policy_store=FakeBtcRiskPolicyStore(_test_risk_policy()),
        approved_source_ids={"venue-a", "venue-b"},
        observed_at=NOW,
    )
    assert result["persisted"] is False
    assert result["reason"] == "btc_quote_quorum_incomplete"
    assert store.saved == []


@pytest.mark.asyncio
async def test_collector_does_not_persist_position_valuation_without_canonical_registry():
    store = FakeStore()
    result = await collect_paper_btc_valuation_snapshot(
        store=store,
        research_store=FakeResearchStore(),
        strategy_id="btc-collector-test",
        risk_policy=_test_risk_policy(),
        risk_policy_store=FakeBtcRiskPolicyStore(_test_risk_policy()),
        approved_source_ids={"venue-a", "venue-b", "venue-c"},
        observed_at=NOW,
    )
    assert result["persisted"] is False
    assert result["reason"] == "btc_quote_quorum_incomplete"
    assert result["evidence"]["reports"]["ETH"]["canonical_root_registry"] is None
    assert store.saved == []


@pytest.mark.asyncio
async def test_cash_only_btc_portfolio_can_be_valued_without_quote_sources():
    store = FakeStore(positions=[])
    research = FakeResearchStore(count=0)
    result = await collect_paper_btc_valuation_snapshot(
        store=store,
        research_store=research,
        strategy_id="btc-collector-test",
        approved_source_ids=set(),
        observed_at=NOW,
    )
    assert result["persisted"] is True
    assert result["valuation"]["equity"] == "0.1"
    assert result["valuation"]["market_value"] == "0"
    assert research.requested == []
    assert len(store.saved) == 1


@pytest.mark.asyncio
async def test_collector_rejects_usd_portfolio_and_does_not_persist():
    store = FakeStore()
    store.portfolio["base_currency"] = "USD"
    with pytest.raises(ValueError, match="only BTC"):
        await collect_paper_btc_valuation_snapshot(
            store=store,
            research_store=FakeResearchStore(),
            strategy_id="btc-collector-test",
            approved_source_ids={"venue-a", "venue-b", "venue-c"},
            observed_at=NOW,
        )
    assert store.saved == []


@pytest.mark.asyncio
async def test_collector_rejects_inactive_portfolio_without_persisting():
    store = FakeStore()
    store.portfolio["status"] = "CLOSED"
    with pytest.raises(ValueError, match="active portfolio"):
        await collect_paper_btc_valuation_snapshot(
            store=store,
            research_store=FakeResearchStore(),
            strategy_id="btc-collector-test",
            approved_source_ids={"venue-a", "venue-b", "venue-c"},
            observed_at=NOW,
        )
    assert store.saved == []


@pytest.mark.asyncio
async def test_collector_rejects_unjournaled_paper_position_in_real_store(monkeypatch):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        strategy_id = "btc-real-store-integration"
        await store.open_paper_portfolio(
            strategy_id=strategy_id,
            initial_cash="0.1",
            base_currency="BTC",
            event_key="btc-real-store-opening",
            created_at=NOW,
        )
        async with store.sessions() as session:
            async with session.begin():
                session.add(PaperPosition(
                    strategy_id=strategy_id,
                    asset="ETH",
                    quantity=Decimal("2"),
                    average_cost=Decimal("0.02"),
                    updated_at=NOW,
                ))

        research = MarketResearchStore(store.sessions)
        registry = _test_registry()
        registry_store = CanonicalRegistryStore(store.sessions)
        await registry_store.persist_snapshot(registry, created_by="test", created_at=NOW)
        risk_policy = _test_risk_policy()
        risk_policy_store = BtcQuorumRiskPolicyStore(
            store.sessions, deployment_environment="test"
        )
        approval = await _signed_policy_approval(store, risk_policy)
        await risk_policy_store.persist_policy(
            risk_policy, persisted_by="test", persisted_at=NOW, approval=approval,
        )
        monkeypatch.setenv("BTC_POLICY_DEPLOYMENT_ENV", "test")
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
                declared_at=NOW - timedelta(days=1),
            )
            await registry_store.pin_source_version(
                source_id=source_id, source_version=1,
                registry_version=registry.registry_version,
                registry_sha256=registry.sha256, pinned_by="test", pinned_at=NOW,
            )
            await research.append_spot_observation(
                source_id=source_id,
                source_version=1,
                instrument="ETH/BTC",
                event_time=NOW - timedelta(seconds=1),
                received_at=NOW,
                price=price,
                raw_payload={"price": price},
            )

        with pytest.raises(
            ValueError, match="BTC paper ledger reconciliation failed: position_presence_mismatch:ETH"
        ):
            await collect_paper_btc_valuation_snapshot(
                store=store,
                research_store=research,
                strategy_id=strategy_id,
                canonical_root_registry=registry,
                risk_policy=risk_policy,
                risk_policy_store=risk_policy_store,
                approved_source_ids={"venue-a", "venue-b", "venue-c"},
                observed_at=NOW,
            )
        # A manually inserted materialized position without its immutable
        # risk-authorized fill event must never be treated as a valid portfolio.
        history = await store.get_paper_portfolio_valuation_history(strategy_id)
        assert history is None or history["snapshot_count"] == 0
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_collector_can_prepare_complete_btc_valuation_without_persisting():
    store = FakeStore()
    result = await collect_paper_btc_valuation_snapshot(
        store=store,
        research_store=FakeResearchStore(),
        strategy_id="btc-collector-test",
        canonical_root_registry=_test_registry(),
        canonical_registry_store=FakeCanonicalRegistryStore(_test_registry()),
        risk_policy=_test_risk_policy(),
        risk_policy_store=FakeBtcRiskPolicyStore(_test_risk_policy()),
        approved_source_ids={"venue-a", "venue-b", "venue-c"},
        observed_at=NOW,
        persist_snapshot=False,
    )
    assert result["persisted"] is False
    assert result["prepared"] is True
    assert len(result["snapshot_key"]) == 64
    assert result["valuation"]["status"] == "complete"
    assert store.saved == []



@pytest.mark.asyncio
async def test_collector_rechecks_pin_before_persisting_snapshot():
    class PinChangesAfterAdapterVerification(FakeCanonicalRegistryStore):
        def __init__(self, registry):
            super().__init__(registry)
            self.calls = 0

        async def verify_source_version_pin(self, *, source_id, source_version):
            self.calls += 1
            result = await super().verify_source_version_pin(
                source_id=source_id, source_version=source_version,
            )
            if self.calls > 3 and result is not None:
                return {**result, "pin_sha256": "0" * 64}
            return result

    store = FakeStore()
    pin_store = PinChangesAfterAdapterVerification(_test_registry())
    result = await collect_paper_btc_valuation_snapshot(
        store=store,
        research_store=FakeResearchStore(),
        strategy_id="btc-collector-test",
        canonical_root_registry=_test_registry(),
        canonical_registry_store=pin_store,
        risk_policy=_test_risk_policy(),
        risk_policy_store=FakeBtcRiskPolicyStore(_test_risk_policy()),
        approved_source_ids={"venue-a", "venue-b", "venue-c"},
        observed_at=NOW,
    )
    assert pin_store.calls >= 4
    assert result["persisted"] is False
    assert result["reason"] == "canonical_source_version_pin_changed_before_persistence"
    assert store.saved == []


@pytest.mark.asyncio
async def test_collector_rejects_caller_override_of_approved_dispersion_policy():
    policy = _test_risk_policy()
    result = await collect_paper_btc_valuation_snapshot(
        store=FakeStore(),
        research_store=FakeResearchStore(),
        strategy_id="btc-collector-test",
        canonical_root_registry=_test_registry(),
        canonical_registry_store=FakeCanonicalRegistryStore(_test_registry()),
        risk_policy=policy,
        risk_policy_store=FakeBtcRiskPolicyStore(policy),
        approved_source_ids={"venue-a", "venue-b", "venue-c"},
        observed_at=NOW,
        max_deviation_bps="10000.0001",
    )
    assert result["persisted"] is False
    assert result["reason"] == "btc_quorum_risk_policy_override_mismatch"


@pytest.mark.asyncio
async def test_collector_blocks_position_valuation_without_approved_policy():
    result = await collect_paper_btc_valuation_snapshot(
        store=FakeStore(),
        research_store=FakeResearchStore(),
        strategy_id="btc-collector-test",
        canonical_root_registry=_test_registry(),
        canonical_registry_store=FakeCanonicalRegistryStore(_test_registry()),
        approved_source_ids={"venue-a", "venue-b", "venue-c"},
        observed_at=NOW,
    )
    assert result["persisted"] is False
    assert result["reason"] == "btc_quorum_risk_policy_unavailable"


@pytest.mark.asyncio
async def test_collector_rejects_test_scope_policy_for_position_valuation():
    policy = BtcQuorumRiskPolicy(
        policy_id="btc.quorum.test-only",
        policy_version=1,
        policy_scope="test",
        required_sources=3,
        max_quote_age_seconds=180,
        max_future_skew_seconds=2,
        max_deviation_bps="50",
        approval_status="approved",
        created_by="test-fixture",
        created_at=NOW,
        approved_by="test-reviewer",
        approved_at=NOW,
        approval_evidence_refs=("test-only:scope",),
    )
    result = await collect_paper_btc_valuation_snapshot(
        store=FakeStore(),
        research_store=FakeResearchStore(),
        strategy_id="btc-collector-test",
        canonical_root_registry=_test_registry(),
        canonical_registry_store=FakeCanonicalRegistryStore(_test_registry()),
        risk_policy=policy,
        risk_policy_store=FakeBtcRiskPolicyStore(policy),
        approved_source_ids={"venue-a", "venue-b", "venue-c"},
        observed_at=NOW,
    )
    assert result["persisted"] is False
    assert result["reason"] == "btc_quorum_risk_policy_not_approved_for_production"
