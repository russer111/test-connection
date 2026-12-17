from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from bot.portfolio import calculate_portfolio_nav, load_portfolio_positions


def test_load_portfolio_positions_validates_quantities_and_price_sources(tmp_path: Path):
    config = tmp_path / "portfolio.yaml"
    config.write_text(
        "portfolio:\n"
        "  base_currency: USD\n"
        "  positions:\n"
        "    - asset: BTC\n"
        "      quantity: '0.25'\n"
        "      price_source: binance\n"
        "      reference: BTCUSDT\n",
        encoding="utf-8",
    )
    positions = load_portfolio_positions(config)
    assert len(positions) == 1
    assert positions[0].asset == "BTC"
    assert positions[0].quantity == Decimal("0.25")


def test_load_portfolio_positions_rejects_signing_secrets(tmp_path: Path):
    config = tmp_path / "portfolio.yaml"
    config.write_text(
        "portfolio:\n"
        "  positions:\n"
        "    - asset: BTC\n"
        "      quantity: '1'\n"
        "      price_source: binance\n"
        "      reference: BTCUSDT\n"
        "      private_key: do-not-store\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="must not contain secrets"):
        load_portfolio_positions(config)


def test_portfolio_nav_is_withheld_if_any_position_quote_is_missing():
    now = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
    positions = load_positions([
        ("BTC", "0.1", "binance", "BTCUSDT"),
        ("USDC", "100", "stablecoin", "USDC"),
    ])
    result = calculate_portfolio_nav(
        positions,
        {("binance", "BTCUSDT"): {"price_usd": "90000", "observed_at": now, "source": "test"}},
        now=now,
    )
    assert result["status"] == "unknown"
    assert result["total_nav_usd"] is None
    assert result["missing_assets"] == ["USDC"]
    assert result["new_risk_allowed"] is False


def test_portfolio_nav_calculates_total_and_concentration_when_all_quotes_fresh():
    now = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
    positions = load_positions([
        ("BTC", "0.1", "binance", "BTCUSDT"),
        ("USDC", "100", "stablecoin", "USDC"),
    ])
    result = calculate_portfolio_nav(
        positions,
        {
            ("binance", "BTCUSDT"): {"price_usd": "90000", "observed_at": now, "source": "Binance"},
            ("stablecoin", "USDC"): {"price_usd": "1", "observed_at": now, "source": "DeFiLlama"},
        },
        now=now,
    )
    assert result["status"] == "healthy"
    assert result["total_nav_usd"] == "9100.0"
    assert result["coverage_complete"] is True
    assert result["new_risk_allowed"] is False
    assert Decimal(result["positions"][0]["portfolio_weight_pct"]) > 98


def test_portfolio_nav_blocks_stale_quotes():
    now = datetime(2026, 12, 17, 12, 0, tzinfo=UTC)
    positions = load_positions([("BTC", "1", "binance", "BTCUSDT")])
    result = calculate_portfolio_nav(
        positions,
        {("binance", "BTCUSDT"): {
            "price_usd": "90000",
            "observed_at": now - timedelta(minutes=10),
        }},
        now=now,
    )
    assert result["status"] == "stale"
    assert result["total_nav_usd"] is None


def load_positions(rows):
    from bot.portfolio import PortfolioPosition

    return tuple(
        PortfolioPosition(asset, Decimal(quantity), source, reference)
        for asset, quantity, source, reference in rows
    )
