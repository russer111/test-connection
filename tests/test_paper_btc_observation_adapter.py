from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select, update

from bot.canonical_source_registry import (
    CanonicalRootAlias,
    CanonicalRootRegistry,
    SourceVersionRootBinding,
)
from bot.market_research_storage import MarketResearchStore, MarketSourceVersion, RawSpotObservation
from bot.canonical_registry_storage import CanonicalRegistryStore
from bot.paper_btc_observation_adapter import build_btc_quorum_evidence
from bot.storage import MarketStore


NOW = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)




def _registry_for_sources(sources):
    roots = sorted({root for _, version, provider, upstream in sources for root in upstream})
    bindings = tuple(
        SourceVersionRootBinding(source_id, version, provider, root, root)
        for source_id, version, provider, upstream in sources
        for root in upstream
    )
    return CanonicalRootRegistry(
        registry_version=1,
        canonical_roots=tuple(roots),
        aliases=(),
        bindings=bindings,
    )


def _seed_registry():
    return _registry_for_sources((
        ("venue-a", 1, "venue-a", ("exchange:a",)),
        ("venue-b", 1, "venue-b", ("exchange:b",)),
        ("venue-c", 1, "venue-c", ("exchange:c",)),
        ("aggregator", 1, "aggregator", ("exchange:a", "exchange:b", "exchange:c")),
        ("unapproved", 1, "unapproved", ("exchange:d",)),
    ))


async def _persist_registry_and_pins(store, registry, source_ids):
    registry_store = CanonicalRegistryStore(store.sessions)
    await registry_store.persist_snapshot(registry, created_by="test", created_at=NOW)
    for source_id in source_ids:
        await registry_store.pin_source_version(
            source_id=source_id, source_version=1,
            registry_version=registry.registry_version,
            registry_sha256=registry.sha256, pinned_by="test", pinned_at=NOW,
        )


async def _seed_sources(research, now):
    sources = [
        ("venue-a", ["exchange:a"], "0.02500"),
        ("venue-b", ["exchange:b"], "0.02502"),
        ("venue-c", ["exchange:c"], "0.02499"),
        ("aggregator", ["exchange:a", "exchange:b", "exchange:c"], "0.02501"),
        ("unapproved", ["exchange:d"], "0.02500"),
    ]
    for source_id, upstream, price in sources:
        await research.record_source_version(
            source_id=source_id, version=1, provider_id=source_id,
            upstream_ids=upstream, instrument_scope=["ETH/BTC"],
            endpoint=f"https://{source_id}.example.test/spot",
            licence_class="public-review-only", declared_at=now,
        )
        await research.append_spot_observation(
            source_id=source_id, source_version=1, instrument="ETH/BTC",
            event_time=now - timedelta(seconds=1), received_at=now,
            price=price, raw_payload={"instrument": "ETH/BTC", "price": price},
            trade_id=f"{source_id}-1",
        )


@pytest.mark.asyncio
async def test_btc_adapter_requires_three_independent_approved_persisted_sources():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    now = datetime.now(UTC)
    await _seed_sources(research, now)
    registry = _seed_registry()
    await _persist_registry_and_pins(
        store, registry, ("venue-a", "venue-b", "venue-c", "aggregator", "unapproved")
    )

    result = await build_btc_quorum_evidence(
        research_store=research, canonical_root_registry=registry, assets=["ETH"],
        approved_source_ids={"venue-a", "venue-b", "venue-c", "aggregator"},
        observed_at=now, required_sources=3, max_quote_age_seconds=30,
        max_deviation_bps="50",
    )
    report = result["reports"]["ETH"]
    assert result["status"] == "complete"
    assert report["status"] == "eligible"
    assert report["independent_source_count"] == 3
    assert set(report["selected_source_ids"]) == {"venue-a", "venue-b", "venue-c"}
    assert report["median_price_btc"] == "0.02500"
    assert all(item["source_version"] == 1 for item in report["selected_evidence"])
    assert all(item["provider_id"] in {"venue-a", "venue-b", "venue-c"} for item in report["selected_evidence"])
    assert any(item["reason"] == "upstream_overlap" for item in report["excluded"])
    assert report["max_deviation_bps"] is not None
    assert result["valuation_snapshot_created"] is False
    assert result["live_execution_enabled"] is False
    await store.close()


