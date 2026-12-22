from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.market_data_evidence import AggregateTradeObservation
from bot.market_data_sources import SourceLineage
from bot.market_data_continuity import ProviderTradeContinuityTracker


NOW = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
LINEAGE = SourceLineage(
    provider_id="test",
    upstream_ids=("exchange:test",),
    instrument="BTC-USDT",
    market_type="spot",
    endpoint="public websocket",
)


def observation(trade_id, *, count=1, second=0, payload_hash=None):
    return AggregateTradeObservation(
        source_id="test_spot_trades",
        lineage=LINEAGE,
        instrument="BTC-USDT",
        trade_id=str(trade_id),
        event_time=NOW + timedelta(seconds=second),
        received_at=NOW + timedelta(seconds=second),
        price=Decimal("90000"),
        quantity=Decimal("0.01"),
        taker_side="buy",
        aggregation_count=count,
        aggregation_semantics="test provider aggregation",
        raw_payload_sha256=payload_hash or f"{trade_id:064x}",
    )


def tracker(mode="single_id"):
    return ProviderTradeContinuityTracker(
        source_id="test_spot_trades",
        instrument="BTC-USDT",
        identity_mode=mode,
    )


def test_single_id_mode_proves_consecutive_ids_and_marks_gap_sticky():
    flow = tracker()
    baseline = flow.observe(observation(100))
    assert baseline.outcome == "baseline"
    assert baseline.continuity_proven is False
    contiguous = flow.observe(observation(101, second=1))
    assert contiguous.outcome == "contiguous"
    assert contiguous.coverage == "observed_contiguous"
    assert contiguous.continuity_proven is True

    gap = flow.observe(observation(104, second=2))
    assert gap.outcome == "gap"
    assert gap.expected_start_id == "102"
    assert gap.coverage == "incomplete"
    assert gap.continuity_proven is False

    later = flow.observe(observation(105, second=3))
    assert later.outcome == "contiguous"
    assert later.coverage == "incomplete"


def test_identical_replay_is_duplicate_but_conflicting_identity_blocks():
    flow = tracker()
    first = observation(10)
    assert flow.observe(first).outcome == "baseline"
    assert flow.observe(first).outcome == "duplicate"

    conflicting = observation(10, payload_hash="f" * 64)
    result = flow.observe(conflicting)
    assert result.outcome == "identity_conflict"
    assert result.coverage == "incomplete"


def test_out_of_order_event_time_is_not_accepted():
    flow = tracker()
    flow.observe(observation(10, second=2))
    result = flow.observe(observation(11, second=1))
    assert result.outcome == "out_of_order"
    assert result.coverage == "incomplete"


def test_inclusive_range_mode_uses_aggregation_count_not_fake_single_ids():
    flow = tracker("inclusive_range")
    assert flow.observe(observation(102, count=3)).outcome == "baseline"
    result = flow.observe(observation(104, count=2, second=1))
    assert result.outcome == "contiguous"
    assert result.observed_start_id == "103"
    assert result.observed_end_id == "104"
    assert result.coverage == "observed_contiguous"


def test_inclusive_range_detects_gap_and_overlap():
    flow = tracker("inclusive_range")
    flow.observe(observation(10, count=2))
    gap = flow.observe(observation(14, count=2, second=1))
    assert gap.outcome == "gap"
    assert gap.expected_start_id == "11"

    flow.reset()
    flow.observe(observation(10, count=3))
    overlap = flow.observe(observation(11, count=2, second=1))
    assert overlap.outcome == "overlap"
    assert overlap.coverage == "incomplete"


def test_single_id_rejects_aggregation_count_that_would_change_identity_semantics():
    flow = tracker("single_id")
    with pytest.raises(ValueError, match="aggregation_count=1"):
        flow.observe(observation(10, count=2))


def test_trade_ids_over_40_digits_are_rejected():
    flow = tracker()
    with pytest.raises(ValueError, match="40 digits"):
        flow.observe(observation("1" * 41, payload_hash="a" * 64))


