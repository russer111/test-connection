"""Immutable, canonical BTC quorum risk-policy value object.

A policy's digest identifies the complete reviewed decision; it does not itself
authenticate the reviewer or authorize a policy outside the persisted approval
workflow.
"""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any


_POLICY_ID = re.compile(r"^[a-z][a-z0-9_.:-]{2,119}$")
_DECIMAL_TEXT = re.compile(r"^[0-9]+(?:\.[0-9]+)?$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _aware_utc(value: datetime, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    return value.astimezone(UTC)


def _canonical_decimal(value: str) -> str:
    if not isinstance(value, str) or not _DECIMAL_TEXT.fullmatch(value):
        raise ValueError("max_deviation_bps must be canonical decimal text")
    try:
        number = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("max_deviation_bps is invalid") from exc
    if not number.is_finite() or number <= 0 or number > Decimal("10000"):
        raise ValueError("max_deviation_bps must be positive and at most 10000 bps")
    normalized = format(number, "f")
    return normalized if "." not in normalized else normalized.rstrip("0").rstrip(".")


@dataclass(frozen=True, slots=True)
class BtcQuorumRiskPolicy:
    policy_id: str
    policy_version: int
    policy_scope: str
    required_sources: int
    max_quote_age_seconds: int
    max_future_skew_seconds: int
    max_deviation_bps: str
    approval_status: str
    created_by: str
    created_at: datetime
    approved_by: str | None = None
    approved_at: datetime | None = None
    approval_evidence_refs: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.policy_id, str) or not _POLICY_ID.fullmatch(self.policy_id):
            raise ValueError("policy_id must be a stable namespaced identifier")
        if type(self.policy_version) is not int or self.policy_version < 1:
            raise ValueError("policy_version must be a positive integer")
        if not isinstance(self.policy_scope, str) or self.policy_scope not in {"production", "test"}:
            raise ValueError("policy_scope must be production or test")
        if type(self.required_sources) is not int or self.required_sources < 1:
            raise ValueError("required_sources must be a positive integer")
        if type(self.max_quote_age_seconds) is not int or self.max_quote_age_seconds < 1:
            raise ValueError("max_quote_age_seconds must be a positive integer")
        if type(self.max_future_skew_seconds) is not int or self.max_future_skew_seconds < 0:
            raise ValueError("max_future_skew_seconds must be a non-negative integer")
        object.__setattr__(self, "max_deviation_bps", _canonical_decimal(self.max_deviation_bps))
        if not isinstance(self.approval_status, str) or self.approval_status not in {
            "approved", "pending", "rejected"
        }:
            raise ValueError("approval_status is invalid")
        if (
            not isinstance(self.created_by, str) or not self.created_by.strip()
            or len(self.created_by.strip()) > 120
        ):
            raise ValueError("created_by must contain 1 to 120 characters")
        object.__setattr__(self, "created_by", self.created_by.strip())
        object.__setattr__(self, "created_at", _aware_utc(self.created_at, "created_at"))
        if not isinstance(self.approval_evidence_refs, tuple) or any(
            not isinstance(ref, str) or not ref.strip() for ref in self.approval_evidence_refs
        ):
            raise ValueError("approval_evidence_refs must be a tuple of non-empty strings")
        refs = tuple(ref.strip() for ref in self.approval_evidence_refs)
        if (
            len(refs) > 50 or any(len(ref) > 500 for ref in refs)
            or len(set(refs)) != len(refs)
        ):
            raise ValueError("approval_evidence_refs must be unique and bounded")
        object.__setattr__(self, "approval_evidence_refs", refs)
        if self.approval_status == "approved":
            if (
                not isinstance(self.approved_by, str) or not self.approved_by.strip()
                or len(self.approved_by.strip()) > 120
            ):
                raise ValueError("approved policy requires approved_by with at most 120 characters")
            object.__setattr__(self, "approved_by", self.approved_by.strip())
            object.__setattr__(self, "approved_at", _aware_utc(self.approved_at, "approved_at"))
            if not refs:
                raise ValueError("approved policy requires approval evidence references")
        elif self.approved_by is not None or self.approved_at is not None or refs:
            raise ValueError("unapproved policy cannot carry approval metadata")

    @property
    def approved_for_production(self) -> bool:
        return self.policy_scope == "production" and self.approval_status == "approved"

    def payload(self) -> dict[str, Any]:
        return {
            "policy_id": self.policy_id,
            "policy_version": self.policy_version,
            "policy_scope": self.policy_scope,
            "required_sources": self.required_sources,
            "max_quote_age_seconds": self.max_quote_age_seconds,
            "max_future_skew_seconds": self.max_future_skew_seconds,
            "max_deviation_bps": self.max_deviation_bps,
            "approval_status": self.approval_status,
            "created_by": self.created_by,
            "created_at": self.created_at.isoformat(),
            "approved_by": self.approved_by,
            "approved_at": (
                self.approved_at.isoformat() if self.approved_at is not None else None
            ),
            "approval_evidence_refs": list(self.approval_evidence_refs),
        }

    @property
    def canonical_json(self) -> str:
        return json.dumps(self.payload(), sort_keys=True, separators=(",", ":"), ensure_ascii=True)

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.canonical_json.encode("utf-8")).hexdigest()

    @classmethod
    def from_payload(cls, payload: Any) -> "BtcQuorumRiskPolicy":
        expected = {
            "policy_id", "policy_version", "policy_scope", "required_sources",
            "max_quote_age_seconds", "max_future_skew_seconds", "max_deviation_bps",
            "approval_status", "created_by", "created_at", "approved_by",
            "approved_at", "approval_evidence_refs",
        }
        if not isinstance(payload, dict) or set(payload) != expected:
            raise ValueError("BTC quorum policy payload has an invalid schema")
        try:
            policy = cls(
                policy_id=payload["policy_id"],
                policy_version=payload["policy_version"],
                policy_scope=payload["policy_scope"],
                required_sources=payload["required_sources"],
                max_quote_age_seconds=payload["max_quote_age_seconds"],
                max_future_skew_seconds=payload["max_future_skew_seconds"],
                max_deviation_bps=payload["max_deviation_bps"],
                approval_status=payload["approval_status"],
                created_by=payload["created_by"],
                created_at=datetime.fromisoformat(payload["created_at"]),
                approved_by=payload["approved_by"],
                approved_at=(
                    datetime.fromisoformat(payload["approved_at"])
                    if payload["approved_at"] is not None else None
                ),
                approval_evidence_refs=tuple(payload["approval_evidence_refs"]),
            )
        except (KeyError, TypeError) as exc:
            raise ValueError("BTC quorum policy payload is malformed") from exc
        if policy.payload() != payload:
            raise ValueError("BTC quorum policy payload is not canonical")
        return policy


def verify_policy_payload(payload: Any, expected_sha256: str) -> BtcQuorumRiskPolicy:
    if not isinstance(expected_sha256, str) or not _SHA256.fullmatch(expected_sha256):
        raise ValueError("BTC quorum policy digest is invalid")
    policy = BtcQuorumRiskPolicy.from_payload(payload)
    if policy.sha256 != expected_sha256:
        raise ValueError("BTC quorum policy digest mismatch")
    return policy
