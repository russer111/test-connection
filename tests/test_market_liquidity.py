import pytest

from bot.market_liquidity import analyze_order_book, analyze_order_book_history


def sample_book():
    return {
        "bids": [["99", "100"], ["98.5", "80"], ["97", "200"]],
        "asks": [["101", "90"], ["101.5", "70"], ["103", "180"]],
    }


def test_order_book_reports_spread_depth_imbalance_and_exit_simulation():
    result = analyze_order_book(sample_book(), symbol="BTCUSDT", observed_at="2026-12-17T10:00:00Z")
    assert result["mid_price"] == 100
    assert result["spread_bps"] == 200
    assert result["depth_quote"]["0.1"]["bid_quote"] == 0
    assert result["depth_quote"]["1"]["bid_quote"] == 9900
    assert -1 <= result["depth_quote"]["1"]["imbalance"] <= 1
    assert "10000" in result["simulated_execution"]
    assert result["simulated_execution"]["10000"]["sell"]["fully_filled"] is True
    assert result["simulated_execution"]["10000"]["sell"]["quote_amount"] < 10000
    assert result["simulated_execution"]["10000"]["sell"]["estimated_slippage_pct"] > 0
    assert result["simulated_execution"]["10000"]["buy"]["fully_filled"] is True
    assert result["simulated_execution"]["10000"]["buy"]["fill_ratio_pct"] == 100
    assert result["simulated_execution"]["10000"]["buy"]["filled_notional_quote"] == 10000
    assert result["data_status"] == "snapshot_only"
    assert result["quote_currency"] == "USDT"
    assert "depth_quote" in result and "depth_usd" not in result


@pytest.mark.parametrize("payload", [
    {"bids": [], "asks": [["101", "1"]]},
    {"bids": [["102", "1"]], "asks": [["101", "1"]]},
    {"bids": [["0", "1"]], "asks": [["101", "1"]]},
])
def test_order_book_rejects_empty_crossed_or_invalid_books(payload):
    with pytest.raises(ValueError):
        analyze_order_book(payload, symbol="BTCUSDT", observed_at="now")


def test_order_book_history_flags_depth_collapse_against_rolling_median():
    samples = []
    for bid_depth in [100000, 100000, 100000, 40000]:
        samples.append({
            "payload": {
                "depth_quote": {"0.5": {"bid_quote": bid_depth, "ask_quote": 100000}},
                "visible_large_orders": [],
            }
        })
    report = analyze_order_book_history(samples)
    assert report["status"] == "warming_up"
    assert report["history_qualified"] is False
    assert report["history_quality"]["timestamp_coverage"] == "missing"
    assert report["depth_collapse_detected"] is True
    assert report["depth_0_5pct"]["bid"]["depth_collapse_review"] is True
    assert report["depth_0_5pct"]["ask"]["depth_collapse_review"] is False
    assert report["thresholds_calibrated"] is False


def test_order_book_history_tracks_wall_persistence_and_disappearance():
    wall = {"side": "bid", "price": 100.0, "notional_quote": 50000.0}
    samples = [
        {"payload": {"depth_quote": {"0.5": {"bid_quote": 100, "ask_quote": 100}}, "visible_large_orders": [wall]}}
        for _ in range(3)
    ]
    samples.append({
        "payload": {
            "depth_quote": {"0.5": {"bid_quote": 100, "ask_quote": 100}},
            "visible_large_orders": [],
        }
    })
    report = analyze_order_book_history(samples)
    assert report["status"] == "warming_up"
    assert report["history_qualified"] is False
    assert report["previous_sample_walls_disappeared"] == [wall]
    assert report["wall_disappearance_review"] is True
    assert report["vanished_wall_notional_quote"] == 50000


def test_order_book_history_measures_wall_persistence_across_samples():
    wall = {"side": "ask", "price": 101.0, "notional_quote": 75000.0}
    samples = [
        {"payload": {"depth_quote": {"0.5": {"bid_quote": 100, "ask_quote": 100}}, "visible_large_orders": [wall]}}
        for _ in range(4)
    ]
    report = analyze_order_book_history(samples)
    assert report["current_wall_persistence"][0]["observed_samples"] == 4
    assert report["current_wall_persistence"][0]["persistence_pct"] == 100


def test_order_book_history_requires_dense_recent_samples_before_qualification():
    from datetime import UTC, datetime, timedelta

    start = datetime(2026, 12, 17, tzinfo=UTC)
    samples = [
        {
            "observed_at": start + timedelta(seconds=index * 60),
            "payload": {
                "depth_quote": {"0.5": {"bid_quote": 100000, "ask_quote": 100000}},
                "visible_large_orders": [],
            },
        }
        for index in range(4)
    ]
    report = analyze_order_book_history(samples)
    assert report["status"] == "warming_up"
    assert report["history_qualified"] is False
    assert report["history_quality"]["max_sample_gap_seconds"] == 60


