import asyncio
import json
import time

import pytest

from bot.bybit_spot_transport import BybitSpotWebSocketTransport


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


def market_frames():
    now = int(time.time() * 1000)
    return [
        frame({"success": True, "ret_msg": "", "op": "subscribe", "req_id": "marketdata-BTCUSDT"}),
        frame({
            "topic": "orderbook.50.BTCUSDT", "type": "snapshot", "ts": now,
            "data": {
                "s": "BTCUSDT", "b": [["100", "2"], ["99", "3"]],
                "a": [["101", "4"], ["102", "5"]], "u": 10, "seq": 100,
            },
        }),
        frame({
            "topic": "publicTrade.BTCUSDT",
            "data": [{
                "s": "BTCUSDT", "i": "trade-1", "S": "Buy",
                "p": "100.5", "v": "0.2", "T": now,
            }],
        }),
    ]


def test_transport_subscribes_and_delivers_validated_book_and_trades(monkeypatch):
    from bot import bybit_spot_transport as module

    socket = FakeWebSocket(market_frames())
    monkeypatch.setattr(module.websockets, "connect", lambda *args, **kwargs: socket)
    books, trades = [], []

    async def on_book(sample):
        books.append(sample)

    raw_trade_digests = []

    async def on_trades(batch, received_at, raw_payload_sha256):
        trades.extend(batch)
        raw_trade_digests.append(raw_payload_sha256)

    transport = BybitSpotWebSocketTransport()
    with pytest.raises(ConnectionError, match="fake socket exhausted"):
        asyncio.run(transport.run_once("BTCUSDT", on_book, on_trades))

    assert socket.closed
    assert socket.sent[0]["op"] == "subscribe"
    assert socket.sent[0]["args"] == ["orderbook.50.BTCUSDT", "publicTrade.BTCUSDT"]
    assert len(books) == 1
    assert books[0].book.provider == "bybit_spot"
    assert books[0].update_event_count == 0
    assert len(trades) == 1
    assert trades[0].trade_id == "trade-1"
    assert len(raw_trade_digests) == 1
    assert len(raw_trade_digests[0]) == 64


def test_transport_rejects_subscription_failure(monkeypatch):
    from bot import bybit_spot_transport as module

    socket = FakeWebSocket([
        frame({"success": False, "ret_msg": "bad topic", "op": "subscribe"}),
    ])
    monkeypatch.setattr(module.websockets, "connect", lambda *args, **kwargs: socket)

    async def unused(*args, **kwargs):
        raise AssertionError("market callback must not run")

    with pytest.raises(ConnectionError, match="rejected"):
        asyncio.run(BybitSpotWebSocketTransport().run_once("BTCUSDT", unused, unused))


def test_transport_requires_spot_depth_50():
    with pytest.raises(ValueError, match="depth 50"):
        BybitSpotWebSocketTransport(depth=200)
