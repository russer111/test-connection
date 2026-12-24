from dataclasses import replace
from decimal import Decimal

import pytest

from bot.venue_l2_event_codec import (
    VenueL2ReplayError,
    _seal,
    make_snapshot_event,
    make_update_event,
    replay_events,
)
from bot.kraken_spot_v2_adapter import kraken_v2_book_checksum


ZERO = "0" * 64
BIDS = [["60000.00", "1.2000"], ["59999.00", "2.000"]]
ASKS = [["60001.00", "1.1000"], ["60002.00", "3.000"]]


def coinbase_snapshot():
    return make_snapshot_event(
        provider_id="coinbase_exchange", instrument="BTCUSD",
        base_asset="BTC", quote_asset="USD", connection_epoch="conn-1",
        event_time="2026-12-24T10:00:00Z", received_at="2026-12-24T10:00:00.1Z",
        raw_payload_sha256=ZERO, bids=BIDS, asks=ASKS,
    )


def test_coinbase_compact_delta_replays_and_preserves_decimal_scale():
    first = coinbase_snapshot()
    second = make_update_event(
        first, event_time="2026-12-24T10:00:00.2Z",
        received_at="2026-12-24T10:00:00.21Z", raw_payload_sha256="1" * 64,
        changes=[("bid", "60000.00", "0"), ("bid", "59998.50", "4.2500"),
                 ("ask", "60001.00", "1.1000")],
    )
    replayed = replay_events(
        [first, second], expected_provider="coinbase_exchange",
        expected_instrument="BTCUSD", expected_base_asset="BTC",
        expected_quote_asset="USD",
    )
    assert replayed.last_event_index == 1
    assert ("59998.50", "4.2500") in replayed.bids
    assert ("60000.00", "1.2000") not in replayed.bids
    assert ("60001.00", "1.1000") in replayed.asks
    assert len(second.delta) == 3
    assert not hasattr(second, "full_book")


def test_changes_are_applied_in_original_order_for_same_price():
    first = coinbase_snapshot()
    second = make_update_event(
        first, event_time="t2", received_at="r2", raw_payload_sha256="2" * 64,
        changes=[("bid", "60000.00", "0"), ("bid", "60000.00", "2.500")],
    )
    result = replay_events(
        [first, second], expected_provider="coinbase_exchange",
        expected_instrument="BTCUSD", expected_base_asset="BTC",
        expected_quote_asset="USD",
    )
    assert result.bids[0] == ("60000.00", "2.500")


def test_replay_rejects_missing_or_reordered_event():
    first = coinbase_snapshot()
    second = make_update_event(
        first, event_time="t2", received_at="r2", raw_payload_sha256="2" * 64,
        changes=[("bid", "59998", "1")],
    )
    third = make_update_event(
        second, event_time="t3", received_at="r3", raw_payload_sha256="3" * 64,
        changes=[("ask", "60003", "1")],
    )
    kwargs = dict(expected_provider="coinbase_exchange", expected_instrument="BTCUSD",
                  expected_base_asset="BTC", expected_quote_asset="USD")
    with pytest.raises(VenueL2ReplayError, match="index gap"):
        replay_events([first, third], **kwargs)
    with pytest.raises(VenueL2ReplayError, match="index gap"):
        replay_events([first, third, second], **kwargs)


def test_replay_rejects_tampered_delta_and_wrong_market_identity():
    first = coinbase_snapshot()
    second = make_update_event(
        first, event_time="t2", received_at="r2", raw_payload_sha256="2" * 64,
        changes=[("bid", "59998", "1")],
    )
    tampered = replace(second, delta=(("bid", "59998", "9"),))
    kwargs = dict(expected_provider="coinbase_exchange", expected_instrument="BTCUSD",
                  expected_base_asset="BTC", expected_quote_asset="USD")
    with pytest.raises(VenueL2ReplayError, match="event hash"):
        replay_events([first, tampered], **kwargs)
    with pytest.raises(VenueL2ReplayError, match="identity mismatch"):
        replay_events([first, second], **{**kwargs, "expected_quote_asset": "USDT"})


