import base64
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from bot.btc_policy_approval import (
    SignedPolicyApproval,
    canonical_approval_bytes,
    evidence_manifest_sha256,
)
from bot.btc_policy_approval_storage import (
    BtcPolicyApprovalDecision,
    BtcPolicyApprovalRegistry,
    BtcPolicyReviewerKey,
    BtcPolicyReviewerKeyEvent,
)
from bot.btc_quorum_policy import BtcQuorumRiskPolicy
from bot.btc_quorum_policy_storage import BtcQuorumRiskPolicyStore
from bot.storage import MarketStore


NOW = datetime(2026, 12, 22, 12, 0, tzinfo=UTC)
_TEST_PRIVATE_KEY = Ed25519PrivateKey.generate()


def _policy(*, approved_at=NOW):
    return BtcQuorumRiskPolicy(
        policy_id="btc.quorum.reviewed",
        policy_version=1,
        policy_scope="production",
        required_sources=3,
        max_quote_age_seconds=180,
        max_future_skew_seconds=2,
        max_deviation_bps="50",
        approval_status="approved",
        created_by="policy-creator",
        created_at=NOW - timedelta(minutes=1),
        approved_by="reviewer-1",
        approved_at=approved_at,
        approval_evidence_refs=("review:ticket-123",),
    )


def _signed(policy, *, issued_at=NOW):
    private = _TEST_PRIVATE_KEY
    public = private.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    public_b64 = base64.b64encode(public).decode("ascii")
    payload = {
        "approval_schema_version": 1,
        "decision_id": "decision-0001",
        "policy_id": policy.policy_id,
        "policy_version": policy.policy_version,
        "policy_sha256": policy.sha256,
        "policy_scope": policy.policy_scope,
        "deployment_environment": "test",
        "decision": "approve",
        "reviewer_principal_id": "reviewer-1",
        "reviewer_key_fingerprint": __import__("hashlib").sha256(public).hexdigest(),
        "reviewer_key_version": "key-v1",
        "created_by": policy.created_by,
        "issued_at": issued_at.isoformat(),
        "expires_at": (issued_at + timedelta(minutes=5)).isoformat(),
        "nonce": "nonce-0001",
        "evidence_manifest_sha256": evidence_manifest_sha256(
            policy.approval_evidence_refs
        ),
    }
    signature = base64.b64encode(private.sign(canonical_approval_bytes(payload))).decode("ascii")
    return public_b64, SignedPolicyApproval(payload, signature)


async def _registry(*, approval_issued_at=NOW):
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    registry = BtcPolicyApprovalRegistry(
        store.sessions, deployment_environment="test"
    )
    public_b64, approval = _signed(
        _policy(approved_at=approval_issued_at), issued_at=approval_issued_at
    )
    await registry.register_reviewer_key(
        principal_id="reviewer-1",
        key_version="key-v1",
        public_key_b64=public_b64,
        roles=("btc_policy_reviewer",),
        valid_from=NOW - timedelta(days=1),
        valid_until=None,
        actor_principal_id="security-admin",
        evidence_ref="key-registration:ticket-1",
        event_id="event-register-1",
        registered_at=NOW - timedelta(minutes=2),
    )
    return store, registry, approval


