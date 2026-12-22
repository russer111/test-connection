from datetime import UTC, datetime, timedelta
from decimal import Decimal
from types import SimpleNamespace

import pytest

from bot.market_flow_analytics import analyze_flow_liquidity


def trade(trade_id, at, side="buy", quote="100", price="100"):
    return SimpleNamespace(
        aggregate_trade_id=trade_id,
        trade_time=at,
        aggressor_side=side,
        quote_quantity=Decimal(quote),
        price=Decimal(price),
    )


def book(at, *, status="sequence_synchronised", spread="2.5", imbalance="0.2"):
    return SimpleNamespace(
        observed_at=at,
        data_status=status,
        payload={
            "quote_currency": "USDT",
            "spread_bps": spread,
            "depth_imbalance": imbalance,
            "last_exchange_event_time_ms": int(at.timestamp() * 1000),
        },
    )


def test_aggregates_flow_and_cvd_in_utc_buckets():
    now = datetime(2026, 12, 18, 12, 5, 30, tzinfo=UTC)
    rows = [
        trade(10, now - timedelta(seconds=50), "buy", "120", "100"),
        trade(11, now - timedelta(seconds=40), "sell", "70", "99"),
        trade(12, now - timedelta(seconds=10), "buy", "30", "101"),
    ]
    result = analyze_flow_liquidity(rows, [], now=now)
    assert result["trade_count"] == 3
    assert result["trade_coverage"] == "contiguous_in_sample"
    assert result["buy_aggressor_quote_volume"] == "150"
    assert result["sell_aggressor_quote_volume"] == "70"
    assert result["cvd_quote"] == "80"
    assert result["bucket_count"] == 2
    assert result["data"][0]["price_change_bps"] == str((Decimal("99") / Decimal("100") - 1) * 10000)


def test_does_not_use_future_orderbook_sample_for_historical_bucket():
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    at = datetime(2026, 12, 18, 12, 0, 5, tzinfo=UTC)
    future_book = book(datetime(2026, 12, 18, 12, 1, 1, tzinfo=UTC))
    result = analyze_flow_liquidity([trade(1, at)], [future_book], now=now)
    assert result["data"][0]["orderbook_context"]["status"] == "unknown"


def test_uses_only_prior_book_sample_and_marks_old_sample_stale():
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    at = datetime(2026, 12, 18, 12, 0, 5, tzinfo=UTC)
    sample = book(datetime(2026, 12, 18, 12, 0, 10, tzinfo=UTC))
    result = analyze_flow_liquidity([trade(1, at)], [sample], now=now)
    assert result["data"][0]["orderbook_context"]["status"] == "stale"


def test_rejects_sequence_unsynchronised_book_as_fresh():
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    at = datetime(2026, 12, 18, 12, 0, 50, tzinfo=UTC)
    sample = book(datetime(2026, 12, 18, 12, 0, 55, tzinfo=UTC), status="gap")
    result = analyze_flow_liquidity([trade(1, at)], [sample], now=now)
    assert result["data"][0]["orderbook_context"]["status"] == "stale"


def test_marks_trade_id_gaps_truncated_history_and_future_trades_incomplete():
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    at = now - timedelta(seconds=10)
    rows = [trade(10, at), trade(12, at + timedelta(seconds=1))]
    result = analyze_flow_liquidity(rows, [], now=now, trades_truncated=True)
    assert result["trade_coverage"] == "incomplete"
    assert result["trade_id_gap_count"] == 1
    future = analyze_flow_liquidity([trade(13, now + timedelta(seconds=2))], [], now=now)
    assert future["trade_coverage"] == "unknown"
    assert future["future_dated_trade_count"] == 1


def test_trade_id_gap_across_bucket_boundary_marks_later_bucket_incomplete():
    now = datetime(2026, 12, 18, 12, 2, 10, tzinfo=UTC)
    first = trade(10, datetime(2026, 12, 18, 12, 0, 59, tzinfo=UTC))
    after_gap = trade(12, datetime(2026, 12, 18, 12, 1, 1, tzinfo=UTC))
    result = analyze_flow_liquidity([first, after_gap], [], now=now)
    assert result["trade_id_gap_count"] == 1
    assert result["trade_coverage"] == "incomplete"
    assert result["data"][0]["trade_coverage"] == "contiguous_in_sample"
    assert result["data"][0]["trade_id_gap_count"] == 0
    assert result["data"][1]["trade_coverage"] == "incomplete"
    assert result["data"][1]["trade_id_gap_count"] == 1


def test_rejects_naive_timestamps_and_unknown_aggressor_side():
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    with pytest.raises(ValueError):
        analyze_flow_liquidity([trade(1, datetime(2026, 12, 18, 12, 0))], [], now=now)
    with pytest.raises(ValueError):
        analyze_flow_liquidity([trade(1, now, "unknown")], [], now=now)



