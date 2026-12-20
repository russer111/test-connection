from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.paper_btc_valuation import value_paper_positions_in_btc


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
APPROVED = {"spot-venue-a"}
POSITION = {"asset": "RUNE", "quantity": "100", "average_cost": "0.00009"}
QUOTE = {
    "base_asset": "RUNE", "quote_asset": "BTC", "price": "0.0001",
    "event_time": (NOW - timedelta(seconds=15)).isoformat(),
    "market_type": "spot", "source_id": "spot-venue-a", "source_version": 1,
    "upstream_ids": ["venue-a-public-spot"],
}


def value(**overrides):
    args = {
        "cash_balance": "0.12499", "positions": [POSITION], "quotes": [QUOTE],
        "approved_source_ids": APPROVED, "observed_at": NOW,
    }
    args.update(overrides)
    return value_paper_positions_in_btc(**args)


def test_btc_equity_uses_direct_asset_btc_quote_and_decimal_accounting():
    result = value()
    assert result["status"] == "complete"
    assert result["base_currency"] == "BTC"
    assert Decimal(result["market_value"]) == Decimal("0.0100")
    assert Decimal(result["unrealized_pnl"]) == Decimal("0.0010")
    assert Decimal(result["equity"]) == Decimal("0.13499")
    assert result["valued_positions"][0]["instrument"] == "RUNE/BTC"
    assert result["live_execution_enabled"] is False


def test_btc_cash_only_portfolio_is_valued_without_market_quotes():
    result = value(cash_balance="0.135", positions=[], quotes=[])
    assert result["status"] == "complete"
    assert Decimal(result["equity"]) == Decimal("0.135")
    assert Decimal(result["market_value"]) == 0


@pytest.mark.parametrize("changes", [
    {"quote_asset": "USD"},
    {"market_type": "perpetual"},
    {"source_id": "unapproved-source"},
    {"source_version": 0},
    {"upstream_ids": []},
])
def test_wrong_quote_currency_market_or_provenance_is_rejected(changes):
    result = value(quotes=[{**QUOTE, **changes}])
    assert result["status"] == "unavailable"
    assert result["equity"] is None


def test_stale_and_future_quotes_are_rejected():
    stale = {**QUOTE, "event_time": (NOW - timedelta(minutes=5)).isoformat()}
    future = {**QUOTE, "event_time": (NOW + timedelta(seconds=1)).isoformat()}
    assert value(quotes=[stale])["equity"] is None
    assert value(quotes=[future])["equity"] is None


def test_missing_or_ambiguous_direct_pair_never_creates_total_equity():
    assert value(quotes=[])["equity"] is None
    assert value(quotes=[QUOTE, QUOTE])["equity"] is None


def test_usd_price_shape_is_not_accepted_as_btc_quote():
    usd_only = {
        "id": "rune", "symbol": "RUNE", "current_price": "5.0",
        "last_updated": NOW.isoformat(),
    }
    result = value(quotes=[usd_only])
    assert result["equity"] is None


def test_naive_observation_time_is_rejected():
    with pytest.raises(ValueError, match="timezone-aware"):
        value(observed_at=datetime(2026, 12, 20, 12, 0))
