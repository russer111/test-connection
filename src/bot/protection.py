"""Deterministic, proposal-only capital protection rules.

This engine never executes trades or signs transactions. It only emits a
risk state and recommendations for a separate, human-reviewed workflow.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from enum import StrEnum


class ProtectionAction(StrEnum):
    ALLOW_NEW_RISK = "allow_new_risk"
    PAUSE_NEW_RISK = "pause_new_risk"
    REDUCE_EXPOSURE_REVIEW = "reduce_exposure_review"
    GLOBAL_KILL_SWITCH = "global_kill_switch"


@dataclass(frozen=True, slots=True)
class ProtectionThresholds:
    max_snapshot_age_seconds: int = 30
    pause_btc_move_5m_pct: Decimal = Decimal("3")
    review_btc_move_5m_pct: Decimal = Decimal("5")
    pause_realized_volatility_1h_pct: Decimal = Decimal("8")
    pause_pool_liquidity_drop_1h_pct: Decimal = Decimal("20")
    review_pool_liquidity_drop_1h_pct: Decimal = Decimal("30")
    kill_pool_liquidity_drop_1h_pct: Decimal = Decimal("60")
    review_stablecoin_depeg_pct: Decimal = Decimal("1")
    kill_stablecoin_depeg_pct: Decimal = Decimal("5")
    pause_oracle_divergence_pct: Decimal = Decimal("2")
    kill_oracle_divergence_pct: Decimal = Decimal("10")
    review_exposure_pct_nav: Decimal = Decimal("50")


@dataclass(frozen=True, slots=True)
class ProtectionSnapshot:
    observed_at: datetime
    btc_data_status: str
    thorchain_data_status: str
    collector_status: str
    btc_move_5m_pct: Decimal = Decimal("0")
    realized_volatility_1h_pct: Decimal = Decimal("0")
    pool_liquidity_drop_1h_pct: Decimal = Decimal("0")
    stablecoin_depeg_pct: Decimal = Decimal("0")
    oracle_divergence_pct: Decimal = Decimal("0")
    exposure_pct_nav: Decimal = Decimal("0")
    protocol_incident: bool = False


@dataclass(frozen=True, slots=True)
class ProtectionDecision:
    action: ProtectionAction
    triggers: tuple[str, ...]
    new_risk_allowed: bool
    manual_review_required: bool
    kill_switch_latched: bool
    execution_authorized: bool = False


class CapitalProtectionEngine:
    """Evaluate explicit thresholds and latch a global stop on critical faults."""

    def __init__(self, thresholds: ProtectionThresholds | None = None) -> None:
        self.thresholds = thresholds or ProtectionThresholds()
        self._kill_switch_latched = False

    @property
    def kill_switch_latched(self) -> bool:
        return self._kill_switch_latched

    def evaluate(
        self, snapshot: ProtectionSnapshot, now: datetime | None = None
    ) -> ProtectionDecision:
        current = now or datetime.now(UTC)
        observed = snapshot.observed_at
        if observed.tzinfo is None:
            observed = observed.replace(tzinfo=UTC)
        age = (current - observed).total_seconds()
        triggers: list[str] = []
        pause = False
        review = False
        critical = False

        if age < -1 or age > self.thresholds.max_snapshot_age_seconds:
            triggers.append("risk_snapshot_stale_or_future_dated")
            pause = True
        if snapshot.btc_data_status != "healthy":
            triggers.append(f"btc_data_{snapshot.btc_data_status}")
            pause = True
        if snapshot.thorchain_data_status != "healthy":
            triggers.append(f"thorchain_data_{snapshot.thorchain_data_status}")
            pause = True
        if snapshot.collector_status != "healthy":
            triggers.append(f"collector_{snapshot.collector_status}")
            pause = True

        if abs(snapshot.btc_move_5m_pct) >= self.thresholds.pause_btc_move_5m_pct:
            triggers.append("btc_5m_move_exceeded_pause_threshold")
            pause = True
        if abs(snapshot.btc_move_5m_pct) >= self.thresholds.review_btc_move_5m_pct:
            triggers.append("btc_5m_move_requires_exposure_review")
            review = True
        if snapshot.realized_volatility_1h_pct >= self.thresholds.pause_realized_volatility_1h_pct:
            triggers.append("realized_volatility_1h_exceeded_threshold")
            pause = True

        if snapshot.pool_liquidity_drop_1h_pct >= self.thresholds.pause_pool_liquidity_drop_1h_pct:
            triggers.append("pool_liquidity_drop_requires_pause")
            pause = True
        if snapshot.pool_liquidity_drop_1h_pct >= self.thresholds.review_pool_liquidity_drop_1h_pct:
            triggers.append("pool_liquidity_drop_requires_exposure_review")
            review = True
        if snapshot.pool_liquidity_drop_1h_pct >= self.thresholds.kill_pool_liquidity_drop_1h_pct:
            triggers.append("pool_liquidity_drop_critical")
            critical = True

        if snapshot.stablecoin_depeg_pct >= self.thresholds.review_stablecoin_depeg_pct:
            triggers.append("stablecoin_depeg_requires_review")
            review = True
        if snapshot.stablecoin_depeg_pct >= self.thresholds.kill_stablecoin_depeg_pct:
            triggers.append("stablecoin_depeg_critical")
            critical = True

        if snapshot.oracle_divergence_pct >= self.thresholds.pause_oracle_divergence_pct:
            triggers.append("oracle_divergence_requires_pause")
            pause = True
        if snapshot.oracle_divergence_pct >= self.thresholds.kill_oracle_divergence_pct:
            triggers.append("oracle_divergence_critical")
            critical = True

        if snapshot.exposure_pct_nav >= self.thresholds.review_exposure_pct_nav:
            triggers.append("portfolio_exposure_requires_review")
            review = True
        if snapshot.protocol_incident:
            triggers.append("protocol_incident_reported")
            critical = True

        if critical:
            self._kill_switch_latched = True

        if self._kill_switch_latched:
            action = ProtectionAction.GLOBAL_KILL_SWITCH
            pause = True
        elif review:
            action = ProtectionAction.REDUCE_EXPOSURE_REVIEW
        elif pause:
            action = ProtectionAction.PAUSE_NEW_RISK
        else:
            action = ProtectionAction.ALLOW_NEW_RISK

        return ProtectionDecision(
            action=action,
            triggers=tuple(triggers),
            new_risk_allowed=action == ProtectionAction.ALLOW_NEW_RISK,
            manual_review_required=action != ProtectionAction.ALLOW_NEW_RISK,
            kill_switch_latched=self._kill_switch_latched,
            execution_authorized=False,
        )

    def reset_kill_switch(
        self, *, manual_approval: bool, snapshot: ProtectionSnapshot
    ) -> None:
        """Require explicit human approval and absence of active critical triggers."""
        if not manual_approval:
            raise PermissionError("Manual approval is required to reset the kill switch.")
        if snapshot.protocol_incident:
            raise ValueError("Cannot reset while a protocol incident is active.")
        if snapshot.pool_liquidity_drop_1h_pct >= self.thresholds.kill_pool_liquidity_drop_1h_pct:
            raise ValueError("Cannot reset while pool liquidity remains at a critical level.")
        if snapshot.stablecoin_depeg_pct >= self.thresholds.kill_stablecoin_depeg_pct:
            raise ValueError("Cannot reset while stablecoin depeg remains critical.")
        if snapshot.oracle_divergence_pct >= self.thresholds.kill_oracle_divergence_pct:
            raise ValueError("Cannot reset while oracle divergence remains critical.")
        self._kill_switch_latched = False
