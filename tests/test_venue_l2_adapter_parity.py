from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from bot.coinbase_exchange_spot_adapter import CoinbaseExchangeSpotAdapter
from bot.kraken_spot_v2_adapter import (
    KrakenSpotV2Adapter,
    kraken_v2_book_checksum,
)
from bot.market_data_evidence import canonical_payload_sha256
from bot.venue_l2_event_codec import (
    make_snapshot_event,
    make_update_event,
    replay_events,
)


def stamp(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def observation_book(observation):
    return (
        tuple((format(p, "f"), format(q, "f")) for p, q in observation.bids),
        tuple((format(p, "f"), format(q, "f")) for p, q in observation.asks),
    )


def replayed_book(replayed):
    return replayed.bids, replayed.asks


def test_coinbase_adapter_observations_match_compact_event_replay():
    adapter = CoinbaseExchangeSpotAdapter(
        product_id="BTC-USD", max_levels=5000, evidence_depth=100
    )
    received = datetime.now(UTC)
    snapshot = {
        "type": "snapshot",
        "product_id": "BTC-USD",
        "time": stamp(received - timedelta(milliseconds=100)),
        "bids": [["60000.00", "1.2000"], ["59999.00", "2.000"]],
        "asks": [["60001.00", "1.1000"], ["60002.00", "3.000"]],
    }
    first_observation = adapter.apply_book_message(snapshot, received_at=received)
    first = make_snapshot_event(
        provider_id="coinbase_exchange",
        instrument="BTCUSD",
        base_asset="BTC",
        quote_asset="USD",
        connection_epoch="coinbase-parity-1",
        event_time=snapshot["time"],
        received_at=stamp(received),
        raw_payload_sha256=canonical_payload_sha256(snapshot),
        bids=snapshot["bids"],
        asks=snapshot["asks"],
    )
    assert replayed_book(replay_events(
        [first], expected_provider="coinbase_exchange",
        expected_instrument="BTCUSD", expected_base_asset="BTC",
        expected_quote_asset="USD", max_levels=5000,
    )) == observation_book(first_observation)

    update = {
        "type": "l2update",
        "product_id": "BTC-USD",
        "time": stamp(received - timedelta(milliseconds=50)),
        "changes": [
            ["buy", "60000.00", "0"],
            ["buy", "59998.50", "4.2500"],
            ["sell", "60001.00", "1.5000"],
        ],
    }
    second_observation = adapter.apply_book_message(update, received_at=received)
    second = make_update_event(
        first,
        event_time=update["time"],
        received_at=stamp(received),
        raw_payload_sha256=canonical_payload_sha256(update),
        changes=[
            ("bid", price, qty) if side == "buy" else ("ask", price, qty)
            for side, price, qty in update["changes"]
        ],
    )
    replayed = replay_events(
        [first, second], expected_provider="coinbase_exchange",
        expected_instrument="BTCUSD", expected_base_asset="BTC",
        expected_quote_asset="USD", max_levels=5000,
    )
    assert replayed_book(replayed) == observation_book(second_observation)


def test_kraken_v2_adapter_observations_match_compact_event_replay():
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
        "channel": "book",
        "type": "snapshot",
        "data": [{
            "symbol": "BTC/USD",
            "bids": [{"price": format(p, "f"), "qty": format(q, "f")} for p, q in bids.items()],
            "asks": [{"price": format(p, "f"), "qty": format(q, "f")} for p, q in asks.items()],
            "checksum": kraken_v2_book_checksum(bids, asks),
            "timestamp": stamp(received - timedelta(milliseconds=100)),
        }],
    }
    first_observation = adapter.apply_book_message(snapshot, received_at=received)
    item = snapshot["data"][0]
    first = make_snapshot_event(
        provider_id="kraken_spot",
        instrument="BTCUSD",
        base_asset="BTC",
        quote_asset="USD",
        connection_epoch="kraken-parity-1",
        event_time=item["timestamp"],
        received_at=stamp(received),
        raw_payload_sha256=canonical_payload_sha256(item),
        bids=[[row["price"], row["qty"]] for row in item["bids"]],
        asks=[[row["price"], row["qty"]] for row in item["asks"]],
        checksum=item["checksum"],
    )
    assert replayed_book(replay_events(
        [first], expected_provider="kraken_spot",
        expected_instrument="BTCUSD", expected_base_asset="BTC",
        expected_quote_asset="USD", max_levels=10,
    )) == observation_book(first_observation)

    next_bids = dict(bids)
    next_bids.pop(Decimal("59999.00"))
    next_bids[Decimal("59998.00")] = Decimal("4.00000000")
    update = {
        "channel": "book",
        "type": "update",
        "data": [{
            "symbol": "BTC/USD",
            "bids": [
                {"price": "59999.00", "qty": "0"},
                {"price": "59998.00", "qty": "4.00000000"},
            ],
            "asks": [{"price": "60002.00", "qty": "0"}],
            "checksum": kraken_v2_book_checksum(next_bids, {Decimal("60001.00"): asks[Decimal("60001.00")]}),
            "timestamp": stamp(received - timedelta(milliseconds=50)),
        }],
    }
    second_observation = adapter.apply_book_message(update, received_at=received)
    item = update["data"][0]
    second = make_update_event(
        first,
        event_time=item["timestamp"],
        received_at=stamp(received),
        raw_payload_sha256=canonical_payload_sha256(item),
        changes=[
            ("bid", row["price"], row["qty"]) for row in item["bids"]
        ] + [
            ("ask", row["price"], row["qty"]) for row in item["asks"]
        ],
        checksum=item["checksum"],
    )
    replayed = replay_events(
        [first, second], expected_provider="kraken_spot",
        expected_instrument="BTCUSD", expected_base_asset="BTC",
        expected_quote_asset="USD", max_levels=10,
    )
    assert replayed_book(replayed) == observation_book(second_observation)
