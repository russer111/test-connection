from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.coinbase_exchange_spot_adapter import CoinbaseExchangeSpotAdapter
from bot.kraken_spot_v2_adapter import KrakenSpotV2Adapter, kraken_v2_book_checksum
from bot.venue_l2_event_codec import VenueL2ReplayError, replay_events
from bot.venue_l2_native_frame import compact_event_from_native_frame


def stamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def book(observation):
    return (
        tuple((format(p, "f"), format(q, "f")) for p, q in observation.bids),
        tuple((format(p, "f"), format(q, "f")) for p, q in observation.asks),
    )


def replayed(result):
    return result.bids, result.asks


def test_coinbase_native_frames_create_replayable_compact_events():
    adapter = CoinbaseExchangeSpotAdapter(product_id="BTC-USD", evidence_depth=100)
    received = datetime.now(UTC)
    snapshot = {
        "type": "snapshot", "product_id": "BTC-USD",
        "time": stamp(received - timedelta(milliseconds=100)),
        "bids": [["60000.00", "1.2000"], ["59999.00", "2.000"]],
        "asks": [["60001.00", "1.1000"], ["60002.00", "3.000"]],
    }
    first_observation = adapter.apply_book_message(snapshot, received_at=received)
    first = compact_event_from_native_frame(
        provider_id="coinbase_exchange", frame=snapshot,
        observation=first_observation, connection_epoch="cb-native-1",
        previous_event=None,
    )
    update = {
        "type": "l2update", "product_id": "BTC-USD",
        "time": stamp(received - timedelta(milliseconds=50)),
        "changes": [
            ["buy", "60000.00", "0"],
            ["buy", "59998.50", "4.2500"],
            ["sell", "60001.00", "1.5000"],
        ],
    }
    second_observation = adapter.apply_book_message(update, received_at=received)
    second = compact_event_from_native_frame(
        provider_id="coinbase_exchange", frame=update,
        observation=second_observation, connection_epoch="cb-native-1",
        previous_event=first,
    )
    result = replay_events(
        [first, second], expected_provider="coinbase_exchange",
        expected_instrument="BTCUSD", expected_base_asset="BTC",
        expected_quote_asset="USD", max_levels=5000,
    )
    assert replayed(result) == book(second_observation)


def test_kraken_native_frames_create_checksum_verified_compact_events():
    adapter = KrakenSpotV2Adapter(symbol="BTC/USD", depth=10)
    received = datetime.now(UTC)
    bids = {
        Decimal("60000.00"): Decimal("1.25000000"),
        Decimal("59999.00"): Decimal("2.00000000"),
    }
    asks = {
        Decimal("60001.00"): Decimal("2.50000000"),
        Decimal("60002.00"): Decimal("3.00000000"),
    }
    snapshot = {
        "channel": "book", "type": "snapshot",
        "data": [{
            "symbol": "BTC/USD",
            "bids": [{"price": format(p, "f"), "qty": format(q, "f")} for p, q in bids.items()],
            "asks": [{"price": format(p, "f"), "qty": format(q, "f")} for p, q in asks.items()],
            "checksum": kraken_v2_book_checksum(bids, asks),
            "timestamp": stamp(received - timedelta(milliseconds=100)),
        }],
    }
    first_observation = adapter.apply_book_message(snapshot, received_at=received)
    first = compact_event_from_native_frame(
        provider_id="kraken_spot", frame=snapshot,
        observation=first_observation, connection_epoch="kr-native-1",
        previous_event=None,
    )
    next_bids = dict(bids)
    next_bids.pop(Decimal("59999.00"))
    next_bids[Decimal("59998.00")] = Decimal("4.00000000")
    next_asks = dict(asks)
    next_asks.pop(Decimal("60002.00"))
    update = {
        "channel": "book", "type": "update",
        "data": [{
            "symbol": "BTC/USD",
            "bids": [
                {"price": "59999.00", "qty": "0"},
                {"price": "59998.00", "qty": "4.00000000"},
            ],
            "asks": [{"price": "60002.00", "qty": "0"}],
            "checksum": kraken_v2_book_checksum(next_bids, next_asks),
            "timestamp": stamp(received - timedelta(milliseconds=50)),
        }],
    }
    second_observation = adapter.apply_book_message(update, received_at=received)
    second = compact_event_from_native_frame(
        provider_id="kraken_spot", frame=update,
        observation=second_observation, connection_epoch="kr-native-1",
        previous_event=first,
    )
    result = replay_events(
        [first, second], expected_provider="kraken_spot",
        expected_instrument="BTCUSD", expected_base_asset="BTC",
        expected_quote_asset="USD", max_levels=10,
    )
    assert replayed(result) == book(second_observation)


