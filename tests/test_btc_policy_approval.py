from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from bot.btc_policy_approval import (
    ReviewerPublicKey,
    SignedPolicyApproval,
    canonical_approval_bytes,
    evidence_manifest_sha256,
    verify_signed_policy_approval,
)
from bot.btc_quorum_policy import BtcQuorumRiskPolicy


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
        "created_by": "creator-1",
        "created_at": NOW - timedelta(minutes=1),
        "approved_by": "reviewer-2",
        "approved_at": NOW,
        "approval_evidence_refs": ("review:ticket-123",),
    }
    values.update(overrides)
    return BtcQuorumRiskPolicy(**values)


def _signed(policy=None, issued_at=NOW, **payload_changes):
    policy = policy or _policy()
    private_key = Ed25519PrivateKey.generate()
    public_bytes = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    public_b64 = base64.b64encode(public_bytes).decode("ascii")
    reviewer = ReviewerPublicKey(
        principal_id="reviewer-2",
        public_key_b64=public_b64,
        key_version="key-v1",
        roles=("btc_policy_reviewer",),
        status="active",
        valid_from=NOW - timedelta(days=1),
    )
    payload = {
        "approval_schema_version": 1,
        "decision_id": "decision-unique-001",
        "policy_id": policy.policy_id,
        "policy_version": policy.policy_version,
        "policy_sha256": policy.sha256,
        "policy_scope": policy.policy_scope,
        "deployment_environment": "production",
        "decision": "approve",
        "reviewer_principal_id": reviewer.principal_id,
        "reviewer_key_fingerprint": reviewer.fingerprint,
        "reviewer_key_version": reviewer.key_version,
        "created_by": policy.created_by,
        "issued_at": issued_at.isoformat(),
        "expires_at": (issued_at + timedelta(minutes=5)).isoformat(),
        "nonce": "nonce-unique-001",
        "evidence_manifest_sha256": evidence_manifest_sha256(
            policy.approval_evidence_refs
        ),
    }
    payload.update(payload_changes)
    signature = base64.b64encode(
        private_key.sign(canonical_approval_bytes(payload))
    ).decode("ascii")
    return policy, reviewer, SignedPolicyApproval(payload, signature), private_key


def _verify(policy, reviewer, approval, **kwargs):
    return verify_signed_policy_approval(
        policy=policy,
        reviewer_key=reviewer,
        approval=approval,
        deployment_environment="production",
        now=NOW,
        **kwargs,
    )


def test_valid_ed25519_approval_is_verified_and_bound_to_policy():
    policy, reviewer, approval, _ = _signed()
    result = _verify(policy, reviewer, approval)
    assert result["policy_sha256"] == policy.sha256
    assert result["reviewer_principal_id"] == "reviewer-2"


def test_modified_policy_digest_is_rejected():
    policy, reviewer, approval, _ = _signed()
    altered = _policy(max_quote_age_seconds=181)
    with pytest.raises(ValueError, match="digest mismatch"):
        _verify(altered, reviewer, approval)


def test_tampered_payload_fails_signature_verification():
    policy, reviewer, approval, _ = _signed()
    changed = dict(approval.payload)
    changed["nonce"] = "attacker-replaced-nonce"
    with pytest.raises(ValueError, match="signature verification failed"):
        _verify(policy, reviewer, SignedPolicyApproval(changed, approval.signature_b64))


def test_evidence_manifest_must_match_exact_policy_evidence_references():
    policy, reviewer, approval, _ = _signed()
    changed = dict(approval.payload)
    changed["evidence_manifest_sha256"] = "b" * 64
    with pytest.raises(ValueError, match="evidence manifest digest mismatch"):
        _verify(policy, reviewer, SignedPolicyApproval(changed, approval.signature_b64))


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"max_lifetime": timedelta(0)}, "positive timedelta"),
        ({"max_lifetime": timedelta(seconds=-1)}, "positive timedelta"),
        ({"max_lifetime": "15 minutes"}, "positive timedelta"),
        ({"allowed_clock_skew": timedelta(seconds=-1)}, "non-negative timedelta"),
        ({"allowed_clock_skew": 30}, "non-negative timedelta"),
    ],
)
def test_invalid_approval_time_policy_is_rejected(kwargs, message):
    policy, reviewer, approval, _ = _signed()
    with pytest.raises(ValueError, match=message):
        _verify(policy, reviewer, approval, **kwargs)


def test_reviewer_key_record_rejects_empty_or_duplicate_roles():
    _, reviewer, _, _ = _signed()
    common = {
        "principal_id": reviewer.principal_id,
        "public_key_b64": reviewer.public_key_b64,
        "key_version": reviewer.key_version,
        "status": "active",
        "valid_from": reviewer.valid_from,
    }
    for roles in ((), ("btc_policy_reviewer", "btc_policy_reviewer"), (" admin",)):
        with pytest.raises(ValueError, match="reviewer roles"):
            ReviewerPublicKey(**common, roles=roles)


def test_reviewer_key_record_rejects_noncanonical_identity_fields():
    _, reviewer, _, _ = _signed()
    common = {
        "public_key_b64": reviewer.public_key_b64,
        "key_version": reviewer.key_version,
        "roles": ("btc_policy_reviewer",),
        "status": "active",
        "valid_from": reviewer.valid_from,
    }
    with pytest.raises(ValueError, match="principal_id"):
        ReviewerPublicKey(principal_id=" reviewer-2", **common)
    with pytest.raises(ValueError, match="key_version"):
        ReviewerPublicKey(
            principal_id=reviewer.principal_id,
            **{**common, "key_version": " key-v1"},
        )


