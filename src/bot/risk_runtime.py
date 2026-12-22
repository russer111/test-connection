"""Fail-closed runtime adapter for evaluating and persisting paper risk decisions.

This module records decisions; it does not place, cancel, or route orders.
A caller must treat a non-permitted decision as a hard block on new simulated entries.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Iterable

from bot.market_data_quality import MarketDataQualityReport
from bot.models import MarketObservation
from bot.paper_intent import fingerprint_paper_intent, paper_intent_matches_market
from bot.risk_integration import IntegratedRiskReport, evaluate_equity_risk
from bot.risk_policy import RiskDecision, RiskProfile, RiskState
from bot.storage import MarketStore
from bot.strategy_performance import EquityPoint


@dataclass(frozen=True, slots=True)
class RiskRuntimeResult:
    """Risk report plus explicit proof of whether its audit event was persisted."""

    report: IntegratedRiskReport
    audit_persisted: bool
    audit_event_id: int | None
    audit_error: str | None
    event_key: str
    strategy_id: str
    market_data_evidence: MarketDataQualityReport | None = None
    intent_fingerprint: str | None = None
    intent_payload: dict | None = None


def _safe_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        numeric = float(value)
    except (OverflowError, ValueError):
        return None
    return numeric if math.isfinite(numeric) else None


def _safe_boolean(value: object) -> bool | None:
    return value if type(value) is bool else None


async def evaluate_and_record_risk_decision(
    *,
    store: MarketStore,
    event_key: str,
    strategy_id: str,
    profile_version: str,
    profile: RiskProfile | None,
    observations: Iterable[EquityPoint],
    daily_loss_pct: float,
    max_asset_exposure_pct: float,
    market_data_evidence: MarketDataQualityReport | None,
    market_observation: MarketObservation | None,
    risk_gateway_healthy: bool,
    accounting_reconciled: bool,
    intent_fingerprint: str | None = None,
    intent_payload: dict | None = None,
) -> RiskRuntimeResult:
    """Evaluate one paper-risk snapshot and durably journal its decision.

    Journal health is probed before policy evaluation. If the read probe fails,
    the policy receives an unhealthy journal signal and returns BLOCKED. If the
    subsequent append fails, a previously permissive decision is downgraded to
    BLOCKED before it is returned to the caller. No order execution is performed.
    """
    normalized_key = str(event_key or "").strip()
    normalized_strategy = str(strategy_id or "").strip()
    normalized_version = str(profile_version or "").strip()
    if not normalized_key or len(normalized_key) > 64:
        raise ValueError("event_key must contain 1 to 64 characters")
    if not normalized_strategy or len(normalized_strategy) > 80:
        raise ValueError("strategy_id must contain 1 to 80 characters")
    if not normalized_version or len(normalized_version) > 40:
        raise ValueError("profile_version must contain 1 to 40 characters")
    normalized_fingerprint = (
        str(intent_fingerprint).strip() if intent_fingerprint is not None else None
    )
    if normalized_fingerprint is not None and (
        len(normalized_fingerprint) != 64
        or any(char not in "0123456789abcdef" for char in normalized_fingerprint)
    ):
        raise ValueError("intent_fingerprint must be a lowercase SHA-256 hex digest")
    if (normalized_fingerprint is None) != (intent_payload is None):
        raise ValueError("intent fingerprint and canonical payload must be supplied together")
    normalized_intent_payload = None
    if intent_payload is not None:
        if not isinstance(intent_payload, dict):
            raise ValueError("intent_payload must be an object")
        normalized_intent_payload = dict(intent_payload)
        if fingerprint_paper_intent(normalized_intent_payload) != normalized_fingerprint:
            raise ValueError("intent fingerprint does not match canonical payload")
        if (
            normalized_intent_payload.get("strategy") != normalized_strategy
            or normalized_intent_payload.get("risk_event_key") != normalized_key
        ):
            raise ValueError("intent payload identity does not match risk event")
        if not paper_intent_matches_market(normalized_intent_payload, market_observation):
            raise ValueError("intent market snapshot does not match risk-evaluated market observation")

    journal_healthy = True
    journal_probe_error: str | None = None
    try:
        await store.get_risk_events(limit=1)
    except Exception as exc:  # database outages must never be treated as healthy
        journal_healthy = False
        journal_probe_error = f"journal_preflight_failed:{type(exc).__name__}"

    market_data_binding_valid = (
        isinstance(market_data_evidence, MarketDataQualityReport)
        and market_data_evidence.is_healthy is True
        and market_data_evidence.is_bound_to(market_observation)
    )
    market_data_fresh = market_data_binding_valid
    market_data_evidence_payload = (
        market_data_evidence.to_payload()
        if isinstance(market_data_evidence, MarketDataQualityReport)
        else {
            "status": "blocked",
            "reasons": ["market_data_evidence_missing_or_invalid"],
            "execution_authorized": False,
        }
    )
    if isinstance(market_data_evidence, MarketDataQualityReport) and not market_data_binding_valid:
        market_data_evidence_payload = {
            **market_data_evidence_payload,
            "status": "blocked",
            "reasons": list(dict.fromkeys([
                *market_data_evidence_payload.get("reasons", []),
                "market_observation_evidence_mismatch",
            ])),
            "execution_authorized": False,
        }
    report = evaluate_equity_risk(
        profile=profile,
        observations=observations,
        daily_loss_pct=daily_loss_pct,
        max_asset_exposure_pct=max_asset_exposure_pct,
        market_data_fresh=market_data_fresh,
        risk_gateway_healthy=risk_gateway_healthy,
        event_journal_healthy=journal_healthy,
        accounting_reconciled=accounting_reconciled,
    )
    decision = report.decision
    profile_payload = None
    if isinstance(profile, RiskProfile):
        profile_payload = {
            "defensive_drawdown_pct": _safe_number(profile.defensive_drawdown_pct),
            "protect_drawdown_pct": _safe_number(profile.protect_drawdown_pct),
            "emergency_drawdown_pct": _safe_number(profile.emergency_drawdown_pct),
            "max_daily_loss_pct": _safe_number(profile.max_daily_loss_pct),
            "max_asset_exposure_pct": _safe_number(profile.max_asset_exposure_pct),
        }
    payload = {
        "schema_version": 1,
        "strategy_id": normalized_strategy,
        "intent_fingerprint": normalized_fingerprint,
        "intent_payload": normalized_intent_payload,
        "decision": {
            "state": decision.state.value,
            "reasons": list(decision.reasons),
            "allow_new_simulated_entries": decision.allow_new_simulated_entries,
            "stop_strategy": decision.stop_strategy,
            "require_human_review": decision.require_human_review,
        },
        "metrics": {
            "current_drawdown_pct": _safe_number(report.current_drawdown_pct),
            "max_drawdown_pct": _safe_number(report.max_drawdown_pct),
            "daily_loss_pct": _safe_number(daily_loss_pct),
            "max_asset_exposure_pct": _safe_number(max_asset_exposure_pct),
            "observation_count": report.observation_count,
            "accounting_reconciled": report.accounting_reconciled,
        },
        "health": {
            "market_data_fresh": _safe_boolean(market_data_fresh),
            "market_data_evidence": market_data_evidence_payload,
            "market_observation_binding_valid": market_data_binding_valid,
            "risk_gateway_healthy": _safe_boolean(risk_gateway_healthy),
            "event_journal_healthy": journal_healthy,
            "accounting_reconciled": _safe_boolean(accounting_reconciled),
        },
        "risk_profile": profile_payload,
    }

    try:
        event_id = await store.record_risk_event(
            event_key=normalized_key,
            state=decision.state.value,
            profile_version=normalized_version,
            payload=payload,
        )
        if isinstance(event_id, bool) or not isinstance(event_id, int) or event_id <= 0:
            raise RuntimeError("risk event store returned an invalid event identifier")
    except Exception as exc:  # persistence failure downgrades even a NORMAL decision
        blocked = RiskDecision(
            state=RiskState.BLOCKED,
            reasons=(*decision.reasons, "risk_event_persistence_failed"),
            allow_new_simulated_entries=False,
            stop_strategy=True,
            require_human_review=True,
        )
        report = IntegratedRiskReport(
            decision=blocked,
            current_drawdown_pct=report.current_drawdown_pct,
            max_drawdown_pct=report.max_drawdown_pct,
            observation_count=report.observation_count,
            accounting_reconciled=report.accounting_reconciled,
        )
        return RiskRuntimeResult(
            report=report,
            audit_persisted=False,
            audit_event_id=None,
            audit_error=f"risk_event_persistence_failed:{type(exc).__name__}",
            event_key=normalized_key,
            strategy_id=normalized_strategy,
            market_data_evidence=market_data_evidence if isinstance(market_data_evidence, MarketDataQualityReport) else None,
            intent_fingerprint=normalized_fingerprint,
            intent_payload=normalized_intent_payload,
        )

    return RiskRuntimeResult(
        report=report,
        audit_persisted=True,
        audit_event_id=event_id,
        audit_error=journal_probe_error,
        event_key=normalized_key,
        strategy_id=normalized_strategy,
        market_data_evidence=market_data_evidence if isinstance(market_data_evidence, MarketDataQualityReport) else None,
        intent_fingerprint=normalized_fingerprint,
        intent_payload=normalized_intent_payload,
    )
