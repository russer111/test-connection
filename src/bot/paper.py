"""Guarded paper broker; never sends orders to an exchange."""
from dataclasses import dataclass
from decimal import Decimal, localcontext

from bot.models import MarketObservation, Side, TradeProposal
from bot.market_data_quality import MarketDataQualityReport
from bot.risk import RiskLimits, RiskManager
from bot.risk_policy import RiskDecision as PortfolioRiskDecision, RiskState
from bot.risk_runtime import RiskRuntimeResult
from bot.paper_intent import build_paper_intent_payload, fingerprint_paper_intent


class PaperOrderRejected(RuntimeError):
    """Raised when an audited portfolio decision or pre-trade gate rejects an intent."""

    def __init__(self, reasons: tuple[str, ...]) -> None:
        self.reasons = reasons
        super().__init__("Paper order rejected: " + ", ".join(reasons))


@dataclass(frozen=True, slots=True)
class PaperFill:
    proposal: TradeProposal
    notional: Decimal
    fee: Decimal
    risk_event_id: int
    risk_state: str
    ledger_event_id: int | None = None


class PaperBroker:
    """Simulate fills only after portfolio-level audit and market-level risk checks."""

    def __init__(self, risk_manager: RiskManager | None = None) -> None:
        self.risk_manager = risk_manager or RiskManager(RiskLimits())

    def simulate(
        self,
        proposal: TradeProposal,
        market: MarketObservation,
        risk_evaluation: RiskRuntimeResult,
    ) -> PaperFill:
        reasons: list[str] = []
        if not isinstance(proposal, TradeProposal):
            raise PaperOrderRejected(("invalid_trade_proposal",))
        if not isinstance(market, MarketObservation):
            raise PaperOrderRejected(("missing_market_observation",))
        if not isinstance(risk_evaluation, RiskRuntimeResult):
            raise PaperOrderRejected(("persisted_portfolio_risk_decision_required",))

        authorized_payload = risk_evaluation.intent_payload
        authorized_fingerprint = risk_evaluation.intent_fingerprint
        if not isinstance(authorized_payload, dict) or not isinstance(authorized_fingerprint, str):
            reasons.append("risk_authorization_missing_canonical_intent")
        else:
            try:
                fill_key = authorized_payload.get("fill_event_key")
                current_payload = build_paper_intent_payload(proposal, market, fill_key)
                current_fingerprint = fingerprint_paper_intent(current_payload)
            except Exception:
                reasons.append("paper_intent_fingerprint_invalid")
            else:
                if current_payload != authorized_payload or current_fingerprint != authorized_fingerprint:
                    reasons.append("paper_intent_fingerprint_mismatch")

        if risk_evaluation.audit_persisted is not True:
            reasons.append("risk_audit_not_persisted")
        event_id = risk_evaluation.audit_event_id
        if isinstance(event_id, bool) or not isinstance(event_id, int) or event_id <= 0:
            reasons.append("risk_audit_event_id_missing")
        if not proposal.risk_event_key:
            reasons.append("risk_event_key_missing")
        elif proposal.risk_event_key != risk_evaluation.event_key:
            reasons.append("risk_event_intent_mismatch")
        if risk_evaluation.strategy_id != proposal.strategy:
            reasons.append("risk_event_strategy_mismatch")
        evidence = risk_evaluation.market_data_evidence
        if not isinstance(evidence, MarketDataQualityReport) or not evidence.is_bound_to(market):
            reasons.append("market_observation_evidence_mismatch")

        decision = getattr(
            getattr(risk_evaluation, "report", None), "decision", None
        )
        if not isinstance(decision, PortfolioRiskDecision):
            reasons.append("portfolio_risk_decision_invalid")
        elif (
            decision.state is not RiskState.NORMAL
            or decision.allow_new_simulated_entries is not True
            or decision.stop_strategy is not False
        ):
            reasons.append("portfolio_risk_gate_blocked")

        if proposal.venue != market.venue or proposal.symbol != market.symbol:
            reasons.append("proposal_market_identity_mismatch")
        if proposal.side not in {Side.BUY, Side.SELL}:
            reasons.append("invalid_order_side")

        decimal_fields = (
            ("quantity", proposal.quantity),
            ("reference_price", proposal.reference_price),
            ("estimated_fee", proposal.estimated_fee),
            ("estimated_slippage_bps", proposal.estimated_slippage_bps),
        )
        for field_name, value in decimal_fields:
            if not isinstance(value, Decimal) or not value.is_finite():
                reasons.append(f"invalid_{field_name}")
        if not reasons:
            if proposal.quantity <= 0 or proposal.reference_price <= 0:
                reasons.append("invalid_order_size_or_price")
            if proposal.estimated_fee < 0 or proposal.estimated_slippage_bps < 0:
                reasons.append("negative_fee_or_slippage")
        if reasons:
            raise PaperOrderRejected(tuple(reasons))

        try:
            market_decision = self.risk_manager.evaluate(proposal, market)
        except Exception as exc:
            raise PaperOrderRejected(
                ("pre_trade_risk_check_failed", type(exc).__name__)
            ) from exc
        if not market_decision.approved:
            raise PaperOrderRejected(market_decision.reasons)

        with localcontext() as context:
            context.prec = 80
            notional = proposal.quantity * proposal.reference_price
        if notional <= 0 or not notional.is_finite():
            raise PaperOrderRejected(("invalid_order_notional",))
        return PaperFill(
            proposal=proposal,
            notional=notional,
            fee=proposal.estimated_fee,
            risk_event_id=event_id,
            risk_state=decision.state.value,
        )
