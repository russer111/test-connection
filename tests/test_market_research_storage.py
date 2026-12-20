from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from bot.market_research_storage import MarketResearchStore
from bot.storage import MarketStore


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


@pytest.mark.asyncio
async def test_source_versions_raw_spot_observations_and_statistics_are_append_only():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    source = {
        "source_id": "venue-a",
        "version": 1,
        "provider_id": "venue-a",
        "upstream_ids": ["exchange:venue-a"],
        "instrument_scope": ["BTC/USDT"],
        "endpoint": "wss://feed.example.test/spot",
        "licence_class": "public-noncommercial-review",
        "declared_at": NOW,
        "methodology_url": "https://example.test/methodology",
        "terms_url": "https://example.test/terms",
        "details": {"timestamp_semantics": "exchange event time"},
    }
    first = await research.record_source_version(**source)
    replay = await research.record_source_version(**source)
    assert first["replayed"] is False
    assert replay["replayed"] is True

    payload = {"symbol": "BTCUSDT", "price": "90000.25", "trade_id": "123"}
    item = {
        "source_id": "venue-a",
        "source_version": 1,
        "instrument": "BTC/USDT",
        "event_time": NOW - timedelta(milliseconds=250),
        "received_at": NOW,
        "price": Decimal("90000.25"),
        "raw_payload": payload,
        "sequence_id": "seq-1",
        "trade_id": "123",
    }
    saved = await research.append_spot_observation(**item)
    repeated = await research.append_spot_observation(**item)
    assert saved["replayed"] is False
    assert repeated["replayed"] is True
    assert saved["payload_hash"] == repeated["payload_hash"]

    stats = await research.get_source_statistics("venue-a")
    assert stats["observation_count"] == 1
    assert stats["sample_size"] == 1
    assert Decimal(stats["average_receive_latency_ms"]) == Decimal("250")
    assert stats["negative_latency_count"] == 0
    await store.close()


@pytest.mark.asyncio
async def test_spot_store_rejects_derivatives_and_unregistered_instruments():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    source = {
        "source_id": "venue-b", "version": 1, "provider_id": "venue-b",
        "upstream_ids": ["exchange:venue-b"], "instrument_scope": ["BTC/USDT"],
        "endpoint": "https://api.example.test/spot", "licence_class": "public",
        "declared_at": NOW,
    }
    await research.record_source_version(**source)
    base = {
        "source_id": "venue-b", "source_version": 1, "event_time": NOW,
        "received_at": NOW, "price": "90000", "raw_payload": {"p": "90000"},
    }
    with pytest.raises(ValueError, match="BASE/QUOTE"):
        await research.append_spot_observation(**{**base, "instrument": "BTCUSDT"})
    with pytest.raises(ValueError, match="outside"):
        await research.append_spot_observation(**{**base, "instrument": "ETH/USDT"})
    with pytest.raises(ValueError, match="positive finite"):
        await research.append_spot_observation(**{**base, "instrument": "BTC/USDT", "price": "NaN"})
    await store.close()


@pytest.mark.asyncio
async def test_source_version_cannot_be_rewritten_and_requires_lineage():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    base = {
        "source_id": "source-x", "version": 1, "provider_id": "vendor-x",
        "upstream_ids": ["exchange:x"], "instrument_scope": ["BTC/USDT"],
        "endpoint": "https://api.example.test", "licence_class": "review-only",
        "declared_at": NOW,
    }
    await research.record_source_version(**base)
    with pytest.raises(ValueError, match="different content"):
        await research.record_source_version(**{**base, "upstream_ids": ["exchange:y"]})
    with pytest.raises(ValueError, match="known upstream"):
        await research.record_source_version(**{**base, "source_id": "unknown", "upstream_ids": []})
    await store.close()


@pytest.mark.asyncio
async def test_anomalies_are_deduplicated_and_reviews_are_append_only():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    anomaly = {
        "anomaly_type": "cross_venue_price_divergence",
        "severity": "high",
        "observed_at": NOW,
        "source_ids": ["venue-a", "venue-b"],
        "evidence_refs": ["obs:101", "obs:102"],
        "metrics": {"dispersion_bps": "42.5"},
        "description": "Spot observations diverged; cause not yet established.",
        "instrument": "BTC/USDT",
    }
    first = await research.append_anomaly(**anomaly)
    replay = await research.append_anomaly(**anomaly)
    assert first["replayed"] is False
    assert replay["replayed"] is True
    await research.review_anomaly(
        anomaly_id=first["id"], verdict="inconclusive", reviewer="research",
        rationale="Possible timestamp skew; further evidence required.",
        reviewed_at=NOW + timedelta(minutes=5), evidence_refs=["incident:clock-skew"],
    )
    await research.review_anomaly(
        anomaly_id=first["id"], verdict="rejected", reviewer="research",
        rationale="Independent venue timestamps were later verified.",
        reviewed_at=NOW + timedelta(minutes=10), evidence_refs=["incident:clock-skew"],
    )
    await store.close()


