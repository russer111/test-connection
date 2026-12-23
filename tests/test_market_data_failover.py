from datetime import UTC, datetime, timedelta

import pytest

from bot.market_data_failover import (
    PROVIDER_PRIORITY,
    VenueHealth,
    select_active_venue,
)

NOW = datetime(2026, 12, 24, 12, 0, tzinfo=UTC)


def venue(provider, *, quote="USDT", book_age=1, trade_age=1, book_status="healthy",
          trade_status="healthy", lineage=None, provenance=True, persisted=True,
          integrity=True):
    roots = lineage if lineage is not None else {
        "binance": ("exchange:binance",),
        "okx_spot": ("exchange:okx",),
        "bybit_spot": ("exchange:bybit",),
        "coinbase_exchange": ("exchange:coinbase",),
        "kraken_spot": ("exchange:kraken",),
    }[provider]
    return VenueHealth(
        provider_id=provider,
        base_asset="BTC",
        quote_asset=quote,
        market_type="spot",
        book_status=book_status,
        trade_status=trade_status,
        book_event_time=NOW - timedelta(seconds=book_age),
        book_received_at=NOW - timedelta(seconds=max(0, book_age - 0.1)),
        trade_event_time=NOW - timedelta(seconds=trade_age),
        trade_received_at=NOW - timedelta(seconds=max(0, trade_age - 0.1)),
        book_integrity_valid=integrity,
        trade_integrity_valid=integrity,
        book_persisted=persisted,
        trade_persisted=persisted,
        provenance_valid=provenance,
        upstream_ids=roots,
    )


def test_priority_includes_bybit_and_prefers_binance_when_all_are_healthy():
    assert "bybit_spot" in PROVIDER_PRIORITY
    report = select_active_venue(
        [venue(provider) for provider in PROVIDER_PRIORITY],
        now=NOW, base_asset="BTC", quote_asset="USDT",
    )
    assert report.selected_provider_id == "binance"
    assert report.reason == "preferred_healthy_venue"


def test_automatically_fails_over_from_binance_to_next_healthy_same_quote_venue():
    report = select_active_venue(
        [
            venue("binance", book_status="degraded"),
            venue("okx_spot"),
            venue("bybit_spot"),
        ],
        now=NOW, base_asset="BTC", quote_asset="USDT",
    )
    assert report.selected_provider_id == "okx_spot"
    assert dict(report.excluded)["binance"] == "book_not_healthy"


def test_skips_venue_with_healthy_book_but_unhealthy_trade_stream():
    report = select_active_venue(
        [venue("binance", trade_status="degraded"), venue("bybit_spot")],
        now=NOW, base_asset="BTC", quote_asset="USDT",
    )
    assert report.selected_provider_id == "bybit_spot"


def test_sticky_fallback_does_not_flap_back_when_primary_recovers():
    report = select_active_venue(
        [venue("binance"), venue("bybit_spot")],
        now=NOW, base_asset="BTC", quote_asset="USDT",
        current_provider_id="bybit_spot",
    )
    assert report.selected_provider_id == "bybit_spot"
    assert report.reason == "retained_healthy_active_venue"


def test_switches_away_from_current_venue_when_it_becomes_unhealthy():
    report = select_active_venue(
        [venue("binance"), venue("bybit_spot", trade_status="degraded")],
        now=NOW, base_asset="BTC", quote_asset="USDT",
        current_provider_id="bybit_spot",
    )
    assert report.selected_provider_id == "binance"


@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [
        ({"book_age": 31}, "book_event_stale"),
        ({"trade_age": 31}, "trade_event_stale"),
        ({"provenance": False}, "provenance_invalid"),
        ({"persisted": False}, "evidence_not_persisted"),
        ({"integrity": False}, "protocol_integrity_not_validated"),
        ({"lineage": ()}, "upstream_lineage_missing_or_unexpected"),
    ],
)
def test_invalid_evidence_never_qualifies_for_failover(kwargs, reason):
    report = select_active_venue(
        [venue("bybit_spot", **kwargs)],
        now=NOW, base_asset="BTC", quote_asset="USDT",
    )
    assert report.selected_provider_id is None
    assert dict(report.excluded)["bybit_spot"] == reason


def test_usd_markets_are_not_silently_substituted_for_usdt():
    report = select_active_venue(
        [venue("coinbase_exchange", quote="USD"), venue("kraken_spot", quote="USD")],
        now=NOW, base_asset="BTC", quote_asset="USDT",
    )
    assert report.selected_provider_id is None
    assert set(dict(report.excluded).values()) == {"instrument_quote_mismatch"}


def test_missing_sources_fail_closed():
    report = select_active_venue([], now=NOW, base_asset="BTC", quote_asset="USDT")
    assert report.selected_provider_id is None
    assert report.reason == "no_eligible_venue"


def test_future_dated_event_is_rejected():
    future = venue("bybit_spot", book_age=-5)
    report = select_active_venue(
        [future], now=NOW, base_asset="BTC", quote_asset="USDT",
    )
    assert report.selected_provider_id is None
    assert dict(report.excluded)["bybit_spot"] == "book_event_time_in_future"