@pytest.mark.asyncio
async def test_btc_adapter_blocks_unapproved_or_insufficient_sources_and_high_dispersion():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    now = datetime.now(UTC)
    await _seed_sources(research, now)
    registry = _seed_registry()
    await _persist_registry_and_pins(
        store, registry, ("venue-a", "venue-b", "venue-c", "aggregator", "unapproved")
    )

    insufficient = await build_btc_quorum_evidence(
        research_store=research, canonical_root_registry=registry, assets=["ETH"],
        approved_source_ids={"venue-a", "venue-b"},
        observed_at=now, required_sources=3, max_quote_age_seconds=30,
    )
    assert insufficient["status"] == "blocked"
    assert insufficient["reports"]["ETH"]["reason"] == "insufficient_independent_sources"
    assert any(
        item["reason"] == "source_not_approved"
        for item in insufficient["reports"]["ETH"]["excluded"]
    )

    dispersed = await build_btc_quorum_evidence(
        research_store=research, canonical_root_registry=_seed_registry(), assets=["ETH"],
        approved_source_ids={"venue-a", "venue-b", "venue-c"},
        observed_at=now, required_sources=3, max_quote_age_seconds=30,
        max_deviation_bps="1",
    )
    assert dispersed["status"] == "blocked"
    assert dispersed["reports"]["ETH"]["reason"] == "price_dispersion_exceeds_limit"
    assert dispersed["reports"]["ETH"]["median_price_btc"] is None
    await store.close()


@pytest.mark.asyncio
async def test_btc_adapter_does_not_count_alias_and_canonical_spelling_as_independent():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    now = datetime.now(UTC)
    for source_id, provider_id, root in (
        ("binance-domain-feed", "binance-spot-adapter", "binance.com"),
        ("binance-typed-feed", "binance-l2-adapter", "exchange:binance"),
    ):
        await research.record_source_version(
            source_id=source_id, version=1, provider_id=provider_id,
            upstream_ids=[root], instrument_scope=["ETH/BTC"],
            endpoint=f"https://{source_id}.example.test/spot",
            licence_class="public-review-only", declared_at=now,
        )
        await research.append_spot_observation(
            source_id=source_id, source_version=1, instrument="ETH/BTC",
            event_time=now - timedelta(seconds=1), received_at=now,
            price="0.025", raw_payload={"price": "0.025"},
        )

    alias = CanonicalRootAlias(
        alias_id="binance-domain-v1",
        provider_id="binance-spot-adapter",
        declared_root="binance.com",
        canonical_root="exchange:binance",
        status="approved",
        reviewer="lineage-review",
        reviewed_at=now,
        evidence_refs=("review:binance-domain-root",),
    )
    registry = CanonicalRootRegistry(
        registry_version=2,
        canonical_roots=("exchange:binance",),
        aliases=(alias,),
        bindings=(
            SourceVersionRootBinding(
                "binance-domain-feed", 1, "binance-spot-adapter",
                "binance.com", "exchange:binance", "binance-domain-v1",
            ),
            SourceVersionRootBinding(
                "binance-typed-feed", 1, "binance-l2-adapter",
                "exchange:binance", "exchange:binance",
            ),
        ),
    )
    await _persist_registry_and_pins(
        store, registry, ("binance-domain-feed", "binance-typed-feed")
    )
    result = await build_btc_quorum_evidence(
        research_store=research,
        canonical_root_registry=registry,
        assets=["ETH"],
        approved_source_ids={"binance-domain-feed", "binance-typed-feed"},
        observed_at=now,
        required_sources=2,
        max_quote_age_seconds=30,
    )
    report = result["reports"]["ETH"]
    assert report["status"] == "blocked"
    assert report["independent_source_count"] == 1
    assert any(item["reason"] == "upstream_overlap" for item in report["excluded"])
    assert report["selected_evidence"][0]["upstream_ids"] == ["exchange:binance"]
    assert report["selected_evidence"][0]["declared_upstream_ids"] in (
        ["binance.com"], ["exchange:binance"]
    )
    await store.close()


