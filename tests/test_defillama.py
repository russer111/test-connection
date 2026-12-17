from datetime import UTC, datetime
from decimal import Decimal

import pytest

from bot.providers.defillama import DefiLlamaStablecoinClient


def test_parse_prices_selects_only_requested_usd_pegged_assets():
    observed = datetime(2026, 12, 17, tzinfo=UTC)
    payload = {
        "peggedAssets": [
            {"symbol": "USDC", "name": "USD Coin", "pegType": "USD", "price": "0.9998"},
            {"symbol": "EURC", "name": "Euro Coin", "pegType": "EUR", "price": "1.08"},
            {"symbol": "DAI", "name": "Dai", "pegType": "USD", "price": None},
            {"symbol": "USDT", "name": "Tether", "pegType": "USD", "price": "1.0001"},
        ]
    }
    rows = DefiLlamaStablecoinClient.parse_prices(payload, ["USDC", "DAI", "USDT"], observed)
    assert [row["symbol"] for row in rows] == ["USDC", "USDT"]
    assert rows[0]["price_usd"] == Decimal("0.9998")
    assert rows[0]["observed_at"] == observed


def test_parse_prices_rejects_ambiguous_duplicate_symbols():
    payload = {
        "peggedAssets": [
            {"symbol": "USDC", "name": "USD Coin A", "pegType": "USD", "price": "1"},
            {"symbol": "USDC", "name": "USD Coin B", "pegType": "USD", "price": "1"},
        ]
    }
    with pytest.raises(ValueError, match="Ambiguous duplicate"):
        DefiLlamaStablecoinClient.parse_prices(payload, ["USDC"])


def test_parse_prices_rejects_malformed_response_and_empty_watchlist():
    with pytest.raises(ValueError, match="Unexpected"):
        DefiLlamaStablecoinClient.parse_prices([], ["USDC"])
    with pytest.raises(ValueError, match="At least one"):
        DefiLlamaStablecoinClient.parse_prices({"peggedAssets": []}, [])