def test_replay_rejects_crossed_book_and_new_connection_epoch():
    first = coinbase_snapshot()
    crossed = make_update_event(
        first, event_time="t2", received_at="r2", raw_payload_sha256="2" * 64,
        changes=[("bid", "60002", "1")],
    )
    kwargs = dict(expected_provider="coinbase_exchange", expected_instrument="BTCUSD",
                  expected_base_asset="BTC", expected_quote_asset="USD")
    with pytest.raises(VenueL2ReplayError, match="crossed"):
        replay_events([first, crossed], **kwargs)
    other_epoch = replace(
        make_update_event(first, event_time="t2", received_at="r2",
                          raw_payload_sha256="2" * 64,
                          changes=[("bid", "59998", "1")]),
        connection_epoch="conn-2",
    )
    with pytest.raises(VenueL2ReplayError, match="epoch"):
        replay_events([first, other_epoch], **kwargs)


def test_kraken_snapshot_and_update_validate_v2_checksum_during_replay():
    bids = [["60000.00", "1.2000"], ["59999.00", "2.000"]]
    asks = [["60001.00", "1.1000"], ["60002.00", "3.000"]]
    first_checksum = kraken_v2_book_checksum(
        {Decimal(p): Decimal(q) for p, q in bids},
        {Decimal(p): Decimal(q) for p, q in asks},
    )
    first = make_snapshot_event(
        provider_id="kraken_spot", instrument="BTCUSD",
        base_asset="BTC", quote_asset="USD", connection_epoch="k-1",
        event_time="t1", received_at="r1", raw_payload_sha256=ZERO,
        bids=bids, asks=asks, checksum=first_checksum,
    )
    next_bids = {Decimal(p): Decimal(q) for p, q in bids}
    next_bids[Decimal("60000.00")] = Decimal("2.5000")
    next_checksum = kraken_v2_book_checksum(
        next_bids, {Decimal(p): Decimal(q) for p, q in asks}
    )
    second = make_update_event(
        first, event_time="t2", received_at="r2", raw_payload_sha256="4" * 64,
        changes=[("bid", "60000.00", "2.5000")], checksum=next_checksum,
    )
    result = replay_events(
        [first, second], expected_provider="kraken_spot",
        expected_instrument="BTCUSD", expected_base_asset="BTC",
        expected_quote_asset="USD",
    )
    assert result.bids[0] == ("60000.00", "2.5000")
    bad = replace(second, checksum=(next_checksum + 1) % (2**32))
    with pytest.raises(VenueL2ReplayError, match="event hash"):
        replay_events(
            [first, bad], expected_provider="kraken_spot",
            expected_instrument="BTCUSD", expected_base_asset="BTC",
            expected_quote_asset="USD",
        )


def test_rejects_unsupported_provider_empty_delta_and_invalid_decimal():
    with pytest.raises(VenueL2ReplayError, match="unsupported provider"):
        make_snapshot_event(
            provider_id="binance", instrument="BTCUSD", base_asset="BTC",
            quote_asset="USD", connection_epoch="x", event_time="t",
            received_at="r", raw_payload_sha256=ZERO, bids=BIDS, asks=ASKS,
        )
    first = coinbase_snapshot()
    with pytest.raises(VenueL2ReplayError, match="at least one"):
        make_update_event(first, event_time="t", received_at="r",
                          raw_payload_sha256="5" * 64, changes=[])
    with pytest.raises(VenueL2ReplayError, match="positive"):
        make_update_event(first, event_time="t", received_at="r",
                          raw_payload_sha256="5" * 64,
                          changes=[("bid", "NaN", "1")])

