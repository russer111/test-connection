"""Cryptographic verification primitives for trusted BTC policy approvals.

This module verifies a signed decision against an immutable policy and a
registered reviewer public-key record. Persistence, nonce consumption, and
revocation serialization are enforced by the storage layer in a later step.
"""
from __future__ import annotations

import base64
import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Mapping

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from bot.btc_quorum_policy import BtcQuorumRiskPolicy


_APPROVAL_FIELDS = {
    "approval_schema_version",
    "decision_id",
    "policy_id",
    "policy_version",
    "policy_sha256",
    "policy_scope",
    "deployment_environment",
    "decision",
    "reviewer_principal_id",
    "reviewer_key_fingerprint",
    "reviewer_key_version",
    "created_by",
    "issued_at",
    "expires_at",
    "nonce",
    "evidence_manifest_sha256",
}


def _utc(value: datetime, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    return value.astimezone(UTC)


def _parse_utc(value: Any, field: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be a canonical UTC timestamp")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError(f"{field} must be a canonical UTC timestamp") from exc
    normalized = _utc(parsed, field)
    if normalized.isoformat() != value:
        raise ValueError(f"{field} must use canonical UTC ISO-8601 form")
    return normalized


def evidence_manifest_sha256(evidence_refs: tuple[str, ...]) -> str:
    """Hash the exact ordered policy evidence-reference list canonically."""
    if not isinstance(evidence_refs, tuple) or not evidence_refs:
        raise ValueError("evidence references must be a non-empty tuple")
    if any(not isinstance(ref, str) or not ref or ref != ref.strip() for ref in evidence_refs):
        raise ValueError("evidence references must be canonical non-empty strings")
    encoded = json.dumps(
        list(evidence_refs), separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def canonical_approval_bytes(payload: Mapping[str, Any]) -> bytes:
    """Serialize the exact versioned approval schema deterministically."""
    if not isinstance(payload, Mapping) or set(payload) != _APPROVAL_FIELDS:
        raise ValueError("approval payload has an invalid schema")
    if type(payload["approval_schema_version"]) is not int or payload["approval_schema_version"] != 1:
        raise ValueError("unsupported approval schema version")
    for field in (
        "decision_id", "policy_id", "policy_sha256", "policy_scope",
        "deployment_environment", "decision", "reviewer_principal_id",
        "reviewer_key_fingerprint", "reviewer_key_version", "created_by",
        "issued_at", "expires_at", "nonce", "evidence_manifest_sha256",
    ):
        value = payload[field]
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{field} must be a non-empty string")
        if value != value.strip() or len(value) > 512:
            raise ValueError(f"{field} is not canonical or exceeds its bound")
    field_limits = {
        "decision_id": 120,
        "policy_id": 120,
        "policy_scope": 20,
        "deployment_environment": 120,
        "decision": 10,
        "reviewer_principal_id": 120,
        "reviewer_key_fingerprint": 64,
        "reviewer_key_version": 120,
        "created_by": 120,
        "nonce": 256,
    }
    for field, limit in field_limits.items():
        if len(payload[field]) > limit:
            raise ValueError(f"{field} exceeds its storage bound")
    for field in ("reviewer_key_fingerprint",):
        if len(payload[field]) != 64 or any(
            char not in "0123456789abcdef" for char in payload[field]
        ):
            raise ValueError(f"{field} must be lowercase SHA-256 hex")
    if type(payload["policy_version"]) is not int or payload["policy_version"] < 1:
        raise ValueError("policy_version must be a positive integer")
    if payload["decision"] not in {"approve", "reject"}:
        raise ValueError("decision must be approve or reject")
    if payload["policy_scope"] not in {"production", "test"}:
        raise ValueError("policy_scope is invalid")
    if len(payload["policy_sha256"]) != 64 or any(
        char not in "0123456789abcdef" for char in payload["policy_sha256"]
    ):
        raise ValueError("policy_sha256 must be lowercase SHA-256 hex")
    if len(payload["evidence_manifest_sha256"]) != 64 or any(
        char not in "0123456789abcdef" for char in payload["evidence_manifest_sha256"]
    ):
        raise ValueError("evidence_manifest_sha256 must be lowercase SHA-256 hex")
    if payload["reviewer_key_version"] == "":
        raise ValueError("reviewer_key_version is required")
    _parse_utc(payload["issued_at"], "issued_at")
    _parse_utc(payload["expires_at"], "expires_at")
    return json.dumps(
        dict(payload), sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")


@dataclass(frozen=True, slots=True)
class ReviewerPublicKey:
    principal_id: str
    public_key_b64: str
    key_version: str
    roles: tuple[str, ...]
    status: str
    valid_from: datetime
    valid_until: datetime | None = None

    def __post_init__(self) -> None:
        for field_name, value, limit in (
            ("principal_id", self.principal_id, 120),
            ("key_version", self.key_version, 120),
        ):
            if (
                not isinstance(value, str) or not value or value != value.strip()
                or len(value) > limit
            ):
                raise ValueError(f"reviewer {field_name} is invalid")
        if not isinstance(self.status, str) or self.status not in {
            "active", "suspended", "revoked"
        }:
            raise ValueError("reviewer key status is invalid")
        if (
            not isinstance(self.roles, tuple) or not self.roles
            or any(
                not isinstance(role, str) or not role or role != role.strip()
                or len(role) > 80 for role in self.roles
            )
            or len(set(self.roles)) != len(self.roles)
        ):
            raise ValueError("reviewer roles must be a non-empty tuple of unique canonical strings")
        object.__setattr__(self, "valid_from", _utc(self.valid_from, "valid_from"))
        if self.valid_until is not None:
            object.__setattr__(self, "valid_until", _utc(self.valid_until, "valid_until"))
            if self.valid_until <= self.valid_from:
                raise ValueError("reviewer key validity interval is invalid")
        if not isinstance(self.public_key_b64, str) or len(self.public_key_b64) > 128:
            raise ValueError("reviewer public key must be valid base64")
        try:
            raw = base64.b64decode(self.public_key_b64, validate=True)
        except (ValueError, TypeError) as exc:
            raise ValueError("reviewer public key must be valid base64") from exc
        if len(raw) != 32 or base64.b64encode(raw).decode("ascii") != self.public_key_b64:
            raise ValueError("reviewer public key must be canonical 32-byte Ed25519 data")

    @property
    def fingerprint(self) -> str:
        raw = base64.b64decode(self.public_key_b64, validate=True)
        return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True, slots=True)
class SignedPolicyApproval:
    payload: Mapping[str, Any]
    signature_b64: str


def verify_signed_policy_approval(
    *,
    policy: BtcQuorumRiskPolicy,
    reviewer_key: ReviewerPublicKey,
    approval: SignedPolicyApproval,
    deployment_environment: str,
    now: datetime,
    max_lifetime: timedelta = timedelta(minutes=15),
    allowed_clock_skew: timedelta = timedelta(seconds=30),
) -> dict[str, Any]:
    """Verify reviewer identity, policy binding, validity, and Ed25519 signature.

    The caller must additionally atomically consume decision_id/nonce and check
    current key/policy revocation state inside the persistence transaction.
    """
    if not isinstance(max_lifetime, timedelta) or max_lifetime <= timedelta(0):
        raise ValueError("max_lifetime must be a positive timedelta")
    if not isinstance(allowed_clock_skew, timedelta) or allowed_clock_skew < timedelta(0):
        raise ValueError("allowed_clock_skew must be a non-negative timedelta")
    observed_now = _utc(now, "now")
    if reviewer_key.status != "active":
        raise ValueError("reviewer key is not active")
    if "btc_policy_reviewer" not in reviewer_key.roles:
        raise ValueError("reviewer lacks btc_policy_reviewer role")
    if (
        not isinstance(deployment_environment, str)
        or not deployment_environment
        or deployment_environment != deployment_environment.strip()
        or len(deployment_environment) > 120
    ):
        raise ValueError("deployment_environment is invalid")

    payload = dict(approval.payload)
    signed_bytes = canonical_approval_bytes(payload)
    if payload["decision"] != "approve":
        raise ValueError("approval decision is not approve")
    if payload["policy_id"] != policy.policy_id:
        raise ValueError("approval policy_id mismatch")
    if payload["policy_version"] != policy.policy_version:
        raise ValueError("approval policy_version mismatch")
    if payload["policy_sha256"] != policy.sha256:
        raise ValueError("approval policy digest mismatch")
    if policy.approval_status != "approved":
        raise ValueError("policy approval metadata is not finalized")
    if payload["reviewer_principal_id"] == payload["created_by"]:
        raise ValueError("policy creator cannot approve their own policy")
    if policy.approved_by != payload["reviewer_principal_id"]:
        raise ValueError("policy approved_by does not match signed reviewer")
    if policy.approved_at is None or _utc(policy.approved_at, "approved_at") != _parse_utc(
        payload["issued_at"], "issued_at"
    ):
        raise ValueError("policy approved_at does not match signed decision time")
    if not policy.approval_evidence_refs:
        raise ValueError("approved policy is missing evidence references")
    if payload["evidence_manifest_sha256"] != evidence_manifest_sha256(
        policy.approval_evidence_refs
    ):
        raise ValueError("approval evidence manifest digest mismatch")
    if payload["policy_scope"] != policy.policy_scope:
        raise ValueError("approval policy scope mismatch")
    if payload["deployment_environment"] != deployment_environment:
        raise ValueError("approval deployment environment mismatch")
    if payload["created_by"] != policy.created_by:
        raise ValueError("approval creator mismatch")
    if payload["reviewer_principal_id"] != reviewer_key.principal_id:
        raise ValueError("approval reviewer principal mismatch")
    if payload["reviewer_key_version"] != reviewer_key.key_version:
        raise ValueError("approval reviewer key version mismatch")
    if payload["reviewer_key_fingerprint"] != reviewer_key.fingerprint:
        raise ValueError("approval reviewer key fingerprint mismatch")
    issued_at = _parse_utc(payload["issued_at"], "issued_at")
    expires_at = _parse_utc(payload["expires_at"], "expires_at")
    if expires_at <= issued_at or expires_at - issued_at > max_lifetime:
        raise ValueError("approval validity interval is invalid")
    if issued_at > observed_now + allowed_clock_skew:
        raise ValueError("approval was issued in the future")
    if expires_at < observed_now - allowed_clock_skew:
        raise ValueError("approval has expired")
    if issued_at < reviewer_key.valid_from or observed_now < reviewer_key.valid_from or (
        reviewer_key.valid_until is not None and (
            issued_at >= reviewer_key.valid_until or observed_now >= reviewer_key.valid_until
        )
    ):
        raise ValueError("reviewer key was not valid at approval verification time")

    try:
        if not isinstance(approval.signature_b64, str) or len(approval.signature_b64) != 88:
            raise ValueError("approval signature must be canonical 64-byte Ed25519 base64")
        signature = base64.b64decode(approval.signature_b64, validate=True)
        if (
            len(signature) != 64
            or base64.b64encode(signature).decode("ascii") != approval.signature_b64
        ):
            raise ValueError("approval signature must be canonical 64-byte Ed25519 base64")
        public_key_bytes = base64.b64decode(reviewer_key.public_key_b64, validate=True)
        Ed25519PublicKey.from_public_bytes(public_key_bytes).verify(signature, signed_bytes)
    except InvalidSignature as exc:
        raise ValueError("approval signature verification failed") from exc
    except (ValueError, TypeError) as exc:
        if isinstance(exc, ValueError) and str(exc).startswith("approval signature"):
            raise
        raise ValueError("approval signature is malformed") from exc

    return {
        "decision_id": payload["decision_id"],
        "nonce": payload["nonce"],
        "reviewer_principal_id": reviewer_key.principal_id,
        "reviewer_key_fingerprint": reviewer_key.fingerprint,
        "policy_id": policy.policy_id,
        "policy_version": policy.policy_version,
        "policy_sha256": policy.sha256,
        "deployment_environment": deployment_environment,
        "issued_at": issued_at.isoformat(),
        "expires_at": expires_at.isoformat(),
    }
