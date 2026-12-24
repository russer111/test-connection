from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.venue_market_data_contract import (
    VenueL2Sample,
    VenueMarketIdentity,
    VenueTradeSample,
    VenueMarketDataBundle,
)


NOW = datetime(2026, 12, 24, 0, 0, tzinfo=UTC)
DIGEST = "a" * 64


def identity(
    provider: str = "bybit_spot",
    instrument: str = "BTCUSDT",
    base: str = "BTC",
    quote: str = "USDT",
    market_type: str = "spot",
) -> VenueMarketIdentity:
    roots = {
        "binance": "exchange:binance",
        "okx_spot": "exchange:okx",
        "bybit_spot": "exchange:bybit",
        "coinbase_exchange": "exchange:coinbase",
        "kraken_spot": "exchange:kraken",
    }
    return VenueMarketIdentity(
        provider_id=provider,
        instrument=instrument,
        base_asset=base,
        quote_asset=quote,
        market_type=market_type,
        endpoint_id="public-ws",
        upstream_ids=(roots[provider],),
    )


def test_identity_accepts_exact_spot_market_and_provider_lineage():
    value = identity()
    assert value.instrument == "BTCUSDT"
    assert value.upstream_ids == ("exchange:bybit",)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"instrument": "BTCUSD"},
        {"instrument": "BTC-USDT", "base": "BTC", "quote": "USDC"},
        {"market_type": "perpetual"},
    ],
)
def test_identity_rejects_market_or_quote_substitution(kwargs):
    with pytest.raises(ValueError):
        identity(**kwargs)


def test_identity_rejects_unknown_provider_lineage():
    with pytest.raises(ValueError):
        VenueMarketIdentity(
            "bybit_spot", "BTCUSDT", "BTC", "USDT", "spot",
            "public-ws", ("exchange:binance",),
        )


def test_bybit_l2_contract_requires_native_update_and_cross_sequence():
    sample = VenueL2Sample(
        identity=identity(),
        source_id="bybit_spot_l2",
        event_time=NOW,
        received_at=NOW + timedelta(milliseconds=10),
        persisted_at=NOW + timedelta(milliseconds=20),
        persistence_receipt_id=101,
        raw_payload_sha256=DIGEST,
        normalized_book_sha256="b" * 64,
        sequence_id="123",
        sequence_semantics="bybit_update_id_and_cross_sequence",
        sequence_metadata={"update_id": 123, "cross_sequence": 456},
    )
    assert sample.sequence_id == "123"


def test_bybit_l2_rejects_mismatched_sequence_metadata():
    with pytest.raises(ValueError):
        VenueL2Sample(
            identity=identity(),
            source_id="bybit_spot_l2",
            event_time=NOW,
            received_at=NOW,
            persisted_at=NOW,
            persistence_receipt_id=202,
            raw_payload_sha256=DIGEST,
            normalized_book_sha256="b" * 64,
            sequence_id="122",
            sequence_semantics="bybit_update_id_and_cross_sequence",
            sequence_metadata={"update_id": 123, "cross_sequence": 456},
        )


def test_coinbase_requires_validated_sequence_continuity_marker():
    value = VenueL2Sample(
        identity=identity("coinbase_exchange", "BTC-USD", "BTC", "USD"),
        source_id="coinbase_exchange_spot_l2",
        event_time=NOW,
        received_at=NOW,
        persisted_at=NOW,
        persistence_receipt_id=202,
        raw_payload_sha256=DIGEST,
        normalized_book_sha256="b" * 64,
        sequence_id=None,
        sequence_semantics="coinbase_l2_batch_sequence",
        sequence_metadata={"sequence_valid": True},
    )
    assert value.identity.quote_asset == "USD"


def test_kraken_requires_validated_checksum_marker():
    value = VenueL2Sample(
        identity=identity("kraken_spot", "BTC/USD", "BTC", "USD"),
        source_id="kraken_spot_l2",
        event_time=NOW,
        received_at=NOW,
        persisted_at=NOW,
        persistence_receipt_id=202,
        raw_payload_sha256=DIGEST,
        normalized_book_sha256="b" * 64,
        sequence_id=None,
        sequence_semantics="kraken_crc32",
        sequence_metadata={"checksum_valid": True},
    )
    assert value.sequence_metadata["checksum_valid"] is True


def test_trade_contract_is_provider_scoped_and_normalizes_decimals():
    sample = VenueTradeSample(
        identity=identity(),
        source_id="bybit_spot_trades",
        venue_trade_id="same-id-on-another-venue-is-allowed",
        side="buy",
        price="90000.10",
        base_quantity=Decimal("0.001"),
        event_time=NOW,
        received_at=NOW,
        persisted_at=NOW,
        persistence_receipt_id=202,
        raw_payload_sha256=DIGEST,
        normalized_payload_sha256="c" * 64,
    )
    assert sample.price == Decimal("90000.10")
    assert sample.base_quantity == Decimal("0.001")


@pytest.mark.parametrize(
    "changes",
    [
        {"source_id": "okx_spot_trades"},
        {"side": "BUY"},
        {"price": "NaN"},
        {"base_quantity": "0"},
        {"raw_payload_sha256": "not-a-digest"},
    ],
)
def test_trade_contract_rejects_invalid_fields(changes):
    values = {
        "identity": identity(),
        "source_id": "bybit_spot_trades",
        "venue_trade_id": "123",
        "side": "buy",
        "price": "90000",
        "base_quantity": "0.01",
        "event_time": NOW,
        "received_at": NOW,
        "persisted_at": NOW,
        "persistence_receipt_id": 404,
        "raw_payload_sha256": DIGEST,
        "normalized_payload_sha256": "c" * 64,
    }
    values.update(changes)
    with pytest.raises(ValueError):
        VenueTradeSample(**values)


