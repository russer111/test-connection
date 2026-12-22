"""Persistent reviewer-key lifecycle and signed BTC policy approval storage.

This module supplies the ORM and transactional registry primitives. It does not
expose an API or create reviewer identities; callers must authenticate and
authorize the actor before invoking lifecycle operations.
"""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKeyConstraint,
    Index,
    Integer,
    JSON,
    String,
    UniqueConstraint,
    select,
)
from sqlalchemy.orm import Mapped, mapped_column

from bot.btc_policy_approval import (
    ReviewerPublicKey,
    SignedPolicyApproval,
    verify_signed_policy_approval,
)
from bot.btc_quorum_policy import BtcQuorumRiskPolicy, verify_policy_payload
from bot.btc_quorum_policy_storage import BtcQuorumRiskPolicySnapshot
from bot.storage import Base


def _utc(value: datetime, field: str) -> datetime:
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    return value.astimezone(UTC)


def _stored_utc(value: datetime, field: str) -> datetime:
    """Normalize database timestamps; SQLite may drop timezone metadata."""
    if not isinstance(value, datetime):
        raise ValueError(f"{field} must be a database datetime")
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=UTC)
    return value.astimezone(UTC)


def _canonical_json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def _sha256(value: Any) -> str:
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


class BtcPolicyReviewerKey(Base):
    __tablename__ = "btc_policy_reviewer_keys"
    __table_args__ = (
        UniqueConstraint("key_fingerprint", name="uq_btc_policy_reviewer_key_fingerprint"),
        CheckConstraint("length(principal_id) BETWEEN 1 AND 120", name="ck_btc_reviewer_principal_length"),
        CheckConstraint("length(key_version) BETWEEN 1 AND 120", name="ck_btc_reviewer_key_version_length"),
        CheckConstraint("length(key_fingerprint) = 64", name="ck_btc_reviewer_fingerprint_length"),
        CheckConstraint("valid_until IS NULL OR valid_until > valid_from", name="ck_btc_reviewer_key_validity"),
    )

    principal_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    key_version: Mapped[str] = mapped_column(String(120), primary_key=True)
    public_key_b64: Mapped[str] = mapped_column(String(128), nullable=False)
    key_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    roles: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    valid_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    registered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    registered_by: Mapped[str] = mapped_column(String(120), nullable=False)


