import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest

from bot.coinbase_exchange_spot_transport import CoinbaseExchangeSpotWebSocketTransport
from bot.market_data_evidence import canonical_payload_sha256


class FakeWebSocket:
    def __init__(self, frames):
        self.frames = list(frames)
        self.sent = []
        self.closed = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        self.closed = True

    async def send(self, payload):
        self.sent.append(json.loads(payload))

    async def recv(self):
        if not self.frames:
            raise ConnectionError("fake socket exhausted")
        return self.frames.pop(0)


def frame(payload):
    return json.dumps(payload, separators=(",", ":"))


def subscription_ack(book_channel="level2_batch"):
    return frame({
        "type": "subscriptions",
        "channels": [
            {"name": book_channel, "product_ids": ["BTC-USD"]},
            {"name": "matches", "product_ids": ["BTC-USD"]},
            {"name": "heartbeat", "product_ids": ["BTC-USD"]},
        ],
    })


def market_frames(book_channel="level2_batch"):
    now = datetime.now(UTC)
    return [
        subscription_ack(book_channel),
        frame({
            "type": "snapshot", "product_id": "BTC-USD",
            "bids": [["60000", "1.0"], ["59999", "2.0"]],
            "asks": [["60001", "1.1"], ["60002", "3.0"]],
        }),
        frame({
            "type": "last_match", "product_id": "BTC-USD", "trade_id": 10,
        }),
        frame({
            "type": "match", "product_id": "BTC-USD", "trade_id": 11,
            "side": "buy", "price": "60001", "size": "0.25",
            "time": (now - timedelta(milliseconds=100)).isoformat().replace("+00:00", "Z"),
        }),
        frame({
            "type": "heartbeat", "product_id": "BTC-USD",
            "sequence": 100, "last_trade_id": 11,
            "time": now.isoformat().replace("+00:00", "Z"),
        }),
    ]


def test_transport_subscribes_to_public_book_matches_and_heartbeat(monkeypatch):
    from bot import coinbase_exchange_spot_transport as module

    socket = FakeWebSocket(market_frames())
    monkeypatch.setattr(module.websockets, "connect", lambda *args, **kwargs: socket)
    books, trades, trade_digests, heartbeats = [], [], [], []

    async def on_book(observation):
        books.append(observation)

    async def on_trades(batch, received_at, raw_digest):
        trades.extend(batch)
        trade_digests.append(raw_digest)

    async def on_heartbeat(sequence, last_trade_id, observed_trade_id, received_at, confirmed, payload):
        heartbeats.append((sequence, last_trade_id, observed_trade_id, confirmed, payload))

    with pytest.raises(ConnectionError, match="fake socket exhausted"):
        asyncio.run(CoinbaseExchangeSpotWebSocketTransport().run_once(
            "BTC-USD", on_book, on_trades, on_heartbeat,
        ))

    assert socket.closed
    assert socket.sent[0]["channels"] == ["level2_batch", "matches", "heartbeat"]
    assert books and books[0].lineage.provider_id == "coinbase_exchange"
    assert len(trades) == 1
    assert trades[0].trade_id == "11"
    # Coinbase side is maker side; buy maker means sell taker.
    assert trades[0].taker_side == "sell"
    assert len(heartbeats) == 1
    assert heartbeats[0][:4] == (100, 11, 11, True)
    assert heartbeats[0][4]["type"] == "heartbeat"
    assert trade_digests == [canonical_payload_sha256({
        "type": "match", "product_id": "BTC-USD", "trade_id": 11,
        "side": "buy", "price": "60001", "size": "0.25",
        "time": trades[0].event_time.isoformat().replace("+00:00", "Z"),
    })]



def test_transport_accepts_documented_legacy_level2_50_acknowledgement(monkeypatch):
    from bot import coinbase_exchange_spot_transport as module

    socket = FakeWebSocket(market_frames(book_channel="level2_50"))
    monkeypatch.setattr(module.websockets, "connect", lambda *args, **kwargs: socket)

    async def unused(*args, **kwargs):
        return None

    with pytest.raises(ConnectionError, match="fake socket exhausted"):
        asyncio.run(CoinbaseExchangeSpotWebSocketTransport().run_once(
            "BTC-USD", unused, unused,
        ))
    assert socket.closed
    assert socket.sent[0]["channels"] == ["level2_batch", "matches", "heartbeat"]

def test_transport_fails_closed_when_heartbeat_confirms_missing_match(monkeypatch):
    from bot import coinbase_exchange_spot_transport as module

    socket = FakeWebSocket([
        subscription_ack(),
        frame({
            "type": "last_match", "product_id": "BTC-USD", "trade_id": 10,
        }),
        frame({
            "type": "heartbeat", "product_id": "BTC-USD",
            "sequence": 100, "last_trade_id": 11,
        }),
        frame({
            "type": "heartbeat", "product_id": "BTC-USD",
            "sequence": 101, "last_trade_id": 11,
        }),
    ])
    monkeypatch.setattr(module.websockets, "connect", lambda *args, **kwargs: socket)

    async def unused(*args, **kwargs):
        raise AssertionError("no market callback expected")

    with pytest.raises(ConnectionError, match="missing from matches"):
        asyncio.run(CoinbaseExchangeSpotWebSocketTransport().run_once(
            "BTC-USD", unused, unused,
        ))
    assert socket.closed