def test_wrong_reviewer_role_is_rejected():
    policy, reviewer, approval, _ = _signed()
    reviewer = ReviewerPublicKey(
        principal_id=reviewer.principal_id,
        public_key_b64=reviewer.public_key_b64,
        key_version=reviewer.key_version,
        roles=("admin",),
        status="active",
        valid_from=reviewer.valid_from,
    )
    with pytest.raises(ValueError, match="lacks"):
        _verify(policy, reviewer, approval)


@pytest.mark.parametrize("status", ["suspended", "revoked"])
def test_inactive_reviewer_key_is_rejected(status):
    policy, reviewer, approval, _ = _signed()
    reviewer = ReviewerPublicKey(
        principal_id=reviewer.principal_id,
        public_key_b64=reviewer.public_key_b64,
        key_version=reviewer.key_version,
        roles=reviewer.roles,
        status=status,
        valid_from=reviewer.valid_from,
    )
    with pytest.raises(ValueError, match="not active"):
        _verify(policy, reviewer, approval)


def test_creator_cannot_self_approve():
    policy, reviewer, approval, _ = _signed()
    changed = dict(approval.payload)
    changed["reviewer_principal_id"] = policy.created_by
    # The original signature is intentionally irrelevant: identity separation
    # is checked before cryptographic verification.
    with pytest.raises(ValueError, match="cannot approve"):
        _verify(policy, reviewer, SignedPolicyApproval(changed, approval.signature_b64))


def test_wrong_environment_and_expired_approval_are_rejected():
    policy, reviewer, approval, _ = _signed()
    with pytest.raises(ValueError, match="environment mismatch"):
        verify_signed_policy_approval(
            policy=policy,
            reviewer_key=reviewer,
            approval=approval,
            deployment_environment="staging",
            now=NOW,
        )
    # The original signed approval expires at NOW + 5 minutes. Verify it
    # after that instant without creating an invalid expires_at < issued_at.
    with pytest.raises(ValueError, match="expired"):
        verify_signed_policy_approval(
            policy=policy,
            reviewer_key=reviewer,
            approval=approval,
            deployment_environment="production",
            now=NOW + timedelta(minutes=10),
        )


def test_canonical_schema_rejects_unknown_fields_and_boolean_version():
    _, _, approval, _ = _signed()
    payload = dict(approval.payload)
    payload["unexpected"] = True
    with pytest.raises(ValueError, match="schema"):
        canonical_approval_bytes(payload)
    payload = dict(approval.payload)
    payload["approval_schema_version"] = True
    with pytest.raises(ValueError, match="schema version"):
        canonical_approval_bytes(payload)


def test_rejection_decision_cannot_be_used_as_approval():
    policy, reviewer, approval, _ = _signed()
    payload = dict(approval.payload)
    payload["decision"] = "reject"
    with pytest.raises(ValueError, match="not approve"):
        _verify(policy, reviewer, SignedPolicyApproval(payload, approval.signature_b64))


def test_key_not_yet_valid_at_verification_is_rejected_even_with_future_skew():
    issued_at = NOW + timedelta(seconds=10)
    policy = _policy(approved_at=issued_at)
    policy, reviewer, approval, _ = _signed(policy, issued_at=issued_at)
    reviewer = ReviewerPublicKey(
        principal_id=reviewer.principal_id,
        public_key_b64=reviewer.public_key_b64,
        key_version=reviewer.key_version,
        roles=reviewer.roles,
        status=reviewer.status,
        valid_from=NOW + timedelta(seconds=5),
    )
    with pytest.raises(ValueError, match="not valid"):
        _verify(policy, reviewer, approval)


@pytest.mark.parametrize("signature", ["", "AA", "A" * 100_000])
def test_malformed_or_oversized_signature_is_rejected(signature):
    policy, reviewer, approval, _ = _signed()
    with pytest.raises(ValueError, match="signature"):
        _verify(policy, reviewer, SignedPolicyApproval(approval.payload, signature))


@pytest.mark.parametrize("environment", [None, 1, "", " production ", "x" * 121])
def test_invalid_deployment_environment_is_rejected(environment):
    policy, reviewer, approval, _ = _signed()
    with pytest.raises(ValueError, match="deployment_environment"):
        verify_signed_policy_approval(
            policy=policy,
            reviewer_key=reviewer,
            approval=approval,
            deployment_environment=environment,
            now=NOW,
        )


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("decision_id", "d" * 121, "decision_id exceeds"),
        ("policy_id", "p" * 121, "policy_id exceeds"),
        ("policy_scope", "s" * 21, "policy_scope exceeds"),
        ("deployment_environment", "e" * 121, "deployment_environment exceeds"),
        ("reviewer_principal_id", "r" * 121, "reviewer_principal_id exceeds"),
        ("reviewer_key_version", "k" * 121, "reviewer_key_version exceeds"),
        ("created_by", "c" * 121, "created_by exceeds"),
        ("nonce", "n" * 257, "nonce exceeds"),
        ("reviewer_key_fingerprint", "z" * 64, "reviewer_key_fingerprint must be"),
    ],
)
def test_signed_payload_enforces_persistent_column_bounds(field, value, message):
    _, _, approval, _ = _signed()
    payload = dict(approval.payload)
    payload[field] = value
    with pytest.raises(ValueError, match=message):
        canonical_approval_bytes(payload)
