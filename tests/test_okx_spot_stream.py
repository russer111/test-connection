import asyncio
import json
from datetime import UTC, datetime, timedelta

import pytest

from bot.okx_spot_adapter import OKXSpotBTCUSDTAdapter
from bot.okx_spot_stream import OKXSpotStreamSupervisor, OKXStreamError, OKXStreamState


def _ts():
    return str(int((datetime.now(UTC) - timedelta(milliseconds=50)).timestamp() * 1000))


def _snapshot():
    return {
        "arg": {"channel": "books", "instId": "BTC-USDT"},
        "action": "snapshot",
        "data": [{
            "ts": _ts(), "seqId": 10, "prevSeqId": -1,
            "bids": [["60000", "1"]], "asks": [["60001", "1"]],
        }],
    }


def _ack(channel):
    return {"event": "subscribe", "arg": {"channel": channel, "instId": "BTC-USDT"}}


class FakeSocket:
    def __init__(self, frames):
        self.frames = asyncio.Queue()
        for frame in frames:
            self.frames.put_nowait(frame)
        self.sent = []
        self.closed = False

    async def send(self, data):
        self.sent.append(data)

    async def recv(self):
        item = await self.frames.get()
        if isinstance(item, Exception):
            raise item
        return item if isinstance(item, str) else json.dumps(item)

    async def close(self):
        self.closed = True


@pytest.mark.asyncio
async def test_okx_session_requires_both_acks_and_fresh_snapshot_before_live():
    captured = []
    socket = FakeSocket([
        _ack("books"), _ack("trades"), _snapshot(),
        RuntimeError("test session end"),
    ])
    async def on_book(observation):
        captured.append(observation)

    supervisor = OKXSpotStreamSupervisor(on_book=on_book)
    with pytest.raises(RuntimeError, match="test session end"):
        await supervisor.run_session(socket)
    assert len(captured) == 1
    assert captured[0].sequence_id == "10"
    assert supervisor.book_healthy is False
    assert supervisor.book_channel_acknowledged is False
    assert supervisor.trade_channel_acknowledged is False
    assert supervisor.adapter.sequence_id is None
    assert supervisor.state == OKXStreamState.DEGRADED
    assert json.loads(socket.sent[0]) == OKXSpotBTCUSDTAdapter.subscription_message()


@pytest.mark.asyncio
async def test_okx_duplicate_subscription_ack_fails_closed():
    socket = FakeSocket([_ack("books"), _ack("books")])
    supervisor = OKXSpotStreamSupervisor()
    with pytest.raises(OKXStreamError, match="duplicate"):
        await supervisor.run_session(socket)
    assert supervisor.adapter.sequence_id is None
    assert supervisor.book_healthy is False


@pytest.mark.asyncio
async def test_okx_negative_subscription_ack_fails_closed():
    socket = FakeSocket([
        {"event": "error", "code": "60012", "msg": "Invalid request"},
    ])
    supervisor = OKXSpotStreamSupervisor()
    with pytest.raises(OKXStreamError, match="rejected"):
        await supervisor.run_session(socket)
    assert supervisor.book_channel_acknowledged is False
    assert supervisor.trade_channel_acknowledged is False
    assert supervisor.adapter.sequence_id is None


@pytest.mark.asyncio
async def test_okx_mismatched_subscription_ack_fails_closed():
    socket = FakeSocket([_ack("books5")])
    supervisor = OKXSpotStreamSupervisor()
    with pytest.raises(OKXStreamError, match="Unexpected or duplicate"):
        await supervisor.run_session(socket)
    assert supervisor.book_channel_acknowledged is False
    assert supervisor.trade_channel_acknowledged is False
    assert supervisor.adapter.sequence_id is None


@pytest.mark.asyncio
async def test_okx_missing_subscription_ack_times_out_fail_closed():
    socket = FakeSocket([_ack("books")])
    supervisor = OKXSpotStreamSupervisor(ack_timeout=0.01)
    with pytest.raises(OKXStreamError, match="Timed out waiting"):
        await supervisor.run_session(socket)
    assert supervisor.book_channel_acknowledged is False
    assert supervisor.trade_channel_acknowledged is False
    assert supervisor.adapter.sequence_id is None


