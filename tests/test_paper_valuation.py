from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.paper_valuation import value_paper_positions


NOW = datetime(2026, 12, 18, 12, 0, tzinfo=UTC)
POSITIONS = [{"asset": "BTC", "quantity": "0.01", "average_cost": "60000"}]
QUOTES = [{
    "id": "bitcoin", "symbol": "BTC", "current_price": "65000",
    "last_updated": (NOW - timedelta(seconds=30)).isoformat(),
}]


def value(**overrides):
    args = {
        "cash_balance": "300",
        "positions": POSITIONS,
        "quotes": QUOTES,
        "asset_ids": {"BTC": "bitcoin"},
        "observed_at": NOW,
        "max_quote_age_seconds": 180,
    }
    args.update(overrides)
    return value_paper_positions(**args)


def test_complete_mark_to_market_uses_cash_plus_market_value_and_cost_basis():
    result = value()
    assert result["status"] == "complete"
    assert Decimal(result["market_value_usd"]) == Decimal("650")
    assert Decimal(result["unrealized_pnl_usd"]) == Decimal("50")
    assert Decimal(result["equity_usd"]) == Decimal("950")
    assert result["valued_positions"][0]["provider_asset_id"] == "bitcoin"


def test_symbol_without_explicit_provider_identity_is_not_guessed():
    result = value(asset_ids={})
    assert result["status"] == "unavailable"
    assert result["equity_usd"] is None
    assert result["unvalued_assets"] == ["BTC"]


def test_stale_quote_makes_total_equity_unavailable():
    stale = [{**QUOTES[0], "last_updated": (NOW - timedelta(minutes=10)).isoformat()}]
    result = value(quotes=stale)
    assert result["status"] == "unavailable"
    assert result["equity_usd"] is None


def test_future_dated_quote_is_rejected():
    future = [{**QUOTES[0], "last_updated": (NOW + timedelta(seconds=1)).isoformat()}]
    result = value(quotes=future)
    assert result["equity_usd"] is None


def test_mismatched_symbol_or_duplicate_provider_identity_is_rejected():
    mismatch = [{**QUOTES[0], "symbol": "WBTC"}]
    assert value(quotes=mismatch)["equity_usd"] is None
    duplicates = [QUOTES[0], QUOTES[0]]
    assert value(quotes=duplicates)["equity_usd"] is None


def test_partial_portfolio_does_not_publish_false_total_equity():
    positions = POSITIONS + [{"asset": "PEPE", "quantity": "1000", "average_cost": "0.00001"}]
    result = value(positions=positions)
    assert result["status"] == "partial"
    assert result["valued_position_count"] == 1
    assert result["market_value_usd"] is None
    assert result["equity_usd"] is None


@pytest.mark.parametrize("price", ["0", "-1", "NaN", "Infinity", None])
def test_invalid_price_is_not_valued(price):
    quote = [{**QUOTES[0], "current_price": price}]
    assert value(quotes=quote)["equity_usd"] is None


def test_naive_observation_time_is_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        value(observed_at=datetime(2026, 12, 18, 12, 0))
