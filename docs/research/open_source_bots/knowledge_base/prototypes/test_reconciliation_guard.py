import unittest
from decimal import Decimal as D
from reconciliation_guard import OrderIntent, OrderStatus, ReconciliationError


class ReconciliationGuardTests(unittest.TestCase):
    def make_order(self):
        return OrderIntent("client-1", D("1.0"))

    def test_timeout_is_unknown_not_rejection(self):
        order = self.make_order()
        order.mark_submit_timeout()
        self.assertEqual(order.status, OrderStatus.UNKNOWN)
        self.assertTrue(order.unresolved)
        self.assertFalse(order.may_submit_replacement())

    def test_retry_requires_proven_idempotency(self):
        order = self.make_order()
        order.mark_submit_timeout()
        self.assertFalse(order.may_retry_same_command(venue_idempotency_proven=False))
        self.assertTrue(order.may_retry_same_command(venue_idempotency_proven=True))

    def test_non_authoritative_evidence_cannot_resolve(self):
        order = self.make_order()
        order.mark_submit_timeout()
        with self.assertRaises(ReconciliationError):
            order.apply_venue_status(OrderStatus.CANCELED, D("0"), authoritative=False)
        self.assertTrue(order.unresolved)

    def test_duplicate_trade_id_is_idempotent(self):
        order = self.make_order()
        self.assertTrue(order.record_fill("trade-1", D("0.4")))
        self.assertFalse(order.record_fill("trade-1", D("0.4")))
        self.assertEqual(order.filled_qty, D("0.4"))

    def test_duplicate_trade_id_conflict_fails(self):
        order = self.make_order()
        order.record_fill("trade-1", D("0.4"))
        with self.assertRaises(ReconciliationError):
            order.record_fill("trade-1", D("0.5"))

    def test_overfill_is_rejected(self):
        order = self.make_order()
        order.record_fill("trade-1", D("0.7"))
        with self.assertRaises(ReconciliationError):
            order.record_fill("trade-2", D("0.4"))

    def test_authoritative_cancel_allows_remaining_replacement(self):
        order = self.make_order()
        order.record_fill("trade-1", D("0.3"))
        order.apply_venue_status(OrderStatus.CANCELED, D("0.3"), authoritative=True)
        self.assertEqual(order.remaining_qty, D("0.7"))
        self.assertTrue(order.may_submit_replacement())

    def test_filled_order_cannot_be_replaced(self):
        order = self.make_order()
        order.record_fill("trade-1", D("1.0"))
        self.assertEqual(order.status, OrderStatus.FILLED)
        self.assertFalse(order.may_submit_replacement())

    def test_cumulative_fill_requires_trade_evidence(self):
        order = self.make_order()
        with self.assertRaises(ReconciliationError):
            order.apply_venue_status(OrderStatus.PARTIALLY_FILLED, D("0.2"), authoritative=True)

    def test_terminal_venue_report_resolves_ambiguous_submission(self):
        order = self.make_order()
        order.mark_submit_timeout()
        order.apply_venue_status(OrderStatus.REJECTED, D("0"), authoritative=True)
        self.assertFalse(order.unresolved)
        self.assertTrue(order.may_submit_replacement())


if __name__ == "__main__":
    unittest.main()
