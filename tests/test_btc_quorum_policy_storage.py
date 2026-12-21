from datetime import UTC, datetime
from decimal import Decimal

import pytest
from sqlalchemy import select

from bot.btc_quorum_policy import BtcQuorumRiskPolicy
from bot.btc_quorum_policy_storage import (
    BtcQuorumRiskPolicyPin,
    BtcQuorumRiskPolicySnapshot,
    BtcQuorumRiskPolicyStore,
)
from bot.storage import MarketStore, PaperPortfolioValuationSnapshot


NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)


def _policy(**overrides):
    values = {
        "policy_id": "btc.quorum.reviewed",
        "policy_version": 1,
        "policy_scope": "production",
        "required_sources": 3,
        "max_quote_age_seconds": 180,
        "max_future_skew_seconds": 2,
        "max_deviation_bps": "50",
        "approval_status": "approved",
        "created_by": "risk-review",
        "created_at": NOW,
        "approved_by": "reviewer-1",
        "approved_at": NOW,
        "approval_evidence_refs": ("review:ticket-123",),
    }
    values.update(overrides)
    return BtcQuorumRiskPolicy(**values)


@pytest.mark.asyncio
async def test_policy_snapshot_is_append_only_and_exact_replay_is_idempotent():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        policy_store = BtcQuorumRiskPolicyStore(store.sessions)
        policy = _policy()
        first = await policy_store.persist_policy(policy, persisted_by="operator", persisted_at=NOW)
        replay = await policy_store.persist_policy(policy, persisted_by="operator", persisted_at=NOW)
        assert first["replayed"] is False
        assert replay["replayed"] is True
        changed = _policy(max_deviation_bps="49")
        with pytest.raises(ValueError, match="different content"):
            await policy_store.persist_policy(changed, persisted_by="operator", persisted_at=NOW)
        async with store.sessions() as session:
            rows = list((await session.scalars(select(BtcQuorumRiskPolicySnapshot))).all())
            assert len(rows) == 1
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_only_approved_production_policy_can_be_pinned_to_valuation():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        policy_store = BtcQuorumRiskPolicyStore(store.sessions)
        approved = _policy()
        pending = _policy(
            policy_id="btc.quorum.pending", approval_status="pending",
            approved_by=None, approved_at=None, approval_evidence_refs=(),
        )
        test_policy = _policy(
            policy_id="btc.quorum.test", policy_scope="test",
        )
        for policy in (approved, pending, test_policy):
            await policy_store.persist_policy(policy, persisted_by="operator", persisted_at=NOW)

        async with store.sessions() as session:
            async with session.begin():
                session.add(PaperPortfolioValuationSnapshot(
                    snapshot_key="approved-snapshot", strategy_id="policy-test",
                    base_currency="BTC", observed_at=NOW, equity=Decimal("1"),
                    cash_balance=Decimal("1"), market_value=Decimal("0"),
                    unrealized_pnl=Decimal("0"), payload_hash="a" * 64, payload={},
                ))
                await session.flush()
                assert await policy_store.pin_policy_in_session(
                    session, snapshot_key="pending-snapshot",
                    policy_id=pending.policy_id, policy_version=pending.policy_version,
                    policy_sha256=pending.sha256, pinned_at=NOW,
                ) is None
                assert await policy_store.pin_policy_in_session(
                    session, snapshot_key="test-snapshot",
                    policy_id=test_policy.policy_id, policy_version=test_policy.policy_version,
                    policy_sha256=test_policy.sha256, pinned_at=NOW,
                ) is None
                pin = await policy_store.pin_policy_in_session(
                    session, snapshot_key="approved-snapshot",
                    policy_id=approved.policy_id, policy_version=approved.policy_version,
                    policy_sha256=approved.sha256, pinned_at=NOW,
                )
                assert pin is not None
                assert pin["policy_sha256"] == approved.sha256
        async with store.sessions() as session:
            verified = await policy_store.verify_policy_pin_in_session(
                session, snapshot_key="approved-snapshot",
                expected_policy_id=approved.policy_id,
                expected_policy_version=approved.policy_version,
                expected_policy_sha256=approved.sha256,
            )
            assert verified is not None
            assert verified["pin_sha256"] == pin["pin_sha256"]
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_policy_pin_rejects_tampered_pin_and_wrong_digest():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        policy_store = BtcQuorumRiskPolicyStore(store.sessions)
        policy = _policy()
        await policy_store.persist_policy(policy, persisted_by="operator", persisted_at=NOW)
        async with store.sessions() as session:
            async with session.begin():
                session.add(PaperPortfolioValuationSnapshot(
                    snapshot_key="tamper-snapshot", strategy_id="policy-test",
                    base_currency="BTC", observed_at=NOW, equity=Decimal("1"),
                    cash_balance=Decimal("1"), market_value=Decimal("0"),
                    unrealized_pnl=Decimal("0"), payload_hash="b" * 64, payload={},
                ))
                await session.flush()
                pin = await policy_store.pin_policy_in_session(
                    session, snapshot_key="tamper-snapshot",
                    policy_id=policy.policy_id, policy_version=policy.policy_version,
                    policy_sha256=policy.sha256, pinned_at=NOW,
                )
                assert pin is not None
        async with store.sessions() as session:
            async with session.begin():
                row = await session.scalar(select(BtcQuorumRiskPolicyPin).where(
                    BtcQuorumRiskPolicyPin.snapshot_key == "tamper-snapshot",
                ))
                row.pin_sha256 = "0" * 64
        async with store.sessions() as session:
            assert await policy_store.verify_policy_pin_in_session(
                session, snapshot_key="tamper-snapshot",
                expected_policy_id=policy.policy_id,
                expected_policy_version=policy.policy_version,
                expected_policy_sha256=policy.sha256,
            ) is None
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_policy_pin_rejects_tampered_persisted_policy_snapshot():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        policy_store = BtcQuorumRiskPolicyStore(store.sessions)
        policy = _policy()
        await policy_store.persist_policy(policy, persisted_by="operator", persisted_at=NOW)
        async with store.sessions() as session:
            async with session.begin():
                session.add(PaperPortfolioValuationSnapshot(
                    snapshot_key="policy-snapshot-tamper", strategy_id="policy-test",
                    base_currency="BTC", observed_at=NOW, equity=Decimal("1"),
                    cash_balance=Decimal("1"), market_value=Decimal("0"),
                    unrealized_pnl=Decimal("0"), payload_hash="c" * 64, payload={},
                ))
                await session.flush()
                pin = await policy_store.pin_policy_in_session(
                    session, snapshot_key="policy-snapshot-tamper",
                    policy_id=policy.policy_id, policy_version=policy.policy_version,
                    policy_sha256=policy.sha256, pinned_at=NOW,
                )
                assert pin is not None
        async with store.sessions() as session:
            async with session.begin():
                row = await session.scalar(select(BtcQuorumRiskPolicySnapshot).where(
                    BtcQuorumRiskPolicySnapshot.policy_id == policy.policy_id,
                    BtcQuorumRiskPolicySnapshot.policy_version == policy.policy_version,
                ))
                row.policy_payload = {**row.policy_payload, "max_quote_age_seconds": 181}
        async with store.sessions() as session:
            assert await policy_store.verify_policy_pin_in_session(
                session, snapshot_key="policy-snapshot-tamper",
                expected_policy_id=policy.policy_id,
                expected_policy_version=policy.policy_version,
                expected_policy_sha256=policy.sha256,
            ) is None
    finally:
        await store.close()
