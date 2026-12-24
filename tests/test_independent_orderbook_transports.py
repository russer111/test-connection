import asyncio
import hashlib
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.independent_orderbook_streams import kraken_v2_book_checksum
from bot import independent_orderbook_transports as transports


class StopAfterSample(Exception):
    pass


class FakeWebSocket:
    def __init__(self, messages):
        self.messages = list(messages)
        self.sent = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return None

    async def send(self, message):
        self.sent.append(json.loads(message))

    async def recv(self):
        if not self.messages:
            raise RuntimeError("no fake messages left")
        return self.messages.pop(0)

    def __aiter__(self):
        async def generate():
            while self.messages:
                yield self.messages.pop(0)
        return generate()


def _now():
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


@pytest.mark.asyncio
async def test_coinbase_public_batch_transport_subscribes_and_emits_snapshot_bridged_book(monkeypatch):
    socket = FakeWebSocket([
        json.dumps({
            "type": "subscriptions",
            "channels": [{"name": "level2_batch", "product_ids": ["BTC-USD"]}],
        }),
        json.dumps({
            "type": "snapshot", "product_id": "BTC-USD",
            "bids": [["100", "2"]], "asks": [["101", "3"]],
        }),
        json.dumps({
            "type": "l2update", "product_id": "BTC-USD", "time": _now(),
            "changes": [["buy", "100", "1.5"]],
        }),
    ])
    monkeypatch.setattr(transports.websockets, "connect", lambda *args, **kwargs: socket)
    samples = []

    async def on_sample(sample):
        samples.append(sample)
        raise StopAfterSample

    with pytest.raises(StopAfterSample):
        await transports.CoinbaseExchangeL2BatchTransport().run_once("BTC-USD", on_sample)

    assert socket.sent == [{
        "type": "subscribe",
        "channels": [{"name": "level2_batch", "product_ids": ["BTC-USD"]}],
    }]
    assert len(samples) == 1
    sample = samples[0]
    assert sample.book.provider == "coinbase_exchange"
    assert sample.book.instrument == "BTC-USD"
    assert sample.book.bids[0] == (Decimal("100"), Decimal("1.5"))
    assert sample.snapshot_received_at <= sample.received_at
    assert len(sample.raw_payload_sha256) == 64
    assert len(sample.snapshot_payload_sha256) == 64
    seed = hashlib.sha256(
        b"coinbase_exchange-spot-l2-snapshot-v1:"
        + bytes.fromhex(sample.snapshot_payload_sha256)
    ).hexdigest()
    expected_chain = hashlib.sha256(
        b"coinbase_exchange-spot-l2-update-v1:"
        + bytes.fromhex(seed)
        + bytes.fromhex(sample.raw_payload_sha256)
    ).hexdigest()
    assert sample.evidence_chain_sha256 == expected_chain
    assert sample.update_event_count == 1


@pytest.mark.asyncio
async def test_coinbase_transport_rejects_unconfirmed_or_wrong_channel_subscription(monkeypatch):
    socket = FakeWebSocket([json.dumps({
        "type": "subscriptions",
        "channels": [{"name": "ticker", "product_ids": ["BTC-USD"]}],
    })])
    monkeypatch.setattr(transports.websockets, "connect", lambda *args, **kwargs: socket)
    with pytest.raises(ConnectionError, match="did not confirm"):
        await transports.CoinbaseExchangeL2BatchTransport().run_once("BTC-USD", lambda _: None)


@pytest.mark.asyncio
async def test_coinbase_transport_rejects_stale_event_before_callback(monkeypatch):
    stale = (datetime.now(UTC) - timedelta(seconds=60)).isoformat().replace("+00:00", "Z")
    socket = FakeWebSocket([
        json.dumps({
            "type": "subscriptions",
            "channels": [{"name": "level2_batch", "product_ids": ["BTC-USD"]}],
        }),
        json.dumps({
            "type": "snapshot", "product_id": "BTC-USD",
            "bids": [["100", "2"]], "asks": [["101", "3"]],
        }),
        json.dumps({
            "type": "l2update", "product_id": "BTC-USD", "time": stale,
            "changes": [],
        }),
    ])
    monkeypatch.setattr(transports.websockets, "connect", lambda *args, **kwargs: socket)
    called = False

    async def on_sample(_):
        nonlocal called
        called = True

    with pytest.raises(ConnectionError, match="stale"):
        await transports.CoinbaseExchangeL2BatchTransport().run_once("BTC-USD", on_sample)
    assert not called


