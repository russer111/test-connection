"""Translate isolated venue-local transport samples into typed L2 evidence."""
from __future__ import annotations

from bot.independent_orderbook_transports import BookTransportSample
from bot.market_data_evidence import L2BookObservation, canonical_payload_sha256
from bot.market_data_sources import SourceLineage

_NO_SEQUENCE = "venue_protocol_has_no_monotonic_sequence_cursor"


def _build_observation(
    sample: BookTransportSample,
    *,
    expected_provider: str,
    source_id: str,
    upstream_id: str,
    endpoint: str,
    instrument_separator: str,
    evidence_hash_semantics: str,
    provider_metadata: tuple[tuple[str, str], ...],
) -> L2BookObservation:
    book = sample.book
    if book.provider != expected_provider:
        raise ValueError("transport sample provider does not match observation adapter")
    if book.event_time is None:
        raise ValueError("transport sample has no exchange event timestamp")
    if not isinstance(book.instrument, str) or book.instrument.count(instrument_separator) != 1:
        raise ValueError("venue instrument does not match expected base/quote format")
    base_asset, quote_asset = book.instrument.split(instrument_separator, 1)
    if not base_asset or not quote_asset:
        raise ValueError("venue instrument has an empty base or quote asset")

    lineage = SourceLineage(
        provider_id=expected_provider,
        upstream_ids=(upstream_id,),
        instrument=book.instrument,
        market_type="spot",
        endpoint=endpoint,
    )
    normalized_book_sha256 = canonical_payload_sha256({
        "provider_id": expected_provider,
        "instrument": book.instrument,
        "bids": [[str(price), str(quantity)] for price, quantity in book.bids],
        "asks": [[str(price), str(quantity)] for price, quantity in book.asks],
    })
    return L2BookObservation(
        source_id=source_id,
        lineage=lineage,
        instrument=book.instrument,
        base_asset=base_asset,
        quote_asset=quote_asset,
        event_time=book.event_time,
        received_at=sample.received_at,
        sequence_id=None,
        sequence_semantics=_NO_SEQUENCE,
        bids=book.bids,
        asks=book.asks,
        raw_payload_sha256=sample.raw_payload_sha256,
        snapshot_payload_sha256=sample.snapshot_payload_sha256,
        snapshot_received_at=sample.snapshot_received_at,
        applied_event_count=sample.update_event_count,
        provider_metadata=provider_metadata,
        previous_evidence_sha256=sample.previous_evidence_sha256,
        evidence_sha256=sample.evidence_chain_sha256,
        evidence_hash_semantics=evidence_hash_semantics,
        normalized_book_sha256=normalized_book_sha256,
    )


def coinbase_exchange_l2_observation(sample: BookTransportSample) -> L2BookObservation:
    """Map public Coinbase Exchange level2_batch evidence without inventing a sequence."""
    return _build_observation(
        sample,
        expected_provider="coinbase_exchange",
        source_id="coinbase_exchange_spot_l2",
        upstream_id="exchange:coinbase",
        endpoint="wss://ws-feed.exchange.coinbase.com#level2_batch",
        instrument_separator="-",
        evidence_hash_semantics="coinbase_exchange_spot_l2_snapshot_update_chain_v1",
        provider_metadata=(("channel", "level2_batch"),),
    )


def kraken_spot_v2_l2_observation(sample: BookTransportSample) -> L2BookObservation:
    """Map Kraken Spot v2 checksum-verified evidence without inventing a sequence."""
    checksum = sample.book.checksum
    if type(checksum) is not int or not 0 <= checksum <= 0xFFFFFFFF:
        raise ValueError("Kraken transport sample is missing a valid CRC32 checksum")
    return _build_observation(
        sample,
        expected_provider="kraken_spot",
        source_id="kraken_spot_v2_l2",
        upstream_id="exchange:kraken",
        endpoint="wss://ws.kraken.com/v2#book",
        instrument_separator="/",
        evidence_hash_semantics="kraken_spot_v2_l2_snapshot_checksum_update_chain_v1",
        provider_metadata=(
            ("channel", "book"),
            ("checksum_crc32", str(checksum)),
        ),
    )
