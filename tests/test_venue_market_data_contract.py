from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.venue_market_data_contract import (
    VenueL2Sample,
    VenueMarketIdentity,
    VenueTradeSample,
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
