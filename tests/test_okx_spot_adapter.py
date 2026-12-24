from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.okx_spot_adapter import (
    OKXProtocolError,
    OKXSequenceError,
    OKXSpotBTCUSDTAdapter,
)


def received():
    return datetime.now(UTC)


def ts(value):
    return str(int(value.timestamp() * 1000))


def snapshot(now=None):
    now = now or received()
    return {
        "arg": {"channel": "books", "instId": "BTC-USDT"},
        "action": "snapshot",
        "data": [{
            "ts": ts(now - timedelta(milliseconds=100)),
            "seqId": 100,
            "prevSeqId": -1,
            "bids": [["60000", "1.5", "0", "2"], ["59999", "2", "0", "1"]],
            "asks": [["60001", "1.2", "0", "1"], ["60002", "3", "0", "2"]],
            "checksum": 0,
        }],
    }


def update(prev, seq, *, bids=None, asks=None, now=None):
    now = now or received()
    return {
        "arg": {"channel": "books", "instId": "BTC-USDT"},
        "action": "update",
        "data": [{
            "ts": ts(now - timedelta(milliseconds=100)),
            "seqId": seq,
            "prevSeqId": prev,
            "bids": bids or [],
            "asks": asks or [],
            "checksum": 0,
        }],
    }


def test_okx_snapshot_creates_provider_bound_btc_usdt_evidence():
    adapter = OKXSpotBTCUSDTAdapter()
    evidence = adapter.apply_book_message(snapshot(), received_at=received())
    assert evidence is not None
    assert evidence.source_id == "okx_spot_l2"
    assert evidence.lineage.provider_id == "okx_spot"
    assert evidence.lineage.upstream_ids == ("exchange:okx",)
    assert evidence.instrument == "BTC-USDT"
    assert evidence.quote_asset == "USDT"
    assert evidence.sequence_id == "100"
    assert evidence.bids[0] == (Decimal("60000"), Decimal("1.5"))
    assert len(evidence.raw_payload_sha256) == 64



def test_okx_adapter_accepts_an_explicit_non_default_spot_instrument():
    adapter = OKXSpotBTCUSDTAdapter(instrument="ETH-USDC")
    now = received()
    message = snapshot(now)
    message["arg"]["instId"] = "ETH-USDC"
    observation = adapter.apply_book_message(message, received_at=now)
    assert observation is not None
    assert observation.instrument == "ETH-USDC"
    assert observation.base_asset == "ETH"
    assert observation.quote_asset == "USDC"
    assert observation.lineage.provider_id == "okx_spot"
    assert observation.lineage.upstream_ids == ("exchange:okx",)
    assert OKXSpotBTCUSDTAdapter.subscription_message("ETH-USDC")["args"][0]["instId"] == "ETH-USDC"


@pytest.mark.parametrize("instrument", ["btcusdt", "BTCUSDT", "BTC--USDT", "BTC-USDT-PERP", "BTC-BTC"])
def test_okx_adapter_rejects_ambiguous_or_noncanonical_instruments(instrument):
    with pytest.raises(ValueError, match="BASE-QUOTE"):
        OKXSpotBTCUSDTAdapter(instrument=instrument)

def test_okx_incremental_update_uses_prev_seq_id_and_absolute_quantities():
    adapter = OKXSpotBTCUSDTAdapter()
    now = received()
    adapter.apply_book_message(snapshot(now), received_at=now)
    evidence = adapter.apply_book_message(
        update(100, 101, bids=[["60000", "0"], ["59998", "4"]], asks=[["60001", "2"]], now=now),
        received_at=now,
    )
    assert evidence.sequence_id == "101"
    assert Decimal("60000") not in adapter.bids
    assert adapter.bids[Decimal("59998")] == Decimal("4")
    assert adapter.asks[Decimal("60001")] == Decimal("2")


def test_okx_empty_unchanged_sequence_is_heartbeat_not_book_mutation():
    adapter = OKXSpotBTCUSDTAdapter()
    now = received()
    adapter.apply_book_message(snapshot(now), received_at=now)
    before = dict(adapter.bids), dict(adapter.asks)
    evidence = adapter.apply_book_message(update(100, 100, now=now), received_at=now)
    assert evidence.sequence_id == "100"
    assert (adapter.bids, adapter.asks) == before


def test_okx_incremental_before_snapshot_is_rejected():
    with pytest.raises(OKXSequenceError, match="before snapshot"):
        OKXSpotBTCUSDTAdapter().apply_book_message(update(99, 100), received_at=received())


