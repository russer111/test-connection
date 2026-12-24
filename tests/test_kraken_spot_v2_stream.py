import asyncio
import json

import pytest

from bot.kraken_spot_v2_adapter import KrakenSpotV2Adapter
from bot.kraken_spot_v2_evidence_collector import KrakenSpotV2Stream


class FakeWebSocket:
    def __init__(self, frames):
        self.frames = list(frames)
        self.sent = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def send(self, payload):
        self.sent.append(json.loads(payload))

    async def recv(self):
        if not self.frames:
            raise ConnectionError("fake socket exhausted")
        return self.frames.pop(0)



def test_stream_accepts_unsolicited_status_updates_before_and_after_acknowledgements():
    socket = FakeWebSocket([
        json.dumps({
            "channel": "status", "type": "update",
            "data": [{
                "api_version": "2.0.0", "connection_id": 123,
                "system": "online", "version": "2.0.0",
            }],
        }),
        json.dumps({
            "method": "subscribe",
            "result": {"channel": "book", "symbol": "BTC/USD", "depth": 100, "snapshot": True},
            "success": True,
        }),
        json.dumps({
            "method": "subscribe",
            "result": {"channel": "trade", "symbol": "BTC/USD", "snapshot": False},
            "success": True,
        }),
        json.dumps({
            "channel": "status", "type": "update",
            "data": [{
                "api_version": "2.0.0", "connection_id": 123,
                "system": "maintenance", "version": "2.0.0",
            }],
        }),
    ])
    stream = KrakenSpotV2Stream(KrakenSpotV2Adapter(), connector=lambda *args, **kwargs: socket)

    async def run():
        with pytest.raises(ConnectionError, match="fake socket exhausted"):
            await stream.run_session(socket)

    asyncio.run(run())
    assert stream.system_status is not None
    assert stream.system_status["system"] == "maintenance"

def test_stream_reports_exact_subscription_rejection(monkeypatch):
    from bot import kraken_spot_v2_evidence_collector as module

    socket = FakeWebSocket([json.dumps({
        "method": "subscribe",
        "result": {
            "channel": "book",
            "symbol": "BTC/USD",
            "depth": 100,
            "snapshot": True,
        },
        "success": False,
        "error": "unsupported depth",
    })])
    errors = []

    async def on_error(detail):
        errors.append(detail)

    async def stop_retry(_delay):
        raise asyncio.CancelledError

    monkeypatch.setattr(module.asyncio, "sleep", stop_retry)
    stream = KrakenSpotV2Stream(
        KrakenSpotV2Adapter(),
        connector=lambda *args, **kwargs: socket,
        on_error=on_error,
    )

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(stream.run_forever())

    assert errors == ["ConnectionError: Kraken rejected book subscription: unsupported depth"]
    assert socket.sent[0]["params"]["channel"] == "book"
    assert socket.sent[1]["params"]["channel"] == "trade"