@pytest.mark.asyncio
async def test_btc_adapter_fails_closed_when_canonical_registry_is_not_supplied():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    now = datetime.now(UTC)
    await _seed_sources(research, now)

    result = await build_btc_quorum_evidence(
        research_store=research,
        assets=["ETH"],
        approved_source_ids={"venue-a", "venue-b", "venue-c"},
        observed_at=now,
        required_sources=3,
        max_quote_age_seconds=30,
    )
    report = result["reports"]["ETH"]
    assert result["status"] == "blocked"
    assert report["independent_source_count"] == 0
    assert report["canonical_root_registry"] is None
    assert any(
        item["reason"] == "canonical_root_registry_unavailable"
        for item in report["excluded"]
    )
    assert any(item["reason"] == "source_not_approved" for item in report["excluded"])
    await store.close()


@pytest.mark.asyncio
async def test_btc_adapter_rejects_bad_asset_and_invalid_deviation_limit():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    with pytest.raises(ValueError, match="base asset"):
        await build_btc_quorum_evidence(
            research_store=research, assets=["ETH/BTC"],
            approved_source_ids=set(), observed_at=datetime.now(UTC),
        )
    with pytest.raises(ValueError, match="positive, finite"):
        await build_btc_quorum_evidence(
            research_store=research, assets=["ETH"],
            approved_source_ids=set(), observed_at=datetime.now(UTC), max_deviation_bps="NaN",
        )
    await store.close()


@pytest.mark.asyncio
async def test_btc_adapter_does_not_count_repeated_observations_from_one_source_twice():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    now = datetime.now(UTC)
    await research.record_source_version(
        source_id="venue-a", version=1, provider_id="venue-a",
        upstream_ids=["exchange:a"], instrument_scope=["ETH/BTC"],
        endpoint="https://venue-a.example.test/spot",
        licence_class="public-review-only", declared_at=now,
    )
    for seconds_ago, price in ((3, "0.025"), (1, "0.02501")):
        await research.append_spot_observation(
            source_id="venue-a", source_version=1, instrument="ETH/BTC",
            event_time=now - timedelta(seconds=seconds_ago), received_at=now,
            price=price, raw_payload={"price": price},
            trade_id=f"trade-{seconds_ago}",
        )
    registry = _registry_for_sources((
        ("venue-a", 1, "venue-a", ("exchange:a",)),
    ))
    await _persist_registry_and_pins(store, registry, ("venue-a",))
    result = await build_btc_quorum_evidence(
        research_store=research,
        canonical_root_registry=registry,
        assets=["ETH"], approved_source_ids={"venue-a"},
        observed_at=now + timedelta(seconds=1), required_sources=2, max_quote_age_seconds=30,
    )
    report = result["reports"]["ETH"]
    assert report["independent_source_count"] == 1
    assert report["status"] == "blocked"
    assert len(report["selected_evidence"]) == 1
    assert report["selected_evidence"][0]["price_btc"] == "0.02501"
    await store.close()



@pytest.mark.asyncio
async def test_btc_adapter_rejects_source_lineage_metadata_changed_after_hashing():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    now = datetime.now(UTC)
    await research.record_source_version(
        source_id="venue-tamper", version=1, provider_id="venue-tamper",
        upstream_ids=["exchange:original"], instrument_scope=["ETH/BTC"],
        endpoint="https://venue-tamper.example.test/spot",
        licence_class="public-review-only", declared_at=now,
    )
    await research.append_spot_observation(
        source_id="venue-tamper", source_version=1, instrument="ETH/BTC",
        event_time=now - timedelta(seconds=1), received_at=now,
        price="0.025", raw_payload={"instrument": "ETH/BTC", "price": "0.025"},
        trade_id="tamper-check-1",
    )

    # Simulate out-of-band database mutation of the upstream declaration.
    async with store.sessions() as session:
        async with session.begin():
            await session.execute(
                update(MarketSourceVersion)
                .where(MarketSourceVersion.source_id == "venue-tamper")
                .values(upstream_ids=["exchange:forged-independent-root"])
            )

    rows = await research.get_recent_spot_observations(
        ["ETH/BTC"], since=now - timedelta(seconds=10), limit=10,
    )
    assert len(rows) == 1
    assert rows[0]["lineage_integrity_valid"] is False

    result = await build_btc_quorum_evidence(
        research_store=research,
        canonical_root_registry=_registry_for_sources((
            ("venue-tamper", 1, "venue-tamper", ("exchange:original",)),
        )),
        assets=["ETH"],
        approved_source_ids={"venue-tamper"},
        observed_at=now + timedelta(seconds=1), required_sources=1, max_quote_age_seconds=30,
    )
    report = result["reports"]["ETH"]
    assert report["status"] == "blocked"
    assert report["independent_source_count"] == 0
    assert any(
        item["reason"] == "source_lineage_integrity_failed"
        for item in report["excluded"]
    )
    await store.close()


