import pytest

from bot.market_liquidity import analyze_order_book


def sample_book():
    return {
        "bids": [["99", "100"], ["98.5", "80"], ["97", "200"]],
        "asks": [["101", "90"], ["101.5", "70"], ["103", "180"]],
    }


def test_order_book_reports_spread_depth_imbalance_and_exit_simulation():
    result = analyze_order_book(sample_book(), symbol="BTCUSDT", observed_at="2026-12-17T10:00:00Z")
    assert result["mid_price"] == 100
    assert result["spread_bps"] == 200
    assert result["depth_usd"]["0.1"]["bid_usd"] == 0
    assert result["depth_usd"]["1"]["bid_usd"] == 9900
    assert -1 <= result["depth_usd"]["1"]["imbalance"] <= 1
    assert "10000" in result["simulated_execution"]
    assert result["simulated_execution"]["10000"]["sell"]["fully_filled"] is True
    assert result["simulated_execution"]["10000"]["sell"]["quote_amount_usd"] < 10000
    assert result["simulated_execution"]["10000"]["sell"]["estimated_slippage_pct"] > 0
    assert result["data_status"] == "snapshot_only"


@pytest.mark.parametrize("payload", [
    {"bids": [], "asks": [["101", "1"]]},
    {"bids": [["102", "1"]], "asks": [["101", "1"]]},
    {"bids": [["0", "1"]], "asks": [["101", "1"]]},
])
def test_order_book_rejects_empty_crossed_or_invalid_books(payload):
    with pytest.raises(ValueError):
        analyze_order_book(payload, symbol="BTCUSDT", observed_at="now")