@pytest.mark.asyncio
async def test_kraken_transport_preserves_decimal_scale_and_emits_checksum_verified_book(monkeypatch):
    bids = {Decimal("100.00"): Decimal("2.000")}
    asks = {Decimal("101.00"): Decimal("3.000")}
    checksum = kraken_v2_book_checksum(bids, asks)
    socket = FakeWebSocket([
        json.dumps({
            "method": "subscribe", "success": True,
            "result": {"channel": "book", "symbol": "BTC/USD", "depth": 100},
            "req_id": 1,
        }),
        '{"channel":"book","type":"snapshot","data":[{"symbol":"BTC/USD",'
        '"timestamp":"' + _now() + '","bids":[{"price":100.00,"qty":2.000}],'
        '"asks":[{"price":101.00,"qty":3.000}],"checksum":' + str(checksum) + '}]}',
    ])
    monkeypatch.setattr(transports.websockets, "connect", lambda *args, **kwargs: socket)
    samples = []

    async def on_sample(sample):
        samples.append(sample)
        raise StopAfterSample

    with pytest.raises(StopAfterSample):
        await transports.KrakenSpotV2BookTransport().run_once("BTC/USD", on_sample)

    assert socket.sent == [{
        "method": "subscribe",
        "params": {
            "channel": "book", "symbol": ["BTC/USD"], "depth": 100, "snapshot": True,
        },
        "req_id": 1,
    }]
    assert len(samples) == 1
    assert samples[0].book.provider == "kraken_spot"
    assert samples[0].book.checksum == checksum
    assert samples[0].book.bids[0] == (Decimal("100.00"), Decimal("2.000"))
    assert len(samples[0].snapshot_payload_sha256) == 64
    expected_chain = hashlib.sha256(
        b"kraken_spot-spot-l2-snapshot-v1:"
        + bytes.fromhex(samples[0].snapshot_payload_sha256)
    ).hexdigest()
    assert samples[0].evidence_chain_sha256 == expected_chain
    assert samples[0].update_event_count == 0
    assert samples[0].snapshot_received_at == samples[0].received_at


@pytest.mark.asyncio
async def test_kraken_transport_rejects_failed_subscription_ack(monkeypatch):
    socket = FakeWebSocket([json.dumps({
        "method": "subscribe", "success": False, "error": "invalid symbol", "req_id": 1,
    })])
    monkeypatch.setattr(transports.websockets, "connect", lambda *args, **kwargs: socket)
    with pytest.raises(ConnectionError, match="rejected"):
        await transports.KrakenSpotV2BookTransport().run_once("BTC/USD", lambda _: None)


@pytest.mark.asyncio
async def test_kraken_transport_rejects_stale_checksum_valid_snapshot(monkeypatch):
    stale = (datetime.now(UTC) - timedelta(seconds=60)).isoformat().replace("+00:00", "Z")
    bids = {Decimal("100.00"): Decimal("2.000")}
    asks = {Decimal("101.00"): Decimal("3.000")}
    checksum = kraken_v2_book_checksum(bids, asks)
    socket = FakeWebSocket([
        json.dumps({
            "method": "subscribe", "success": True,
            "result": {"channel": "book", "symbol": "BTC/USD", "depth": 100},
            "req_id": 1,
        }),
        '{"channel":"book","type":"snapshot","data":[{"symbol":"BTC/USD",'
        '"timestamp":"' + stale + '","bids":[{"price":100.00,"qty":2.000}],'
        '"asks":[{"price":101.00,"qty":3.000}],"checksum":' + str(checksum) + '}]}',
    ])
    monkeypatch.setattr(transports.websockets, "connect", lambda *args, **kwargs: socket)
    with pytest.raises(ConnectionError, match="stale"):
        await transports.KrakenSpotV2BookTransport().run_once("BTC/USD", lambda _: None)



