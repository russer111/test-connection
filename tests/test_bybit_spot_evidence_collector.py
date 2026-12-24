from datetime import UTC, datetime
from decimal import Decimal
import hashlib

import pytest

from bot.bybit_spot_adapter import BybitSpotBook, BybitSpotTrade
from bot.bybit_spot_evidence_collector import (
    build_bybit_l2_evidence,
    build_bybit_trade_evidence,
    run_bybit_spot_evidence_collector,
)
from bot.independent_orderbook_transports import (
    BookTransportSample,
    _seed_evidence_chain,
)


def _book_sample():
    now = datetime.now(UTC)
    snapshot_digest = hashlib.sha256(b"bybit-snapshot").hexdigest()
    evidence_seed = _seed_evidence_chain("bybit_spot", snapshot_digest)
    book = BybitSpotBook(
        provider="bybit_spot",
        instrument="BTCUSDT",
        event_time=now,
        bids=((Decimal("100"), Decimal("2")), (Decimal("99"), Decimal("3"))),
        asks=((Decimal("101"), Decimal("4")), (Decimal("102"), Decimal("5"))),
        update_id=10,
        cross_sequence=100,
    )
    return BookTransportSample(
        book=book,
        received_at=now,
        snapshot_received_at=now,
        raw_payload_sha256=snapshot_digest,
        snapshot_payload_sha256=snapshot_digest,
        previous_evidence_sha256=None,
        evidence_chain_sha256=evidence_seed,
        update_event_count=0,
    )


def _trade():
    return BybitSpotTrade(
        provider="bybit_spot",
        instrument="BTCUSDT",
        trade_id="bybit-trade-1",
        side="buy",
        price=Decimal("100.5"),
        quantity=Decimal("0.2"),
        event_time=datetime.now(UTC),
    )


def test_bybit_l2_bridge_builds_provider_scoped_hash_valid_payload():
    sample = _book_sample()
    payload = build_bybit_l2_evidence(
        sample, base_asset="BTC", quote_asset="USDT",
    )
    assert payload["provider_id"] == "bybit_spot"
    assert payload["source_id"] == "bybit_spot_l2"
    assert payload["sequence_id"] == "10"
    assert payload["sequence_metadata"] == {"update_id": 10, "cross_sequence": 100}
    assert payload["evidence_sha256"] == sample.evidence_chain_sha256
    assert payload["observation_payload"]["bids"][0] == ["100", "2"]


def test_bybit_trade_bridge_preserves_raw_digest_and_exact_pair():
    raw_digest = hashlib.sha256(b"raw-bybit-trade-frame").hexdigest()
    payload = build_bybit_trade_evidence(
        _trade(),
        instrument="BTCUSDT",
        base_asset="BTC",
        quote_asset="USDT",
        received_at=datetime.now(UTC),
        raw_payload_sha256=raw_digest,
    )
    assert payload["raw_payload_sha256"] == raw_digest
    assert payload["quote_quantity"] == "20.10"
    assert payload["source_id"] == "bybit_spot_trades"


def test_bybit_bridge_rejects_quote_substitution():
    with pytest.raises(ValueError, match="exactly match"):
        build_bybit_l2_evidence(
            _book_sample(), base_asset="BTC", quote_asset="USD",
        )


@pytest.mark.asyncio
async def test_bybit_collector_persists_both_channels_before_healthy_state():
    sample = _book_sample()
    trade = _trade()
    raw_digest = hashlib.sha256(b"raw-trade-batch").hexdigest()

    class FakeStore:
        def __init__(self):
            self.books = []
            self.trades = []

        async def save_venue_spot_l2_evidence(self, payload):
            self.books.append(payload)
            return 101

        async def save_venue_spot_trade_evidence(self, payload):
            self.trades.append(payload)
            return 202

    class FakeTransport:
        async def run_once(self, instrument, on_book, on_trades):
            await on_book(sample)
            await on_trades((trade,), datetime.now(UTC), raw_digest)
            raise __import__("asyncio").CancelledError

    store = FakeStore()
    health = []

    async def on_health(provider, instrument, state, detail, row_id):
        health.append((provider, instrument, state, detail, row_id))

    with pytest.raises(__import__("asyncio").CancelledError):
        await run_bybit_spot_evidence_collector(
            store=store,
            instrument="BTCUSDT",
            base_asset="BTC",
            quote_asset="USDT",
            on_health=on_health,
            transport=FakeTransport(),
        )

    assert len(store.books) == 1
    assert len(store.trades) == 1
    assert store.trades[0]["raw_payload_sha256"] == raw_digest
    # One persisted book and one persisted trade batch are both required.
    assert [item[2] for item in health] == ["starting", "healthy"]
    assert [item[4] for item in health] == [None, 202]


@pytest.mark.asyncio
async def test_bybit_collector_does_not_report_healthy_from_book_alone():
    sample = _book_sample()

    class FakeStore:
        async def save_venue_spot_l2_evidence(self, payload):
            return 101

        async def save_venue_spot_trade_evidence(self, payload):
            raise AssertionError("trade persistence must not be called")

    class BookOnlyTransport:
        async def run_once(self, instrument, on_book, on_trades):
            await on_book(sample)
            raise __import__("asyncio").CancelledError

    health = []

    async def on_health(provider, instrument, state, detail, row_id):
        health.append((state, row_id))

    with pytest.raises(__import__("asyncio").CancelledError):
        await run_bybit_spot_evidence_collector(
            store=FakeStore(),
            instrument="BTCUSDT",
            base_asset="BTC",
            quote_asset="USDT",
            on_health=on_health,
            transport=BookOnlyTransport(),
        )

    assert health == [("starting", None)]
