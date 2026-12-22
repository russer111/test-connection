"""PostgreSQL concurrency tests for trusted BTC policy approval storage."""
import asyncio
import base64
import hashlib
import os
import subprocess
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
import pytest
from sqlalchemy.exc import IntegrityError

from bot.btc_policy_approval import (
    SignedPolicyApproval,
    canonical_approval_bytes,
    evidence_manifest_sha256,
)
from bot.btc_policy_approval_storage import BtcPolicyApprovalRegistry
from bot.btc_quorum_policy import BtcQuorumRiskPolicy
from bot.btc_quorum_policy_storage import (
    BtcQuorumRiskPolicySnapshot,
    BtcQuorumRiskPolicyStore,
)
from bot.storage import MarketStore


def _policy_and_key():
    now = datetime.now(UTC)
    suffix = uuid4().hex
    policy = BtcQuorumRiskPolicy(
        policy_id=f"btc.quorum.race.{suffix}",
        policy_version=1,
        policy_scope="production",
        required_sources=3,
        max_quote_age_seconds=180,
        max_future_skew_seconds=2,
        max_deviation_bps="50",
        approval_status="approved",
        created_by=f"creator-{suffix}",
        created_at=now - timedelta(minutes=2),
        approved_by=f"reviewer-{suffix}",
        approved_at=now,
        approval_evidence_refs=(f"review:ticket-{suffix}",),
    )
    private_key = Ed25519PrivateKey.generate()
    public_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    principal_id = f"reviewer-{suffix}"
    key_version = "key-v1"
    public_b64 = base64.b64encode(public_bytes).decode("ascii")
    return now, suffix, policy, private_key, public_bytes, public_b64, principal_id, key_version


def _approval(policy, private_key, public_bytes, principal_id, key_version, now, suffix):
    payload = {
        "approval_schema_version": 1,
        "decision_id": f"decision-{suffix}",
        "policy_id": policy.policy_id,
        "policy_version": policy.policy_version,
        "policy_sha256": policy.sha256,
        "policy_scope": policy.policy_scope,
        "deployment_environment": "test",
        "decision": "approve",
        "reviewer_principal_id": principal_id,
        "reviewer_key_fingerprint": hashlib.sha256(public_bytes).hexdigest(),
        "reviewer_key_version": key_version,
        "created_by": policy.created_by,
        "issued_at": now.isoformat(),
        "expires_at": (now + timedelta(minutes=5)).isoformat(),
        "nonce": f"nonce-{suffix}",
        "evidence_manifest_sha256": evidence_manifest_sha256(
            policy.approval_evidence_refs
        ),
    }
    signature = base64.b64encode(
        private_key.sign(canonical_approval_bytes(payload))
    ).decode("ascii")
    return SignedPolicyApproval(payload=payload, signature_b64=signature)


async def _prepare_postgres_approval():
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
    (
        now, suffix, policy, private_key, public_bytes, public_b64,
        principal_id, key_version,
    ) = _policy_and_key()
    registry = BtcPolicyApprovalRegistry(
        store.sessions, deployment_environment="test"
    )
    await registry.register_reviewer_key(
        principal_id=principal_id,
        key_version=key_version,
        public_key_b64=public_b64,
        roles=("btc_policy_reviewer",),
        valid_from=now - timedelta(days=1),
        valid_until=None,
        actor_principal_id=f"security-admin-{suffix}",
        evidence_ref=f"key-registration:{suffix}",
        event_id=f"register-{suffix}",
        registered_at=now - timedelta(minutes=1),
    )
    await registry.append_key_event(
        principal_id=principal_id,
        key_version=key_version,
        event_type="activated",
        actor_principal_id=f"security-admin-{suffix}",
        evidence_ref=f"key-activation:{suffix}",
        event_id=f"activate-{suffix}",
        event_at=now - timedelta(seconds=30),
    )
    approval = _approval(
        policy, private_key, public_bytes, principal_id, key_version, now, suffix
    )
    policy_store = BtcQuorumRiskPolicyStore(
        store.sessions, deployment_environment="test"
    )
    await policy_store.persist_policy(
        policy, persisted_by=f"test-operator-{suffix}",
        persisted_at=now, approval=approval,
    )
    return (
        store, registry, policy, private_key, public_bytes,
        principal_id, key_version, now, suffix,
    )