def test_order_book_history_qualifies_one_hour_baseline_before_depth_collapse_alert():
    from datetime import UTC, datetime, timedelta

    start = datetime(2026, 12, 17, tzinfo=UTC)
    samples = [
        {
            "observed_at": start + timedelta(seconds=index * 15),
            "payload": {
                "depth_quote": {
                    "0.5": {
                        "bid_quote": 40000 if index == 199 else 100000,
                        "ask_quote": 100000,
                    }
                },
                "visible_large_orders": [],
            },
        }
        for index in range(200)
    ]
    report = analyze_order_book_history(samples)
    assert report["history_qualified"] is True
    assert report["status"] == "review_required"
    assert report["depth_collapse_detected"] is True


def test_order_book_history_requires_complete_monotonic_timestamps_for_alert_qualification():
    from datetime import UTC, datetime, timedelta

    start = datetime(2026, 12, 17, tzinfo=UTC)
    samples = [
        {
            "observed_at": start + timedelta(seconds=index * 15),
            "payload": {
                "depth_quote": {"0.5": {"bid_quote": 100000, "ask_quote": 100000}},
                "visible_large_orders": [],
            },
        }
        for index in range(4)
    ]
    report = analyze_order_book_history(samples)
    assert report["history_qualified"] is False
    assert report["status"] == "warming_up"

    samples = [
        {
            "observed_at": start + timedelta(seconds=index * 15),
            "payload": {
                "depth_quote": {"0.5": {"bid_quote": 100000, "ask_quote": 100000}},
                "visible_large_orders": [],
            },
        }
        for index in range(200)
    ]
    samples[100]["observed_at"] = samples[99]["observed_at"]
    report = analyze_order_book_history(samples)
    assert report["history_qualified"] is False
    assert report["history_quality"]["timestamp_order"] == "invalid"
    assert report["status"] == "warming_up"


def test_order_book_history_does_not_promote_short_timestamped_window_to_alert():
    from datetime import UTC, datetime, timedelta

    start = datetime(2026, 12, 17, tzinfo=UTC)
    wall = {"side": "bid", "price": 100.0, "notional_quote": 75000.0}
    samples = [
        {
            "observed_at": start + timedelta(seconds=index * 15),
            "payload": {
                "depth_quote": {"0.5": {"bid_quote": 100000, "ask_quote": 100000}},
                "visible_large_orders": [wall] if index < 3 else [],
            },
        }
        for index in range(4)
    ]
    report = analyze_order_book_history(samples)
    assert report["wall_disappearance_review"] is True
    assert report["history_qualified"] is False
    assert report["status"] == "warming_up"



def test_order_book_uses_actual_quote_asset_and_rejects_unknown_pair_suffix():
    from bot.market_liquidity import quote_currency_for_symbol

    assert quote_currency_for_symbol("BTCUSDT") == "USDT"
    assert quote_currency_for_symbol("ETHUSD") == "USD"
    assert quote_currency_for_symbol("RUNEUSDC") == "USDC"
    with pytest.raises(ValueError, match="Unsupported or ambiguous"):
        quote_currency_for_symbol("BTCXYZ")



def test_order_book_marks_sequence_synchronised_input_separately_from_rest_snapshot():
    payload = sample_book()
    payload["sequence_status"] = "synchronised"
    result = analyze_order_book(
        payload, symbol="BTCUSDT", observed_at="2026-12-17T10:00:00Z"
    )
    assert result["data_status"] == "sequence_synchronised"
    assert "WebSocket" in result["source"]
    assert "no sequence-synchronised stream state" not in result["limitations"][0]



def test_order_book_history_does_not_qualify_legacy_mislabelled_usd_depth():
    from datetime import UTC, datetime, timedelta

    start = datetime(2026, 12, 17, tzinfo=UTC)
    samples = [
        {
            "observed_at": start + timedelta(seconds=index * 15),
            "payload": {
                # Legacy records used *_usd for BTCUSDT quote amounts.
                # They are intentionally not reinterpreted as USD or quote depth.
                "depth_usd": {"0.5": {"bid_usd": 100000, "ask_usd": 100000}},
                "visible_large_orders": [],
            },
        }
        for index in range(200)
    ]
    report = analyze_order_book_history(samples)
    assert report["history_qualified"] is False
    assert report["depth_data_status"] == "incomplete"
    assert report["depth_data_coverage_pct"] == 0
    assert report["status"] == "warming_up"
