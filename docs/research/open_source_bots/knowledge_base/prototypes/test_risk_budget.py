"""Deterministic tests for the isolated original risk-budget prototype."""
import unittest
from decimal import Decimal as D

from risk_budget import SpotSizingInput, size_spot_position


def sample(**overrides):
    values = dict(
        equity_quote=D("10000"),
        remaining_risk_quote=D("100"),
        entry_price=D("100"),
        stop_distance_fraction=D("0.05"),
        round_trip_fee_fraction=D("0.002"),
        slippage_fraction=D("0.003"),
        max_notional_fraction=D("0.50"),
        available_quote=D("10000"),
        quantity_step=D("0.001"),
    )
    values.update(overrides)
    return SpotSizingInput(**values)


class SpotRiskBudgetTests(unittest.TestCase):
    def test_risk_cap_is_applied_and_quantity_is_step_rounded(self):
        result = size_spot_position(sample())
        self.assertEqual(result.quantity_base, D("17.857"))
        self.assertLessEqual(result.modeled_loss_quote, D("100"))
        self.assertEqual(result.quantity_base % D("0.001"), D("0"))

    def test_notional_cap_can_be_tighter_than_risk_cap(self):
        result = size_spot_position(sample(max_notional_fraction=D("0.01")))
        self.assertEqual(result.quantity_base, D("1.000"))
        self.assertEqual(result.notional_quote, D("100"))

    def test_available_balance_is_an_independent_cap(self):
        result = size_spot_position(sample(available_quote=D("250")))
        self.assertEqual(result.quantity_base, D("2.500"))
        self.assertEqual(result.notional_quote, D("250"))

    def test_rounding_down_never_exceeds_risk_budget(self):
        result = size_spot_position(sample(quantity_step=D("0.03")))
        self.assertLessEqual(result.modeled_loss_quote, D("100"))
        self.assertEqual(result.quantity_base % D("0.03"), D("0"))

    def test_rejects_zero_modeled_risk(self):
        with self.assertRaises(ValueError):
            size_spot_position(sample(
                stop_distance_fraction=D("0"),
                round_trip_fee_fraction=D("0"),
                slippage_fraction=D("0"),
            ))

    def test_rejects_fraction_over_one(self):
        with self.assertRaises(ValueError):
            size_spot_position(sample(max_notional_fraction=D("1.01")))

    def test_rejects_float_inputs(self):
        with self.assertRaises(TypeError):
            size_spot_position(sample(entry_price=100.0))


if __name__ == "__main__":
    unittest.main()
