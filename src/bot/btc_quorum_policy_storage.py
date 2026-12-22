"""Append-only persistence and transactional pins for BTC quorum risk policies."""
from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint, DateTime, ForeignKeyConstraint, Integer, JSON, String,
    UniqueConstraint, select,
)
from sqlalchemy.orm import Mapped, mapped_column

from bot.storage import Base
from bot.btc_policy_approval import SignedPolicyApproval
from bot.btc_quorum_policy import BtcQuorumRiskPolicy, verify_policy_payload


def _deployment_environment(explicit: str | None = None) -> str | None:
    value = explicit if explicit is not None else os.getenv("BTC_POLICY_DEPLOYMENT_ENV", "")
    if (
        not isinstance(value, str) or not value
        or value != value.strip() or len(value) > 120
    ):
        return None
    return value


def _digest(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


class BtcQuorumRiskPolicySnapshot(Base):
    __tablename__ = "btc_quorum_risk_policy_snapshots"
    __table_args__ = (
        UniqueConstraint("policy_id", "policy_version", name="uq_btc_risk_policy_identity"),
        CheckConstraint("policy_version >= 1", name="ck_btc_risk_policy_positive_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    policy_id: Mapped[str] = mapped_column(String(120), nullable=False)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    policy_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    policy_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    persisted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    persisted_by: Mapped[str] = mapped_column(String(120), nullable=False)


class BtcQuorumRiskPolicyPin(Base):
    __tablename__ = "btc_quorum_risk_policy_pins"
    __table_args__ = (
        ForeignKeyConstraint(
            ["snapshot_key"], ["paper_portfolio_valuation_snapshots.snapshot_key"],
            ondelete="RESTRICT", name="fk_btc_risk_policy_pin_valuation",
        ),
        ForeignKeyConstraint(
            ["policy_id", "policy_version"],
            ["btc_quorum_risk_policy_snapshots.policy_id",
             "btc_quorum_risk_policy_snapshots.policy_version"],
            ondelete="RESTRICT", name="fk_btc_risk_policy_pin_snapshot",
        ),
        UniqueConstraint("snapshot_key", name="uq_btc_risk_policy_pin_snapshot"),
        CheckConstraint("policy_version >= 1", name="ck_btc_risk_policy_pin_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    snapshot_key: Mapped[str] = mapped_column(String(64), nullable=False)
    policy_id: Mapped[str] = mapped_column(String(120), nullable=False)
    policy_version: Mapped[int] = mapped_column(Integer, nullable=False)
    policy_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    pin_payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    pin_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    pinned_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


def _pin_payload(
    *, snapshot_key: str, policy_id: str, policy_version: int, policy_sha256: str,
) -> dict[str, Any]:
    return {
        "snapshot_key": snapshot_key,
        "policy_id": policy_id,
        "policy_version": policy_version,
        "policy_sha256": policy_sha256,
    }


class BtcQuorumRiskPolicyStore:
    """Persist immutable policies and verify/pin them inside valuation transactions."""

    def __init__(self, sessions: Any, *, deployment_environment: str | None = None):
        self.sessions = sessions
        self.deployment_environment = _deployment_environment(deployment_environment)

    async def persist_policy(
        self, policy: BtcQuorumRiskPolicy, *, persisted_by: str,
        persisted_at: datetime | None = None,
        approval: SignedPolicyApproval | None = None,
        deployment_environment: str | None = None,
    ) -> dict[str, Any]:
        if not isinstance(policy, BtcQuorumRiskPolicy):
            raise TypeError("policy must be a BtcQuorumRiskPolicy")
        if (
            not isinstance(persisted_by, str) or not persisted_by.strip()
            or len(persisted_by.strip()) > 120
        ):
            raise ValueError("persisted_by must contain 1 to 120 characters")
        now = persisted_at or datetime.now(UTC)
        if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("persisted_at must be timezone-aware")
        if approval is not None and not isinstance(approval, SignedPolicyApproval):
            raise TypeError("approval must be a SignedPolicyApproval")
        environment = _deployment_environment(
            deployment_environment if deployment_environment is not None else self.deployment_environment
        )
        if policy.approved_for_production and (approval is None or environment is None):
            raise ValueError("production-approved BTC policy requires a signed approval and deployment environment")
        if approval is not None and not policy.approved_for_production:
            raise ValueError("signed production approval cannot be attached to a non-production-approved policy")
        payload = policy.payload()
        verified = verify_policy_payload(payload, policy.sha256)
        if verified != policy:
            raise ValueError("BTC risk policy canonical verification failed")
        async with self.sessions() as session:
            async with session.begin():
                existing = await session.scalar(select(BtcQuorumRiskPolicySnapshot).where(
                    BtcQuorumRiskPolicySnapshot.policy_id == policy.policy_id,
                    BtcQuorumRiskPolicySnapshot.policy_version == policy.policy_version,
                ).with_for_update())
                if existing is not None:
                    if (
                        existing.policy_sha256 != policy.sha256
                        or existing.policy_payload != payload
                    ):
                        raise ValueError("BTC risk policy version already exists with different content")
                    if policy.approved_for_production:
                        from bot.btc_policy_approval_storage import BtcPolicyApprovalRegistry

                        persisted_approval = await BtcPolicyApprovalRegistry.verify_approval_in_session(
                            session, policy=policy, deployment_environment=environment,
                        )
                        if (
                            persisted_approval is None
                            or approval is None
                            or persisted_approval["decision_id"] != approval.payload.get("decision_id")
                        ):
                            raise ValueError("existing production policy approval does not match the replay")
                    return {
                        "policy_id": policy.policy_id, "policy_version": policy.policy_version,
                        "policy_sha256": policy.sha256, "replayed": True,
                    }
                collision = await session.scalar(select(BtcQuorumRiskPolicySnapshot).where(
                    BtcQuorumRiskPolicySnapshot.policy_sha256 == policy.sha256,
                ))
                if collision is not None:
                    raise ValueError("BTC risk policy digest is assigned to another policy version")
                session.add(BtcQuorumRiskPolicySnapshot(
                    policy_id=policy.policy_id, policy_version=policy.policy_version,
                    policy_sha256=policy.sha256, policy_payload=payload,
                    persisted_at=now.astimezone(UTC), persisted_by=persisted_by.strip(),
                ))
                await session.flush()
                if policy.approved_for_production:
                    from bot.btc_policy_approval_storage import BtcPolicyApprovalRegistry

                    await BtcPolicyApprovalRegistry.persist_approval_in_session(
                        session, policy=policy, approval=approval,
                        deployment_environment=environment,
                        verified_at=now.astimezone(UTC),
                    )
        return {
            "policy_id": policy.policy_id, "policy_version": policy.policy_version,
            "policy_sha256": policy.sha256, "replayed": False,
        }

    async def verify_policy(
        self, *, policy_id: str, policy_version: int, policy_sha256: str,
        require_production: bool = True,
        deployment_environment: str | None = None,
    ) -> BtcQuorumRiskPolicy | None:
        async with self.sessions() as session:
            return await self.verify_policy_in_session(
                session, policy_id=policy_id, policy_version=policy_version,
                policy_sha256=policy_sha256, require_production=require_production,
                deployment_environment=(
                    deployment_environment
                    if deployment_environment is not None
                    else self.deployment_environment
                ),
            )

    @staticmethod
    async def verify_policy_in_session(
        session: Any, *, policy_id: str, policy_version: int, policy_sha256: str,
        require_production: bool = True,
        deployment_environment: str | None = None,
    ) -> BtcQuorumRiskPolicy | None:
        if (
            not isinstance(policy_id, str) or not policy_id
            or type(policy_version) is not int or policy_version < 1
            or not isinstance(policy_sha256, str) or len(policy_sha256) != 64
        ):
            return None
        row = await session.scalar(select(BtcQuorumRiskPolicySnapshot).where(
            BtcQuorumRiskPolicySnapshot.policy_id == policy_id,
            BtcQuorumRiskPolicySnapshot.policy_version == policy_version,
        ).with_for_update())
        if row is None or row.policy_sha256 != policy_sha256:
            return None
        try:
            policy = verify_policy_payload(row.policy_payload, row.policy_sha256)
        except ValueError:
            return None
        if policy.policy_id != policy_id or policy.policy_version != policy_version:
            return None
        if require_production:
            environment = _deployment_environment(deployment_environment)
            if not policy.approved_for_production or environment is None:
                return None
            from bot.btc_policy_approval_storage import BtcPolicyApprovalRegistry

            if await BtcPolicyApprovalRegistry.verify_approval_in_session(
                session, policy=policy, deployment_environment=environment,
            ) is None:
                return None
        return policy

    @staticmethod
    async def pin_policy_in_session(
        session: Any, *, snapshot_key: str, policy_id: str, policy_version: int,
        policy_sha256: str, pinned_at: datetime | None = None,
        deployment_environment: str | None = None,
    ) -> dict[str, Any] | None:
        if not isinstance(snapshot_key, str) or not snapshot_key or len(snapshot_key) > 64:
            return None
        policy = await BtcQuorumRiskPolicyStore.verify_policy_in_session(
            session, policy_id=policy_id, policy_version=policy_version,
            policy_sha256=policy_sha256, require_production=True,
            deployment_environment=deployment_environment,
        )
        if policy is None:
            return None
        data = _pin_payload(
            snapshot_key=snapshot_key, policy_id=policy_id,
            policy_version=policy_version, policy_sha256=policy_sha256,
        )
        digest = _digest(data)
        existing = await session.scalar(select(BtcQuorumRiskPolicyPin).where(
            BtcQuorumRiskPolicyPin.snapshot_key == snapshot_key,
        ).with_for_update())
        if existing is not None:
            if (
                existing.snapshot_key != snapshot_key
                or existing.policy_id != policy_id
                or existing.policy_version != policy_version
                or existing.policy_sha256 != policy_sha256
                or existing.pin_sha256 != digest
                or existing.pin_payload != data
            ):
                return None
            return {"pin_sha256": digest, **data}
        now = pinned_at or datetime.now(UTC)
        if now.tzinfo is None or now.utcoffset() is None:
            return None
        session.add(BtcQuorumRiskPolicyPin(
            **data, pin_payload=data, pin_sha256=digest, pinned_at=now.astimezone(UTC),
        ))
        await session.flush()
        return {"pin_sha256": digest, **data}

    @staticmethod
    async def verify_policy_pin_in_session(
        session: Any, *, snapshot_key: str, expected_policy_id: str,
        expected_policy_version: int, expected_policy_sha256: str,
        deployment_environment: str | None = None,
    ) -> dict[str, Any] | None:
        row = await session.scalar(select(BtcQuorumRiskPolicyPin).where(
            BtcQuorumRiskPolicyPin.snapshot_key == snapshot_key,
        ).with_for_update())
        if row is None:
            return None
        expected = _pin_payload(
            snapshot_key=snapshot_key, policy_id=expected_policy_id,
            policy_version=expected_policy_version, policy_sha256=expected_policy_sha256,
        )
        if (
            row.snapshot_key != snapshot_key
            or row.policy_id != expected_policy_id
            or row.policy_version != expected_policy_version
            or row.policy_sha256 != expected_policy_sha256
            or row.pin_payload != expected
            or row.pin_sha256 != _digest(expected)
        ):
            return None
        policy = await BtcQuorumRiskPolicyStore.verify_policy_in_session(
            session, policy_id=expected_policy_id,
            policy_version=expected_policy_version,
            policy_sha256=expected_policy_sha256, require_production=True,
            deployment_environment=deployment_environment,
        )
        if policy is None:
            return None
        return {"pin_sha256": row.pin_sha256, **expected}
