"""Minimal paper broker; never sends orders to an exchange."""
from dataclasses import dataclass
from decimal import Decimal

from bot.models import TradeProposal


@dataclass(frozen=True, slots=True)
class PaperFill:
    proposal: TradeProposal
    notional: Decimal
    fee: Decimal


class PaperBroker:
    def simulate(self, proposal: TradeProposal) -> PaperFill:
        notional = proposal.quantity * proposal.reference_price
        return PaperFill(proposal=proposal, notional=notional, fee=proposal.estimated_fee)