@pytest.mark.asyncio
async def test_research_entries_are_versioned_and_keep_counterarguments():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    entry = {
        "record_key": "binance-ws-451",
        "version": 1,
        "topic": "feed availability",
        "claim": "The CI environment could not establish the public WebSocket connection.",
        "evidence_grade": "B",
        "status": "inconclusive",
        "conclusion": "Regional restrictions and service conditions remain competing explanations.",
        "source_refs": ["ci:run-1360", "provider:status-page"],
        "counterarguments": ["The failure may be specific to the CI region, not a global outage."],
        "created_at": NOW,
    }
    first = await research.record_research_entry(**entry)
    replay = await research.record_research_entry(**entry)
    assert first["replayed"] is False
    assert replay["replayed"] is True
    second = await research.record_research_entry(**{**entry, "version": 2, "status": "supported"})
    assert second["version"] == 2
    await store.close()


@pytest.mark.asyncio
async def test_collection_attempt_journal_counts_failures_gaps_and_empty_successes():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    await research.record_source_version(
        source_id="venue-journal", version=1, provider_id="venue-journal",
        upstream_ids=["exchange:venue-journal"], instrument_scope=["BTC/USDT"],
        endpoint="wss://feed.example.test", licence_class="public",
        declared_at=NOW,
    )
    first = await research.record_collection_attempt(
        source_id="venue-journal", source_version=1, status="success",
        request_started_at=NOW, completed_at=NOW + timedelta(milliseconds=120),
        received_items=10, gap_count=1, reconnect_count=0,
        request_window_start=NOW - timedelta(minutes=1), request_window_end=NOW,
    )
    replay = await research.record_collection_attempt(
        source_id="venue-journal", source_version=1, status="success",
        request_started_at=NOW, completed_at=NOW + timedelta(milliseconds=120),
        received_items=10, gap_count=1, reconnect_count=0,
        request_window_start=NOW - timedelta(minutes=1), request_window_end=NOW,
    )
    assert first["replayed"] is False
    assert replay["replayed"] is True
    await research.record_collection_attempt(
        source_id="venue-journal", source_version=1, status="error",
        request_started_at=NOW + timedelta(minutes=1),
        completed_at=NOW + timedelta(minutes=1, seconds=2),
        error_code="websocket_unavailable", reconnect_count=2,
    )
    await research.record_collection_attempt(
        source_id="venue-journal", source_version=1, status="success",
        request_started_at=NOW + timedelta(minutes=2),
        completed_at=NOW + timedelta(minutes=2, milliseconds=20),
        received_items=0,
    )
    explicit = await research.record_collection_attempt(
        source_id="venue-journal", source_version=1, status="partial",
        request_started_at=NOW + timedelta(minutes=3),
        completed_at=NOW + timedelta(minutes=3, seconds=1),
        received_items=2, attempt_key="stable-explicit-attempt-key",
    )
    explicit_replay = await research.record_collection_attempt(
        source_id="venue-journal", source_version=1, status="partial",
        request_started_at=NOW + timedelta(minutes=3),
        completed_at=NOW + timedelta(minutes=3, seconds=1),
        received_items=2, attempt_key="stable-explicit-attempt-key",
    )
    assert explicit["replayed"] is False
    assert explicit_replay["replayed"] is True
    with pytest.raises(ValueError, match="different attempt content"):
        await research.record_collection_attempt(
            source_id="venue-journal", source_version=1, status="partial",
            request_started_at=NOW + timedelta(minutes=3),
            completed_at=NOW + timedelta(minutes=3, seconds=1),
            received_items=3, attempt_key="stable-explicit-attempt-key",
        )

    stats = await research.get_collection_statistics("venue-journal")
    assert stats["attempt_count"] == 4
    assert stats["status_counts"]["success"] == 2
    assert stats["status_counts"]["error"] == 1
    assert stats["received_items"] == 12
    assert stats["gap_count"] == 1
    assert stats["reconnect_count"] == 2
    assert stats["empty_success_count"] == 1
    assert stats["p95_duration_ms"] == "2000.0"
    await store.close()


