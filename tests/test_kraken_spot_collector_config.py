import pytest

from bot.collector import (
    kraken_spot_collector_enabled,
    parse_kraken_spot_markets,
)


def test_kraken_spot_market_parser_preserves_quote_currency_and_native_symbol():
    assert parse_kraken_spot_markets("BTC:USD,ETH:USDC") == ["BTC/USD", "ETH/USDC"]


@pytest.mark.parametrize("value", ["btc:usd", "BTCUSD", "BTC:BTC", "BTC:USD:PERP", "BTC:"])
def test_kraken_spot_market_parser_rejects_ambiguous_markets(value):
    with pytest.raises(ValueError):
        parse_kraken_spot_markets(value)


def test_kraken_spot_collector_is_opt_in():
    assert kraken_spot_collector_enabled("true")
    assert kraken_spot_collector_enabled("1")
    assert not kraken_spot_collector_enabled(None)
    assert not kraken_spot_collector_enabled("false")
    with pytest.raises(ValueError):
        kraken_spot_collector_enabled("sometimes")