def test_transport_rejects_missing_required_channel_ack(monkeypatch):
    from bot import coinbase_exchange_spot_transport as module

    socket = FakeWebSocket([frame({
        "type": "subscriptions",
        "channels": [{"name": "level2_batch", "product_ids": ["BTC-USD"]}],
    })])
    monkeypatch.setattr(module.websockets, "connect", lambda *args, **kwargs: socket)

    async def unused(*args, **kwargs):
        raise AssertionError("market callback must not run")

    with pytest.raises(ConnectionError, match="acknowledgement incomplete") as exc:
        asyncio.run(CoinbaseExchangeSpotWebSocketTransport().run_once(
            "BTC-USD", unused, unused,
        ))
    assert "matches" in str(exc.value)
    assert "heartbeat" in str(exc.value)


def test_transport_validates_limits():
    with pytest.raises(ValueError, match="finite positive"):
        CoinbaseExchangeSpotWebSocketTransport(heartbeat_timeout_seconds=0)


def test_transport_stops_only_after_heartbeat_confirms_final_trade(monkeypatch):
    from bot import coinbase_exchange_spot_transport as module

    socket = FakeWebSocket(market_frames())
    monkeypatch.setattr(module.websockets, "connect", lambda *args, **kwargs: socket)
    stop_event = asyncio.Event()
    books, trades, heartbeats = [], [], []

    async def on_book(observation):
        books.append(observation)

    async def on_trades(batch, received_at, raw_digest):
        trades.extend(batch)
        stop_event.set()

    async def on_heartbeat(sequence, last_trade_id, observed_trade_id, received_at, confirmed, payload):
        heartbeats.append((last_trade_id, observed_trade_id, confirmed))

    asyncio.run(CoinbaseExchangeSpotWebSocketTransport().run_once(
        "BTC-USD", on_book, on_trades, on_heartbeat, stop_event=stop_event,
    ))

    assert socket.closed
    assert len(books) == 1
    assert [trade.trade_id for trade in trades] == ["11"]
    assert heartbeats == [(11, 11, True)]


def test_transport_can_persist_bounded_top_ten_book_for_soak(monkeypatch):
    from bot import coinbase_exchange_spot_transport as module

    bids = [[str(60000 - i), "1.0"] for i in range(12)]
    asks = [[str(60001 + i), "1.0"] for i in range(12)]
    now = datetime.now(UTC)
    socket = FakeWebSocket([
        subscription_ack(),
        frame({"type": "snapshot", "product_id": "BTC-USD", "bids": bids, "asks": asks}),
        frame({"type": "last_match", "product_id": "BTC-USD", "trade_id": 10}),
        frame({
            "type": "heartbeat", "product_id": "BTC-USD",
            "sequence": 100, "last_trade_id": 10,
            "time": now.isoformat().replace("+00:00", "Z"),
        }),
    ])
    monkeypatch.setattr(module.websockets, "connect", lambda *args, **kwargs: socket)
    stop_event = asyncio.Event()
    stop_event.set()
    books = []

    async def on_book(observation):
        books.append(observation)

    async def unused(*args, **kwargs):
        return None

    asyncio.run(CoinbaseExchangeSpotWebSocketTransport(evidence_depth=10).run_once(
        "BTC-USD", on_book, unused, unused, stop_event=stop_event,
    ))

    assert socket.closed
    assert len(books) == 1
    assert len(books[0].bids) == 10
    assert len(books[0].asks) == 10



def test_transport_emits_exact_native_book_frame_to_optional_shadow_callback(monkeypatch):
    from bot import coinbase_exchange_spot_transport as module

    frames = market_frames()
    socket = FakeWebSocket(frames)
    monkeypatch.setattr(module.websockets, "connect", lambda *args, **kwargs: socket)
    native = []
    stop_event = asyncio.Event()

    async def on_book(observation):
        return None

    async def on_trades(batch, received_at, raw_digest):
        return None

    async def on_native_book(frame_payload, observation):
        native.append((frame_payload, observation))
        stop_event.set()

    async def on_heartbeat(*args):
        return None

    asyncio.run(CoinbaseExchangeSpotWebSocketTransport().run_once(
        "BTC-USD", on_book, on_trades, on_heartbeat,
        stop_event=stop_event, on_native_book=on_native_book,
    ))
    assert len(native) == 1
    assert native[0][0]["type"] == "snapshot"
    assert native[0][0]["product_id"] == "BTC-USD"
    assert native[0][1].raw_payload_sha256 == canonical_payload_sha256(native[0][0])
