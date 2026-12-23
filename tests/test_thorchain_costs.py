from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.thorchain_costs import Asset, FeeAmount, FxRate, value_thorchain_quote_costs
from bot.thorchain_quote import normalize_thorchain_swap_quote


NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


def make_quote():
    return normalize_thorchain_swap_quote(
        {
            "expected_amount_out": "100000000",
            "recommended_min_amount_in": "1",
            "expiry": int((NOW + timedelta(minutes=5)).timestamp()),
            "slippage_bps": 25,
            "streaming_swap_blocks": 0,
            "total_swap_seconds": 0,
            "fees": {
                "asset": "ETH.ETH", "affiliate": "0", "outbound": "1000",
                "liquidity": "2000", "total": "3000",
                "slippage_bps": "10", "total_bps": "20",
            },
        },
        from_asset="BTC.BTC", to_asset="ETH.ETH",
        amount_in_base_units=100_000_000, now=NOW,
    )


def evaluate(**overrides):
    args = dict(
        quote=make_quote(),
        input_asset=Asset("BTC.BTC", 8),
        output_asset=Asset("ETH.ETH", 8),
        additional_fees=(FeeAmount("BTC.BTC", 100, "inbound"),),
        asset_metadata=(Asset("BTC.BTC", 8), Asset("ETH.ETH", 8)),
        fx_rates=(FxRate("BTC.BTC", "ETH.ETH", Decimal("2"), NOW, "independent-feed-a"),),
        now=NOW,
    )
    args.update(overrides)
    return value_thorchain_quote_costs(**args)


def test_converts_input_chain_fee_to_output_asset_and_does_not_double_count_protocol_fee():
    result = evaluate()
    assert result.status == "complete"
    assert result.mandatory_costs_output_base_units == 200
    assert result.net_output_base_units == 99_999_800
    assert result.protocol_output_fees_retained_base_units == 3_000
    assert result.conversions_used == ("BTC.BTC->ETH.ETH",)


def test_missing_fx_rate_is_unknown_not_zero():
    result = evaluate(fx_rates=())
    assert result.status == "unknown"
    assert result.net_output_base_units is None
    assert "fx_rate_missing:BTC.BTC->ETH.ETH" in result.unknown_reasons


def test_stale_fx_rate_is_rejected():
    stale = FxRate("BTC.BTC", "ETH.ETH", Decimal("2"), NOW - timedelta(seconds=31), "feed")
    result = evaluate(fx_rates=(stale,))
    assert result.status == "unknown"
    assert result.net_output_base_units is None
    assert any(reason.startswith("fx_rate_not_fresh") for reason in result.unknown_reasons)


def test_quote_asset_fee_needs_no_fx_conversion():
    result = evaluate(additional_fees=(FeeAmount("ETH.ETH", 123, "outbound-network"),))
    assert result.mandatory_costs_output_base_units == 123
    assert result.net_output_base_units == 99_999_877
    assert result.conversions_used == ()


def test_conditional_refund_fee_without_probability_blocks_expected_net_but_keeps_worst_case():
    result = evaluate(
        conditional_refund_fee=FeeAmount("ETH.ETH", 500, "possible-refund"),
        refund_probability=None,
    )
    assert result.status == "unknown"
    assert result.net_output_base_units is None
    assert result.worst_case_net_output_base_units == 99_999_300
    assert "refund_probability_unknown" in result.unknown_reasons


def test_conditional_refund_probability_is_validated():
    with pytest.raises(ValueError, match="refund_probability"):
        evaluate(
            conditional_refund_fee=FeeAmount("ETH.ETH", 500, "possible-refund"),
            refund_probability=Decimal("1.1"),
        )


def test_rejects_expired_quote():
    q = make_quote()
    expired = NOW + timedelta(minutes=5)
    with pytest.raises(ValueError, match="expired"):
        value_thorchain_quote_costs(
            q, input_asset=Asset("BTC.BTC", 8), output_asset=Asset("ETH.ETH", 8),
            additional_fees=(), asset_metadata=(), fx_rates=(), now=expired,
        )


def test_rejects_asset_identity_mismatch():
    with pytest.raises(ValueError, match="metadata does not match"):
        evaluate(output_asset=Asset("BTC.BTC", 8))


def test_refund_probability_is_included_in_expected_cost():
    result = evaluate(
        conditional_refund_fee=FeeAmount("ETH.ETH", 500, "possible-refund"),
        refund_probability=Decimal("0.1"),
    )
    assert result.status == "complete"
    assert result.net_output_base_units == 99_999_750
    assert result.worst_case_net_output_base_units == 99_999_300


def test_rejects_duplicate_fx_rates_instead_of_silently_using_last():
    rate = FxRate("BTC.BTC", "ETH.ETH", Decimal("2"), NOW, "feed-a")
    with pytest.raises(ValueError, match="duplicate FX rate"):
        evaluate(fx_rates=(rate, FxRate("BTC.BTC", "ETH.ETH", Decimal("3"), NOW, "feed-b")))


def test_rejects_duplicate_asset_metadata():
    with pytest.raises(ValueError, match="duplicate asset metadata"):
        evaluate(asset_metadata=(Asset("BTC.BTC", 8), Asset("BTC.BTC", 9)))


def test_rejects_refund_probability_without_refund_fee():
    with pytest.raises(ValueError, match="requires conditional_refund_fee"):
        evaluate(refund_probability=Decimal("0.1"))


def test_rejects_metadata_conflicting_with_canonical_asset():
    with pytest.raises(ValueError, match="conflicts with canonical asset"):
        evaluate(asset_metadata=(Asset("BTC.BTC", 9),))