@pytest.mark.asyncio
async def test_reviewer_key_requires_explicit_activation_and_rejects_bad_transitions():
    store, registry, _ = await _registry()
    try:
        with pytest.raises(ValueError, match="transition"):
            await registry.append_key_event(
                principal_id="reviewer-1", key_version="key-v1",
                event_type="suspended", actor_principal_id="security-admin",
                evidence_ref="ticket:suspend", event_id="event-suspend-early",
                event_at=NOW,
            )
        activated = await registry.append_key_event(
            principal_id="reviewer-1", key_version="key-v1",
            event_type="activated", actor_principal_id="security-admin",
            evidence_ref="ticket:activate", event_id="event-activate",
            event_at=NOW - timedelta(minutes=1),
        )
        assert activated["status"] == "active"
        suspended = await registry.append_key_event(
            principal_id="reviewer-1", key_version="key-v1",
            event_type="suspended", actor_principal_id="security-admin",
            evidence_ref="ticket:suspend", event_id="event-suspend",
            event_at=NOW,
        )
        assert suspended["status"] == "suspended"
        reactivated = await registry.append_key_event(
            principal_id="reviewer-1", key_version="key-v1",
            event_type="activated", actor_principal_id="security-admin",
            evidence_ref="ticket:reactivate", event_id="event-reactivate",
            event_at=NOW + timedelta(seconds=1),
        )
        assert reactivated["status"] == "active"
        revoked = await registry.append_key_event(
            principal_id="reviewer-1", key_version="key-v1",
            event_type="revoked", actor_principal_id="security-admin",
            evidence_ref="ticket:revoke", event_id="event-revoke",
            event_at=NOW + timedelta(seconds=2),
        )
        assert revoked["status"] == "revoked"
        with pytest.raises(ValueError, match="transition"):
            await registry.append_key_event(
                principal_id="reviewer-1", key_version="key-v1",
                event_type="activated", actor_principal_id="security-admin",
                evidence_ref="ticket:reactivate-again", event_id="event-reactivate-again",
                event_at=NOW + timedelta(seconds=3),
            )
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_signed_approval_is_persisted_once_and_rechecked_against_active_key():
    store, registry, approval = await _registry()
    try:
        await registry.append_key_event(
            principal_id="reviewer-1", key_version="key-v1",
            event_type="activated", actor_principal_id="security-admin",
            evidence_ref="ticket:activate-for-approval", event_id="event-activate-for-approval",
            event_at=NOW - timedelta(seconds=30),
        )
        policy = _policy()
        policy_store = BtcQuorumRiskPolicyStore(store.sessions, deployment_environment="test")
        await policy_store.persist_policy(
            policy, persisted_by="test", persisted_at=NOW, approval=approval,
        )
        async with store.sessions() as session:
            verified = await registry.verify_approval_in_session(
                session, policy=policy, deployment_environment="test", now=NOW
            )
            assert verified is not None
            assert verified["policy_sha256"] == policy.sha256
        with pytest.raises(IntegrityError):
            async with store.sessions() as session:
                async with session.begin():
                    await registry.persist_approval_in_session(
                        session, policy=policy, approval=approval,
                        deployment_environment="test", verified_at=NOW,
                    )
        # A fresh signature with a different decision ID and nonce must still
        # not create a second approval for the same immutable policy version.
        second_payload = dict(approval.payload)
        second_payload["decision_id"] = "decision-0002"
        second_payload["nonce"] = "nonce-0002"
        second_approval = SignedPolicyApproval(
            second_payload,
            base64.b64encode(
                _TEST_PRIVATE_KEY.sign(canonical_approval_bytes(second_payload))
            ).decode("ascii"),
        )
        with pytest.raises(IntegrityError):
            async with store.sessions() as session:
                async with session.begin():
                    await registry.persist_approval_in_session(
                        session, policy=policy, approval=second_approval,
                        deployment_environment="test", verified_at=NOW,
                    )
        async with store.sessions() as session:
            rows = list((await session.scalars(select(BtcPolicyApprovalDecision))).all())
            assert len(rows) == 1
        await registry.append_key_event(
            principal_id="reviewer-1", key_version="key-v1",
            event_type="revoked", actor_principal_id="security-admin",
            evidence_ref="ticket:revoke-after-approval", event_id="event-revoke-after",
            event_at=NOW + timedelta(minutes=1),
        )
        async with store.sessions() as session:
            assert await registry.verify_approval_in_session(
                session, policy=policy, deployment_environment="test",
                now=NOW + timedelta(minutes=2),
            ) is None
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_reviewer_event_hash_chain_tampering_is_detected():
    store, registry, _ = await _registry()
    try:
        await registry.append_key_event(
            principal_id="reviewer-1", key_version="key-v1",
            event_type="activated", actor_principal_id="security-admin",
            evidence_ref="ticket:activate", event_id="event-activate",
            event_at=NOW,
        )
        async with store.sessions() as session:
            async with session.begin():
                row = await session.scalar(select(BtcPolicyReviewerKeyEvent).where(
                    BtcPolicyReviewerKeyEvent.event_id == "event-activate"
                ))
                row.event_payload = {"previous_event_sha256": "f" * 64}
        async with store.sessions() as session:
            events = await registry._events(session, "reviewer-1", "key-v1")
            from bot.btc_policy_approval_storage import BtcPolicyReviewerKey

            key = await session.get(BtcPolicyReviewerKey, ("reviewer-1", "key-v1"))
            with pytest.raises(ValueError, match="hash chain"):
                registry._derive_status(events, key)
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_persisted_approval_requires_matching_deployment_environment():
    store, registry, approval = await _registry()
    try:
        await registry.append_key_event(
            principal_id="reviewer-1", key_version="key-v1",
            event_type="activated", actor_principal_id="security-admin",
            evidence_ref="ticket:activate-for-approval", event_id="event-activate-for-approval",
            event_at=NOW - timedelta(seconds=30),
        )
        policy = _policy()
        policy_store = BtcQuorumRiskPolicyStore(store.sessions, deployment_environment="test")
        await policy_store.persist_policy(
            policy, persisted_by="test", persisted_at=NOW, approval=approval,
        )
        async with store.sessions() as session:
            assert await registry.verify_approval_in_session(
                session, policy=policy, deployment_environment="staging", now=NOW
            ) is None
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_reviewer_key_roles_are_bound_to_registration_event():
    store, registry, _ = await _registry()
    try:
        async with store.sessions() as session:
            async with session.begin():
                key = await session.get(BtcPolicyReviewerKey, ("reviewer-1", "key-v1"))
                key.roles = ["admin", "btc_policy_reviewer"]
        async with store.sessions() as session:
            key = await session.get(BtcPolicyReviewerKey, ("reviewer-1", "key-v1"))
            events = await registry._events(session, "reviewer-1", "key-v1")
            with pytest.raises(ValueError, match="registration event"):
                registry._derive_status(events, key)
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_approval_issued_before_latest_key_activation_is_rejected():
    store, registry, approval = await _registry(
        approval_issued_at=NOW - timedelta(seconds=45)
    )
    try:
        await registry.append_key_event(
            principal_id="reviewer-1", key_version="key-v1",
            event_type="activated", actor_principal_id="security-admin",
            evidence_ref="ticket:activate-after-signature",
            event_id="event-activate-after-signature",
            event_at=NOW - timedelta(seconds=30),
        )
        policy = _policy(approved_at=NOW - timedelta(seconds=45))
        policy_store = BtcQuorumRiskPolicyStore(
            store.sessions, deployment_environment="test"
        )
        with pytest.raises(ValueError, match="not active when approval was issued"):
            await policy_store.persist_policy(
                policy, persisted_by="test", persisted_at=NOW, approval=approval,
            )
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_old_approval_is_rejected_after_key_suspension_and_reactivation():
    issued_at = NOW - timedelta(seconds=45)
    store, registry, approval = await _registry(approval_issued_at=issued_at)
    try:
        await registry.append_key_event(
            principal_id="reviewer-1", key_version="key-v1",
            event_type="activated", actor_principal_id="security-admin",
            evidence_ref="ticket:initial-activation", event_id="event-initial-activation",
            event_at=NOW - timedelta(seconds=60),
        )
        await registry.append_key_event(
            principal_id="reviewer-1", key_version="key-v1",
            event_type="suspended", actor_principal_id="security-admin",
            evidence_ref="ticket:suspension", event_id="event-suspension",
            event_at=NOW - timedelta(seconds=30),
        )
        await registry.append_key_event(
            principal_id="reviewer-1", key_version="key-v1",
            event_type="activated", actor_principal_id="security-admin",
            evidence_ref="ticket:reactivation", event_id="event-reactivation",
            event_at=NOW - timedelta(seconds=20),
        )
        policy = _policy(approved_at=issued_at)
        policy_store = BtcQuorumRiskPolicyStore(
            store.sessions, deployment_environment="test"
        )
        with pytest.raises(ValueError, match="not active when approval was issued"):
            await policy_store.persist_policy(
                policy, persisted_by="test", persisted_at=NOW, approval=approval,
            )
    finally:
        await store.close()