@pytest.mark.asyncio
async def test_supervisor_uses_bounded_exponential_backoff_and_reports_states(monkeypatch):
    calls = 0
    states = []
    delays = []

    async def run_once():
        nonlocal calls
        calls += 1
        if calls < 4:
            raise ConnectionError("feed disconnected")
        raise asyncio.CancelledError

    async def on_state(status, error):
        states.append((status, error))

    async def fake_sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(transports.asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(transports.random, "uniform", lambda low, high: low)

    with pytest.raises(asyncio.CancelledError):
        await transports.supervise_public_transport(
            run_once,
            on_state,
            initial_backoff_seconds=1,
            max_backoff_seconds=2,
            jitter_ratio=0,
        )

    assert delays == [1, 2, 2]
    assert [status for status, _ in states] == [
        "starting", "degraded", "starting", "degraded",
        "starting", "degraded", "starting",
    ]
    assert all(error == "ConnectionError: feed disconnected"
               for status, error in states if status == "degraded")


@pytest.mark.asyncio
async def test_supervisor_resets_backoff_after_a_stable_session(monkeypatch):
    calls = 0
    clock = iter([0.0, 0.1, 0.2, 61.0, 61.1])
    delays = []

    async def run_once():
        nonlocal calls
        calls += 1
        if calls <= 2:
            raise ConnectionError("temporary disconnect")
        raise asyncio.CancelledError

    async def on_state(_status, _error):
        return None

    async def fake_sleep(delay):
        delays.append(delay)

    monkeypatch.setattr(transports.asyncio, "sleep", fake_sleep)

    with pytest.raises(asyncio.CancelledError):
        await transports.supervise_public_transport(
            run_once,
            on_state,
            initial_backoff_seconds=1,
            max_backoff_seconds=8,
            jitter_ratio=0,
            stable_session_seconds=60,
            clock=lambda: next(clock),
        )

    assert delays == [1, 1]


@pytest.mark.asyncio
async def test_supervisor_propagates_cancellation_without_marking_degraded():
    states = []

    async def run_once():
        raise asyncio.CancelledError

    async def on_state(status, error):
        states.append((status, error))

    with pytest.raises(asyncio.CancelledError):
        await transports.supervise_public_transport(run_once, on_state)

    assert states == [("starting", "connecting")]


def test_supervisor_rejects_unbounded_or_inconsistent_backoff_policy():
    async def run_once():
        return None

    async def on_state(_status, _error):
        return None

    with pytest.raises(ValueError, match="invalid public transport supervisor policy"):
        asyncio.run(transports.supervise_public_transport(
            run_once, on_state, initial_backoff_seconds=2, max_backoff_seconds=1,
        ))



@pytest.mark.asyncio
async def test_kraken_transport_chains_each_checksum_verified_update(monkeypatch):
    initial_bids = {Decimal("100.00"): Decimal("2.000")}
    asks = {Decimal("101.00"): Decimal("3.000")}
    updated_bids = {Decimal("100.00"): Decimal("2.500")}
    snapshot_checksum = kraken_v2_book_checksum(initial_bids, asks)
    update_checksum = kraken_v2_book_checksum(updated_bids, asks)
    snapshot_raw = (
        '{"channel":"book","type":"snapshot","data":[{"symbol":"BTC/USD",'
        '"timestamp":"' + _now() + '","bids":[{"price":100.00,"qty":2.000}],'
        '"asks":[{"price":101.00,"qty":3.000}],"checksum":'
        + str(snapshot_checksum) + '}]}'
    )
    update_raw = (
        '{"channel":"book","type":"update","data":[{"symbol":"BTC/USD",'
        '"timestamp":"' + _now() + '","bids":[{"price":100.00,"qty":2.500}],'
        '"asks":[],"checksum":' + str(update_checksum) + '}]}'
    )
    socket = FakeWebSocket([
        json.dumps({
            "method": "subscribe", "success": True,
            "result": {"channel": "book", "symbol": "BTC/USD", "depth": 100},
            "req_id": 1,
        }),
        snapshot_raw,
        update_raw,
    ])
    monkeypatch.setattr(transports.websockets, "connect", lambda *args, **kwargs: socket)
    samples = []

    async def on_sample(sample):
        samples.append(sample)
        if len(samples) == 2:
            raise StopAfterSample

    with pytest.raises(StopAfterSample):
        await transports.KrakenSpotV2BookTransport().run_once("BTC/USD", on_sample)

    assert len(samples) == 2
    assert samples[0].update_event_count == 0
    assert samples[1].update_event_count == 1
    assert samples[1].book.bids[0] == (Decimal("100.00"), Decimal("2.500"))
    seed = hashlib.sha256(
        b"kraken_spot-spot-l2-snapshot-v1:"
        + bytes.fromhex(samples[1].snapshot_payload_sha256)
    ).hexdigest()
    expected_chain = hashlib.sha256(
        b"kraken_spot-spot-l2-update-v1:"
        + bytes.fromhex(seed)
        + bytes.fromhex(samples[1].raw_payload_sha256)
    ).hexdigest()
    assert samples[1].evidence_chain_sha256 == expected_chain



@pytest.mark.asyncio
async def test_coinbase_reconnect_discards_previous_book_and_requires_new_snapshot(monkeypatch):
    def message_snapshot(bid, bid_qty, ask, ask_qty):
        return json.dumps({
            "type": "snapshot", "product_id": "BTC-USD",
            "bids": [[bid, bid_qty]], "asks": [[ask, ask_qty]],
        })

    def message_delta(bid, bid_qty):
        return json.dumps({
            "type": "l2update", "product_id": "BTC-USD", "time": _now(),
            "changes": [["buy", bid, bid_qty]],
        })

    ack = json.dumps({
        "type": "subscriptions",
        "channels": [{"name": "level2_batch", "product_ids": ["BTC-USD"]}],
    })
    sockets = [
        FakeWebSocket([ack, message_snapshot("100", "2", "101", "3"), message_delta("100", "1.5")]),
        FakeWebSocket([ack, message_snapshot("200", "4", "201", "5"), message_delta("200", "3.5")]),
    ]
    monkeypatch.setattr(transports.websockets, "connect", lambda *args, **kwargs: sockets.pop(0))
    client = transports.CoinbaseExchangeL2BatchTransport()
    samples = []

    async def on_sample(sample):
        samples.append(sample)

    with pytest.raises(ConnectionError, match="closed"):
        await client.run_once("BTC-USD", on_sample)
    with pytest.raises(ConnectionError, match="closed"):
        await client.run_once("BTC-USD", on_sample)

    assert len(samples) == 2
    assert samples[0].book.bids[0] == (Decimal("100"), Decimal("1.5"))
    assert samples[1].book.bids[0] == (Decimal("200"), Decimal("3.5"))
    assert samples[0].snapshot_payload_sha256 != samples[1].snapshot_payload_sha256
    assert samples[1].update_event_count == 1
    expected_seed = hashlib.sha256(
        b"coinbase_exchange-spot-l2-snapshot-v1:"
        + bytes.fromhex(samples[1].snapshot_payload_sha256)
    ).hexdigest()
    assert samples[1].previous_evidence_sha256 == expected_seed


@pytest.mark.asyncio
async def test_kraken_reconnect_discards_previous_book_and_requires_new_snapshot(monkeypatch):
    first_bids = {Decimal("100.00"): Decimal("2.000")}
    first_asks = {Decimal("101.00"): Decimal("3.000")}
    first_updated_bids = {Decimal("100.00"): Decimal("2.500")}
    second_bids = {Decimal("200.00"): Decimal("4.000")}
    second_asks = {Decimal("201.00"): Decimal("5.000")}
    second_updated_bids = {Decimal("200.00"): Decimal("4.500")}
    checksums = [
        kraken_v2_book_checksum(first_bids, first_asks),
        kraken_v2_book_checksum(first_updated_bids, first_asks),
        kraken_v2_book_checksum(second_bids, second_asks),
        kraken_v2_book_checksum(second_updated_bids, second_asks),
    ]

    def ack():
        return json.dumps({
            "method": "subscribe", "success": True,
            "result": {"channel": "book", "symbol": "BTC/USD", "depth": 100},
            "req_id": 1,
        })

    def snapshot(price, qty, ask_price, ask_qty, checksum):
        return (
            '{"channel":"book","type":"snapshot","data":[{"symbol":"BTC/USD",'
            '"timestamp":"' + _now() + '","bids":[{"price":' + price
            + ',"qty":' + qty + '}],"asks":[{"price":' + ask_price
            + ',"qty":' + ask_qty + '}],"checksum":' + str(checksum) + '}]}'
        )

    def update(price, qty, checksum):
        return (
            '{"channel":"book","type":"update","data":[{"symbol":"BTC/USD",'
            '"timestamp":"' + _now() + '","bids":[{"price":' + price
            + ',"qty":' + qty + '}],"asks":[],"checksum":' + str(checksum) + '}]}'
        )

    sockets = [
        FakeWebSocket([
            ack(),
            snapshot("100.00", "2.000", "101.00", "3.000", checksums[0]),
            update("100.00", "2.500", checksums[1]),
        ]),
        FakeWebSocket([
            ack(),
            snapshot("200.00", "4.000", "201.00", "5.000", checksums[2]),
            update("200.00", "4.500", checksums[3]),
        ]),
    ]
    monkeypatch.setattr(transports.websockets, "connect", lambda *args, **kwargs: sockets.pop(0))
    client = transports.KrakenSpotV2BookTransport()
    samples = []

    async def on_sample(sample):
        samples.append(sample)

    with pytest.raises(ConnectionError, match="closed"):
        await client.run_once("BTC/USD", on_sample)
    with pytest.raises(ConnectionError, match="closed"):
        await client.run_once("BTC/USD", on_sample)

    assert len(samples) == 4
    assert samples[2].book.bids[0] == (Decimal("200.00"), Decimal("4.000"))
    assert samples[3].book.bids[0] == (Decimal("200.00"), Decimal("4.500"))
    assert samples[0].snapshot_payload_sha256 != samples[2].snapshot_payload_sha256
    assert samples[3].update_event_count == 1
    expected_seed = hashlib.sha256(
        b"kraken_spot-spot-l2-snapshot-v1:"
        + bytes.fromhex(samples[2].snapshot_payload_sha256)
    ).hexdigest()
    assert samples[3].previous_evidence_sha256 == expected_seed


@pytest.mark.asyncio
async def test_supervisor_returns_cleanly_after_stop_event_and_normal_session_end():
    stop_event = asyncio.Event()
    states = []

    async def run_once():
        stop_event.set()

    async def on_state(status, error):
        states.append((status, error))

    await transports.supervise_public_transport(
        run_once, on_state, stop_event=stop_event,
    )

    assert states == [("starting", "connecting")]