@pytest.mark.asyncio
async def test_okx_application_heartbeat_uses_text_ping_and_pong():
    socket = FakeSocket([
        _ack("books"), _ack("trades"),
        TimeoutError("simulate idle"), "pong",
        {"event": "error", "code": "60000", "msg": "stop test"},
    ])
    supervisor = OKXSpotStreamSupervisor(heartbeat_interval=0.01, pong_timeout=0.1)
    with pytest.raises(OKXStreamError, match="protocol error"):
        await supervisor.run_session(socket)
    assert "ping" in socket.sent


@pytest.mark.asyncio
async def test_okx_stream_invalidation_requires_new_snapshot_after_session_error():
    adapter = OKXSpotBTCUSDTAdapter()
    supervisor = OKXSpotStreamSupervisor(adapter)
    now = datetime.now(UTC)
    adapter.apply_book_message({
        **_snapshot(),
        "data": [{**_snapshot()["data"][0], "ts": str(int(now.timestamp() * 1000))}],
    }, received_at=now)
    supervisor.book_healthy = True
    supervisor._invalidate_session()
    assert adapter.sequence_id is None
    assert adapter.bids == {}
    assert supervisor.book_healthy is False


@pytest.mark.asyncio
async def test_okx_market_data_idle_deadlines_are_independent_of_heartbeat():
    socket = FakeSocket([_ack("books"), _ack("trades")])
    supervisor = OKXSpotStreamSupervisor(
        heartbeat_interval=10.0,
        book_idle_timeout=0.01,
        trade_idle_timeout=1.0,
    )
    with pytest.raises(OKXStreamError, match="books channel exceeded"):
        await supervisor.run_session(socket)
    assert supervisor.book_healthy is False
    assert supervisor.adapter.sequence_id is None


@pytest.mark.asyncio
async def test_okx_unrelated_market_data_cannot_extend_pong_deadline():
    class DelayedSocket(FakeSocket):
        def __init__(self, frames):
            super().__init__(frames)
            self.received = 0

        async def recv(self):
            if self.received >= 2:
                await asyncio.sleep(0.04)
            self.received += 1
            return await super().recv()

    def trade(trade_id):
        return {
            "arg": {"channel": "trades", "instId": "BTC-USDT"},
            "data": [{
                "instId": "BTC-USDT", "tradeId": str(trade_id),
                "px": "60000", "sz": "0.01", "side": "buy",
                "source": "0", "count": "1", "ts": _ts(),
            }],
        }

    captured = []
    async def on_trade(observation):
        captured.append(observation)

    socket = DelayedSocket([_ack("books"), _ack("trades"), trade(1), trade(2)])
    supervisor = OKXSpotStreamSupervisor(
        on_trade=on_trade,
        heartbeat_interval=0.01,
        pong_timeout=0.055,
        book_idle_timeout=1.0,
        trade_idle_timeout=1.0,
    )
    with pytest.raises(OKXStreamError, match="pong timed out"):
        await supervisor.run_session(socket)
    assert socket.sent[-1] == "ping"
    assert len(captured) == 1


@pytest.mark.asyncio
async def test_okx_trade_channel_idle_deadline_is_independent_of_book():
    socket = FakeSocket([
        _ack("books"), _ack("trades"), _snapshot(),
    ])
    supervisor = OKXSpotStreamSupervisor(
        heartbeat_interval=10.0,
        book_idle_timeout=1.0,
        trade_idle_timeout=0.01,
    )
    with pytest.raises(OKXStreamError, match="trades channel exceeded"):
        await supervisor.run_session(socket)
    # The session fails closed, so its accepted snapshot is invalidated on exit.
    assert supervisor.book_healthy is False
    assert supervisor.adapter.sequence_id is None
    assert "ping" not in socket.sent


@pytest.mark.asyncio
async def test_okx_unexpected_pong_without_outstanding_ping_fails_closed():
    socket = FakeSocket([
        _ack("books"), _ack("trades"), "pong",
    ])
    supervisor = OKXSpotStreamSupervisor(
        heartbeat_interval=1.0,
        book_idle_timeout=2.0,
        trade_idle_timeout=2.0,
    )
    with pytest.raises(OKXStreamError, match="Unexpected OKX application heartbeat pong"):
        await supervisor.run_session(socket)


