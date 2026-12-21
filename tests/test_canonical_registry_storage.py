from datetime import UTC, datetime

import pytest

from bot.market_research_storage import MarketResearchStore
from bot.storage import MarketStore
from bot.canonical_source_registry import CanonicalRootRegistry, SourceVersionRootBinding
from bot.canonical_registry_storage import CanonicalRegistryStore


NOW = datetime(2026, 12, 21, 12, 0, tzinfo=UTC)


@pytest.mark.asyncio
async def test_registry_snapshot_and_source_pin_are_immutable_and_verifiable():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    registry_store = CanonicalRegistryStore(store.sessions)
    source = {
        "source_id": "venue-a", "version": 1, "provider_id": "venue-a",
        "upstream_ids": ["exchange:venue-a"], "instrument_scope": ["BTC/USDT"],
        "endpoint": "wss://venue-a.example.test/spot", "licence_class": "review-only",
        "declared_at": NOW,
    }
    await research.record_source_version(**source)
    registry = CanonicalRootRegistry(
        registry_version=1, canonical_roots=("exchange:venue-a",),
        aliases=(), bindings=(SourceVersionRootBinding(
            source_id="venue-a", source_version=1, provider_id="venue-a",
            declared_root="exchange:venue-a", canonical_root="exchange:venue-a",
        ),),
    )
    snapshot = await registry_store.persist_snapshot(registry, created_by="operator", created_at=NOW)
    replay = await registry_store.persist_snapshot(registry, created_by="operator", created_at=NOW)
    assert snapshot["replayed"] is False
    assert replay["replayed"] is True
    pin = await registry_store.pin_source_version(
        source_id="venue-a", source_version=1, registry_version=1,
        registry_sha256=registry.sha256, pinned_by="operator", pinned_at=NOW,
    )
    assert pin["replayed"] is False
    assert (await registry_store.pin_source_version(
        source_id="venue-a", source_version=1, registry_version=1,
        registry_sha256=registry.sha256, pinned_by="operator", pinned_at=NOW,
    ))["replayed"] is True
    verified = await registry_store.verify_source_version_pin(source_id="venue-a", source_version=1)
    assert verified and verified["valid"] is True
    await store.close()


@pytest.mark.asyncio
async def test_registry_snapshot_and_pin_reject_version_conflicts_and_missing_pin():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    research = MarketResearchStore(store.sessions)
    registry_store = CanonicalRegistryStore(store.sessions)
    source = {
        "source_id": "venue-b", "version": 1, "provider_id": "venue-b",
        "upstream_ids": ["exchange:venue-b"], "instrument_scope": ["BTC/USDT"],
        "endpoint": "wss://venue-b.example.test/spot", "licence_class": "review-only",
        "declared_at": NOW,
    }
    await research.record_source_version(**source)
    registry = CanonicalRootRegistry(
        registry_version=1, canonical_roots=("exchange:venue-b",),
        aliases=(), bindings=(SourceVersionRootBinding(
            source_id="venue-b", source_version=1, provider_id="venue-b",
            declared_root="exchange:venue-b", canonical_root="exchange:venue-b",
        ),),
    )
    await registry_store.persist_snapshot(registry, created_by="operator", created_at=NOW)
    # A different but internally valid snapshot must still be rejected for the
    # already-persisted registry version.
    changed = CanonicalRootRegistry(
        registry_version=1, canonical_roots=("exchange:other",),
        aliases=(), bindings=(SourceVersionRootBinding(
            source_id="other-source", source_version=1, provider_id="other-provider",
            declared_root="exchange:other", canonical_root="exchange:other",
        ),),
    )
    with pytest.raises(ValueError, match="different content"):
        await registry_store.persist_snapshot(changed, created_by="operator", created_at=NOW)
    with pytest.raises(ValueError, match="exact registry snapshot"):
        await registry_store.pin_source_version(
            source_id="venue-b", source_version=1, registry_version=1,
            registry_sha256="0" * 64, pinned_by="operator", pinned_at=NOW,
        )
    assert await registry_store.verify_source_version_pin(
        source_id="venue-b", source_version=1,
    ) is None
    await store.close()
