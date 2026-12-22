from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.market_data_sources import (
    MarketDataObservation,
    SourceLineage,
    assess_independent_quorum,
    sources_are_independent,
)


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
HASH = "a" * 64


def observation(source_id, upstream, price="90000", *, age=1, revision=0):
    return MarketDataObservation(
        source_id=source_id,
        lineage=SourceLineage(
            provider_id=source_id or "test-provider",
            upstream_ids=tuple(upstream),
            instrument="BTC/USDT",
            market_type="spot",
            endpoint="public websocket",
        ),
        event_time=NOW - timedelta(seconds=age),
        received_at=NOW,
        price=Decimal(price),
        raw_payload_sha256=HASH,
        revision=revision,
    )


def test_independent_direct_venues_count_but_shared_aggregator_does_not_add_vote():
    observations = [
        observation("binance", ["exchange:binance"]),
        observation("coinbase", ["exchange:coinbase"]),
        observation("kraken", ["exchange:kraken"]),
        observation("okx", ["exchange:okx"]),
        observation("bybit", ["exchange:bybit"]),
        observation("coingecko", [
            "exchange:binance", "exchange:coinbase", "exchange:kraken",
            "exchange:okx", "exchange:bybit",
        ]),
        observation("cmc", [
            "exchange:binance", "exchange:coinbase", "exchange:kraken",
            "exchange:okx", "exchange:bybit",
        ]),
    ]
    report = assess_independent_quorum(observations, now=NOW, required_sources=5)

    assert report.eligible is True
    assert report.independent_source_count == 5
    assert set(report.selected_source_ids) == {"binance", "coinbase", "kraken", "okx", "bybit"}
    assert dict(report.excluded)["coingecko"] == "upstream_overlap"
    assert dict(report.excluded)["cmc"] == "upstream_overlap"


def test_unknown_lineage_never_counts_as_an_independent_vote():
    report = assess_independent_quorum(
        [observation("opaque_vendor", [])],
        now=NOW,
        required_sources=1,
    )
    assert report.eligible is False
    assert dict(report.excluded)["opaque_vendor"] == "lineage_unknown"


def test_stale_and_future_observations_are_excluded():
    report = assess_independent_quorum(
        [
            observation("fresh", ["exchange:fresh"]),
            observation("stale", ["exchange:stale"], age=5.1),
            observation("future", ["exchange:future"], age=-3),
        ],
        now=NOW,
        required_sources=1,
        max_age_seconds=5,
        max_future_skew_seconds=2,
    )
    assert report.eligible is True
    assert dict(report.excluded) == {"future": "future_dated", "stale": "stale"}


def test_quorum_reports_dispersion_without_claiming_truth():
    report = assess_independent_quorum(
        [
            observation("a", ["exchange:a"], "90000"),
            observation("b", ["exchange:b"], "90090"),
            observation("c", ["exchange:c"], "89910"),
        ],
        now=NOW,
        required_sources=3,
    )
    assert report.median_price == Decimal("90000")
    assert report.max_deviation_bps == Decimal("10.000")


def test_same_upstream_is_not_independent_and_distinct_upstreams_are():
    a = SourceLineage("vendor-a", ("exchange:binance",), "BTC/USDT", "spot", "ws")
    b = SourceLineage("vendor-b", ("exchange:binance",), "BTC/USDT", "spot", "api")
    c = SourceLineage("vendor-c", ("exchange:kraken",), "BTC/USD", "spot", "ws")
    unknown = SourceLineage("unknown", (), "BTC/USD", "spot", "api")
    assert sources_are_independent(a, b) is False
    assert sources_are_independent(a, c) is True
    assert sources_are_independent(a, unknown) is False


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"source_id": "", "upstream": ["exchange:x"]}, "source_id"),
        ({"source_id": "bad", "upstream": ["exchange:x"], "price": "NaN"}, "positive finite"),
        ({"source_id": "bad", "upstream": ["exchange:x"], "price": "0"}, "positive finite"),
    ],
)
def test_invalid_observations_are_rejected(kwargs, message):
    with pytest.raises(ValueError, match=message):
        observation(**kwargs)


def test_duplicate_source_ids_do_not_inflate_quorum():
    item = observation("one", ["exchange:one"])
    report = assess_independent_quorum([item, item], now=NOW, required_sources=2)
    assert report.independent_source_count == 1
    assert report.eligible is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("max_age_seconds", float("nan")),
        ("max_age_seconds", float("inf")),
        ("max_age_seconds", 0),
        ("max_age_seconds", True),
        ("max_future_skew_seconds", float("nan")),
        ("max_future_skew_seconds", float("inf")),
        ("max_future_skew_seconds", -1),
        ("max_future_skew_seconds", False),
    ],
)
def test_invalid_freshness_limits_fail_closed(field, value):
    with pytest.raises(ValueError, match=field):
        assess_independent_quorum(
            [observation("source", ["exchange:source"])],
            now=NOW,
            **{field: value},
        )



@pytest.mark.parametrize(
    ("received_offset", "persisted_offset", "expected_reason"),
    [
        (timedelta(seconds=3), None, "received_in_future"),
        (timedelta(seconds=-4), None, "received_before_event"),
        (None, timedelta(seconds=3), "persisted_in_future"),
        (None, timedelta(seconds=-3), "persisted_before_received"),
    ],
)
def test_inconsistent_receive_or_persistence_timestamps_are_excluded(
    received_offset, persisted_offset, expected_reason
):
    item = observation("clock-skew", ["exchange:clock-skew"])
    received_at = NOW + received_offset if received_offset is not None else NOW
    persisted_at = NOW + persisted_offset if persisted_offset is not None else None
    item = MarketDataObservation(
        source_id=item.source_id,
        lineage=item.lineage,
        event_time=item.event_time,
        received_at=received_at,
        persisted_at=persisted_at,
        price=item.price,
        raw_payload_sha256=item.raw_payload_sha256,
    )
    report = assess_independent_quorum(
        [item], now=NOW, required_sources=1, max_future_skew_seconds=2
    )
    assert report.eligible is False
    assert dict(report.excluded)["clock-skew"] == expected_reason
