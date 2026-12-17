"""Central safety gate. No strategy can bypass this module."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from bot.models import MarketObservation, TradeProposal


@dataclass(frozen=True, slots=True)
class RiskLimits:
    max_market_data_age_seconds: int = 10
    max_spread_bps: Decimal = Decimal("30")
    max_slippage_bps: Decimal = Decimal("50")
    live_trading_enabled: bool = False


@dataclass(frozen=True, slots=True)
class RiskDecision:
    approved: bool
    reasons: tuple[str, ...]


class RiskManager:
    def __init__(self, limits: RiskLimits) -> None:
        self.limits = limits

    def evaluate(self, proposal: TradeProposal, market: MarketObservation) -> RiskDecision:
        reasons: list[str] = []
        now = datetime.now(timezone.utc)
        age = (now - market.observed_at).total_seconds()
        if age < -1 or age > self.limits.max_market_data_age_seconds:
            reasons.append("market_data_stale_or_future_dated")
        if market.bid is None or market.ask is None or market.bid <= 0 or market.ask < market.bid:
            reasons.append("invalid_or_missing_order_book")
        else:
            mid = (market.bid + market.ask) / Decimal("2")
            spread_bps = (market.ask - market.bid) / mid * Decimal("10000")
            if spread_bps > self.limits.max_spread_bps:
                reasons.append("spread_limit_exceeded")
        if proposal.quantity <= 0 or proposal.reference_price <= 0:
            reasons.append("invalid_order_size_or_price")
        if proposal.estimated_slippage_bps > self.limits.max_slippage_bps:
            reasons.append("slippage_limit_exceeded")
        if self.limits.live_trading_enabled:
            reasons.append("live_execution_not_implemented_in_scaffold")
        return RiskDecision(approved=not reasons, reasons=tuple(reasons))
