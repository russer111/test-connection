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

    The ledger accepts a BASE/QUOTE market only when QUOTE matches the portfolio's
    single base-currency cash account. Multi-currency cash balances and cross-currency
    portfolio valuation remain unsupported. A failed ledger write raises; callers
    must treat the intent as unfilled.
    """
    pair = proposal.symbol.strip().upper().split("/")
    if len(pair) != 2 or not all(pair):
        raise ValueError("paper ledger requires a BASE/QUOTE market symbol")
    portfolio = await store.get_paper_portfolio(proposal.strategy)
    if portfolio is None or portfolio.get("status") != "ACTIVE":
        raise ValueError("active paper portfolio is required")
    quote_currency = pair[1]
    if quote_currency != portfolio.get("base_currency"):
        raise ValueError("paper market quote currency must match portfolio base currency")
    fill = broker.simulate(proposal, market, risk_evaluation)
    event_id = await store.record_paper_fill(
        strategy_id=proposal.strategy,
        event_key=fill_event_key,
        risk_event_key=proposal.risk_event_key or "",
        risk_event_id=fill.risk_event_id,
        intent_fingerprint=risk_evaluation.intent_fingerprint,
        asset=pair[0],
        side=proposal.side.value,
        quantity=proposal.quantity,
        price=proposal.reference_price,
        fee=proposal.estimated_fee,
        quote_currency=quote_currency,
        occurred_at=occurred_at,
    )
    return replace(fill, ledger_event_id=event_id)