def test_native_frame_bridge_rejects_frame_observation_digest_mismatch():
    adapter = CoinbaseExchangeSpotAdapter(product_id="BTC-USD")
    received = datetime.now(UTC)
    frame = {
        "type": "snapshot", "product_id": "BTC-USD",
        "time": stamp(received - timedelta(milliseconds=100)),
        "bids": [["60000.00", "1.2000"]],
        "asks": [["60001.00", "1.1000"]],
    }
    observation = adapter.apply_book_message(frame, received_at=received)
    altered = {**frame, "bids": [["60000.00", "9.9999"]]}
    with pytest.raises(VenueL2ReplayError, match="digest"):
        compact_event_from_native_frame(
            provider_id="coinbase_exchange", frame=altered,
            observation=observation, connection_epoch="cb-native-bad",
            previous_event=None,
        )



def test_kraken_native_decimal_frame_matches_adapter_raw_digest():
    adapter = KrakenSpotV2Adapter(symbol="BTC/USD", depth=10)
    received = datetime.now(UTC)
    bids = {Decimal("60000.00"): Decimal("1.25000000")}
    asks = {Decimal("60001.00"): Decimal("2.50000000")}
    # This mirrors the live stream decoder, which parses JSON numeric tokens as Decimal.
    item = {
        "symbol": "BTC/USD",
        "bids": [{"price": Decimal("60000.00"), "qty": Decimal("1.25000000")}],
        "asks": [{"price": Decimal("60001.00"), "qty": Decimal("2.50000000")}],
        "checksum": kraken_v2_book_checksum(bids, asks),
        "timestamp": stamp(received - timedelta(milliseconds=50)),
    }
    frame = {"channel": "book", "type": "snapshot", "data": [item]}
    observation = adapter.apply_book_message(frame, received_at=received)
    event = compact_event_from_native_frame(
        provider_id="kraken_spot", frame=frame, observation=observation,
        connection_epoch="kr-decimal-live", previous_event=None,
    )
    result = replay_events(
        [event], expected_provider="kraken_spot", expected_instrument="BTCUSD",
        expected_base_asset="BTC", expected_quote_asset="USD", max_levels=10,
    )
    assert replayed(result) == book(observation)


def test_kraken_native_snapshot_rejects_malformed_level_instead_of_dropping_it():
    adapter = KrakenSpotV2Adapter(symbol="BTC/USD", depth=10)
    received = datetime.now(UTC)
    bids = {Decimal("60000.00"): Decimal("1.25000000")}
    asks = {Decimal("60001.00"): Decimal("2.50000000")}
    item = {
        "symbol": "BTC/USD",
        "bids": [
            {"price": "60000.00", "qty": "1.25000000"},
            {"price": "59999.00", "quantity": "9"},
        ],
        "asks": [{"price": "60001.00", "qty": "2.50000000"}],
        "checksum": kraken_v2_book_checksum(bids, asks),
        "timestamp": stamp(received - timedelta(milliseconds=50)),
    }
    frame = {"channel": "book", "type": "snapshot", "data": [item]}
    observation = adapter.apply_book_message(frame, received_at=received)
    with pytest.raises(VenueL2ReplayError, match="malformed Kraken snapshot level"):
        compact_event_from_native_frame(
            provider_id="kraken_spot", frame=frame, observation=observation,
            connection_epoch="kr-malformed", previous_event=None,
        )
