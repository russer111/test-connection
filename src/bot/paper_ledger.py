"""Transactional bridge from guarded simulation to the persistent paper ledger."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime

from bot.models import MarketObservation, TradeProposal
from bot.paper import PaperBroker, PaperFill
from bot.risk_runtime import RiskRuntimeResult
from bot.storage import MarketStore


async def simulate_and_record_paper_fill(
    *,
    store: MarketStore,
    broker: PaperBroker,
    proposal: TradeProposal,
    market: MarketObservation,
    risk_evaluation: RiskRuntimeResult,
    fill_event_key: str,
    occurred_at: datetime | None = None,
) -> PaperFill:
    """Simulate a guarded order and atomically persist its virtual accounting event.

    The ledger accepts USD-quoted pairs only until multi-currency cash accounting
    and FX valuation are implemented. A failed ledger write raises; callers must
    treat the intent as unfilled.
    """
    pair = proposal.symbol.strip().upper().split("/")
    if len(pair) != 2 or not all(pair) or pair[1] != "USD":
        raise ValueError("paper ledger currently supports USD-quoted symbols only")
    fill = broker.simulate(proposal, market, risk_evaluation)
    event_id = await store.record_paper_fill(
        strategy_id=proposal.strategy,
        event_key=fill_event_key,
        risk_event_key=proposal.risk_event_key or "",
        risk_event_id=fill.risk_event_id,
        asset=pair[0],
        side=proposal.side.value,
        quantity=proposal.quantity,
        price=proposal.reference_price,
        fee=proposal.estimated_fee,
        occurred_at=occurred_at,
    )
    return replace(fill, ledger_event_id=event_id)