@pytest.mark.asyncio
async def test_collection_attempt_rejects_invalid_times_and_unknown_source():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    with pytest.raises(ValueError, match="not registered"):
        await research.record_collection_attempt(
            source_id="missing", source_version=1, status="error",
            request_started_at=NOW, completed_at=NOW,
        )
    with pytest.raises(ValueError, match="cannot precede"):
        await research.record_collection_attempt(
            source_id="missing", source_version=1, status="error",
            request_started_at=NOW + timedelta(seconds=1), completed_at=NOW,
        )
    await store.close()


@pytest.mark.asyncio
async def test_recent_spot_observations_return_registered_lineage_and_bounded_window():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    for source_id, upstream in (("venue-a", "exchange:a"), ("venue-b", "exchange:b")):
        await research.record_source_version(
            source_id=source_id, version=1, provider_id=source_id,
            upstream_ids=[upstream], instrument_scope=["ETH/BTC", "BTC/USDT"],
            endpoint=f"wss://{source_id}.example.test/spot",
            licence_class="public-review-only", declared_at=NOW,
            details={"timestamp_semantics": "exchange event time"},
        )
        await research.append_spot_observation(
            source_id=source_id, source_version=1, instrument="ETH/BTC",
            event_time=NOW - timedelta(seconds=2), received_at=NOW,
            price="0.025", raw_payload={"symbol": "ETHBTC", "price": "0.025"},
            trade_id=f"{source_id}-trade",
        )
    await research.append_spot_observation(
        source_id="venue-a", source_version=1, instrument="BTC/USDT",
        event_time=NOW - timedelta(seconds=1), received_at=NOW,
        price="90000", raw_payload={"symbol": "BTCUSDT", "price": "90000"},
    )

    rows = await research.get_recent_spot_observations(
        ["ETH/BTC"], since=NOW - timedelta(seconds=10), limit=10,
    )
    assert len(rows) == 2
    assert {row["source_id"] for row in rows} == {"venue-a", "venue-b"}
    assert {row["instrument"] for row in rows} == {"ETH/BTC"}
    assert {row["market_type"] for row in rows} == {"spot"}
    assert {tuple(row["upstream_ids"]) for row in rows} == {
        ("exchange:a",), ("exchange:b",),
    }
    assert all(row["source_version"] == 1 for row in rows)
    assert all(row["instrument_scope"] == ["BTC/USDT", "ETH/BTC"] for row in rows)
    assert all(row["payload_hash"] and row["raw_payload"] for row in rows)
    assert {row["price"] for row in rows} == {"0.025", "0.025"}

    bounded = await research.get_recent_spot_observations(
        ["ETH/BTC", "BTC/USDT"], since=NOW - timedelta(seconds=10), limit=1,
    )
    assert len(bounded) == 1
    assert bounded[0]["instrument"] == "BTC/USDT"
    with pytest.raises(ValueError, match="BASE/QUOTE"):
        await research.get_recent_spot_observations(["ETHBTC"], since=NOW)
    with pytest.raises(ValueError, match="limit"):
        await research.get_recent_spot_observations(["ETH/BTC"], since=NOW, limit=0)
    await store.close()


@pytest.mark.asyncio
async def test_spot_observation_identity_includes_exact_price_when_payload_is_unchanged():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    await research.record_source_version(
        source_id="price-identity", version=1, provider_id="price-identity",
        upstream_ids=["exchange:price-identity"], instrument_scope=["ETH/BTC"],
        endpoint="https://price-identity.example.test/spot",
        licence_class="public-review-only", declared_at=NOW,
    )
    common = {
        "source_id": "price-identity", "source_version": 1,
        "instrument": "ETH/BTC", "event_time": NOW - timedelta(seconds=1),
        "received_at": NOW, "raw_payload": {"symbol": "ETHBTC", "status": "trade"},
        "trade_id": "same-trade-id",
    }
    first = await research.append_spot_observation(**common, price="0.025")
    exact_replay = await research.append_spot_observation(**common, price="0.025")
    changed_price = await research.append_spot_observation(**common, price="0.0251")

    assert first["replayed"] is False
    assert exact_replay["replayed"] is True
    assert changed_price["replayed"] is False
    rows = await research.get_recent_spot_observations(
        ["ETH/BTC"], since=NOW - timedelta(seconds=10), limit=10,
    )
    assert {row["price"] for row in rows} == {"0.025", "0.0251"}
    assert len({row["event_key"] for row in rows}) == 2
    await store.close()
