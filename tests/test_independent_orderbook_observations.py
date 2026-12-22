from datetime import UTC, datetime, timedelta
import hashlib
from decimal import Decimal

import pytest

from bot.independent_orderbook_observations import (
    coinbase_exchange_l2_observation,
    kraken_spot_v2_l2_observation,
)
from bot.independent_orderbook_streams import ParsedBook
from bot.independent_orderbook_transports import BookTransportSample

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


def _sample(provider: str, instrument: str, *, checksum=None) -> BookTransportSample:
    book = ParsedBook(
        provider=provider,
        instrument=instrument,
        event_time=NOW,
        bids=((Decimal("100.00"), Decimal("2.000")),),
        asks=((Decimal("101.00"), Decimal("3.000")),),
        checksum=checksum,
    )
    snapshot_digest = "b" * 64
    event_digests = ("d" * 64, "e" * 64)
    chain = hashlib.sha256(
        f"{provider}-spot-l2-snapshot-v1:".encode("ascii")
        + bytes.fromhex(snapshot_digest)
    ).hexdigest()
    for digest in event_digests:
        chain = hashlib.sha256(
            f"{provider}-spot-l2-update-v1:".encode("ascii")
            + bytes.fromhex(chain) + bytes.fromhex(digest)
        ).hexdigest()
    return BookTransportSample(
        book=book,
        received_at=NOW + timedelta(seconds=1),
        snapshot_received_at=NOW - timedelta(seconds=1),
        raw_payload_sha256=event_digests[-1],
        snapshot_payload_sha256=snapshot_digest,
        event_payload_sha256=event_digests,
        evidence_chain_sha256=chain,
        update_event_count=len(event_digests),
    )


def test_coinbase_adapter_preserves_public_channel_lineage_and_no_sequence_semantics():
    sample = _sample("coinbase_exchange", "BTC-USD")
    observation = coinbase_exchange_l2_observation(sample)

    assert observation.source_id == "coinbase_exchange_spot_l2"
    assert observation.lineage.provider_id == "coinbase_exchange"
    assert observation.lineage.upstream_ids == ("exchange:coinbase",)
    assert observation.lineage.endpoint.endswith("#level2_batch")
    assert observation.instrument == "BTC-USD"
    assert (observation.base_asset, observation.quote_asset) == ("BTC", "USD")
    assert observation.sequence_id is None
    assert observation.sequence_semantics == "venue_protocol_has_no_monotonic_sequence_cursor"
    assert observation.snapshot_payload_sha256 == "b" * 64
    assert observation.snapshot_received_at == NOW - timedelta(seconds=1)
    assert observation.applied_event_count == 2
    assert observation.event_payload_sha256 == ("d" * 64, "e" * 64)
    assert observation.evidence_sha256 == sample.evidence_chain_sha256
    assert observation.provider_metadata == (("channel", "level2_batch"),)


def test_kraken_adapter_preserves_checksum_and_venue_lineage():
    observation = kraken_spot_v2_l2_observation(
        _sample("kraken_spot", "BTC/USD", checksum=974947235)
    )

    assert observation.source_id == "kraken_spot_v2_l2"
    assert observation.lineage.provider_id == "kraken_spot"
    assert observation.lineage.upstream_ids == ("exchange:kraken",)
    assert observation.lineage.endpoint.endswith("#book")
    assert observation.instrument == "BTC/USD"
    assert (observation.base_asset, observation.quote_asset) == ("BTC", "USD")
    assert observation.sequence_id is None
    assert observation.provider_metadata == (
        ("channel", "book"),
        ("checksum_crc32", "974947235"),
    )


def test_adapters_reject_mismatched_provider_and_instrument_format():
    with pytest.raises(ValueError, match="provider"):
        coinbase_exchange_l2_observation(_sample("kraken_spot", "BTC-USD"))
    with pytest.raises(ValueError, match="base/quote"):
        coinbase_exchange_l2_observation(_sample("coinbase_exchange", "BTC/USD"))
    with pytest.raises(ValueError, match="CRC32"):
        kraken_spot_v2_l2_observation(_sample("kraken_spot", "BTC/USD"))