@pytest.mark.asyncio
async def test_okx_session_cancellation_invalidates_state_and_does_not_swallow_cancel():
    class BlockingAfterSnapshotSocket(FakeSocket):
        def __init__(self):
            super().__init__([_ack("books"), _ack("trades"), _snapshot()])
            self.waiting_for_market_data = asyncio.Event()

        async def recv(self):
            if self.frames.empty():
                self.waiting_for_market_data.set()
            return await super().recv()

    socket = BlockingAfterSnapshotSocket()
    supervisor = OKXSpotStreamSupervisor(
        book_idle_timeout=10.0,
        trade_idle_timeout=10.0,
        heartbeat_interval=10.0,
    )
    task = asyncio.create_task(supervisor.run_session(socket))
    await asyncio.wait_for(socket.waiting_for_market_data.wait(), timeout=1.0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert supervisor.book_healthy is False
    assert supervisor.book_channel_acknowledged is False
    assert supervisor.trade_channel_acknowledged is False
    assert supervisor.adapter.sequence_id is None
    assert supervisor.state == OKXStreamState.STOPPING


@pytest.mark.asyncio
async def test_okx_run_forever_cancels_during_backoff_without_another_connect():
    attempts = []
    delays = []

    def connector(*args, **kwargs):
        attempts.append((args, kwargs))
        raise OSError("simulated connect failure")

    async def stop_during_backoff(delay):
        delays.append(delay)
        raise asyncio.CancelledError

    supervisor = OKXSpotStreamSupervisor(
        connector=connector,
        initial_backoff=0.5,
        max_backoff=2.0,
        random_source=lambda: 0.5,
        sleep=stop_during_backoff,
    )
    with pytest.raises(asyncio.CancelledError):
        await supervisor.run_forever()

    assert len(attempts) == 1
    assert delays == [0.5]
    assert supervisor.reconnect_count == 1
    assert supervisor.state == OKXStreamState.STOPPED
    assert supervisor.adapter.sequence_id is None


@pytest.mark.asyncio
async def test_okx_run_forever_closes_socket_before_backoff_and_reconnect():
    socket = FakeSocket([
        _ack("books"), _ack("trades"), RuntimeError("simulated remote failure"),
    ])
    delays = []

    class SocketContext:
        async def __aenter__(self):
            return socket

        async def __aexit__(self, exc_type, exc, traceback):
            await socket.close()
            return False

    attempts = []

    def connector(*args, **kwargs):
        attempts.append((args, kwargs))
        return SocketContext()

    async def stop_during_backoff(delay):
        delays.append(delay)
        raise asyncio.CancelledError

    supervisor = OKXSpotStreamSupervisor(
        connector=connector,
        initial_backoff=0.25,
        max_backoff=1.0,
        random_source=lambda: 0.5,
        sleep=stop_during_backoff,
    )
    with pytest.raises(asyncio.CancelledError):
        await supervisor.run_forever()

    assert len(attempts) == 1
    assert socket.closed is True
    assert delays == [0.25]
    assert supervisor.reconnect_count == 1
    assert supervisor.state == OKXStreamState.STOPPED
    assert supervisor.book_healthy is False
    assert supervisor.adapter.sequence_id is None



@pytest.mark.asyncio
async def test_okx_run_forever_cancellation_during_receive_closes_socket_without_reconnect():
    class BlockingAfterSnapshotSocket(FakeSocket):
        def __init__(self):
            super().__init__([_ack("books"), _ack("trades"), _snapshot()])
            self.waiting_for_market_data = asyncio.Event()

        async def recv(self):
            if self.frames.empty():
                self.waiting_for_market_data.set()
            return await super().recv()

    socket = BlockingAfterSnapshotSocket()
    attempts = []

    class SocketContext:
        async def __aenter__(self):
            return socket

        async def __aexit__(self, exc_type, exc, traceback):
            await socket.close()
            return False

    def connector(*args, **kwargs):
        attempts.append((args, kwargs))
        return SocketContext()

    supervisor = OKXSpotStreamSupervisor(
        connector=connector,
        book_idle_timeout=10.0,
        trade_idle_timeout=10.0,
        heartbeat_interval=10.0,
    )
    task = asyncio.create_task(supervisor.run_forever())
    await asyncio.wait_for(socket.waiting_for_market_data.wait(), timeout=1.0)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert len(attempts) == 1
    assert socket.closed is True
    assert supervisor.reconnect_count == 0
    assert supervisor.state == OKXStreamState.STOPPED
    assert supervisor.book_healthy is False
    assert supervisor.adapter.sequence_id is None


@pytest.mark.asyncio
async def test_okx_reconnect_jitter_never_exceeds_max_backoff():
    attempts = []
    delays = []

    def connector(*args, **kwargs):
        attempts.append((args, kwargs))
        raise OSError("simulated connect failure")

    async def stop_after_two_backoffs(delay):
        delays.append(delay)
        if len(delays) == 2:
            raise asyncio.CancelledError

    supervisor = OKXSpotStreamSupervisor(
        connector=connector,
        initial_backoff=1.0,
        max_backoff=1.0,
        random_source=lambda: 1.0,
        sleep=stop_after_two_backoffs,
    )
    with pytest.raises(asyncio.CancelledError):
        await supervisor.run_forever()

    assert len(attempts) == 2
    assert delays == [1.0, 1.0]




@pytest.mark.asyncio
async def test_okx_book_only_session_does_not_count_as_stable_healthy_session():
    delays = []
    attempts = []

    class SocketContext:
        async def __aenter__(self):
            return FakeSocket([_ack("books"), _ack("trades"), _snapshot()])

        async def __aexit__(self, exc_type, exc, traceback):
            return False

    def connector(*args, **kwargs):
        attempts.append((args, kwargs))
        return SocketContext()

    async def cancel_after_second_backoff(delay):
        delays.append(delay)
        if len(delays) == 2:
            raise asyncio.CancelledError

    supervisor = OKXSpotStreamSupervisor(
        connector=connector,
        initial_backoff=0.1,
        max_backoff=1.0,
        stable_session_seconds=0.01,
        book_idle_timeout=1.0,
        trade_idle_timeout=0.03,
        random_source=lambda: 0.5,
        sleep=cancel_after_second_backoff,
    )
    with pytest.raises(asyncio.CancelledError):
        await supervisor.run_forever()

    assert len(attempts) == 2
    assert delays == [0.1, 0.2]
    assert supervisor.book_healthy is False
    assert supervisor.trade_healthy is False

@pytest.mark.asyncio
async def test_okx_stale_healthy_duration_does_not_reset_backoff_on_connect_failure():
    delays = []
    attempts = []

    def connector(*args, **kwargs):
        attempts.append((args, kwargs))
        raise OSError("simulated connection failure")

    async def cancel_after_second_backoff(delay):
        delays.append(delay)
        if len(delays) == 2:
            raise asyncio.CancelledError

    supervisor = OKXSpotStreamSupervisor(
        connector=connector,
        initial_backoff=0.1,
        max_backoff=1.0,
        stable_session_seconds=0.01,
        random_source=lambda: 0.5,
        sleep=cancel_after_second_backoff,
    )
    # Simulate the health-duration marker left by a previously healthy session.
    supervisor._last_healthy_duration = 0.01

    with pytest.raises(asyncio.CancelledError):
        await supervisor.run_forever()

    assert len(attempts) == 2
    assert delays == [0.1, 0.2]

@pytest.mark.asyncio
async def test_okx_unhealthy_session_duration_does_not_reset_reconnect_backoff():
    delays = []
    attempts = []

    class SlowFailureSocket(FakeSocket):
        async def recv(self):
            if self.frames.empty():
                await asyncio.sleep(0.03)
                raise RuntimeError("session ended without a book snapshot")
            return await super().recv()

    class SocketContext:
        def __init__(self):
            self.socket = SlowFailureSocket([_ack("books"), _ack("trades")])

        async def __aenter__(self):
            return self.socket

        async def __aexit__(self, exc_type, exc, traceback):
            await self.socket.close()
            return False

    def connector(*args, **kwargs):
        attempts.append((args, kwargs))
        return SocketContext()

    async def cancel_after_second_backoff(delay):
        delays.append(delay)
        if len(delays) == 2:
            raise asyncio.CancelledError

    supervisor = OKXSpotStreamSupervisor(
        connector=connector,
        initial_backoff=0.1,
        max_backoff=1.0,
        stable_session_seconds=0.01,
        book_idle_timeout=1.0,
        trade_idle_timeout=1.0,
        random_source=lambda: 0.5,
        sleep=cancel_after_second_backoff,
    )
    with pytest.raises(asyncio.CancelledError):
        await supervisor.run_forever()

    assert len(attempts) == 2
    assert delays == [0.1, 0.2]
    assert supervisor.state == OKXStreamState.STOPPED


@pytest.mark.asyncio
async def test_okx_book_sequence_gap_does_not_count_prior_healthy_time_for_backoff():
    delays = []
    attempts = []

    def trade():
        return {
            "arg": {"channel": "trades", "instId": "BTC-USDT"},
            "data": [{
                "instId": "BTC-USDT", "tradeId": "1",
                "px": "60000", "sz": "0.01", "side": "buy",
                "count": "1", "ts": _ts(),
            }],
        }

    class DelayedSequenceGapSocket(FakeSocket):
        async def recv(self):
            if self.frames.empty():
                await asyncio.sleep(0.03)
                return json.dumps({
                    "arg": {"channel": "books", "instId": "BTC-USDT"},
                    "action": "update",
                    "data": [{
                        "ts": _ts(), "seqId": 12, "prevSeqId": 11,
                        "bids": [], "asks": [],
                    }],
                })
            return await super().recv()

    class SocketContext:
        async def __aenter__(self):
            return DelayedSequenceGapSocket([
                _ack("books"), _ack("trades"), _snapshot(), trade(),
            ])

        async def __aexit__(self, exc_type, exc, traceback):
            return False

    def connector(*args, **kwargs):
        attempts.append((args, kwargs))
        return SocketContext()

    async def cancel_after_second_backoff(delay):
        delays.append(delay)
        if len(delays) == 2:
            raise asyncio.CancelledError

    supervisor = OKXSpotStreamSupervisor(
        connector=connector,
        initial_backoff=0.1,
        max_backoff=1.0,
        stable_session_seconds=0.01,
        book_idle_timeout=1.0,
        trade_idle_timeout=1.0,
        heartbeat_interval=1.0,
        random_source=lambda: 0.5,
        sleep=cancel_after_second_backoff,
    )
    with pytest.raises(asyncio.CancelledError):
        await supervisor.run_forever()

    assert len(attempts) == 2
    assert delays == [0.1, 0.2]
    assert supervisor.book_healthy is False
    assert supervisor.trade_healthy is False


@pytest.mark.asyncio
async def test_okx_malformed_frame_after_healthy_period_does_not_reset_backoff():
    delays = []
    attempts = []

    def trade():
        return {
            "arg": {"channel": "trades", "instId": "BTC-USDT"},
            "data": [{
                "instId": "BTC-USDT", "tradeId": "1",
                "px": "60000", "sz": "0.01", "side": "buy",
                "count": "1", "ts": _ts(),
            }],
        }

    class DelayedMalformedSocket(FakeSocket):
        async def recv(self):
            if self.frames.empty():
                await asyncio.sleep(0.03)
                return "not-json"
            return await super().recv()

    class SocketContext:
        async def __aenter__(self):
            return DelayedMalformedSocket([
                _ack("books"), _ack("trades"), _snapshot(), trade(),
            ])

        async def __aexit__(self, exc_type, exc, traceback):
            return False

    def connector(*args, **kwargs):
        attempts.append((args, kwargs))
        return SocketContext()

    async def cancel_after_second_backoff(delay):
        delays.append(delay)
        if len(delays) == 2:
            raise asyncio.CancelledError

    supervisor = OKXSpotStreamSupervisor(
        connector=connector,
        initial_backoff=0.1,
        max_backoff=1.0,
        stable_session_seconds=0.01,
        book_idle_timeout=1.0,
        trade_idle_timeout=1.0,
        heartbeat_interval=1.0,
        random_source=lambda: 0.5,
        sleep=cancel_after_second_backoff,
    )
    with pytest.raises(asyncio.CancelledError):
        await supervisor.run_forever()

    assert len(attempts) == 2
    assert delays == [0.1, 0.2]
    assert supervisor.book_healthy is False
    assert supervisor.trade_healthy is False


@pytest.mark.asyncio
async def test_okx_silent_trade_channel_does_not_count_prior_healthy_time_for_backoff():
    delays = []
    attempts = []

    def trade():
        return {
            "arg": {"channel": "trades", "instId": "BTC-USDT"},
            "data": [{
                "instId": "BTC-USDT", "tradeId": "1",
                "px": "60000", "sz": "0.01", "side": "buy",
                "count": "1", "ts": _ts(),
            }],
        }

    class BookKeepaliveSocket(FakeSocket):
        def __init__(self):
            super().__init__([_ack("books"), _ack("trades"), _snapshot(), trade()])
            self.sequence = 10

        async def recv(self):
            if not self.frames.empty():
                return await super().recv()
            await asyncio.sleep(0.005)
            previous = self.sequence
            self.sequence += 1
            return json.dumps({
                "arg": {"channel": "books", "instId": "BTC-USDT"},
                "action": "update",
                "data": [{
                    "ts": _ts(), "seqId": self.sequence, "prevSeqId": previous,
                    "bids": [], "asks": [],
                }],
            })

    class SocketContext:
        async def __aenter__(self):
            return BookKeepaliveSocket()

        async def __aexit__(self, exc_type, exc, traceback):
            return False

    def connector(*args, **kwargs):
        attempts.append((args, kwargs))
        return SocketContext()

    async def cancel_after_second_backoff(delay):
        delays.append(delay)
        if len(delays) == 2:
            raise asyncio.CancelledError

    supervisor = OKXSpotStreamSupervisor(
        connector=connector,
        initial_backoff=0.1,
        max_backoff=1.0,
        stable_session_seconds=0.01,
        book_idle_timeout=1.0,
        trade_idle_timeout=0.04,
        heartbeat_interval=1.0,
        random_source=lambda: 0.5,
        sleep=cancel_after_second_backoff,
    )
    with pytest.raises(asyncio.CancelledError):
        await supervisor.run_forever()

    assert len(attempts) == 2
    assert delays == [0.1, 0.2]
    assert supervisor.book_healthy is False
    assert supervisor.trade_healthy is False


@pytest.mark.asyncio
async def test_okx_stalled_book_callback_times_out_and_reconnects_with_backoff():
    delays = []
    attempts = []

    class SocketContext:
        async def __aenter__(self):
            return FakeSocket([_ack("books"), _ack("trades"), _snapshot()])

        async def __aexit__(self, exc_type, exc, traceback):
            return False

    def connector(*args, **kwargs):
        attempts.append((args, kwargs))
        return SocketContext()

    async def stalled_callback(_observation):
        await asyncio.Event().wait()

    async def cancel_after_second_backoff(delay):
        delays.append(delay)
        if len(delays) == 2:
            raise asyncio.CancelledError

    supervisor = OKXSpotStreamSupervisor(
        connector=connector,
        on_book=stalled_callback,
        callback_timeout=0.01,
        initial_backoff=0.1,
        max_backoff=1.0,
        stable_session_seconds=0.01,
        random_source=lambda: 0.5,
        sleep=cancel_after_second_backoff,
    )
    with pytest.raises(asyncio.CancelledError):
        await supervisor.run_forever()

    assert len(attempts) == 2
    assert delays == [0.1, 0.2]
    assert supervisor.state == OKXStreamState.STOPPED
    assert supervisor.adapter.sequence_id is None
    assert supervisor.book_healthy is False
    assert supervisor.trade_healthy is False


@pytest.mark.asyncio
async def test_okx_callback_timeout_configuration_must_be_positive():
    with pytest.raises(ValueError, match="Invalid OKX stream timeout"):
        OKXSpotStreamSupervisor(callback_timeout=0)


@pytest.mark.asyncio
async def test_okx_callback_failure_after_healthy_period_does_not_reset_backoff():
    delays = []
    attempts = []

    def trade():
        return {
            "arg": {"channel": "trades", "instId": "BTC-USDT"},
            "data": [{
                "instId": "BTC-USDT", "tradeId": "1",
                "px": "60000", "sz": "0.01", "side": "buy",
                "count": "1", "ts": _ts(),
            }],
        }

    class SocketContext:
        async def __aenter__(self):
            return FakeSocket([
                _ack("books"), _ack("trades"), _snapshot(), trade(),
            ])

        async def __aexit__(self, exc_type, exc, traceback):
            return False

    def connector(*args, **kwargs):
        attempts.append((args, kwargs))
        return SocketContext()

    async def failing_trade_callback(_observation):
        await asyncio.sleep(0.03)
        raise RuntimeError("downstream persistence unavailable")

    async def cancel_after_second_backoff(delay):
        delays.append(delay)
        if len(delays) == 2:
            raise asyncio.CancelledError

    supervisor = OKXSpotStreamSupervisor(
        connector=connector,
        on_trade=failing_trade_callback,
        callback_timeout=1.0,
        initial_backoff=0.1,
        max_backoff=1.0,
        stable_session_seconds=0.01,
        book_idle_timeout=1.0,
        trade_idle_timeout=1.0,
        heartbeat_interval=1.0,
        random_source=lambda: 0.5,
        sleep=cancel_after_second_backoff,
    )
    with pytest.raises(asyncio.CancelledError):
        await supervisor.run_forever()

    assert len(attempts) == 2
    assert delays == [0.1, 0.2]
    assert supervisor.state == OKXStreamState.STOPPED
    assert supervisor.book_healthy is False
    assert supervisor.trade_healthy is False