def test_derives_spread_and_quote_depth_imbalance_from_persisted_l2_levels():
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    at = datetime(2026, 12, 18, 12, 0, 55, tzinfo=UTC)
    sample = SimpleNamespace(
        observed_at=datetime(2026, 12, 18, 12, 0, 58, tzinfo=UTC),
        data_status="sequence_synchronised",
        payload={
            "bids": [["99.9", "2"], ["99.5", "1"], ["99.4", "1"]],
            "asks": [["100.1", "1"], ["100.5", "1"], ["100.6", "1"]],
            "last_exchange_event_time_ms": int(datetime(2026, 12, 18, 12, 0, 58, tzinfo=UTC).timestamp() * 1000),
            "quote_currency": "USDT",
        },
    )
    result = analyze_flow_liquidity([trade(1, at)], [sample], now=now)
    context = result["data"][0]["orderbook_context"]
    assert context["status"] == "fresh"
    assert Decimal(context["spread_bps"]) == Decimal("20")
    bid_quote = Decimal("99.9") * 2 + Decimal("99.5")
    ask_quote = Decimal("100.1") + Decimal("100.5")
    assert Decimal(context["depth_imbalance"]) == (bid_quote - ask_quote) / (bid_quote + ask_quote)
    assert context["quote_currency"] == "USDT"


def test_malformed_or_crossed_l2_keeps_derived_metrics_unknown():
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    at = datetime(2026, 12, 18, 12, 0, 55, tzinfo=UTC)
    for payload in (
        {
            "bids": [["bad", "2"]], "asks": [["101", "1"]],
            "last_exchange_event_time_ms": int(datetime(2026, 12, 18, 12, 0, 58, tzinfo=UTC).timestamp() * 1000),
        },
        {
            "bids": [["102", "2"]], "asks": [["101", "1"]],
            "last_exchange_event_time_ms": int(datetime(2026, 12, 18, 12, 0, 58, tzinfo=UTC).timestamp() * 1000),
        },
    ):
        sample = SimpleNamespace(
            observed_at=datetime(2026, 12, 18, 12, 0, 58, tzinfo=UTC),
            data_status="sequence_synchronised",
            payload=payload,
        )
        result = analyze_flow_liquidity([trade(1, at)], [sample], now=now)
        context = result["data"][0]["orderbook_context"]
        assert context["status"] == "fresh"
        assert context["spread_bps"] is None
        assert context["depth_imbalance"] is None

def test_reads_imbalance_from_actual_persisted_orderbook_metrics():
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    at = datetime(2026, 12, 18, 12, 0, 55, tzinfo=UTC)
    sample = SimpleNamespace(
        observed_at=datetime(2026, 12, 18, 12, 0, 58, tzinfo=UTC),
        data_status="sequence_synchronised",
        payload={
            "spread_bps": 3.25,
            "depth_quote": {"0.5": {"bid_quote": 1200.0, "ask_quote": 800.0, "imbalance": 0.2}},
            "last_exchange_event_time_ms": int(datetime(2026, 12, 18, 12, 0, 58, tzinfo=UTC).timestamp() * 1000),
        },
    )
    result = analyze_flow_liquidity([trade(1, at)], [sample], now=now)
    context = result["data"][0]["orderbook_context"]
    assert context["status"] == "fresh"
    assert Decimal(context["spread_bps"]) == Decimal("3.25")
    assert Decimal(context["depth_imbalance"]) == Decimal("0.2")


def test_book_age_threshold_uses_fractional_seconds_without_truncation():
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    at = datetime(2026, 12, 18, 12, 0, 55, tzinfo=UTC)
    over_threshold = book(datetime(2026, 12, 18, 12, 0, 39, 999000, tzinfo=UTC))
    exact_threshold = book(datetime(2026, 12, 18, 12, 0, 40, tzinfo=UTC))
    stale = analyze_flow_liquidity([trade(1, at)], [over_threshold], now=now)
    fresh = analyze_flow_liquidity([trade(1, at)], [exact_threshold], now=now)
    assert stale["data"][0]["orderbook_context"]["status"] == "stale"
    assert stale["data"][0]["orderbook_context"]["age_seconds"] == 20.001
    assert fresh["data"][0]["orderbook_context"]["status"] == "fresh"
    assert fresh["data"][0]["orderbook_context"]["age_seconds"] == 20.0



def test_selects_latest_eligible_book_from_unsorted_samples_without_lookahead():
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    trade_at = datetime(2026, 12, 18, 12, 0, 55, tzinfo=UTC)
    older = book(datetime(2026, 12, 18, 12, 0, 50, tzinfo=UTC), spread="4.0")
    latest_eligible = book(datetime(2026, 12, 18, 12, 0, 58, tzinfo=UTC), spread="2.0")
    after_bucket_end = book(datetime(2026, 12, 18, 12, 1, 1, tzinfo=UTC), spread="1.0")
    result = analyze_flow_liquidity(
        [trade(1, trade_at)],
        [after_bucket_end, older, latest_eligible],
        now=now,
    )
    context = result["data"][0]["orderbook_context"]
    assert context["status"] == "fresh"
    assert context["observed_at"] == latest_eligible.observed_at.isoformat()
    assert context["spread_bps"] == "2.0"


