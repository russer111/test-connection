from datetime import datetime, timedelta, timezone
from decimal import Decimal

from bot.models import MarketObservation, Side, TradeProposal
from bot.risk import RiskLimits, RiskManager


def sample(now: datetime) -> tuple[TradeProposal, MarketObservation]:
    proposal = TradeProposal(
        strategy="test",
        venue="test",
        symbol="BTC/USD",
        side=Side.BUY,
        quantity=Decimal("0.001"),
        reference_price=Decimal("60000"),
        created_at=now,
    )
    market = MarketObservation(
        venue="test",
        symbol="BTC/USD",
        observed_at=now,
        bid=Decimal("59999"),
        ask=Decimal("60001"),
    )
    return proposal, market


def test_fresh_market_is_approved_in_paper_mode():
    now = datetime.now(timezone.utc)
    proposal, market = sample(now)
    decision = RiskManager(RiskLimits()).evaluate(proposal, market)
    assert decision.approved
    assert decision.reasons == ()


def test_stale_market_is_rejected():
    now = datetime.now(timezone.utc)
    proposal, market = sample(now - timedelta(seconds=30))
    decision = RiskManager(RiskLimits()).evaluate(proposal, market)
    assert not decision.approved
    assert "market_data_stale_or_future_dated" in decision.reasons


def test_live_execution_flag_still_rejects_proposal():
    now = datetime.now(timezone.utc)
    proposal, market = sample(now)
    decision = RiskManager(RiskLimits(live_trading_enabled=True)).evaluate(proposal, market)
    assert not decision.approved
    assert "live_execution_not_implemented_in_scaffold" in decision.reasons
