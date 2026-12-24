from bot.venue_market_data_failover import select_active_venue, venue_is_eligible


def _evidence(provider):
    config = {
        "binance": ("binance_spot_l2", "binance_spot_trades",
                    "binance_spot_ws_diff_depth+rest_depth_snapshot",
                    "binance_spot_ws_aggtrade", ("exchange:binance",), "100",
                    {"update_id": 100}),
        "okx_spot": ("okx_spot_l2", "okx_spot_trades",
                     "okx_spot_public_ws", "okx_spot_public_ws",
                     ("exchange:okx",), "200",
                     {"seq_id": 200, "prev_seq_id": -1, "action": "snapshot"}),
        "bybit_spot": ("bybit_spot_l2", "bybit_spot_trades",
                       "bybit_v5_public_spot_ws", "bybit_v5_public_spot_ws",
                       ("exchange:bybit",), "300",
                       {"update_id": 300, "cross_sequence": 40}),
    }[provider]
    book_source, trade_source, book_endpoint, trade_endpoint, roots, seq, metadata = config
    common = {
        "provider_id": provider, "instrument": "BTCUSDT",
        "base_asset": "BTC", "quote_asset": "USDT", "market_type": "spot",
        "fresh": True, "persisted": True, "integrity_valid": True,
    }
    return {
        "book": {
            **common, "source_id": book_source, "endpoint_id": book_endpoint,
            "upstream_roots": roots, "sequence_id": seq,
            "sequence_metadata": metadata,
        },
        "trades": {
            **common, "source_id": trade_source, "endpoint_id": trade_endpoint,
            "upstream_roots": roots,
        },
    }


def test_prefers_binance_when_all_venues_eligible():
    feeds = {p: _evidence(p) for p in ("binance", "okx_spot", "bybit_spot")}
    result = select_active_venue(
        feeds, instrument="BTCUSDT", base_asset="BTC", quote_asset="USDT",
    )
    assert result.provider_id == "binance"
    assert result.reason == "priority_failover"


def test_sticky_venue_does_not_flap_when_higher_priority_recovers():
    feeds = {p: _evidence(p) for p in ("binance", "okx_spot", "bybit_spot")}
    result = select_active_venue(
        feeds, instrument="BTCUSDT", base_asset="BTC", quote_asset="USDT",
        current_provider="bybit_spot",
    )
    assert result.provider_id == "bybit_spot"
    assert result.reason == "sticky_current_venue"


def test_fails_over_when_current_venue_is_stale():
    feeds = {p: _evidence(p) for p in ("binance", "okx_spot", "bybit_spot")}
    feeds["binance"]["book"]["fresh"] = False
    result = select_active_venue(
        feeds, instrument="BTCUSDT", base_asset="BTC", quote_asset="USDT",
        current_provider="binance",
    )
    assert result.provider_id == "okx_spot"


def test_never_pairs_book_and_trades_from_different_venues():
    feeds = {"okx_spot": _evidence("okx_spot")}
    feeds["okx_spot"]["trades"] = _evidence("bybit_spot")["trades"]
    assert not venue_is_eligible(
        "okx_spot", instrument="BTCUSDT", base_asset="BTC",
        quote_asset="USDT", market_type="spot",
        book=feeds["okx_spot"]["book"], trades=feeds["okx_spot"]["trades"],
    )


def test_never_substitutes_quote_currency_or_market_type():
    feeds = {"okx_spot": _evidence("okx_spot")}
    feeds["okx_spot"]["book"]["quote_asset"] = "USD"
    result = select_active_venue(
        feeds, instrument="BTCUSDT", base_asset="BTC", quote_asset="USDT",
    )
    assert result.provider_id is None
    feeds = {"okx_spot": _evidence("okx_spot")}
    feeds["okx_spot"]["book"]["market_type"] = "perpetual"
    result = select_active_venue(
        feeds, instrument="BTCUSDT", base_asset="BTC", quote_asset="USDT",
    )
    assert result.provider_id is None


def test_fails_closed_without_fresh_persisted_integrity_evidence():
    feeds = {"bybit_spot": _evidence("bybit_spot")}
    feeds["bybit_spot"]["trades"]["persisted"] = False
    result = select_active_venue(
        feeds, instrument="BTCUSDT", base_asset="BTC", quote_asset="USDT",
    )
    assert result.provider_id is None
    assert result.reason == "no_eligible_venue_fail_closed"