def test_duplicate_trade_ids_are_not_double_counted_and_mark_coverage_incomplete():
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    at = datetime(2026, 12, 18, 12, 0, 20, tzinfo=UTC)
    original = trade(42, at, "buy", "100", "100")
    replay = trade(42, at + timedelta(seconds=1), "buy", "100", "100")
    next_trade = trade(43, at + timedelta(seconds=2), "sell", "40", "99")
    result = analyze_flow_liquidity([original, replay, next_trade], [], now=now)
    assert result["trade_count"] == 2
    assert result["duplicate_trade_id_count"] == 1
    assert result["trade_coverage"] == "incomplete"
    assert result["buy_aggressor_quote_volume"] == "100"
    assert result["sell_aggressor_quote_volume"] == "40"
    assert result["data"][0]["duplicate_trade_id_count"] == 1
    assert result["data"][0]["trade_coverage"] == "incomplete"


@pytest.mark.parametrize("price", ["0", "-1", "-0.01"])
def test_rejects_non_positive_price_on_any_trade_in_bucket(price):
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    at = now - timedelta(seconds=10)
    rows = [trade(1, at, price="100"), trade(2, at + timedelta(seconds=1), price=price)]
    with pytest.raises(ValueError, match="Trade prices must be positive"):
        analyze_flow_liquidity(rows, [], now=now)


def test_rejects_malformed_duplicate_trade_before_deduplication():
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    at = now - timedelta(seconds=10)
    original = trade(42, at, "buy", "100", "100")
    malformed_replay = trade(42, at + timedelta(seconds=1), "buy", "-5", "100")
    with pytest.raises(ValueError, match="Trade quote quantities must be positive"):
        analyze_flow_liquidity([original, malformed_replay], [], now=now)


@pytest.mark.parametrize("quote", ["0", "-1", "-0.01"])
def test_rejects_non_positive_quote_quantity(quote):
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    with pytest.raises(ValueError, match="Trade quote quantities must be positive"):
        analyze_flow_liquidity([trade(1, now - timedelta(seconds=1), quote=quote)], [], now=now)


def test_rejects_negative_aggregate_trade_ids():
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    with pytest.raises(ValueError, match="non-negative"):
        analyze_flow_liquidity([trade(-1, now - timedelta(seconds=1))], [], now=now)


@pytest.mark.parametrize("invalid_id", [1.5, 1.0, True, "1", "1.0", None])
def test_rejects_non_integer_aggregate_trade_ids(invalid_id):
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    with pytest.raises(ValueError, match="non-negative integers"):
        analyze_flow_liquidity([trade(invalid_id, now - timedelta(seconds=1))], [], now=now)



def test_book_bucket_alignment_uses_exchange_event_time_not_local_sample_time():
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    trade_at = datetime(2026, 12, 18, 12, 0, 55, tzinfo=UTC)
    # Local sample arrives just after the bucket boundary, but its last Binance
    # depth event belongs before the boundary and is therefore valid context.
    sample = SimpleNamespace(
        observed_at=datetime(2026, 12, 18, 12, 1, 2, tzinfo=UTC),
        data_status="sequence_synchronised",
        payload={
            "spread_bps": "2.0",
            "depth_imbalance": "0.1",
            "last_exchange_event_time_ms": int(datetime(2026, 12, 18, 12, 0, 59, tzinfo=UTC).timestamp() * 1000),
        },
    )
    result = analyze_flow_liquidity([trade(1, trade_at)], [sample], now=now)
    context = result["data"][0]["orderbook_context"]
    assert context["status"] == "fresh"
    assert context["alignment_basis"] == "binance_exchange_event_time"
    assert context["exchange_event_time"] == "2026-12-18T12:00:59+00:00"


def test_book_event_after_bucket_end_is_not_used_even_if_local_sample_is_earlier():
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    trade_at = datetime(2026, 12, 18, 12, 0, 55, tzinfo=UTC)
    sample = SimpleNamespace(
        observed_at=datetime(2026, 12, 18, 12, 0, 58, tzinfo=UTC),
        data_status="sequence_synchronised",
        payload={
            "spread_bps": "2.0",
            "depth_imbalance": "0.1",
            "last_exchange_event_time_ms": int(datetime(2026, 12, 18, 12, 1, 1, tzinfo=UTC).timestamp() * 1000),
        },
    )
    result = analyze_flow_liquidity([trade(1, trade_at)], [sample], now=now)
    assert result["data"][0]["orderbook_context"]["status"] == "unknown"


def test_book_without_exchange_event_timestamp_is_not_joined_to_trade_bucket():
    now = datetime(2026, 12, 18, 12, 1, 10, tzinfo=UTC)
    trade_at = datetime(2026, 12, 18, 12, 0, 55, tzinfo=UTC)
    sample = SimpleNamespace(
        observed_at=datetime(2026, 12, 18, 12, 0, 58, tzinfo=UTC),
        data_status="sequence_synchronised",
        payload={"spread_bps": "2.0", "depth_imbalance": "0.1"},
    )
    result = analyze_flow_liquidity([trade(1, trade_at)], [sample], now=now)
    assert result["data"][0]["orderbook_context"]["status"] == "unknown"