class BtcPolicyReviewerKeyEvent(Base):
    __tablename__ = "btc_policy_reviewer_key_events"
    __table_args__ = (
        ForeignKeyConstraint(
            ["principal_id", "key_version"],
            ["btc_policy_reviewer_keys.principal_id", "btc_policy_reviewer_keys.key_version"],
            ondelete="RESTRICT", name="fk_btc_reviewer_key_event_key",
        ),
        CheckConstraint(
            "event_type IN ('registered', 'activated', 'suspended', 'revoked')",
            name="ck_btc_reviewer_key_event_type",
        ),
        CheckConstraint("length(event_sha256) = 64", name="ck_btc_reviewer_event_digest_length"),
        UniqueConstraint("event_id", name="uq_btc_reviewer_key_event_id"),
        Index(
            "ix_btc_policy_reviewer_key_events_key_time",
            "principal_id", "key_version", "event_at", "id",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    event_id: Mapped[str] = mapped_column(String(120), nullable=False)
    principal_id: Mapped[str] = mapped_column(String(120), nullable=False)
    key_version: Mapped[str] = mapped_column(String(120), nullable=False)
    event_type: Mapped[str] = mapped_column(String(20), nullable=False)
    event_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    actor_principal_id: Mapped[str] = mapped_column(String(120), nullable=False)
    evidence_ref: Mapped[str] = mapped_column(String(512), nullable=False)
    event_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    event_sha256: Mapped[str] = mapped_column(String(64), nullable=False)


class BtcPolicyApprovalDecision(Base):
    __tablename__ = "btc_policy_approval_decisions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["policy_id", "policy_version"],
            ["btc_quorum_risk_policy_snapshots.policy_id",
             "btc_quorum_risk_policy_snapshots.policy_version"],
            ondelete="RESTRICT", name="fk_btc_policy_decision_policy",
        ),
        ForeignKeyConstraint(
            ["principal_id", "key_version"],
            ["btc_policy_reviewer_keys.principal_id", "btc_policy_reviewer_keys.key_version"],
            ondelete="RESTRICT", name="fk_btc_policy_decision_reviewer_key",
        ),
        UniqueConstraint("decision_id", name="uq_btc_policy_approval_decision_id"),
        UniqueConstraint("nonce", name="uq_btc_policy_approval_nonce"),
        CheckConstraint("policy_version >= 1", name="ck_btc_policy_decision_version"),
        CheckConstraint("policy_scope IN ('production', 'test')", name="ck_btc_policy_decision_scope"),
        CheckConstraint("decision IN ('approve', 'reject')", name="ck_btc_policy_decision_type"),
        CheckConstraint("expires_at > issued_at", name="ck_btc_policy_decision_validity"),
        CheckConstraint("length(policy_sha256) = 64", name="ck_btc_policy_decision_policy_digest"),
        CheckConstraint("length(key_fingerprint) = 64", name="ck_btc_policy_decision_key_fingerprint"),
        Index(
            "ix_btc_policy_approval_decisions_policy",
            "policy_id", "policy_version", "policy_sha256",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    decision_id: Mapped[str] = mapped_column(String(120), nullable=False)
    nonce: Mapped[str] = mapped_column(String(256), nullable=False)
    policy_id: Mapped[str] = mapped_column(String(120), nullable=False)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    policy_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    policy_scope: Mapped[str] = mapped_column(String(20), nullable=False)
    principal_id: Mapped[str] = mapped_column(String(120), nullable=False)
    key_version: Mapped[str] = mapped_column(String(120), nullable=False)
    key_fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    decision: Mapped[str] = mapped_column(String(10), nullable=False)
    deployment_environment: Mapped[str] = mapped_column(String(120), nullable=False)
    issued_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    canonical_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    signature_b64: Mapped[str] = mapped_column(String(128), nullable=False)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    verification_result: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)


def _key_record_payload(key: "BtcPolicyReviewerKey") -> dict[str, Any]:
    return {
        "principal_id": key.principal_id,
        "key_version": key.key_version,
        "public_key_b64": key.public_key_b64,
        "key_fingerprint": key.key_fingerprint,
        "roles": sorted(key.roles),
        "valid_from": _stored_utc(key.valid_from, "valid_from").isoformat(),
        "valid_until": (
            _stored_utc(key.valid_until, "valid_until").isoformat()
            if key.valid_until is not None else None
        ),
    }


class BtcPolicyApprovalRegistry:
    """Append-only reviewer registry and signed-decision persistence boundary."""

    _TRANSITIONS = {
        "registered": {"pending"},
        "activated": {"pending", "suspended"},
        "suspended": {"active"},
        "revoked": {"pending", "active", "suspended"},
    }
    _STATUS = {
        "registered": "pending",
        "activated": "active",
        "suspended": "suspended",
        "revoked": "revoked",
    }

    def __init__(self, sessions: Any, *, deployment_environment: str):
        if (
            not isinstance(deployment_environment, str)
            or not deployment_environment
            or deployment_environment != deployment_environment.strip()
            or len(deployment_environment) > 120
        ):
            raise ValueError("deployment_environment must be explicitly configured")
        self.sessions = sessions
        self.deployment_environment = deployment_environment

    @staticmethod
    async def _events(session: Any, principal_id: str, key_version: str) -> list[BtcPolicyReviewerKeyEvent]:
        result = await session.scalars(
            select(BtcPolicyReviewerKeyEvent)
            .where(
                BtcPolicyReviewerKeyEvent.principal_id == principal_id,
                BtcPolicyReviewerKeyEvent.key_version == key_version,
            )
            .order_by(BtcPolicyReviewerKeyEvent.event_at, BtcPolicyReviewerKeyEvent.id)
        )
        return list(result.all())

    @classmethod
    def _active_at(cls, events: list[BtcPolicyReviewerKeyEvent], issued_at: datetime) -> bool:
        """Require the latest activation to precede the signed decision time."""
        if not events or events[-1].event_type != "activated":
            return False
        return _stored_utc(events[-1].event_at, "event_at") <= _utc(
            issued_at, "approval issued_at"
        )

    @classmethod
    def _derive_status(
        cls, events: list[BtcPolicyReviewerKeyEvent], key: BtcPolicyReviewerKey,
    ) -> str:
        if not events or events[0].event_type != "registered":
            raise ValueError("reviewer key has no valid registration event")
        status = "pending"
        previous_at: datetime | None = None
        previous_digest = None
        for index, event in enumerate(events):
            event_at = _stored_utc(event.event_at, "event_at")
            if previous_at is not None and event_at < previous_at:
                raise ValueError("reviewer key lifecycle events are out of order")
            expected_payload = dict(event.event_payload)
            if index == 0:
                if (
                    event.event_type != "registered"
                    or expected_payload != {
                        "previous_event_sha256": None,
                        "key_record_sha256": _sha256(_key_record_payload(key)),
                    }
                ):
                    raise ValueError("reviewer key registration event is invalid")
            else:
                if set(expected_payload) != {"previous_event_sha256"}:
                    raise ValueError("reviewer key lifecycle event payload is invalid")
                if event.event_type not in cls._TRANSITIONS or status not in cls._TRANSITIONS[event.event_type]:
                    raise ValueError("reviewer key lifecycle transition is invalid")
                status = cls._STATUS[event.event_type]
            if expected_payload.get("previous_event_sha256") != previous_digest:
                raise ValueError("reviewer key lifecycle hash chain is invalid")
            base = {
                "event_id": event.event_id,
                "principal_id": event.principal_id,
                "key_version": event.key_version,
                "event_type": event.event_type,
                "event_at": event_at.isoformat(),
                "actor_principal_id": event.actor_principal_id,
                "evidence_ref": event.evidence_ref,
                "event_payload": expected_payload,
            }
            if _sha256(base) != event.event_sha256:
                raise ValueError("reviewer key lifecycle event digest mismatch")
            previous_digest = event.event_sha256
            previous_at = event_at
        return status

    async def register_reviewer_key(
        self, *, principal_id: str, key_version: str, public_key_b64: str,
        roles: tuple[str, ...], valid_from: datetime, valid_until: datetime | None,
        actor_principal_id: str, evidence_ref: str, event_id: str,
        registered_at: datetime | None = None,
    ) -> dict[str, Any]:
        now = _utc(registered_at or datetime.now(UTC), "registered_at")
        if not isinstance(actor_principal_id, str) or not actor_principal_id.strip() or len(actor_principal_id.strip()) > 120:
            raise ValueError("actor_principal_id is invalid")
        if not isinstance(evidence_ref, str) or not evidence_ref.strip() or len(evidence_ref.strip()) > 512:
            raise ValueError("evidence_ref is invalid")
        candidate = ReviewerPublicKey(
            principal_id=principal_id, public_key_b64=public_key_b64,
            key_version=key_version, roles=roles, status="suspended",
            valid_from=valid_from, valid_until=valid_until,
        )
        async with self.sessions() as session:
            async with session.begin():
                existing = await session.scalar(
                    select(BtcPolicyReviewerKey).where(
                        BtcPolicyReviewerKey.principal_id == principal_id,
                        BtcPolicyReviewerKey.key_version == key_version,
                    ).with_for_update()
                )
                if existing is not None:
                    raise ValueError("reviewer key version is already registered")
                key = BtcPolicyReviewerKey(
                    principal_id=principal_id, key_version=key_version,
                    public_key_b64=public_key_b64, key_fingerprint=candidate.fingerprint,
                    roles=list(candidate.roles), valid_from=candidate.valid_from,
                    valid_until=candidate.valid_until, registered_at=now,
                    registered_by=actor_principal_id.strip(),
                )
                session.add(key)
                await session.flush()
                payload = {
                    "previous_event_sha256": None,
                    "key_record_sha256": _sha256(_key_record_payload(key)),
                }
                event = BtcPolicyReviewerKeyEvent(
                    event_id=event_id, principal_id=principal_id, key_version=key_version,
                    event_type="registered", event_at=now,
                    actor_principal_id=actor_principal_id.strip(),
                    evidence_ref=evidence_ref.strip(), event_payload=payload,
                    event_sha256=_sha256({
                        "event_id": event_id, "principal_id": principal_id,
                        "key_version": key_version, "event_type": "registered",
                        "event_at": now.isoformat(),
                        "actor_principal_id": actor_principal_id.strip(),
                        "evidence_ref": evidence_ref.strip(), "event_payload": payload,
                    }),
                )
                session.add(event)
                await session.flush()
        return {"principal_id": principal_id, "key_version": key_version, "fingerprint": candidate.fingerprint, "status": "pending"}

    async def append_key_event(
        self, *, principal_id: str, key_version: str, event_type: str,
        actor_principal_id: str, evidence_ref: str, event_id: str,
        event_at: datetime | None = None,
    ) -> dict[str, Any]:
        if event_type not in {"activated", "suspended", "revoked"}:
            raise ValueError("unsupported reviewer key lifecycle event")
        when = _utc(event_at or datetime.now(UTC), "event_at")
        if not isinstance(actor_principal_id, str) or not actor_principal_id.strip() or len(actor_principal_id.strip()) > 120:
            raise ValueError("actor_principal_id is invalid")
        if not isinstance(evidence_ref, str) or not evidence_ref.strip() or len(evidence_ref.strip()) > 512:
            raise ValueError("evidence_ref is invalid")
        async with self.sessions() as session:
            async with session.begin():
                key = await session.scalar(
                    select(BtcPolicyReviewerKey).where(
                        BtcPolicyReviewerKey.principal_id == principal_id,
                        BtcPolicyReviewerKey.key_version == key_version,
                    ).with_for_update()
                )
                if key is None:
                    raise ValueError("reviewer key is not registered")
                events = await self._events(session, principal_id, key_version)
                status = self._derive_status(events, key)
                if event_type not in self._TRANSITIONS or status not in self._TRANSITIONS[event_type]:
                    raise ValueError("reviewer key lifecycle transition is invalid")
                if events and when < _stored_utc(events[-1].event_at, "event_at"):
                    raise ValueError("reviewer key lifecycle event time cannot move backwards")
                previous_digest = events[-1].event_sha256 if events else None
                payload = {"previous_event_sha256": previous_digest}
                actor = actor_principal_id.strip()
                evidence = evidence_ref.strip()
                base = {
                    "event_id": event_id, "principal_id": principal_id,
                    "key_version": key_version, "event_type": event_type,
                    "event_at": when.isoformat(), "actor_principal_id": actor,
                    "evidence_ref": evidence, "event_payload": payload,
                }
                session.add(BtcPolicyReviewerKeyEvent(
                    event_id=event_id, principal_id=principal_id,
                    key_version=key_version, event_type=event_type,
                    event_at=when, actor_principal_id=actor,
                    evidence_ref=evidence, event_payload=payload,
                    event_sha256=_sha256(base),
                ))
                await session.flush()
                new_status = self._STATUS[event_type]
        return {"principal_id": principal_id, "key_version": key_version, "status": new_status}

    @classmethod
    async def persist_approval_in_session(
        cls, session: Any, *, policy: BtcQuorumRiskPolicy,
        approval: SignedPolicyApproval, deployment_environment: str,
        verified_at: datetime | None = None,
    ) -> dict[str, Any]:
        if not isinstance(approval, SignedPolicyApproval):
            raise TypeError("approval must be a SignedPolicyApproval")
        if (
            not isinstance(deployment_environment, str)
            or not deployment_environment
            or deployment_environment != deployment_environment.strip()
            or len(deployment_environment) > 120
        ):
            raise ValueError("deployment_environment is invalid")
        now = _utc(verified_at or datetime.now(UTC), "verified_at")
        snapshot = await session.scalar(
            select(BtcQuorumRiskPolicySnapshot).where(
                BtcQuorumRiskPolicySnapshot.policy_id == policy.policy_id,
                BtcQuorumRiskPolicySnapshot.policy_version == policy.policy_version,
            ).with_for_update()
        )
        if snapshot is None or snapshot.policy_sha256 != policy.sha256:
            raise ValueError("approval policy snapshot is missing or does not match")
        persisted_policy = verify_policy_payload(snapshot.policy_payload, snapshot.policy_sha256)
        if persisted_policy != policy:
            raise ValueError("approval policy snapshot content mismatch")
        payload = dict(approval.payload)
        principal_id = payload.get("reviewer_principal_id")
        key_version = payload.get("reviewer_key_version")
        key = await session.scalar(
            select(BtcPolicyReviewerKey).where(
                BtcPolicyReviewerKey.principal_id == principal_id,
                BtcPolicyReviewerKey.key_version == key_version,
            ).with_for_update()
        )
        if key is None:
            raise ValueError("approval reviewer key is not registered")
        events = await cls._events(session, principal_id, key_version)
        status = cls._derive_status(events, key)
        issued_at = _utc(
            datetime.fromisoformat(payload["issued_at"]), "approval issued_at"
        )
        if status != "active" or not cls._active_at(events, issued_at):
            raise ValueError("reviewer key was not active when approval was issued")
        reviewer = ReviewerPublicKey(
            principal_id=key.principal_id, public_key_b64=key.public_key_b64,
            key_version=key.key_version, roles=tuple(key.roles), status=status,
            valid_from=_stored_utc(key.valid_from, "valid_from"),
            valid_until=_stored_utc(key.valid_until, "valid_until") if key.valid_until is not None else None,
        )
        result = verify_signed_policy_approval(
            policy=policy, reviewer_key=reviewer, approval=approval,
            deployment_environment=deployment_environment, now=now,
        )
        row = BtcPolicyApprovalDecision(
            decision_id=payload["decision_id"], nonce=payload["nonce"],
            policy_id=policy.policy_id, policy_version=policy.policy_version,
            policy_sha256=policy.sha256, policy_scope=policy.policy_scope,
            principal_id=reviewer.principal_id, key_version=reviewer.key_version,
            key_fingerprint=reviewer.fingerprint, decision=payload["decision"],
            deployment_environment=deployment_environment,
            issued_at=datetime.fromisoformat(payload["issued_at"]),
            expires_at=datetime.fromisoformat(payload["expires_at"]),
            canonical_payload=payload, signature_b64=approval.signature_b64,
            verified_at=now, verification_result=result,
        )
        session.add(row)
        await session.flush()
        return result

    @classmethod
    async def verify_approval_in_session(
        cls, session: Any, *, policy: BtcQuorumRiskPolicy,
        deployment_environment: str, now: datetime | None = None,
    ) -> dict[str, Any] | None:
        decision = await session.scalar(
            select(BtcPolicyApprovalDecision).where(
                BtcPolicyApprovalDecision.policy_id == policy.policy_id,
                BtcPolicyApprovalDecision.policy_version == policy.policy_version,
                BtcPolicyApprovalDecision.policy_sha256 == policy.sha256,
                BtcPolicyApprovalDecision.decision == "approve",
                BtcPolicyApprovalDecision.deployment_environment == deployment_environment,
            ).with_for_update()
        )
        if decision is None:
            return None
        payload = decision.canonical_payload
        if (
            not isinstance(payload, dict)
            or payload.get("decision_id") != decision.decision_id
            or payload.get("nonce") != decision.nonce
            or payload.get("policy_id") != decision.policy_id
            or payload.get("policy_version") != decision.policy_version
            or payload.get("policy_sha256") != decision.policy_sha256
            or payload.get("policy_scope") != decision.policy_scope
            or payload.get("reviewer_principal_id") != decision.principal_id
            or payload.get("reviewer_key_version") != decision.key_version
            or payload.get("reviewer_key_fingerprint") != decision.key_fingerprint
            or payload.get("decision") != decision.decision
            or payload.get("deployment_environment") != decision.deployment_environment
            or payload.get("issued_at") != _stored_utc(decision.issued_at, "issued_at").isoformat()
            or payload.get("expires_at") != _stored_utc(decision.expires_at, "expires_at").isoformat()
        ):
            return None
        key = await session.scalar(
            select(BtcPolicyReviewerKey).where(
                BtcPolicyReviewerKey.principal_id == decision.principal_id,
                BtcPolicyReviewerKey.key_version == decision.key_version,
            ).with_for_update()
        )
        if key is None:
            return None
        events = await cls._events(session, key.principal_id, key.key_version)
        try:
            status = cls._derive_status(events, key)
            issued_at = datetime.fromisoformat(payload["issued_at"])
            if status != "active" or not cls._active_at(events, issued_at):
                return None
            reviewer = ReviewerPublicKey(
                principal_id=key.principal_id, public_key_b64=key.public_key_b64,
                key_version=key.key_version, roles=tuple(key.roles), status=status,
                valid_from=_stored_utc(key.valid_from, "valid_from"),
                valid_until=_stored_utc(key.valid_until, "valid_until") if key.valid_until is not None else None,
            )
            approval = SignedPolicyApproval(
                payload=decision.canonical_payload, signature_b64=decision.signature_b64,
            )
            result = verify_signed_policy_approval(
                policy=policy, reviewer_key=reviewer, approval=approval,
                deployment_environment=deployment_environment,
                # The signed approval is checked at its original persisted
                # verification time; its short submission window is not a
                # recurring policy-expiry timer. Current revocation is checked
                # independently above.
                now=_stored_utc(decision.verified_at, "verified_at"),
            )
        except (TypeError, ValueError):
            return None
        if result != decision.verification_result:
            return None
        return result

    async def verify_policy_approval(
        self, *, policy_id: str, policy_version: int, policy_sha256: str,
        now: datetime | None = None,
    ) -> dict[str, Any] | None:
        async with self.sessions() as session:
            row = await session.scalar(select(BtcQuorumRiskPolicySnapshot).where(
                BtcQuorumRiskPolicySnapshot.policy_id == policy_id,
                BtcQuorumRiskPolicySnapshot.policy_version == policy_version,
            ))
            if row is None or row.policy_sha256 != policy_sha256:
                return None
            try:
                policy = verify_policy_payload(row.policy_payload, row.policy_sha256)
            except ValueError:
                return None
            return await self.verify_approval_in_session(
                session, policy=policy, deployment_environment=self.deployment_environment,
                now=now,
            )
