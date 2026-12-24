import asyncio
import json
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.kraken_spot_v2_adapter import KrakenSpotV2Adapter, kraken_v2_book_checksum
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
        "symbol": "BTC/USD",
        "req_id": 1,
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

    assert errors == ["ConnectionError: Kraken rejected unknown subscription: unsupported depth"]
    assert socket.sent[0]["params"]["channel"] == "book"
    assert socket.sent[1]["params"]["channel"] == "trade"



def test_stream_emits_exact_native_book_frame_to_optional_shadow_callback():
    now = datetime.now(UTC)
    bids = {Decimal("60000.00"): Decimal("1.25000000")}
    asks = {Decimal("60001.00"): Decimal("2.50000000")}
    snapshot = {
        "channel": "book", "type": "snapshot",
        "data": [{
            "symbol": "BTC/USD",
            "bids": [{"price": "60000.00", "qty": "1.25000000"}],
            "asks": [{"price": "60001.00", "qty": "2.50000000"}],
            "checksum": kraken_v2_book_checksum(bids, asks),
            "timestamp": (now - timedelta(milliseconds=10)).isoformat(),
        }],
    }
    socket = FakeWebSocket([
        json.dumps({
            "method": "subscribe", "success": True,
            "result": {"channel": "book", "symbol": "BTC/USD", "depth": 100, "snapshot": True},
        }),
        json.dumps({
            "method": "subscribe", "success": True,
            "result": {"channel": "trade", "symbol": "BTC/USD", "snapshot": False},
        }),
        json.dumps(snapshot),
    ])
    native = []

    async def on_native(frame_payload, observation):
        native.append((frame_payload, observation))

    stream = KrakenSpotV2Stream(
        KrakenSpotV2Adapter(), connector=lambda *args, **kwargs: socket,
        on_native_book=on_native,
    )

    async def run():
        with pytest.raises(ConnectionError, match="fake socket exhausted"):
            await stream.run_session(socket)

    asyncio.run(run())
    assert len(native) == 1
    assert native[0][0] == snapshot
    assert native[0][1].raw_payload_sha256
    assert native[0][1].provider_metadata
