import unittest
from decimal import Decimal as D
from paper_execution_model import BookLevel, BookSnapshot, SimulationError, simulate_marketable_order


class PaperExecutionModelTests(unittest.TestCase):
    def book(self, **changes):
        values = dict(
            venue="cex-read-only", symbol="BTC/USDT", observed_at_epoch=1000,
            sequence_status="sequence_synchronised", sequence_id="seq-42",
            bids=(BookLevel(D("99"), D("1")), BookLevel(D("98"), D("2"))),
            asks=(BookLevel(D("101"), D("1")), BookLevel(D("102"), D("2"))),
        )
        values.update(changes)
        return BookSnapshot(**values)

    def test_buy_consumes_asks_and_computes_vwap(self):
        result = simulate_marketable_order(self.book(), side="BUY", quantity=D("1.5"), now_epoch=1001)
        self.assertEqual(result.filled_quantity, D("1.5"))
        self.assertEqual(result.quote_notional, D("152"))
        self.assertEqual(result.vwap, D("152") / D("1.5"))
        self.assertTrue(result.fully_filled)

    def test_sell_consumes_bids_and_computes_vwap(self):
        result = simulate_marketable_order(self.book(), side="SELL", quantity=D("1.5"), now_epoch=1001)
        self.assertEqual(result.quote_notional, D("148"))
        self.assertEqual(result.vwap, D("148") / D("1.5"))

    def test_insufficient_depth_returns_partial_fill(self):
        result = simulate_marketable_order(self.book(), side="BUY", quantity=D("5"), now_epoch=1001)
        self.assertEqual(result.filled_quantity, D("3"))
        self.assertEqual(result.remaining_quantity, D("2"))
        self.assertFalse(result.fully_filled)

    def test_limit_price_caps_consumed_levels(self):
        result = simulate_marketable_order(self.book(), side="BUY", quantity=D("2"), now_epoch=1001, limit_price=D("101"))
        self.assertEqual(result.filled_quantity, D("1"))
        self.assertEqual(result.remaining_quantity, D("1"))

    def test_misordered_levels_rejected(self):
        with self.assertRaises(SimulationError):
            self.book(asks=(BookLevel(D("102"), D("1")), BookLevel(D("101"), D("1"))))

    def test_stale_snapshot_rejected(self):
        with self.assertRaises(SimulationError):
            simulate_marketable_order(self.book(), side="BUY", quantity=D("1"), now_epoch=1006)

    def test_unsynchronized_snapshot_rejected(self):
        with self.assertRaises(SimulationError):
            self.book(sequence_status="gap_detected")

    def test_crossed_book_rejected(self):
        with self.assertRaises(SimulationError):
            self.book(bids=(BookLevel(D("102"), D("1")),))

    def test_fee_is_charged_in_quote_currency(self):
        result = simulate_marketable_order(self.book(), side="BUY", quantity=D("1"), now_epoch=1001, fee_bps=D("10"))
        self.assertEqual(result.fee_quote, D("0.101"))

    def test_adverse_buffer_is_applied_to_buy_and_sell(self):
        buy = simulate_marketable_order(self.book(), side="BUY", quantity=D("1"), now_epoch=1001, adverse_buffer_bps=D("10"))
        sell = simulate_marketable_order(self.book(), side="SELL", quantity=D("1"), now_epoch=1001, adverse_buffer_bps=D("10"))
        self.assertGreater(buy.vwap, D("101"))
        self.assertLess(sell.vwap, D("99"))

    def test_float_money_values_rejected(self):
        with self.assertRaises(SimulationError):
            simulate_marketable_order(self.book(), side="BUY", quantity=0.1, now_epoch=1001)

    def test_invalid_side_and_zero_quantity_rejected(self):
        with self.assertRaises(SimulationError):
            simulate_marketable_order(self.book(), side="HOLD", quantity=D("1"), now_epoch=1001)
        with self.assertRaises(SimulationError):
            simulate_marketable_order(self.book(), side="BUY", quantity=D("0"), now_epoch=1001)


if __name__ == "__main__":
    unittest.main(verbosity=2)
