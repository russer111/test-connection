"""Tests for the isolated order-book integrity guard."""
import unittest

from order_book_integrity import (
    BookState, Decision, accept_snapshot, apply_diff, signal_eligible,
)


class OrderBookIntegrityTests(unittest.TestCase):
    def test_fresh_snapshot_is_accepted(self):
        state = accept_snapshot(100, 1_000, 1_050, 500)
        self.assertTrue(state.healthy)
        self.assertEqual(state.last_update_id, 100)

    def test_stale_snapshot_is_rejected(self):
        with self.assertRaises(ValueError):
            accept_snapshot(100, 1_000, 2_000, 500)

    def test_contiguous_diff_is_accepted(self):
        state = accept_snapshot(100, 1_000, 1_050, 500)
        result = apply_diff(state, 101, 103, 1_100, 1_150, 500)
        self.assertEqual(result.decision, Decision.ACCEPTED)
        self.assertEqual(result.state.last_update_id, 103)

    def test_overlapping_diff_is_accepted_when_it_covers_next_id(self):
        state = accept_snapshot(100, 1_000, 1_050, 500)
        result = apply_diff(state, 99, 102, 1_100, 1_150, 500)
        self.assertEqual(result.decision, Decision.ACCEPTED)
        self.assertEqual(result.state.last_update_id, 102)

    def test_old_duplicate_diff_is_ignored(self):
        state = accept_snapshot(100, 1_000, 1_050, 500)
        result = apply_diff(state, 90, 100, 1_100, 1_150, 500)
        self.assertEqual(result.decision, Decision.DUPLICATE)
        self.assertEqual(result.state.last_update_id, 100)

    def test_sequence_gap_requires_resnapshot(self):
        state = accept_snapshot(100, 1_000, 1_050, 500)
        result = apply_diff(state, 103, 105, 1_100, 1_150, 500)
        self.assertEqual(result.decision, Decision.RESYNC_REQUIRED)
        self.assertFalse(result.state.healthy)

    def test_stale_diff_invalidates_book(self):
        state = accept_snapshot(100, 1_000, 1_050, 500)
        result = apply_diff(state, 101, 101, 1_000, 2_000, 500)
        self.assertEqual(result.decision, Decision.RESYNC_REQUIRED)

    def test_invalid_sequence_range_invalidates_book(self):
        state = accept_snapshot(100, 1_000, 1_050, 500)
        result = apply_diff(state, 102, 101, 1_100, 1_150, 500)
        self.assertEqual(result.decision, Decision.RESYNC_REQUIRED)

    def test_diff_without_snapshot_requires_resync(self):
        result = apply_diff(BookState(), 1, 1, 100, 100, 500)
        self.assertEqual(result.decision, Decision.RESYNC_REQUIRED)

    def test_signal_requires_fresh_healthy_book(self):
        state = accept_snapshot(100, 1_000, 1_050, 500)
        self.assertTrue(signal_eligible(state, 1_400, 500))
        self.assertFalse(signal_eligible(state, 1_600, 500))


if __name__ == "__main__":
    unittest.main()
