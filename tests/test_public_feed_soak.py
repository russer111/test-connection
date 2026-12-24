from __future__ import annotations

import sys

import pytest

from bot.public_feed_soak import parse_args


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
