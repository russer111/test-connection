"""Offline, fail-closed transaction preflight policy.

This module evaluates evidence only. It has no wallet, signer, RPC, network,
broadcast, or execution integration and can never authorize live signing.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from enum import Enum
import hashlib
import json
import re
from typing import Iterable


REQUIRED_CHECKS = frozenset({
    "network_identity",
    "source_address",
    "destination_address",
    "asset_identity",
    "amount_and_fees",
    "memo_routing",
    "contract_safety",
    "calldata_binding",
    "simulation",
    "nonce_replay",
    "quote_freshness",
    "balance_sufficiency",
})
_HASH_RE = re.compile(r"^[0-9a-f]{64}$")


class CheckStatus(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    UNKNOWN = "unknown"
    NOT_APPLICABLE = "not_applicable"


@dataclass(frozen=True, slots=True)
class TransactionManifest:
    """Canonical transaction facts reviewed before any future signing flow."""

    network_id: str
    asset_id: str
    fee_asset_id: str
    source_address: str
    destination_address: str
    amount_in_base_units: int
    expected_receive_base_units: int
    minimum_receive_base_units: int
    max_fee_base_units: int
    payload_sha256: str
    created_at: datetime
    quote_expires_at: datetime
    memo_required: bool = False
    memo: str | None = None
    contract_address: str | None = None
    nonce: str | None = None

    def validate(self, *, now: datetime) -> None:
        _aware(now, "now")
        for field in (
            "network_id", "asset_id", "fee_asset_id",
            "source_address", "destination_address",
        ):
            value = getattr(self, field)
            if not isinstance(value, str) or not value.strip() or len(value) > 512:
                raise ValueError(f"{field} must be a non-empty bounded string")
        for field in (
            "amount_in_base_units", "expected_receive_base_units",
            "minimum_receive_base_units", "max_fee_base_units",
        ):
            value = getattr(self, field)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError(f"{field} must be a non-negative integer")
        if self.amount_in_base_units <= 0 or self.expected_receive_base_units <= 0:
            raise ValueError("input and expected receive amounts must be positive")
        if not 0 < self.minimum_receive_base_units <= self.expected_receive_base_units:
            raise ValueError("minimum receive must be positive and no greater than expected receive")
        if not isinstance(self.memo_required, bool):
            raise ValueError("memo_required must be boolean")
        if self.memo_required and (not isinstance(self.memo, str) or not self.memo.strip()):
            raise ValueError("required memo/routing field is missing")
        if self.memo is not None and (not isinstance(self.memo, str) or len(self.memo) > 2048):
            raise ValueError("memo must be a bounded string")
        if self.contract_address is not None and (
            not isinstance(self.contract_address, str) or not self.contract_address.strip()
        ):
            raise ValueError("contract_address must be a non-empty string when supplied")
        if self.nonce is not None and (
            not isinstance(self.nonce, str) or not self.nonce.strip() or len(self.nonce) > 128
        ):
            raise ValueError("nonce must be a bounded non-empty string when supplied")
        if not isinstance(self.payload_sha256, str) or not _HASH_RE.fullmatch(self.payload_sha256):
            raise ValueError("payload_sha256 must be a lowercase SHA-256 hex digest")
        created = _aware(self.created_at, "created_at")
        expiry = _aware(self.quote_expires_at, "quote_expires_at")
        if expiry <= created:
            raise ValueError("quote expiry must be later than manifest creation")
        if now >= expiry:
            raise ValueError("quote has expired")
        if created > now:
            raise ValueError("manifest creation time cannot be in the future")

    def digest(self) -> str:
        """Hash the exact immutable manifest; integer amounts avoid float rounding."""
        payload = asdict(self)
        for key in ("created_at", "quote_expires_at"):
            payload[key] = _aware(payload[key], key).isoformat()
        encoded = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False,
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()


@dataclass(frozen=True, slots=True)
class CheckEvidence:
    check_id: str
    status: CheckStatus
    manifest_sha256: str
    evidence_ref: str
    observed_at: datetime
    rationale: str = ""


@dataclass(frozen=True, slots=True)
class TransactionSecurityDecision:
    state: str
    manifest_sha256: str | None
    reasons: tuple[str, ...]
    passed_checks: tuple[str, ...]
    not_applicable_checks: tuple[str, ...]
    allow_signing: bool = False
    allow_broadcast: bool = False
    live_execution_enabled: bool = False


def _aware(value: datetime, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    return value.astimezone(UTC)


def evaluate_transaction_security(
    manifest: TransactionManifest | None,
    checks: Iterable[CheckEvidence] | None,
    *,
    now: datetime,
) -> TransactionSecurityDecision:
    """Return readiness for human review, never permission to sign or broadcast.

    Missing, duplicate, unknown, stale/expired, mismatched, or unverifiable
    evidence blocks the transaction. Chain-specific validators must supply the
    evidence; this evaluator does not claim to validate addresses/contracts itself.
    """
    reasons: list[str] = []
    passed: list[str] = []
    not_applicable: list[str] = []
    digest: str | None = None
    try:
        now_utc = _aware(now, "now")
    except (TypeError, ValueError, OverflowError) as exc:
        now_utc = None
        reasons.append(f"invalid_current_time:{exc}")
    try:
        if manifest is None:
            raise ValueError("transaction manifest is missing")
        if now_utc is None:
            raise ValueError("current time is unavailable or invalid")
        manifest.validate(now=now_utc)
        digest = manifest.digest()
    except (TypeError, ValueError, OverflowError) as exc:
        reasons.append(f"invalid_manifest:{exc}")

    if checks is None:
        evidence_items: list[CheckEvidence] = []
        reasons.append("verification_evidence_missing")
    else:
        try:
            evidence_items = list(checks)
        except TypeError:
            evidence_items = []
            reasons.append("verification_evidence_invalid")

    by_id: dict[str, CheckEvidence] = {}
    for item in evidence_items:
        if not isinstance(item, CheckEvidence):
            reasons.append("verification_evidence_invalid_item")
            continue
        if item.check_id not in REQUIRED_CHECKS:
            reasons.append(f"unknown_check:{item.check_id}")
            continue
        if item.check_id in by_id:
            reasons.append(f"duplicate_check:{item.check_id}")
            continue
        by_id[item.check_id] = item

    for check_id in sorted(REQUIRED_CHECKS):
        item = by_id.get(check_id)
        if item is None:
            reasons.append(f"missing_check:{check_id}")
            continue
        if digest is None or item.manifest_sha256 != digest:
            reasons.append(f"manifest_binding_mismatch:{check_id}")
            continue
        if not isinstance(item.status, CheckStatus):
            reasons.append(f"invalid_check_status:{check_id}")
            continue
        try:
            observed = _aware(item.observed_at, f"{check_id}.observed_at")
        except (TypeError, ValueError):
            reasons.append(f"invalid_evidence_time:{check_id}")
            continue
        if now_utc is None:
            reasons.append(f"invalid_current_time:{check_id}")
            continue
        if observed > now_utc:
            reasons.append(f"future_evidence:{check_id}")
            continue
        if not isinstance(item.evidence_ref, str) or not item.evidence_ref.strip():
            reasons.append(f"missing_evidence_reference:{check_id}")
            continue
        if item.status is CheckStatus.PASS:
            passed.append(check_id)
        elif item.status is CheckStatus.NOT_APPLICABLE:
            if not isinstance(item.rationale, str) or not item.rationale.strip():
                reasons.append(f"missing_not_applicable_rationale:{check_id}")
            else:
                not_applicable.append(check_id)
        else:
            reasons.append(f"check_{item.status.value}:{check_id}")

    if reasons:
        state = "BLOCKED"
    else:
        state = "READY_FOR_HUMAN_REVIEW"
    return TransactionSecurityDecision(
        state=state,
        manifest_sha256=digest,
        reasons=tuple(sorted(set(reasons))),
        passed_checks=tuple(sorted(passed)),
        not_applicable_checks=tuple(sorted(not_applicable)),
    )