@pytest.mark.parametrize("trade_id", ["١", "-1"])
def test_trade_ids_must_be_ascii_decimal(trade_id):
    flow = tracker()
    item = observation(1)
    invalid = AggregateTradeObservation(
        source_id=item.source_id,
        lineage=item.lineage,
        instrument=item.instrument,
        trade_id=trade_id,
        event_time=item.event_time,
        received_at=item.received_at,
        price=item.price,
        quantity=item.quantity,
        taker_side=item.taker_side,
        aggregation_count=item.aggregation_count,
        aggregation_semantics=item.aggregation_semantics,
        raw_payload_sha256=item.raw_payload_sha256,
    )
    with pytest.raises(ValueError, match="ASCII decimal"):
        flow.observe(invalid)


def test_tracker_rejects_cross_source_observations():
    flow = tracker()
    item = observation(1)
    wrong_source = AggregateTradeObservation(
        source_id="another_source",
        lineage=item.lineage,
        instrument=item.instrument,
        trade_id=item.trade_id,
        event_time=item.event_time,
        received_at=item.received_at,
        price=item.price,
        quantity=item.quantity,
        taker_side=item.taker_side,
        aggregation_count=item.aggregation_count,
        aggregation_semantics=item.aggregation_semantics,
        raw_payload_sha256=item.raw_payload_sha256,
    )
    with pytest.raises(ValueError, match="source_id"):
        flow.observe(wrong_source)


def test_tracker_rejects_instrument_mismatch():
    flow = tracker()
    item = observation(1)
    wrong_instrument = AggregateTradeObservation(
        source_id=item.source_id,
        lineage=SourceLineage(
            provider_id="test",
            upstream_ids=("exchange:test",),
            instrument="ETH-USDT",
            market_type="spot",
            endpoint="public websocket",
        ),
        instrument="ETH-USDT",
        trade_id=item.trade_id,
        event_time=item.event_time,
        received_at=item.received_at,
        price=item.price,
        quantity=item.quantity,
        taker_side=item.taker_side,
        aggregation_count=item.aggregation_count,
        aggregation_semantics=item.aggregation_semantics,
        raw_payload_sha256=item.raw_payload_sha256,
    )
    with pytest.raises(ValueError, match="instrument"):
        flow.observe(wrong_instrument)


def test_provider_metadata_is_optional_and_does_not_constrain_other_providers():
    item = observation(1)
    assert item.provider_metadata == ()
    okx_like = AggregateTradeObservation(
        source_id=item.source_id,
        lineage=item.lineage,
        instrument=item.instrument,
        trade_id=item.trade_id,
        event_time=item.event_time,
        received_at=item.received_at,
        price=item.price,
        quantity=item.quantity,
        taker_side=item.taker_side,
        aggregation_count=item.aggregation_count,
        aggregation_semantics=item.aggregation_semantics,
        raw_payload_sha256=item.raw_payload_sha256,
        provider_metadata=(("okx.source", "1"),),
    )
    assert okx_like.provider_metadata == (("okx.source", "1"),)


@pytest.mark.parametrize(
    "metadata",
    [
        ["okx.source", "1"],
        (("", "1"),),
        (("provider.field", 1),),
        (("provider.field", "a"), ("provider.field", "b")),
    ],
)
def test_provider_metadata_rejects_mutable_or_ambiguous_values(metadata):
    item = observation(1)
    with pytest.raises(ValueError, match="provider_metadata"):
        AggregateTradeObservation(
            source_id=item.source_id,
            lineage=item.lineage,
            instrument=item.instrument,
            trade_id=item.trade_id,
            event_time=item.event_time,
            received_at=item.received_at,
            price=item.price,
            quantity=item.quantity,
            taker_side=item.taker_side,
            aggregation_count=item.aggregation_count,
            aggregation_semantics=item.aggregation_semantics,
            raw_payload_sha256=item.raw_payload_sha256,
            provider_metadata=metadata,
        )
