from datetime import UTC, datetime
import hashlib
from decimal import Decimal

import pytest

from bot.market_data_evidence import L2BookObservation
from bot.market_data_sources import SourceLineage


NOW = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)
LINEAGE = SourceLineage(
    provider_id="test",
    upstream_ids=("exchange:test",),
    instrument="BTC-USDT",
    market_type="spot",
    endpoint="public websocket",
)


def book_observation(*, bids=None, asks=None, sequence_id="100", raw_payload_sha256="a" * 64, **extra):
    return L2BookObservation(
        source_id="test_spot_book",
        lineage=LINEAGE,
        instrument="BTC-USDT",
        base_asset="BTC",
        quote_asset="USDT",
        event_time=NOW,
        received_at=NOW,
        sequence_id=sequence_id,
        bids=bids if bids is not None else ((Decimal("100"), Decimal("2")),),
        asks=asks if asks is not None else ((Decimal("101"), Decimal("3")),),
        raw_payload_sha256=raw_payload_sha256,
        **extra,
    )


def test_l2_book_normalizes_numeric_levels_to_immutable_decimals():
    item = book_observation(bids=(("100.0", "2"),), asks=((101, 3),))
    assert item.bids == ((Decimal("100.0"), Decimal("2")),)
    assert item.asks == ((Decimal("101"), Decimal("3")),)
    assert isinstance(item.bids[0][0], Decimal)
    assert isinstance(item.asks[0][1], Decimal)


@pytest.mark.parametrize("field", ["bids", "asks"])
def test_l2_book_rejects_mutable_level_containers(field):
    levels = [[Decimal("100"), Decimal("2")]]
    with pytest.raises(ValueError, match=f"{field} must be a non-empty tuple"):
        book_observation(**{field: levels})


@pytest.mark.parametrize(
    ("field", "levels"),
    [
        ("bids", (("not-a-price", "2"),)),
        ("asks", (("101", "not-a-quantity"),)),
        ("bids", (("NaN", "2"),)),
        ("asks", (("101", "Infinity"),)),
    ],
)
def test_l2_book_rejects_malformed_or_non_finite_decimal_levels(field, levels):
    with pytest.raises(ValueError, match=field):
        book_observation(**{field: levels})


def test_l2_book_rejects_unsorted_and_duplicate_price_levels():
    with pytest.raises(ValueError, match="bids must be strictly price sorted"):
        book_observation(bids=(("100", "1"), ("100", "2")))
    with pytest.raises(ValueError, match="asks must be strictly price sorted"):
        book_observation(asks=(("102", "1"), ("101", "2")))


def test_l2_book_rejects_crossed_top_of_book_after_normalization():
    with pytest.raises(ValueError, match="must not be crossed"):
        book_observation(bids=(("101", "1"),), asks=(("101", "2"),))



def test_l2_book_allows_missing_venue_sequence_only_with_explicit_protocol_semantics():
    with pytest.raises(ValueError, match="sequence_semantics"):
        book_observation(sequence_id=None)

    snapshot_digest = "b" * 64
    chain = hashlib.sha256(
        b"test-spot-l2-snapshot-v1:" + bytes.fromhex(snapshot_digest)
    ).hexdigest()
    item = book_observation(
        sequence_id=None,
        sequence_semantics="venue_protocol_has_no_monotonic_sequence_cursor",
        snapshot_payload_sha256=snapshot_digest,
        snapshot_received_at=NOW,
        applied_event_count=0,
        raw_payload_sha256=snapshot_digest,
        event_payload_sha256=(),
        evidence_sha256=chain,
        evidence_hash_semantics="test_spot_l2_snapshot_update_chain_v1",
    )
    assert item.sequence_id is None
    assert item.applied_event_count == 0


def test_l2_book_rejects_boolean_update_count_for_sequence_less_venue():
    with pytest.raises(ValueError, match="applied_event_count"):
        book_observation(
            sequence_id=None,
            sequence_semantics="venue_protocol_has_no_monotonic_sequence_cursor",
            snapshot_payload_sha256="b" * 64,
            snapshot_received_at=NOW,
            applied_event_count=True,
            evidence_sha256="c" * 64,
            evidence_hash_semantics="test_spot_l2_snapshot_update_chain_v1",
        )