def test_okx_sequence_gap_discards_book_and_requires_new_snapshot():
    adapter = OKXSpotBTCUSDTAdapter()
    now = received()
    adapter.apply_book_message(snapshot(now), received_at=now)
    with pytest.raises(OKXSequenceError, match="sequence gap"):
        adapter.apply_book_message(update(99, 101, bids=[["60000", "0"]], now=now), received_at=now)
    assert adapter.sequence_id is None
    assert adapter.bids == {}
    assert adapter.asks == {}
    with pytest.raises(OKXSequenceError, match="before snapshot"):
        adapter.apply_book_message(update(100, 101, now=now), received_at=now)
    assert adapter.apply_book_message(snapshot(now), received_at=now).sequence_id == "100"


def test_okx_sequence_reset_discards_book_and_requires_new_snapshot():
    adapter = OKXSpotBTCUSDTAdapter()
    now = received()
    adapter.apply_book_message(snapshot(now), received_at=now)
    with pytest.raises(OKXSequenceError, match="reset"):
        adapter.apply_book_message(update(101, 100, now=now), received_at=now)
    assert adapter.sequence_id is None
    assert adapter.bids == {}
    assert adapter.asks == {}


def test_okx_malformed_or_crossed_update_discards_untrusted_book():
    adapter = OKXSpotBTCUSDTAdapter()
    now = received()
    adapter.apply_book_message(snapshot(now), received_at=now)
    with pytest.raises(OKXProtocolError, match="price or quantity"):
        adapter.apply_book_message(
            update(100, 101, bids=[["60000", "-1"]], now=now), received_at=now
        )
    assert adapter.sequence_id is None
    assert adapter.bids == {}
    assert adapter.asks == {}

    adapter.apply_book_message(snapshot(now), received_at=now)
    with pytest.raises(OKXProtocolError, match="crossed"):
        adapter.apply_book_message(
            update(100, 101, bids=[["60002", "1"]], now=now), received_at=now
        )
    assert adapter.sequence_id is None
    assert adapter.bids == {}
    assert adapter.asks == {}


def test_okx_malformed_replacement_snapshot_discards_previous_book():
    adapter = OKXSpotBTCUSDTAdapter()
    now = received()
    adapter.apply_book_message(snapshot(now), received_at=now)
    bad_snapshot = snapshot(now)
    bad_snapshot["data"][0]["asks"] = [["59999", "1"]]
    with pytest.raises(OKXProtocolError, match="crossed"):
        adapter.apply_book_message(bad_snapshot, received_at=now)
    assert adapter.sequence_id is None
    assert adapter.bids == {}
    assert adapter.asks == {}


def test_okx_book_rejects_stale_and_future_event_timestamps_and_clears_state():
    adapter = OKXSpotBTCUSDTAdapter(
        max_event_age=timedelta(seconds=2),
        max_future_skew=timedelta(milliseconds=500),
    )
    now = received()
    adapter.apply_book_message(snapshot(now), received_at=now)

    stale = snapshot(now)
    stale["data"][0]["ts"] = ts(now - timedelta(seconds=3))
    with pytest.raises(OKXProtocolError, match="stale"):
        adapter.apply_book_message(stale, received_at=now)
    assert adapter.sequence_id is None
    assert adapter.bids == {}
    assert adapter.asks == {}

    future = snapshot(now)
    future["data"][0]["ts"] = ts(now + timedelta(seconds=2))
    with pytest.raises(OKXProtocolError, match="future"):
        adapter.apply_book_message(future, received_at=now)
    assert adapter.sequence_id is None
    assert adapter.bids == {}
    assert adapter.asks == {}


@pytest.mark.parametrize("timestamp", ["1" * 14, "١٧٠٠٠٠٠٠٠٠٠٠٠"])
def test_okx_timestamp_rejects_unbounded_or_non_ascii_values(timestamp):
    with pytest.raises(OKXProtocolError, match="ASCII integer millisecond"):
        OKXSpotBTCUSDTAdapter._timestamp(timestamp)


def test_okx_book_freshness_policy_validates_configuration():
    with pytest.raises(ValueError, match="max_event_age"):
        OKXSpotBTCUSDTAdapter(max_event_age=timedelta(0))
    with pytest.raises(ValueError, match="max_future_skew"):
        OKXSpotBTCUSDTAdapter(max_future_skew=timedelta(seconds=-1))


