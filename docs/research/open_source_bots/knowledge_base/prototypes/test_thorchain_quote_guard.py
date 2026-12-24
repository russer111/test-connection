import unittest
from thorchain_quote_guard import QuoteRequest, QuoteValidationError, validate_quote


class ThorchainQuoteGuardTests(unittest.TestCase):
    def request(self, **changes):
        values = dict(from_asset="BTC.BTC", to_asset="ETH.ETH", amount_base_units=100_000_000,
                      destination="0xabc123", fetched_at_epoch=1_800_000_000)
        values.update(changes)
        return QuoteRequest(**values)

    def payload(self, **changes):
        values = {
            "expiry": 1_800_000_600,
            "expected_amount_out": "2035299208",
            "recommended_min_amount_in": "10760",
            "dust_threshold": "10000",
            "fees": {"asset": "ETH.ETH", "affiliate": "0", "outbound": "54840",
                     "liquidity": "2037232", "total": "2092072",
                     "slippage_bps": 9, "total_bps": 10},
            "slippage_bps": 41,
            "streaming_slippage_bps": 9,
            "expected_amount_out_streaming": "2035299208",
            "streaming_swap_seconds": 42,
            "total_swap_seconds": 1674,
            "inbound_address": "ephemeral-address-must-not-be-returned",
        }
        values.update(changes)
        return values

    def test_valid_quote_returns_economics_without_inbound_address(self):
        result = validate_quote(self.request(), self.payload(), now_epoch=1_800_000_100)
        self.assertEqual(result.expected_amount_out_base_units, 2_035_299_208)
        self.assertEqual(result.fee_total_base_units, 2_092_072)
        self.assertEqual(result.quoted_slippage_bps, 41)
        self.assertEqual(result.fees_slippage_bps, 9)
        self.assertEqual(result.streaming_slippage_bps, 9)
        self.assertFalse(hasattr(result, "inbound_address"))

    def test_expired_quote_rejected(self):
        with self.assertRaises(QuoteValidationError):
            validate_quote(self.request(), self.payload(expiry=1_800_000_099), now_epoch=1_800_000_100)

    def test_stale_quote_over_ten_minutes_rejected(self):
        with self.assertRaises(QuoteValidationError):
            validate_quote(self.request(), self.payload(), now_epoch=1_800_000_601)

    def test_expiry_beyond_ten_minutes_rejected(self):
        with self.assertRaises(QuoteValidationError):
            validate_quote(self.request(), self.payload(expiry=1_800_000_601), now_epoch=1_800_000_100)

    def test_input_below_recommended_minimum_rejected(self):
        with self.assertRaises(QuoteValidationError):
            validate_quote(self.request(amount_base_units=10_000), self.payload(), now_epoch=1_800_000_100)

    def test_input_below_dust_threshold_rejected(self):
        with self.assertRaises(QuoteValidationError):
            validate_quote(self.request(amount_base_units=9_999), self.payload(recommended_min_amount_in="1"), now_epoch=1_800_000_100)

    def test_missing_fee_object_rejected(self):
        with self.assertRaises(QuoteValidationError):
            validate_quote(self.request(), self.payload(fees=None), now_epoch=1_800_000_100)

    def test_invalid_fee_integer_rejected(self):
        with self.assertRaises(QuoteValidationError):
            validate_quote(self.request(), self.payload(fees={"asset":"ETH.ETH","total":"1.2"}), now_epoch=1_800_000_100)

    def test_excessive_slippage_rejected(self):
        with self.assertRaises(QuoteValidationError):
            validate_quote(self.request(), self.payload(fees={**self.payload()["fees"],"slippage_bps":10000}), now_epoch=1_800_000_100)

    def test_fee_components_must_sum_to_total(self):
        with self.assertRaises(QuoteValidationError):
            validate_quote(self.request(), self.payload(fees={**self.payload()["fees"], "liquidity": "1"}), now_epoch=1_800_000_100)

    def test_missing_fee_component_rejected(self):
        fees = self.payload()["fees"]
        fees.pop("affiliate")
        with self.assertRaises(QuoteValidationError):
            validate_quote(self.request(), self.payload(fees=fees), now_epoch=1_800_000_100)

    def test_numeric_string_request_amount_is_normalized(self):
        request = self.request(amount_base_units="100000000")
        result = validate_quote(request, self.payload(), now_epoch=1_800_000_100)
        self.assertEqual(result.amount_base_units, 100_000_000)

    def test_missing_quote_slippage_rejected(self):
        payload = self.payload()
        payload.pop("slippage_bps")
        with self.assertRaises(QuoteValidationError):
            validate_quote(self.request(), payload, now_epoch=1_800_000_100)

    def test_boolean_base_amount_rejected(self):
        with self.assertRaises(QuoteValidationError):
            self.request(amount_base_units=True)

    def test_binary_float_base_amount_rejected(self):
        with self.assertRaises(QuoteValidationError):
            self.request(amount_base_units=1.5)

    def test_liquidity_tolerance_must_be_bounded(self):
        with self.assertRaises(QuoteValidationError):
            self.request(liquidity_tolerance_bps=10000)

    def test_absent_streaming_output_remains_unknown_not_zero(self):
        result = validate_quote(self.request(), self.payload(expected_amount_out_streaming=""), now_epoch=1_800_000_100)
        self.assertIsNone(result.streaming_expected_amount_out_base_units)


if __name__ == "__main__":
    unittest.main(verbosity=2)