@pytest.mark.asyncio
async def test_btc_adapter_rejects_registry_mapping_without_persisted_source_pin():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    now = datetime.now(UTC)
    await research.record_source_version(
        source_id="venue-unpinned", version=1, provider_id="venue-unpinned",
        upstream_ids=["exchange:unpinned"], instrument_scope=["ETH/BTC"],
        endpoint="https://venue-unpinned.example.test/spot",
        licence_class="public-review-only", declared_at=now,
    )
    await research.append_spot_observation(
        source_id="venue-unpinned", source_version=1, instrument="ETH/BTC",
        event_time=now - timedelta(seconds=1), received_at=now,
        price="0.025", raw_payload={"price": "0.025"},
    )
    registry = _registry_for_sources((
        ("venue-unpinned", 1, "venue-unpinned", ("exchange:unpinned",)),
    ))
    registry_store = CanonicalRegistryStore(store.sessions)
    await registry_store.persist_snapshot(registry, created_by="test", created_at=now)

    result = await build_btc_quorum_evidence(
        research_store=research, canonical_root_registry=registry,
        assets=["ETH"], approved_source_ids={"venue-unpinned"},
        observed_at=now, required_sources=1, max_quote_age_seconds=30,
    )
    report = result["reports"]["ETH"]
    assert report["status"] == "blocked"
    assert report["independent_source_count"] == 0
    assert any(
        item["reason"] == "canonical_source_version_pin_missing_or_invalid"
        for item in report["excluded"]
    )
    await store.close()



@pytest.mark.asyncio
async def test_btc_adapter_rejects_tampered_raw_spot_payload():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    now = datetime.now(UTC)
    await research.record_source_version(
        source_id="venue-observation-tamper", version=1,
        provider_id="venue-observation-tamper",
        upstream_ids=["exchange:observation-tamper"],
        instrument_scope=["ETH/BTC"],
        endpoint="https://venue-observation-tamper.example.test/spot",
        licence_class="public-review-only", declared_at=now,
    )
    await research.append_spot_observation(
        source_id="venue-observation-tamper", source_version=1,
        instrument="ETH/BTC", event_time=now - timedelta(seconds=1),
        received_at=now, price="0.025",
        raw_payload={"price": "0.025"}, trade_id="tamper-payload-1",
    )
    registry = _registry_for_sources((
        ("venue-observation-tamper", 1, "venue-observation-tamper",
         ("exchange:observation-tamper",)),
    ))
    await _persist_registry_and_pins(store, registry, ("venue-observation-tamper",))
    async with store.sessions() as session:
        async with session.begin():
            row = await session.scalar(select(RawSpotObservation).where(
                RawSpotObservation.source_id == "venue-observation-tamper"
            ))
            row.raw_payload = {"price": "0.999"}

    rows = await research.get_recent_spot_observations(
        ["ETH/BTC"], since=now - timedelta(seconds=10), limit=10,
    )
    assert len(rows) == 1
    assert rows[0]["observation_integrity_valid"] is False
    result = await build_btc_quorum_evidence(
        research_store=research, canonical_root_registry=registry,
        assets=["ETH"], approved_source_ids={"venue-observation-tamper"},
        observed_at=now, required_sources=1, max_quote_age_seconds=30,
    )
    report = result["reports"]["ETH"]
    assert report["status"] == "blocked"
    assert report["independent_source_count"] == 0
    assert any(
        item["reason"] == "observation_integrity_failed"
        for item in report["excluded"]
    )
    await store.close()
