import unittest
from dataclasses import replace
from decimal import Decimal as D

from risk_intent_fingerprint import (
    FillEvidence, FingerprintError, OrderIntent, intent_fingerprint,
    issue_authorization, verify_fill,
)


class IntentFingerprintTests(unittest.TestCase):
    def intent(self):
        return OrderIntent(
            intent_id="intent-01", portfolio_id="portfolio-A", strategy_id="strategy-X",
            venue="DEX:THORCHAIN", market="BTC/USDC", side="BUY",
            base_asset="BTC", quote_asset="USDC", quantity=D("0.0100"),
            limit_price=D("90000.00"), max_fee=D("4.25"), fee_asset="USDC",
            quote_version="quote-v7",
        )

    def fill(self, **changes):
        values = dict(
            intent_id="intent-01", portfolio_id="portfolio-A", strategy_id="strategy-X",
            venue="DEX:THORCHAIN", market="BTC/USDC", side="BUY",
            base_asset="BTC", quote_asset="USDC", filled_quantity=D("0.004"),
            execution_price=D("89950.25"), fee_amount=D("1.10"), fee_asset="USDC",
            quote_version="quote-v7", fill_id="fill-1",
        )
        values.update(changes)
        return FillEvidence(**values)

    def test_canonical_decimal_spellings_have_same_fingerprint(self):
        a = self.intent()
        b = replace(a, quantity=D("0.01"), limit_price=D("9.000000E+4"))
        self.assertEqual(intent_fingerprint(a), intent_fingerprint(b))

    def test_partial_fill_within_authorized_bounds_passes(self):
        self.assertTrue(verify_fill(self.intent(), issue_authorization(self.intent(), "risk-1"), self.fill()))

    def test_full_quantity_fill_passes(self):
        intent = replace(self.intent(), quantity=D("0.01"))
        fill = self.fill(filled_quantity=D("0.01"))
        self.assertTrue(verify_fill(intent, issue_authorization(intent, "risk-1"), fill))

    def test_each_identity_dimension_is_bound(self):
        intent = self.intent()
        auth = issue_authorization(intent, "risk-1")
        for field, value in (
            ("portfolio_id", "portfolio-B"), ("strategy_id", "strategy-Y"),
            ("venue", "OTHER"), ("market", "BTC/USDT"), ("side", "SELL"),
            ("base_asset", "ETH"), ("quote_asset", "USDT"),
            ("fee_asset", "BTC"), ("quote_version", "quote-v8"),
            ("intent_id", "intent-02"),
        ):
            with self.subTest(field=field):
                with self.assertRaises(FingerprintError):
                    verify_fill(intent, auth, self.fill(**{field: value}))

    def test_quantity_over_authorization_rejected(self):
        intent = self.intent()
        with self.assertRaises(FingerprintError):
            verify_fill(intent, issue_authorization(intent, "risk-1"),
                        self.fill(filled_quantity=D("0.010001")))

    def test_buy_price_above_limit_rejected(self):
        intent = self.intent()
        with self.assertRaises(FingerprintError):
            verify_fill(intent, issue_authorization(intent, "risk-1"),
                        self.fill(execution_price=D("90000.0001")))

    def test_sell_price_below_limit_rejected(self):
        intent = replace(self.intent(), side="SELL")
        auth = issue_authorization(intent, "risk-1")
        fill = self.fill(side="SELL", execution_price=D("89999.99"))
        with self.assertRaises(FingerprintError):
            verify_fill(intent, auth, fill)

    def test_fee_above_limit_rejected(self):
        intent = self.intent()
        with self.assertRaises(FingerprintError):
            verify_fill(intent, issue_authorization(intent, "risk-1"),
                        self.fill(fee_amount=D("4.250001")))

    def test_tampered_intent_after_authorization_rejected(self):
        original = self.intent()
        auth = issue_authorization(original, "risk-1")
        changed = replace(original, quantity=D("0.02"))
        with self.assertRaises(FingerprintError):
            verify_fill(changed, auth, self.fill())

    def test_denied_or_malformed_authorization_rejected(self):
        with self.assertRaises(FingerprintError):
            from risk_intent_fingerprint import RiskAuthorization
            RiskAuthorization("intent-01", "not-a-hash", "risk-1")
        with self.assertRaises(FingerprintError):
            from risk_intent_fingerprint import RiskAuthorization
            RiskAuthorization("intent-01", "0" * 64, "risk-1", allowed=False)

    def test_bool_and_non_finite_money_values_rejected(self):
        with self.assertRaises(FingerprintError):
            replace(self.intent(), quantity=True)
        with self.assertRaises(FingerprintError):
            replace(self.intent(), limit_price=D("NaN"))

    def test_fill_id_required(self):
        intent = self.intent()
        with self.assertRaises(FingerprintError):
            self.fill(fill_id=" ")


if __name__ == "__main__":
    unittest.main()
