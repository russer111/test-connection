import unittest
from decimal import Decimal as D
from types import SimpleNamespace
from market_data_quorum_gate import evaluate_quorum_gate


class QuorumGateTests(unittest.TestCase):
    def assessment(self, **changes):
        values = dict(status="eligible", independent_source_count=3,
                      selected_source_ids=("a", "b", "c"), median_price=D("90000"),
                      max_deviation_bps=D("10"))
        values.update(changes)
        return SimpleNamespace(**values)

    def test_valid_independent_quorum_passes(self):
        result = evaluate_quorum_gate(self.assessment())
        self.assertTrue(result.allowed)
        self.assertEqual(result.selected_source_ids, ("a", "b", "c"))

    def test_insufficient_count_blocks(self):
        result = evaluate_quorum_gate(self.assessment(independent_source_count=2))
        self.assertFalse(result.allowed)
        self.assertIn("independent_source_quorum_insufficient", result.reasons)

    def test_blocked_assessment_blocks_even_if_count_is_high(self):
        result = evaluate_quorum_gate(self.assessment(status="blocked", independent_source_count=5))
        self.assertFalse(result.allowed)

    def test_high_price_dispersion_blocks(self):
        result = evaluate_quorum_gate(self.assessment(max_deviation_bps=D("25.01")))
        self.assertFalse(result.allowed)
        self.assertIn("independent_source_price_dispersion_exceeded", result.reasons)

    def test_dispersion_at_threshold_passes(self):
        self.assertTrue(evaluate_quorum_gate(self.assessment(max_deviation_bps=D("25"))).allowed)

    def test_missing_median_blocks(self):
        result = evaluate_quorum_gate(self.assessment(median_price=None))
        self.assertFalse(result.allowed)

    def test_missing_dispersion_blocks(self):
        result = evaluate_quorum_gate(self.assessment(max_deviation_bps=None))
        self.assertFalse(result.allowed)

    def test_float_threshold_rejected(self):
        with self.assertRaises(ValueError):
            evaluate_quorum_gate(self.assessment(), max_deviation_bps=25.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
