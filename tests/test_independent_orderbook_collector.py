import asyncio
import hashlib
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.independent_orderbook_collector import (
    run_coinbase_exchange_l2_collector,
    run_kraken_spot_v2_l2_collector,
)
from bot.independent_orderbook_streams import ParsedBook
from bot.independent_orderbook_transports import BookTransportSample
from bot import independent_orderbook_transports as transports

NOW = datetime(2026, 12, 23, 12, 0, tzinfo=UTC)


def _sample(provider: str, instrument: str) -> BookTransportSample:
    snapshot_digest = "b" * 64
    event_digest = "d" * 64
    previous_evidence = hashlib.sha256(
        f"{provider}-spot-l2-snapshot-v1:".encode("ascii")
        + bytes.fromhex(snapshot_digest)
    ).hexdigest()
    chain = hashlib.sha256(
        f"{provider}-spot-l2-update-v1:".encode("ascii")
        + bytes.fromhex(previous_evidence) + bytes.fromhex(event_digest)
    ).hexdigest()
    return BookTransportSample(
        book=ParsedBook(
            provider=provider,
            instrument=instrument,
            event_time=NOW,
            bids=((Decimal("100.00"), Decimal("2.000")),),
            asks=((Decimal("101.00"), Decimal("3.000")),),
            checksum=974947235 if provider == "kraken_spot" else None,
        ),
        received_at=NOW + timedelta(seconds=1),
        snapshot_received_at=NOW - timedelta(seconds=1),
        raw_payload_sha256=event_digest,
        snapshot_payload_sha256=snapshot_digest,
        previous_evidence_sha256=previous_evidence,
        evidence_chain_sha256=chain,
        update_event_count=1,
    )


class _FakeStore:
    def __init__(self, *, fail=False):
        self.saved = []
        self.fail = fail

    async def save_independent_spot_book_observation(self, observation):
        if self.fail:
            raise RuntimeError("persistence unavailable")
        self.saved.append(observation)
        return 42


class _FakeTransport:
    def __init__(self, sample):
        self.sample = sample

    async def run_once(self, instrument, on_sample):
        assert instrument == self.sample.book.instrument
        await on_sample(self.sample)
        raise asyncio.CancelledError


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("provider", "instrument", "runner"),
    [
        ("coinbase_exchange", "BTC-USD", run_coinbase_exchange_l2_collector),
        ("kraken_spot", "BTC/USD", run_kraken_spot_v2_l2_collector),
    ],
)
async def test_independent_l2_collector_reports_healthy_only_after_persistence(
    provider, instrument, runner
):
    store = _FakeStore()
    sample = _sample(provider, instrument)
    transport = _FakeTransport(sample)
    health = []

    async def on_health(provider_id, symbol, state, detail, observation_id):
        if state == "healthy":
            assert store.saved
        health.append((provider_id, symbol, state, detail, observation_id))

    kwargs = (
        {"product_id": instrument}
        if provider == "coinbase_exchange"
        else {"symbol": instrument}
    )
    with pytest.raises(asyncio.CancelledError):
        await runner(
            store=store,
            on_health=on_health,
            transport=transport,
            **kwargs,
        )

    assert len(store.saved) == 1
    assert [item[2] for item in health] == ["starting", "healthy"]
    assert health[-1] == (provider, instrument, "healthy", None, 42)


@pytest.mark.asyncio
async def test_independent_l2_collector_never_reports_healthy_when_persistence_fails(monkeypatch):
    store = _FakeStore(fail=True)
    sample = _sample("coinbase_exchange", "BTC-USD")
    transport = _FakeTransport(sample)
    health = []

    async def on_health(provider_id, symbol, state, detail, observation_id):
        health.append((state, detail, observation_id))

    async def stop_after_first_failure(_delay):
        raise asyncio.CancelledError

    monkeypatch.setattr(transports.asyncio, "sleep", stop_after_first_failure)
    with pytest.raises(asyncio.CancelledError):
        await run_coinbase_exchange_l2_collector(
            store=store,
            product_id="BTC-USD",
            on_health=on_health,
            transport=transport,
        )

    assert store.saved == []
    assert [item[0] for item in health] == ["starting", "degraded"]
    assert health[-1][2] is None