@pytest.mark.asyncio
async def test_postgres_concurrent_duplicate_nonce_consumption_has_one_winner():
    (
        store, registry, policy, private_key, public_bytes,
        principal_id, key_version, now, suffix,
    ) = await _prepare_postgres_approval()
    try:
        # Use two distinct immutable policy snapshots so the policy-version
        # uniqueness constraint does not mask the nonce uniqueness race.
        policy_a = replace(policy, policy_id=f"{policy.policy_id}.nonce-a")
        policy_b = replace(policy, policy_id=f"{policy.policy_id}.nonce-b")
        async with store.sessions() as session:
            async with session.begin():
                for candidate in (policy_a, policy_b):
                    session.add(BtcQuorumRiskPolicySnapshot(
                        policy_id=candidate.policy_id,
                        policy_version=candidate.policy_version,
                        policy_sha256=candidate.sha256,
                        policy_payload=candidate.payload(),
                        persisted_at=now,
                        persisted_by=f"test-operator-{suffix}",
                    ))

        shared_nonce = f"race-nonce-{suffix}"

        def signed_for(candidate, label):
            payload = {
                "approval_schema_version": 1,
                "decision_id": f"race-decision-{label}-{suffix}",
                "policy_id": candidate.policy_id,
                "policy_version": candidate.policy_version,
                "policy_sha256": candidate.sha256,
                "policy_scope": candidate.policy_scope,
                "deployment_environment": "test",
                "decision": "approve",
                "reviewer_principal_id": principal_id,
                "reviewer_key_fingerprint": hashlib.sha256(public_bytes).hexdigest(),
                "reviewer_key_version": key_version,
                "created_by": candidate.created_by,
                "issued_at": now.isoformat(),
                "expires_at": (now + timedelta(minutes=5)).isoformat(),
                "nonce": shared_nonce,
                "evidence_manifest_sha256": evidence_manifest_sha256(
                    candidate.approval_evidence_refs
                ),
            }
            signature = base64.b64encode(
                private_key.sign(canonical_approval_bytes(payload))
            ).decode("ascii")
            return SignedPolicyApproval(payload=payload, signature_b64=signature)

        approval_a = signed_for(policy_a, "a")
        approval_b = signed_for(policy_b, "b")
        barrier = asyncio.Barrier(2)

        async def consume(candidate, approval):
            async with store.sessions() as session:
                async with session.begin():
                    await barrier.wait()
                    return await registry.persist_approval_in_session(
                        session,
                        policy=candidate,
                        approval=approval,
                        deployment_environment="test",
                        verified_at=now,
                    )

        outcomes = await asyncio.gather(
            consume(policy_a, approval_a),
            consume(policy_b, approval_b),
            return_exceptions=True,
        )
        successes = [item for item in outcomes if isinstance(item, dict)]
        failures = [item for item in outcomes if isinstance(item, Exception)]
        assert len(successes) == 1, outcomes
        assert len(failures) == 1, outcomes
        assert isinstance(failures[0], IntegrityError), outcomes
        assert "uq_btc_policy_approval_nonce" in str(failures[0]), outcomes
    finally:
        await store.close()


@pytest.mark.asyncio
async def test_postgres_concurrent_approval_verification_and_key_revocation_serialize():
    (
        store, registry, policy, _private_key, _public_bytes,
        principal_id, key_version, now, suffix,
    ) = await _prepare_postgres_approval()
    try:
        barrier = asyncio.Barrier(2)

        async def verify():
            async with store.sessions() as session:
                async with session.begin():
                    await barrier.wait()
                    return await registry.verify_approval_in_session(
                        session,
                        policy=policy,
                        deployment_environment="test",
                        now=now,
                    )

        async def revoke():
            await barrier.wait()
            return await registry.append_key_event(
                principal_id=principal_id,
                key_version=key_version,
                event_type="revoked",
                actor_principal_id=f"security-admin-{suffix}",
                evidence_ref=f"key-revocation:{suffix}",
                event_id=f"revoke-{suffix}",
                event_at=now + timedelta(seconds=1),
            )

        verified, revoked = await asyncio.gather(verify(), revoke())
        assert revoked["status"] == "revoked"
        # Either the verification transaction serialized first and observed
        # the active key, or revocation serialized first and verification
        # failed closed. After both commits, no new verification may succeed.
        assert verified is None or isinstance(verified, dict)
        async with store.sessions() as session:
            async with session.begin():
                assert await registry.verify_approval_in_session(
                    session,
                    policy=policy,
                    deployment_environment="test",
                    now=now + timedelta(seconds=2),
                ) is None
    finally:
        await store.close()
