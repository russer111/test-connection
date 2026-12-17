from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.protection import (
    CapitalProtectionEngine,
    ProtectionAction,
    ProtectionSnapshot,
)


def snapshot(**changes):
    values = {
        "observed_at": datetime.now(UTC),
        "btc_data_status": "healthy",
        "thorchain_data_status": "healthy",
        "collector_status": "healthy",
    }
    values.update(changes)
    return ProtectionSnapshot(**values)


def test_healthy_snapshot_allows_new_risk_but_never_authorizes_execution():
    decision = CapitalProtectionEngine().evaluate(snapshot())
    assert decision.action == ProtectionAction.ALLOW_NEW_RISK
    assert decision.new_risk_allowed is True
    assert decision.execution_authorized is False


@pytest.mark.parametrize(
    ("changes", "trigger"),
    [
        ({"btc_data_status": "stale"}, "btc_data_stale"),
        ({"thorchain_data_status": "unknown"}, "thorchain_data_unknown"),
        ({"collector_status": "degraded"}, "collector_degraded"),
        ({"btc_move_5m_pct": Decimal("3.5")}, "btc_5m_move_exceeded_pause_threshold"),
        ({"realized_volatility_1h_pct": Decimal("9")}, "realized_volatility_1h_exceeded_threshold"),
        ({"oracle_divergence_pct": Decimal("2.5")}, "oracle_divergence_requires_pause"),
    ],
)
def test_operational_and_market_faults_pause_new_risk(changes, trigger):
    decision = CapitalProtectionEngine().evaluate(snapshot(**changes))
    assert decision.action == ProtectionAction.PAUSE_NEW_RISK
    assert trigger in decision.triggers
    assert decision.new_risk_allowed is False
    assert decision.execution_authorized is False


@pytest.mark.parametrize(
    ("changes", "trigger"),
    [
        ({"btc_move_5m_pct": Decimal("-6")}, "btc_5m_move_requires_exposure_review"),
        ({"pool_liquidity_drop_1h_pct": Decimal("35")}, "pool_liquidity_drop_requires_exposure_review"),
        ({"stablecoin_depeg_pct": Decimal("1.2")}, "stablecoin_depeg_requires_review"),
        ({"exposure_pct_nav": Decimal("55")}, "portfolio_exposure_requires_review"),
    ],
)
def test_material_risk_requires_manual_exposure_review(changes, trigger):
    decision = CapitalProtectionEngine().evaluate(snapshot(**changes))
    assert decision.action == ProtectionAction.REDUCE_EXPOSURE_REVIEW
    assert trigger in decision.triggers
    assert decision.manual_review_required is True
    assert decision.execution_authorized is False


@pytest.mark.parametrize(
    "changes",
    [
        {"protocol_incident": True},
        {"stablecoin_depeg_pct": Decimal("5")},
        {"pool_liquidity_drop_1h_pct": Decimal("60")},
        {"oracle_divergence_pct": Decimal("10")},
    ],
)
def test_critical_fault_latches_global_kill_switch(changes):
    engine = CapitalProtectionEngine()
    decision = engine.evaluate(snapshot(**changes))
    assert decision.action == ProtectionAction.GLOBAL_KILL_SWITCH
    assert decision.kill_switch_latched is True
    assert decision.execution_authorized is False


def test_kill_switch_stays_latched_after_fault_disappears_until_manual_reset():
    engine = CapitalProtectionEngine()
    engine.evaluate(snapshot(protocol_incident=True))
    healthy = snapshot()
    decision = engine.evaluate(healthy)
    assert decision.action == ProtectionAction.GLOBAL_KILL_SWITCH
    with pytest.raises(PermissionError):
        engine.reset_kill_switch(manual_approval=False, snapshot=healthy)
    engine.reset_kill_switch(manual_approval=True, snapshot=healthy)
    assert engine.evaluate(healthy).action == ProtectionAction.ALLOW_NEW_RISK


def test_kill_switch_cannot_be_reset_while_critical_incident_is_active():
    engine = CapitalProtectionEngine()
    engine.evaluate(snapshot(protocol_incident=True))
    with pytest.raises(ValueError):
        engine.reset_kill_switch(manual_approval=True, snapshot=snapshot(protocol_incident=True))


def test_old_snapshot_pauses_new_risk():
    old = snapshot(observed_at=datetime.now(UTC) - timedelta(seconds=90))
    decision = CapitalProtectionEngine().evaluate(old)
    assert decision.action == ProtectionAction.PAUSE_NEW_RISK
    assert "risk_snapshot_stale_or_future_dated" in decision.triggers