def test_l2_rejects_persist_time_before_receive_time():
    with pytest.raises(ValueError):
        VenueL2Sample(
            identity=identity(),
            source_id="bybit_spot_l2",
            event_time=NOW,
            received_at=NOW + timedelta(seconds=1),
            persisted_at=NOW,
            persistence_receipt_id=202,
        persistence_receipt_id=202,
            raw_payload_sha256=DIGEST,
            normalized_book_sha256="b" * 64,
            sequence_id="123",
            sequence_semantics="bybit_update_id_and_cross_sequence",
            sequence_metadata={"update_id": 123, "cross_sequence": 456},
        )


@pytest.mark.parametrize(
    "kwargs",
    [
        {"instrument": "btcusdt"},
        {"base": "btc"},
        {"quote": "usdt"},
        {"endpoint_id": ""},
        {"endpoint_id": " public-ws "},
    ],
)
def test_identity_rejects_noncanonical_assets_and_endpoint(kwargs):
    with pytest.raises(ValueError):
        identity(**kwargs)



def _valid_bybit_book():
    return VenueL2Sample(
        identity=identity(),
        source_id="bybit_spot_l2",
        event_time=NOW,
        received_at=NOW + timedelta(seconds=1),
        persisted_at=NOW + timedelta(seconds=1, milliseconds=10),
        persistence_receipt_id=101,
        raw_payload_sha256=DIGEST,
        normalized_book_sha256="b" * 64,
        sequence_id="123",
        sequence_semantics="bybit_update_id_and_cross_sequence",
        sequence_metadata={"update_id": 123, "cross_sequence": 456},
    )


def _valid_bybit_trade():
    return VenueTradeSample(
        identity=identity(),
        source_id="bybit_spot_trades",
        venue_trade_id="123",
        side="buy",
        price="90000",
        base_quantity="0.01",
        event_time=NOW,
        received_at=NOW + timedelta(seconds=1),
        persisted_at=NOW + timedelta(seconds=1, milliseconds=10),
        persistence_receipt_id=202,
        raw_payload_sha256=DIGEST,
        normalized_payload_sha256="c" * 64,
    )


def test_bundle_accepts_fresh_persisted_book_and_trade_from_same_venue():
    bundle = VenueMarketDataBundle(
        book=_valid_bybit_book(),
        trade=_valid_bybit_trade(),
        checked_at=NOW + timedelta(seconds=2),
    )
    assert bundle.book.identity.provider_id == "bybit_spot"


def test_bundle_rejects_cross_venue_book_and_trade():
    trade = VenueTradeSample(
        identity=identity("okx_spot"),
        source_id="okx_spot_trades",
        venue_trade_id="123",
        side="buy",
        price="90000",
        base_quantity="0.01",
        event_time=NOW,
        received_at=NOW + timedelta(seconds=1),
        persisted_at=NOW + timedelta(seconds=1, milliseconds=10),
        persistence_receipt_id=303,
        raw_payload_sha256=DIGEST,
        normalized_payload_sha256="c" * 64,
    )
    with pytest.raises(ValueError, match="exact same venue"):
        VenueMarketDataBundle(
            book=_valid_bybit_book(),
            trade=trade,
            checked_at=NOW + timedelta(seconds=2),
        )


def test_bundle_rejects_quote_currency_substitution():
    trade = VenueTradeSample(
        identity=identity("bybit_spot", "BTCUSDC", "BTC", "USDC"),
        source_id="bybit_spot_trades",
        venue_trade_id="123",
        side="buy",
        price="90000",
        base_quantity="0.01",
        event_time=NOW,
        received_at=NOW + timedelta(seconds=1),
        persisted_at=NOW + timedelta(seconds=1, milliseconds=10),
        persistence_receipt_id=303,
        raw_payload_sha256=DIGEST,
        normalized_payload_sha256="c" * 64,
    )
    with pytest.raises(ValueError, match="exact same venue"):
        VenueMarketDataBundle(
            book=_valid_bybit_book(),
            trade=trade,
            checked_at=NOW + timedelta(seconds=2),
        )


def test_bundle_fails_closed_when_book_is_stale():
    book = _valid_bybit_book()
    stale_book = VenueL2Sample(
        identity=book.identity,
        source_id=book.source_id,
        event_time=NOW,
        received_at=NOW,
        persisted_at=NOW + timedelta(milliseconds=1),
        persistence_receipt_id=101,
        raw_payload_sha256=book.raw_payload_sha256,
        normalized_book_sha256=book.normalized_book_sha256,
        sequence_id=book.sequence_id,
        sequence_semantics=book.sequence_semantics,
        sequence_metadata=book.sequence_metadata,
    )
    with pytest.raises(ValueError, match="stale"):
        VenueMarketDataBundle(
            book=stale_book,
            trade=_valid_bybit_trade(),
            checked_at=NOW + timedelta(seconds=20),
        )


def test_bundle_requires_database_persistence_receipt():
    with pytest.raises(ValueError, match="receipt"):
        VenueL2Sample(
            identity=identity(),
            source_id="bybit_spot_l2",
            event_time=NOW,
            received_at=NOW,
            persisted_at=NOW,
            persistence_receipt_id=0,
            raw_payload_sha256=DIGEST,
            normalized_book_sha256="b" * 64,
            sequence_id="123",
            sequence_semantics="bybit_update_id_and_cross_sequence",
            sequence_metadata={"update_id": 123, "cross_sequence": 456},
        )
