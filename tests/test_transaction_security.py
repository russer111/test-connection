from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from bot.transaction_security import (
    REQUIRED_CHECKS,
    CheckEvidence,
    CheckStatus,
    TransactionManifest,
    evaluate_transaction_security,
)


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
MANIFEST = TransactionManifest(
    network_id="thorchain",
    asset_id="BTC.BTC",
    fee_asset_id="BTC.BTC",
    source_address="bc1qsource-full-address",
    destination_address="thor1destination-full-address",
    amount_in_base_units=100_000,
    expected_receive_base_units=99_000,
    minimum_receive_base_units=98_000,
    max_fee_base_units=1_000,
    payload_sha256="a" * 64,
    created_at=NOW - timedelta(seconds=5),
    quote_expires_at=NOW + timedelta(minutes=1),
    memo_required=True,
    memo="=:BTC.BTC:bc1qrecipient:100000",
)


def evidence(manifest=MANIFEST):
    digest = manifest.digest()
    return [
        CheckEvidence(
            check_id=check_id,
            status=CheckStatus.PASS,
            manifest_sha256=digest,
            evidence_ref=f"fixture://{check_id}",
            observed_at=NOW - timedelta(seconds=1),
        )
        for check_id in sorted(REQUIRED_CHECKS)
    ]


def test_all_passed_evidence_only_marks_ready_for_human_review():
    result = evaluate_transaction_security(MANIFEST, evidence(), now=NOW)
    assert result.state == "READY_FOR_HUMAN_REVIEW"
    assert len(result.passed_checks) == len(REQUIRED_CHECKS)
    assert result.allow_signing is False
    assert result.allow_broadcast is False
    assert result.live_execution_enabled is False


def test_missing_check_fails_closed():
    checks = evidence()[:-1]
    result = evaluate_transaction_security(MANIFEST, checks, now=NOW)
    assert result.state == "BLOCKED"
    assert any(reason.startswith("missing_check:") for reason in result.reasons)


@pytest.mark.parametrize("status", [CheckStatus.FAIL, CheckStatus.UNKNOWN])
def test_failed_or_unknown_check_blocks(status):
    checks = evidence()
    checks[0] = replace(checks[0], status=status)
    result = evaluate_transaction_security(MANIFEST, checks, now=NOW)
    assert result.state == "BLOCKED"
    assert result.allow_signing is False


def test_evidence_must_be_bound_to_exact_manifest():
    checks = evidence()
    checks[0] = replace(checks[0], manifest_sha256="b" * 64)
    result = evaluate_transaction_security(MANIFEST, checks, now=NOW)
    assert result.state == "BLOCKED"
    assert any(reason.startswith("manifest_binding_mismatch:") for reason in result.reasons)


def test_duplicate_and_unknown_checks_block():
    checks = evidence()
    checks.extend([checks[0], replace(checks[0], check_id="unreviewed_check")])
    result = evaluate_transaction_security(MANIFEST, checks, now=NOW)
    assert result.state == "BLOCKED"
    assert any(reason.startswith("duplicate_check:") for reason in result.reasons)
    assert any(reason.startswith("unknown_check:") for reason in result.reasons)


def test_required_memo_cannot_be_missing():
    invalid = replace(MANIFEST, memo=None)
    result = evaluate_transaction_security(invalid, evidence(invalid), now=NOW)
    assert result.state == "BLOCKED"
    assert any("required memo" in reason for reason in result.reasons)


def test_expired_quote_blocks_even_with_otherwise_good_evidence():
    expired = replace(MANIFEST, quote_expires_at=NOW)
    result = evaluate_transaction_security(expired, evidence(expired), now=NOW)
    assert result.state == "BLOCKED"
    assert any("quote has expired" in reason for reason in result.reasons)


def test_non_applicable_requires_explicit_rationale():
    checks = evidence()
    checks[0] = replace(checks[0], status=CheckStatus.NOT_APPLICABLE, rationale="")
    result = evaluate_transaction_security(MANIFEST, checks, now=NOW)
    assert result.state == "BLOCKED"
    assert any(reason.startswith("missing_not_applicable_rationale:") for reason in result.reasons)


def test_non_applicable_with_rationale_is_recorded_but_not_treated_as_pass():
    checks = evidence()
    checks[0] = replace(
        checks[0], status=CheckStatus.NOT_APPLICABLE,
        rationale="Native transfer has no token contract call.",
    )
    result = evaluate_transaction_security(MANIFEST, checks, now=NOW)
    assert result.state == "READY_FOR_HUMAN_REVIEW"
    assert checks[0].check_id in result.not_applicable_checks
    assert checks[0].check_id not in result.passed_checks


def test_manifest_rejects_float_amounts_and_invalid_minimum():
    invalid = replace(MANIFEST, amount_in_base_units=1.5)
    with pytest.raises(ValueError):
        invalid.validate(now=NOW)
    invalid = replace(MANIFEST, minimum_receive_base_units=100_001)
    with pytest.raises(ValueError):
        invalid.validate(now=NOW)


def test_manifest_hash_changes_when_destination_or_amount_changes():
    assert MANIFEST.digest() != replace(
        MANIFEST, destination_address="thor1different-destination"
    ).digest()
    assert MANIFEST.digest() != replace(
        MANIFEST, amount_in_base_units=100_001
    ).digest()


def test_future_evidence_blocks():
    checks = evidence()
    checks[0] = replace(checks[0], observed_at=NOW + timedelta(seconds=1))
    result = evaluate_transaction_security(MANIFEST, checks, now=NOW)
    assert result.state == "BLOCKED"
    assert any(reason.startswith("future_evidence:") for reason in result.reasons)


def test_missing_manifest_or_evidence_fails_closed():
    assert evaluate_transaction_security(None, evidence(), now=NOW).state == "BLOCKED"
    assert evaluate_transaction_security(MANIFEST, None, now=NOW).state == "BLOCKED"
