from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.coinbase_exchange_spot_adapter import (
    CoinbaseExchangeSpotAdapter,
    CoinbaseProtocolError,
    CoinbaseSequenceError,
    coinbase_l2_observation_to_venue_evidence_payload,
    coinbase_trade_observation_to_storage_payload,
)


def now():
    return datetime.now(UTC)


def stamp(value):
    return value.isoformat().replace("+00:00", "Z")


def snapshot(t=None):
    t = t or now()
    return {
        "type": "snapshot", "product_id": "BTC-USD",
        "time": stamp(t - timedelta(milliseconds=100)),
        "bids": [["60000", "1.2"], ["59999", "2"]],
        "asks": [["60001", "1.1"], ["60002", "3"]],
    }


def update(t=None, changes=None):
    t = t or now()
    return {
        "type": "l2update", "product_id": "BTC-USD",
        "time": stamp(t - timedelta(milliseconds=100)),
        "changes": changes or [["buy", "60000", "0"], ["buy", "59998", "4"]],
    }


def test_coinbase_snapshot_and_update_build_persistable_provider_chain():
    adapter = CoinbaseExchangeSpotAdapter()
    t = now()
    first = adapter.apply_book_message(snapshot(t), received_at=t)
    second = adapter.apply_book_message(update(t), received_at=t)
    assert first.sequence_id is None
    assert first.lineage.provider_id == "coinbase_exchange"
    assert first.lineage.market_type == "spot"
    assert second.applied_event_count == 1
    assert second.previous_evidence_sha256 == first.evidence_sha256
    assert Decimal("60000") not in adapter.bids
    payload = coinbase_l2_observation_to_venue_evidence_payload(second)
    assert payload["provider_id"] == "coinbase_exchange"
    assert payload["sequence_id"] is None
    assert payload["evidence_sha256"] == second.evidence_sha256


def test_coinbase_update_before_snapshot_and_reconnect_are_fail_closed():
    adapter = CoinbaseExchangeSpotAdapter()
    with pytest.raises(CoinbaseSequenceError, match="before snapshot"):
        adapter.apply_book_message(update(), received_at=now())
    t = now()
    adapter.apply_book_message(snapshot(t), received_at=t)
    adapter.reset_book()
    with pytest.raises(CoinbaseSequenceError, match="before snapshot"):
        adapter.apply_book_message(update(t), received_at=t)


def test_coinbase_bad_update_discards_old_book():
    adapter = CoinbaseExchangeSpotAdapter()
    t = now()
    adapter.apply_book_message(snapshot(t), received_at=t)
    with pytest.raises(CoinbaseProtocolError, match="crossed"):
        adapter.apply_book_message(update(t, [["buy", "60002", "1"]]), received_at=t)
    assert not adapter.ready
    assert adapter.bids == {}
    assert adapter.asks == {}


def test_coinbase_snapshot_rejects_unsorted_duplicate_and_crossed_levels():
    adapter = CoinbaseExchangeSpotAdapter()
    t = now()
    bad = snapshot(t)
    bad["bids"] = [["59999", "1"], ["60000", "1"]]
    with pytest.raises(CoinbaseProtocolError, match="price sorted"):
        adapter.apply_book_message(bad, received_at=t)
    bad = snapshot(t)
    bad["asks"] = [["60000", "1"]]
    with pytest.raises(CoinbaseProtocolError, match="crossed"):
        adapter.apply_book_message(bad, received_at=t)


def test_coinbase_trade_parser_skips_initial_last_match_and_deduplicates_match():
    adapter = CoinbaseExchangeSpotAdapter()
    t = now()
    old = {"type": "last_match", "product_id": "BTC-USD", "trade_id": 10}
    assert adapter.parse_match_message(old, received_at=t) is None
    message = {
        "type": "match", "product_id": "BTC-USD", "trade_id": 123,
        "side": "buy", "price": "60001.5", "size": "0.25",
        "time": stamp(t - timedelta(milliseconds=100)),
    }
    trade = adapter.parse_match_message(message, received_at=t)
    assert trade.trade_id == "123"
    assert trade.taker_side == "sell"
    assert dict(trade.provider_metadata)["maker_side"] == "buy"
    payload = coinbase_trade_observation_to_storage_payload(trade)
    assert payload["venue_trade_id"] == "123"
    assert payload["quote_quantity"] == "15000.375"
    assert adapter.parse_match_message(message, received_at=t) is None


def test_coinbase_wrong_product_is_ignored_and_invalid_trade_is_rejected():
    adapter = CoinbaseExchangeSpotAdapter()
    t = now()
    wrong = snapshot(t)
    wrong["product_id"] = "BTC-USDT"
    assert adapter.apply_book_message(wrong, received_at=t) is None
    bad = {
        "type": "match", "product_id": "BTC-USD", "trade_id": 12,
        "side": "unknown", "price": "1", "size": "1", "time": stamp(t),
    }
    with pytest.raises(CoinbaseProtocolError, match="side"):
        adapter.parse_match_message(bad, received_at=t)


def test_coinbase_stale_and_future_events_are_rejected_and_invalidate_book():
    adapter = CoinbaseExchangeSpotAdapter(
        max_event_age=timedelta(seconds=2),
        max_future_skew=timedelta(milliseconds=500),
    )
    t = now()
    adapter.apply_book_message(snapshot(t), received_at=t)
    stale = update(t - timedelta(seconds=3))
    with pytest.raises(CoinbaseProtocolError, match="stale"):
        adapter.apply_book_message(stale, received_at=t)
    assert not adapter.ready
    future = snapshot(t + timedelta(seconds=2))
    with pytest.raises(CoinbaseProtocolError, match="future"):
        adapter.apply_book_message(future, received_at=t)


def test_coinbase_subscription_uses_unauthenticated_batch_l2_and_matches():
    assert CoinbaseExchangeSpotAdapter.subscription_message() == {
        "type": "subscribe",
        "product_ids": ["BTC-USD"],
        "channels": ["level2_batch", "matches"],
    }
    assert CoinbaseExchangeSpotAdapter.WS_URL == "wss://ws-feed.exchange.coinbase.com"


@pytest.mark.parametrize("product", ["btcusd", "BTCUSD", "BTC--USD", "BTC-USD-PERP", "BTC-BTC"])
def test_coinbase_rejects_ambiguous_or_noncanonical_product_ids(product):
    with pytest.raises(ValueError, match="BASE-QUOTE"):
        CoinbaseExchangeSpotAdapter(product_id=product)


def test_coinbase_persists_top_depth_but_keeps_full_book_for_level_refill():
    adapter = CoinbaseExchangeSpotAdapter(evidence_depth=100)
    t = now()
    bids = [[str(60000 - i), "1"] for i in range(120)]
    asks = [[str(60001 + i), "1"] for i in range(120)]
    message = {
        "type": "snapshot", "product_id": "BTC-USD",
        "time": stamp(t - timedelta(milliseconds=100)),
        "bids": bids, "asks": asks,
    }
    first = adapter.apply_book_message(message, received_at=t)
    assert len(adapter.bids) == 120
    assert len(first.bids) == 100
    assert first.bids[0][0] == Decimal("60000")
    assert first.bids[-1][0] == Decimal("59901")

    next_update = update(t, [["buy", "60000", "0"]])
    second = adapter.apply_book_message(next_update, received_at=t)
    assert len(adapter.bids) == 119
    assert len(second.bids) == 100
    # The previously 101st level is promoted into the persisted top 100.
    assert second.bids[-1][0] == Decimal("59900")
    assert Decimal("59900") in adapter.bids
