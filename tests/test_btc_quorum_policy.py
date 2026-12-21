from datetime import UTC, datetime
from dataclasses import FrozenInstanceError

import pytest

from bot.btc_quorum_policy import BtcQuorumRiskPolicy, verify_policy_payload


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


def test_policy_digest_is_deterministic_and_canonical():
    first = _policy(max_deviation_bps="50.000")
    second = _policy(max_deviation_bps="50")
    assert first.payload() == second.payload()
    assert first.sha256 == second.sha256
    assert first.payload()["max_deviation_bps"] == "50"
    assert verify_policy_payload(first.payload(), first.sha256) == first


def test_policy_digest_binds_approval_and_all_thresholds():
    original = _policy()
    changed = _policy(approved_by="reviewer-2")
    assert original.sha256 != changed.sha256
    changed = _policy(max_future_skew_seconds=3)
    assert original.sha256 != changed.sha256
    changed = _policy(approval_evidence_refs=("review:ticket-124",))
    assert original.sha256 != changed.sha256


def test_policy_is_immutable():
    policy = _policy()
    with pytest.raises(FrozenInstanceError):
        policy.required_sources = 1


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("policy_version", True),
        ("required_sources", True),
        ("max_quote_age_seconds", 180.0),
        ("max_future_skew_seconds", -1),
        ("max_deviation_bps", 50.0),
        ("max_deviation_bps", "1e2"),
        ("max_deviation_bps", "10000.0001"),
        ("policy_scope", "staging"),
    ],
)
def test_policy_rejects_invalid_values(field, value):
    with pytest.raises(ValueError):
        _policy(**{field: value})


def test_approved_policy_requires_reviewer_time_and_evidence():
    with pytest.raises(ValueError, match="approved_by"):
        _policy(approved_by=None)
    with pytest.raises(ValueError, match="approved_at"):
        _policy(approved_at=None)
    with pytest.raises(ValueError, match="evidence"):
        _policy(approval_evidence_refs=())


def test_unapproved_policy_cannot_claim_approval_metadata():
    with pytest.raises(ValueError, match="cannot carry approval"):
        _policy(
            approval_status="pending",
            approved_by=None,
            approved_at=None,
            approval_evidence_refs=("review:pending",),
        )
    pending = _policy(
        approval_status="pending",
        approved_by=None,
        approved_at=None,
        approval_evidence_refs=(),
    )
    assert pending.approved_for_production is False


def test_test_scope_never_counts_as_production_approval():
    test_policy = _policy(policy_scope="test")
    assert test_policy.approval_status == "approved"
    assert test_policy.approved_for_production is False


def test_payload_rejects_unknown_fields_and_digest_tampering():
    policy = _policy()
    payload = policy.payload()
    payload["unexpected"] = "value"
    with pytest.raises(ValueError, match="schema"):
        BtcQuorumRiskPolicy.from_payload(payload)
    with pytest.raises(ValueError, match="digest mismatch"):
        verify_policy_payload(policy.payload(), "0" * 64)


def test_policy_requires_timezone_aware_timestamps():
    with pytest.raises(ValueError, match="created_at"):
        _policy(created_at=datetime(2026, 12, 22, 12, 0))
    with pytest.raises(ValueError, match="approved_at"):
        _policy(approved_at=datetime(2026, 12, 22, 12, 0))
