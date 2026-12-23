from datetime import UTC, datetime, timedelta

import pytest

from bot.thorchain_quote import normalize_thorchain_swap_quote


NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


def quote(**overrides):
    payload = {
        "inbound_address": "ephemeral-address-must-not-be-exposed",
        "expected_amount_out": "2035299208",
        "recommended_min_amount_in": "10760",
        "expiry": int((NOW + timedelta(minutes=9)).timestamp()),
        "slippage_bps": 41,
        "streaming_slippage_bps": 9,
        "streaming_swap_blocks": 7,
        "total_swap_seconds": 1674,
        "fees": {
            "asset": "ETH.ETH",
            "affiliate": "0",
            "outbound": "54840",
            "liquidity": "2037232",
            "total": "2092072",
            "slippage_bps": 9,
            "total_bps": 10,
        },
    }
    payload.update(overrides)
    return payload


def normalize(payload=None, *, amount_in_base_units=100_000_000):
    return normalize_thorchain_swap_quote(
        quote() if payload is None else payload,
        from_asset="BTC.BTC",
        to_asset="ETH.ETH",
        amount_in_base_units=amount_in_base_units,
        now=NOW,
    )


def test_normalizes_quote_without_exposing_ephemeral_address_or_memo():
    result = normalize()
    assert result.from_asset == "BTC.BTC"
    assert result.to_asset == "ETH.ETH"
    assert result.amount_in_base_units == 100_000_000
    assert result.expected_amount_out_base_units == 2_035_299_208
    assert result.fees.total == 2_092_072
    assert result.is_valid_at(NOW)
    assert not hasattr(result, "inbound_address")
    assert not hasattr(result, "memo")
    assert len(result.raw_response_sha256) == 64


def test_rejects_expired_quote():
    payload = quote(expiry=int(NOW.timestamp()))
    with pytest.raises(ValueError, match="expired"):
        normalize(payload)


def test_quote_is_expired_at_exact_expiry_second():
    result = normalize()
    expiry = datetime.fromtimestamp(result.expiry_epoch_seconds, UTC)
    assert not result.is_valid_at(expiry)


def test_rejects_fee_asset_mismatch():
    payload = quote(fees={**quote()["fees"], "asset": "BTC.BTC"})
    with pytest.raises(ValueError, match="fee asset"):
        normalize(payload)


def test_rejects_fee_component_mismatch():
    payload = quote(fees={**quote()["fees"], "total": "1"})
    with pytest.raises(ValueError, match="do not reconcile"):
        normalize(payload)


def test_rejects_amount_below_recommended_minimum():
    with pytest.raises(ValueError, match="below THORChain recommended minimum"):
        normalize(amount_in_base_units=10_000)


def test_rejects_boolean_amount_and_boolean_fee():
    with pytest.raises(ValueError, match="amount_in_base_units"):
        normalize(amount_in_base_units=True)
    payload = quote(fees={**quote()["fees"], "affiliate": True})
    with pytest.raises(ValueError, match="fees.affiliate"):
        normalize(payload)


def test_rejects_missing_or_non_positive_expected_output():
    for value in (None, "0", "-1", "1.5"):
        payload = quote(expected_amount_out=value)
        with pytest.raises(ValueError, match="expected_amount_out"):
            normalize(payload)


def test_rejects_naive_clock():
    with pytest.raises(ValueError, match="timezone-aware"):
        normalize_thorchain_swap_quote(
            quote(),
            from_asset="BTC.BTC",
            to_asset="ETH.ETH",
            amount_in_base_units=100_000_000,
            now=datetime(2026, 12, 23, 12, 0),
        )


def test_rejects_non_json_quote_payload():
    payload = quote()
    payload["unexpected"] = object()
    with pytest.raises(ValueError, match="JSON-compatible"):
        normalize(payload)