def test_okx_explicit_reset_discards_book_state():
    adapter = OKXSpotBTCUSDTAdapter()
    now = received()
    adapter.apply_book_message(snapshot(now), received_at=now)
    adapter.reset_book_state()
    assert adapter.sequence_id is None
    assert adapter.event_time is None
    assert adapter.bids == {}
    assert adapter.asks == {}


def test_okx_wrong_instrument_and_invalid_snapshot_sentinel_are_rejected():
    adapter = OKXSpotBTCUSDTAdapter()
    wrong = snapshot()
    wrong["arg"]["instId"] = "BTC-USD"
    with pytest.raises(OKXProtocolError, match="channel or instrument"):
        adapter.apply_book_message(wrong, received_at=received())
    bad_sentinel = snapshot()
    bad_sentinel["data"][0]["prevSeqId"] = 0
    with pytest.raises(OKXProtocolError, match="prevSeqId must be -1"):
        adapter.apply_book_message(bad_sentinel, received_at=received())


def test_okx_trade_parser_preserves_taker_order_aggregation_semantics():
    adapter = OKXSpotBTCUSDTAdapter()
    now = received()
    message = {
        "arg": {"channel": "trades", "instId": "BTC-USDT"},
        "data": [{
            "instId": "BTC-USDT",
            "tradeId": "123",
            "px": "60010.5",
            "sz": "0.25",
            "side": "buy",
            "count": "3",
            "source": "1",
            "ts": ts(now - timedelta(milliseconds=100)),
        }],
    }
    trade = adapter.parse_trade_message(message, received_at=now)
    assert trade.source_id == "okx_spot_trades"
    assert trade.provider_metadata == (("okx.source", "1"),)
    assert trade.aggregation_count == 3
    assert trade.aggregation_semantics == "one_taker_order_message_may_aggregate_multiple_matches"
    assert trade.taker_side == "buy"
    assert trade.quantity == Decimal("0.25")


def test_okx_trade_parser_rejects_stale_and_future_events():
    adapter = OKXSpotBTCUSDTAdapter(
        max_event_age=timedelta(seconds=2),
        max_future_skew=timedelta(milliseconds=500),
    )
    now = received()
    message = {
        "arg": {"channel": "trades", "instId": "BTC-USDT"},
        "data": [{
            "instId": "BTC-USDT", "tradeId": "124", "px": "60010",
            "sz": "0.1", "side": "buy", "count": "1", "source": "0",
            "ts": ts(now - timedelta(seconds=3)),
        }],
    }
    with pytest.raises(OKXProtocolError, match="stale"):
        adapter.parse_trade_message(message, received_at=now)
    message["data"][0]["ts"] = ts(now + timedelta(seconds=2))
    with pytest.raises(OKXProtocolError, match="future"):
        adapter.parse_trade_message(message, received_at=now)


def test_okx_trade_parser_rejects_bad_count_and_unknown_side():
    adapter = OKXSpotBTCUSDTAdapter()
    now = received()
    message = {
        "arg": {"channel": "trades", "instId": "BTC-USDT"},
        "data": [{
            "instId": "BTC-USDT",
            "tradeId": "123", "px": "60010", "sz": "0.1",
            "side": "buy", "count": "0", "source": "0", "ts": ts(now - timedelta(milliseconds=100)),
        }],
    }
    with pytest.raises(OKXProtocolError, match="count"):
        adapter.parse_trade_message(message, received_at=now)
    message["data"][0]["count"] = "1"
    message["data"][0]["side"] = "unknown"
    with pytest.raises(OKXProtocolError, match="side"):
        adapter.parse_trade_message(message, received_at=now)


def test_okx_subscription_is_public_read_only_and_spot_specific():
    args = OKXSpotBTCUSDTAdapter.subscription_message()["args"]
    assert args == [
        {"channel": "books", "instId": "BTC-USDT"},
        {"channel": "trades", "instId": "BTC-USDT"},
    ]


def test_okx_trade_parser_rejects_inner_instrument_mismatch():
    adapter = OKXSpotBTCUSDTAdapter()
    now = received()
    message = {
        "arg": {"channel": "trades", "instId": "BTC-USDT"},
        "data": [{
            "instId": "BTC-USD", "tradeId": "123", "px": "60010",
            "sz": "0.1", "side": "buy", "count": "1", "source": "0",
            "ts": ts(now - timedelta(milliseconds=100)),
        }],
    }
    with pytest.raises(OKXProtocolError, match="instrument mismatch"):
        adapter.parse_trade_message(message, received_at=now)

