from __future__ import annotations

import sys

import pytest

from bot.public_feed_soak import (
    _final_cursor_failure,
    _health_state_changed,
    _preflight_failure,
    parse_args,
)


def test_public_feed_soak_defaults_to_short_btc_usd_read_only_window(monkeypatch, tmp_path):
    monkeypatch.setattr(
        sys, "argv",
        ["public_feed_soak", "--output-dir", str(tmp_path)],
    )
    args = parse_args()
    assert args.market == "BTC:USD"
    assert args.duration_seconds == 900
    assert args.sample_interval_seconds == 15


def test_public_feed_soak_accepts_explicit_market_and_bounded_duration(monkeypatch, tmp_path):
    monkeypatch.setattr(
        sys, "argv",
        [
            "public_feed_soak", "--output-dir", str(tmp_path),
            "--market", "ETH:USD", "--duration-seconds", "7200",
            "--sample-interval-seconds", "30",
        ],
    )
    args = parse_args()
    assert args.market == "ETH:USD"
    assert args.duration_seconds == 7200
    assert args.sample_interval_seconds == 30


@pytest.mark.parametrize(
    "extra",
    [
        ["--duration-seconds", "59"],
        ["--duration-seconds", "86401"],
        ["--sample-interval-seconds", "4"],
        ["--market", "BTC:USDT:USD"],
        ["--market", "BTC:BTC"],
    ],
)
def test_public_feed_soak_rejects_unsafe_or_ambiguous_arguments(monkeypatch, tmp_path, extra):
    monkeypatch.setattr(
        sys, "argv",
        ["public_feed_soak", "--output-dir", str(tmp_path), *extra],
    )
    with pytest.raises(SystemExit):
        parse_args()


def test_preflight_gate_requires_both_venues_and_persisted_evidence():
    snapshot = {"heartbeats": [{"service_name": "soak_coinbase_exchange_spot", "status": "healthy"}, {"service_name": "soak_kraken_spot", "status": "healthy"}], "l2_rows_by_provider": {"coinbase_exchange": 1, "kraken_spot": 1}, "trade_rows_by_provider": {"coinbase_exchange": 1, "kraken_spot": 1}, "checkpoint_rows": 1, "coinbase_cursor_confirmed": True}
    assert _preflight_failure(snapshot) is None


@pytest.mark.parametrize("change, expected", [({"heartbeats": [{"service_name": "soak_coinbase_exchange_spot", "status": "degraded"}]}, "coinbase_exchange is not healthy"), ({"l2_rows_by_provider": {"coinbase_exchange": 0, "kraken_spot": 1}}, "coinbase_exchange has no persisted L2"), ({"trade_rows_by_provider": {"coinbase_exchange": 1, "kraken_spot": 0}}, "kraken_spot has no persisted trade"), ({"checkpoint_rows": 0}, "heartbeat checkpoint"), ({"coinbase_cursor_confirmed": False}, "latest persisted trade cursor")])
def test_preflight_gate_fails_closed_when_evidence_is_missing(change, expected):
    snapshot = {"heartbeats": [{"service_name": "soak_coinbase_exchange_spot", "status": "healthy"}, {"service_name": "soak_kraken_spot", "status": "healthy"}], "l2_rows_by_provider": {"coinbase_exchange": 1, "kraken_spot": 1}, "trade_rows_by_provider": {"coinbase_exchange": 1, "kraken_spot": 1}, "checkpoint_rows": 1, "coinbase_cursor_confirmed": True}
    snapshot.update(change)
    assert expected in _preflight_failure(snapshot)



def test_health_event_journal_only_records_state_transitions():
    previous = ("healthy", None)
    assert not _health_state_changed(previous, "healthy", None)
    assert _health_state_changed(previous, "degraded", "stale event")
    assert _health_state_changed(("degraded", "stale event"), "degraded", "new diagnostic")


def test_final_cursor_check_rejects_unconfirmed_trade_added_during_shutdown():
    assert _final_cursor_failure({"coinbase_cursor_consistent": True}) is None
    failure = _final_cursor_failure({"coinbase_cursor_consistent": False})
    assert "after collector shutdown" in failure
