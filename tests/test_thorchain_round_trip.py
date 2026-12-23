from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.thorchain_costs import Asset, FeeAmount
from bot.thorchain_quote import normalize_thorchain_swap_quote
from bot.thorchain_round_trip import value_thorchain_round_trip


NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


def quote(from_asset, to_asset, amount_in, amount_out):
    return normalize_thorchain_swap_quote(
        {
            "expected_amount_out": str(amount_out),
            "recommended_min_amount_in": "1",
            "expiry": int((NOW + timedelta(minutes=2)).timestamp()),
            "slippage_bps": 25,
            "streaming_swap_blocks": 0,
            "total_swap_seconds": 0,
            "fees": {
                "asset": to_asset, "affiliate": "0", "outbound": "0",
                "liquidity": "0", "total": "0",
                "slippage_bps": "0", "total_bps": "0",
            },
        },
        from_asset=from_asset, to_asset=to_asset,
        amount_in_base_units=amount_in, now=NOW,
    )


def evaluate(forward_amount_out=200_000_000, reverse_amount_in=None, reverse_amount_out=105_000_000, **kwargs):
    btc = Asset("BTC.BTC", 8)
    eth = Asset("ETH.ETH", 8)
    forward = quote("BTC.BTC", "ETH.ETH", 100_000_000, forward_amount_out)
    reverse_input = forward_amount_out if reverse_amount_in is None else reverse_amount_in
    reverse = quote("ETH.ETH", "BTC.BTC", reverse_input, reverse_amount_out)
    args = dict(
        forward_quote=forward, reverse_quote=reverse,
        initial_asset=btc, intermediate_asset=eth,
        initial_asset_metadata=(btc, eth), intermediate_asset_metadata=(btc, eth),
        forward_additional_fees=(), reverse_additional_fees=(),
        forward_fx_rates=(), reverse_fx_rates=(),
        forward_observed_at=NOW, reverse_observed_at=NOW,
        forward_source_id="thor-node-a", reverse_source_id="thor-node-a",
        now=NOW,
    )
    args.update(kwargs)
    return value_thorchain_round_trip(**args)


def test_round_trip_net_profit_is_reported_in_original_asset():
    result = evaluate()
    assert result.status == "complete"
    assert result.initial_asset_id == "BTC.BTC"
    assert result.intermediate_amount_base_units == 200_000_000
    assert result.returned_amount_base_units == 105_000_000
    assert result.net_profit_base_units == 5_000_000
    assert result.net_return_bps == Decimal("500")


def test_reverse_quote_must_match_exact_forward_net_amount():
    with pytest.raises(ValueError, match="exact forward net output"):
        evaluate(reverse_amount_in=199_999_999)


def test_forward_costs_are_deducted_before_reverse_quote_size_is_checked():
    # A 100-base-unit fee in the intermediate asset makes the reverse quote
    # require 199,999,900 units, not the gross forward quote output.
    result = evaluate(
        forward_additional_fees=(FeeAmount("ETH.ETH", 100, "network-fee"),),
        reverse_amount_in=199_999_900,
    )
    assert result.status == "complete"
    assert result.intermediate_amount_base_units == 199_999_900


def test_unknown_forward_fee_blocks_round_trip_result():
    result = evaluate(
        forward_additional_fees=(FeeAmount("UNKNOWN.COIN", 1, "unknown-fee"),),
    )
    assert result.status == "unknown"
    assert result.net_profit_base_units is None
    assert "asset_metadata_missing:UNKNOWN.COIN" in result.unknown_reasons


def test_stale_quote_observation_is_rejected():
    with pytest.raises(ValueError, match="stale or future-dated"):
        evaluate(forward_observed_at=NOW - timedelta(seconds=21))


def test_quote_observation_gap_is_rejected():
    with pytest.raises(ValueError, match="too far apart"):
        evaluate(
            forward_observed_at=NOW - timedelta(seconds=20),
            reverse_observed_at=NOW,
        )


def test_reverse_quote_must_be_observed_after_forward_quote():
    with pytest.raises(ValueError, match="after the forward quote"):
        evaluate(
            forward_observed_at=NOW,
            reverse_observed_at=NOW - timedelta(seconds=1),
        )


def test_wrong_quote_direction_is_rejected():
    btc = Asset("BTC.BTC", 8)
    eth = Asset("ETH.ETH", 8)
    with pytest.raises(ValueError, match="directions"):
        value_thorchain_round_trip(
            quote("ETH.ETH", "BTC.BTC", 100_000_000, 100_000_000),
            quote("ETH.ETH", "BTC.BTC", 100_000_000, 100_000_000),
            initial_asset=btc, intermediate_asset=eth,
            initial_asset_metadata=(btc, eth), intermediate_asset_metadata=(btc, eth),
            forward_additional_fees=(), reverse_additional_fees=(),
            forward_fx_rates=(), reverse_fx_rates=(),
            forward_observed_at=NOW, reverse_observed_at=NOW,
            forward_source_id="a", reverse_source_id="a", now=NOW,
        )
