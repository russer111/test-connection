"""Orchestrate one strategy intent through persisted risk and paper accounting only.

This controller has no exchange client, credentials, signing capability, or live-order path.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Protocol, Sequence

from bot.models import MarketObservation, Side, TradeProposal
from bot.market_data_quality import MarketDataQualityReport
from bot.paper import PaperBroker, PaperFill, PaperOrderRejected
from bot.paper_ledger import simulate_and_record_paper_fill
from bot.paper_intent import build_paper_intent_payload, fingerprint_paper_intent
from bot.paper_reconciliation import reconcile_paper_portfolio
from bot.risk_policy import RiskProfile
from bot.risk_runtime import RiskRuntimeResult, evaluate_and_record_risk_decision
from bot.storage import MarketStore
from bot.strategy_performance import EquityPoint


class PaperStrategyAdapter(Protocol):
    """Minimal engine-owned proposal interface; implementations cannot execute orders."""

    strategy_id: str

    def propose(
        self, market: MarketObservation, *, intent_key: str
    ) -> TradeProposal | None:
        """Return at most one proposal for this observation and unique intent key."""


@dataclass(frozen=True, slots=True)
class PaperRiskContext:
    """Explicit, caller-supplied portfolio evidence required for each intent."""

    profile: RiskProfile | None
    profile_version: str
    equity_observations: Sequence[EquityPoint]
    daily_loss_pct: float
    max_asset_exposure_pct: float
    market_data_quality: MarketDataQualityReport | None
    risk_gateway_healthy: bool
    accounting_reconciled: bool


@dataclass(frozen=True, slots=True)
class PaperExecutionResult:
    status: str
    intent_key: str
    strategy_id: str
    risk: RiskRuntimeResult | None
    fill: PaperFill | None
    rejection_reasons: tuple[str, ...] = ()


class DeterministicMockPaperEngine:
    """A fixed-size test adapter; it emits intents and never performs execution."""

    def __init__(
        self,
        *,
        strategy_id: str,
        quantity: Decimal,
        estimated_fee: Decimal = Decimal("0"),
        estimated_slippage_bps: Decimal = Decimal("0"),
        side: Side = Side.BUY,
    ) -> None:
        self.strategy_id = strategy_id
        self.quantity = quantity
        self.estimated_fee = estimated_fee
        self.estimated_slippage_bps = estimated_slippage_bps
        self.side = side

    def propose(
        self, market: MarketObservation, *, intent_key: str
    ) -> TradeProposal:
        if market.bid is None or market.ask is None:
            raise ValueError("mock engine requires a complete bid/ask observation")
        if market.bid <= 0 or market.ask < market.bid:
            raise ValueError("mock engine received an invalid market observation")
        price = market.last or (market.bid + market.ask) / Decimal("2")
        return TradeProposal(
            strategy=self.strategy_id,
            venue=market.venue,
            symbol=market.symbol,
            side=self.side,
            quantity=self.quantity,
            reference_price=price,
            created_at=datetime.now(UTC),
            estimated_fee=self.estimated_fee,
            estimated_slippage_bps=self.estimated_slippage_bps,
            rationale="deterministic mock adapter; simulation only",
            risk_event_key=intent_key,
        )


def _intent_fingerprint(
    proposal: TradeProposal, market: MarketObservation, fill_event_key: str
) -> str:
    """Compatibility wrapper around the shared canonical intent implementation."""
    return fingerprint_paper_intent(
        build_paper_intent_payload(proposal, market, fill_event_key)
    )


class PaperExecutionController:
    """Run one proposal through risk audit, guarded broker and persistent paper ledger."""

    def __init__(
        self, store: MarketStore, broker: PaperBroker | None = None
    ) -> None:
        self.store = store
        self.broker = broker or PaperBroker()

    async def execute_once(
        self,
        *,
        adapter: PaperStrategyAdapter,
        market: MarketObservation,
        risk_context: PaperRiskContext,
        intent_key: str,
        fill_event_key: str,
    ) -> PaperExecutionResult:
        key = str(intent_key or "").strip()
        fill_key = str(fill_event_key or "").strip()
        strategy = str(getattr(adapter, "strategy_id", "") or "").strip()
        if not key or len(key) > 64 or not fill_key or len(fill_key) > 64:
            raise ValueError("intent_key and fill_event_key must contain 1 to 64 characters")
        if not strategy or len(strategy) > 80:
            raise ValueError("adapter strategy_id must contain 1 to 80 characters")

        try:
            proposal = adapter.propose(market, intent_key=key)
        except Exception as exc:
            return PaperExecutionResult(
                "rejected", key, strategy, None, None,
                (f"strategy_proposal_failed:{type(exc).__name__}",),
            )
        if proposal is None:
            return PaperExecutionResult("no_intent", key, strategy, None, None)
        if not isinstance(proposal, TradeProposal) or proposal.strategy != strategy:
            return PaperExecutionResult(
                "rejected", key, strategy, None, None,
                ("invalid_proposal_or_strategy_identity_mismatch",),
            )
        if proposal.risk_event_key != key:
            return PaperExecutionResult(
                "rejected", key, strategy, None, None,
                ("proposal_intent_key_mismatch",),
            )

        try:
            reconciliation = await reconcile_paper_portfolio(self.store, strategy)
            accounting_reconciled = (
                risk_context.accounting_reconciled is True
                and reconciliation.get("status") == "RECONCILED"
            )
            intent_payload = build_paper_intent_payload(proposal, market, fill_key)
            risk = await evaluate_and_record_risk_decision(
                store=self.store,
                event_key=key,
                strategy_id=strategy,
                profile_version=risk_context.profile_version,
                profile=risk_context.profile,
                observations=risk_context.equity_observations,
                daily_loss_pct=risk_context.daily_loss_pct,
                max_asset_exposure_pct=risk_context.max_asset_exposure_pct,
                market_data_evidence=risk_context.market_data_quality,
                market_observation=market,
                risk_gateway_healthy=risk_context.risk_gateway_healthy is True,
                accounting_reconciled=accounting_reconciled,
                intent_fingerprint=fingerprint_paper_intent(intent_payload),
                intent_payload=intent_payload,
            )
        except Exception as exc:
            return PaperExecutionResult(
                "rejected", key, strategy, None, None,
                (f"risk_evaluation_failed:{type(exc).__name__}",),
            )

        if risk.audit_persisted is not True:
            return PaperExecutionResult(
                "rejected", key, strategy, risk, None,
                ("risk_audit_not_persisted",),
            )
        if risk.report.decision.allow_new_simulated_entries is not True:
            return PaperExecutionResult(
                "rejected", key, strategy, risk, None,
                risk.report.decision.reasons or ("portfolio_risk_gate_blocked",),
            )

        try:
            fill = await simulate_and_record_paper_fill(
                store=self.store,
                broker=self.broker,
                proposal=proposal,
                market=market,
                risk_evaluation=risk,
                fill_event_key=fill_key,
            )
        except PaperOrderRejected as exc:
            return PaperExecutionResult(
                "rejected", key, strategy, risk, None, exc.reasons
            )
        except Exception as exc:
            return PaperExecutionResult(
                "rejected", key, strategy, risk, None,
                (f"paper_ledger_write_failed:{type(exc).__name__}",),
            )

        if fill.ledger_event_id is None:
            return PaperExecutionResult(
                "rejected", key, strategy, risk, None,
                ("paper_fill_not_persisted",),
            )
        return PaperExecutionResult("filled", key, strategy, risk, fill)