def test_okx_public_websocket_uses_current_default_tls_port():
    assert OKXSpotBTCUSDTAdapter.WS_URL == "wss://ws.okx.com/ws/v5/public"
    assert ":8443" not in OKXSpotBTCUSDTAdapter.WS_URL


def test_okx_stale_incremental_update_discards_existing_book():
    adapter = OKXSpotBTCUSDTAdapter(max_event_age=timedelta(seconds=2))
    now = received()
    adapter.apply_book_message(snapshot(now), received_at=now)
    stale_update = update(
        100, 101, bids=[["60000", "2"]], now=now - timedelta(seconds=3)
    )
    with pytest.raises(OKXProtocolError, match="stale"):
        adapter.apply_book_message(stale_update, received_at=now)
    assert adapter.sequence_id is None
    assert adapter.event_time is None
    assert adapter.bids == {}
    assert adapter.asks == {}


def test_okx_invalid_second_side_does_not_partially_commit_update():
    adapter = OKXSpotBTCUSDTAdapter()
    now = received()
    adapter.apply_book_message(snapshot(now), received_at=now)
    invalid_update = update(
        100,
        101,
        bids=[["60000", "0"], ["59998", "4"]],
        asks=[["60001", "-1"]],
        now=now,
    )
    with pytest.raises(OKXProtocolError, match="price or quantity"):
        adapter.apply_book_message(invalid_update, received_at=now)
    assert adapter.sequence_id is None
    assert adapter.event_time is None
    assert adapter.bids == {}
    assert adapter.asks == {}


def test_okx_trade_parser_rejects_missing_or_unknown_order_source():
    adapter = OKXSpotBTCUSDTAdapter()
    now = received()
    message = {
        "arg": {"channel": "trades", "instId": "BTC-USDT"},
        "data": [{
            "instId": "BTC-USDT", "tradeId": "125", "px": "60010",
            "sz": "0.1", "side": "buy", "count": "1",
            "ts": ts(now - timedelta(milliseconds=100)),
        }],
    }
    with pytest.raises(OKXProtocolError, match="source"):
        adapter.parse_trade_message(message, received_at=now)
    message["data"][0]["source"] = "2"
    with pytest.raises(OKXProtocolError, match="source"):
        adapter.parse_trade_message(message, received_at=now)
    message["data"][0]["source"] = ["0"]
    with pytest.raises(OKXProtocolError, match="source"):
        adapter.parse_trade_message(message, received_at=now)



@pytest.mark.parametrize(
    ("trade_id", "count", "expected_error"),
    [
        ("not-a-number", "1", "tradeId"),
        ("123", None, "count"),
        ("123", 1, "count"),
        ("0", "2", "range"),
    ],
)
def test_okx_trade_parser_rejects_invalid_trade_identity_and_aggregation_range(
    trade_id, count, expected_error
):
    adapter = OKXSpotBTCUSDTAdapter()
    now = received()
    item = {
        "instId": "BTC-USDT",
        "tradeId": trade_id,
        "px": "60010",
        "sz": "0.1",
        "side": "buy",
        "source": "0",
        "ts": ts(now - timedelta(milliseconds=100)),
    }
    if count is not None:
        item["count"] = count
    message = {
        "arg": {"channel": "trades", "instId": "BTC-USDT"},
        "data": [item],
    }
    with pytest.raises(OKXProtocolError, match=expected_error):
        adapter.parse_trade_message(message, received_at=now)

@pytest.mark.parametrize(
    ("field", "value", "expected_error"),
    [
        ("tradeId", "1" * 41, "tradeId"),
        ("count", "1" * 41, "count"),
    ],
)
def test_okx_trade_parser_rejects_unbounded_integer_fields(field, value, expected_error):
    adapter = OKXSpotBTCUSDTAdapter()
    now = received()
    item = {
        "instId": "BTC-USDT",
        "tradeId": "123",
        "px": "60010",
        "sz": "0.1",
        "side": "buy",
        "count": "1",
        "source": "0",
        "ts": ts(now - timedelta(milliseconds=100)),
    }
    item[field] = value
    message = {
        "arg": {"channel": "trades", "instId": "BTC-USDT"},
        "data": [item],
    }
    with pytest.raises(OKXProtocolError, match=expected_error):
        adapter.parse_trade_message(message, received_at=now)