def test_kraken_checksum_is_recomputed_even_when_event_hash_is_resealed():
    bids = [["60000.00", "1.2000"], ["59999.00", "2.000"]]
    asks = [["60001.00", "1.1000"], ["60002.00", "3.000"]]
    checksum = kraken_v2_book_checksum(
        {Decimal(p): Decimal(q) for p, q in bids},
        {Decimal(p): Decimal(q) for p, q in asks},
    )
    first = make_snapshot_event(
        provider_id="kraken_spot", instrument="BTCUSD",
        base_asset="BTC", quote_asset="USD", connection_epoch="k-2",
        event_time="t1", received_at="r1", raw_payload_sha256=ZERO,
        bids=bids, asks=asks, checksum=checksum,
    )
    bad = replace(first, checksum=(checksum + 1) % (2**32), event_sha256="")
    bad = replace(bad, event_sha256=_seal(bad.body()))
    with pytest.raises(VenueL2ReplayError, match="snapshot checksum"):
        replay_events(
            [bad], expected_provider="kraken_spot",
            expected_instrument="BTCUSD", expected_base_asset="BTC",
            expected_quote_asset="USD",
        )



def test_replay_rejects_malformed_snapshot_as_controlled_error():
    first = coinbase_snapshot()
    malformed = replace(first, snapshot=(("bids", first.snapshot[0][1]),))
    with pytest.raises(VenueL2ReplayError, match="snapshot"):
        replay_events(
            [malformed], expected_provider="coinbase_exchange",
            expected_instrument="BTCUSD", expected_base_asset="BTC",
            expected_quote_asset="USD",
        )


def test_update_requires_nonempty_timestamps_and_valid_predecessor():
    first = coinbase_snapshot()
    with pytest.raises(VenueL2ReplayError, match="event_time"):
        make_update_event(
            first, event_time=" ", received_at="r2", raw_payload_sha256="6" * 64,
            changes=[("bid", "59998", "1")],
        )
    altered = replace(first, event_sha256="f" * 64)
    with pytest.raises(VenueL2ReplayError, match="preceding event hash"):
        make_update_event(
            altered, event_time="t2", received_at="r2", raw_payload_sha256="6" * 64,
            changes=[("bid", "59998", "1")],
        )


def test_replay_limits_must_be_positive_integers():
    first = coinbase_snapshot()
    kwargs = dict(expected_provider="coinbase_exchange", expected_instrument="BTCUSD",
                  expected_base_asset="BTC", expected_quote_asset="USD")
    with pytest.raises(VenueL2ReplayError, match="max_events"):
        replay_events([first], **kwargs, max_events=True)
    with pytest.raises(VenueL2ReplayError, match="max_levels"):
        replay_events([first], **kwargs, max_levels=0)


def test_replay_keeps_book_depth_bounded_after_new_levels():
    first = coinbase_snapshot()
    second = make_update_event(
        first, event_time="t2", received_at="r2", raw_payload_sha256="7" * 64,
        changes=[("bid", "59999.00", "0"), ("bid", "60000.50", "0.5"),
                 ("ask", "60002.00", "0"), ("ask", "60001.50", "0.5")],
    )
    result = replay_events(
        [first, second], expected_provider="coinbase_exchange",
        expected_instrument="BTCUSD", expected_base_asset="BTC",
        expected_quote_asset="USD", max_levels=2,
    )
    assert len(result.bids) == 2
    assert len(result.asks) == 2
    assert ("60000.50", "0.5") in result.bids
    assert ("60001.50", "0.5") in result.asks



def test_replay_fails_closed_instead_of_silently_truncating_book():
    first = coinbase_snapshot()
    second = make_update_event(
        first, event_time="t2", received_at="r2", raw_payload_sha256="8" * 64,
        changes=[("bid", "60000.50", "0.5")],
    )
    with pytest.raises(VenueL2ReplayError, match="exceeds configured book depth"):
        replay_events(
            [first, second], expected_provider="coinbase_exchange",
            expected_instrument="BTCUSD", expected_base_asset="BTC",
            expected_quote_asset="USD", max_levels=2,
        )
