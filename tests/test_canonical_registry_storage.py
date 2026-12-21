from datetime import UTC, datetime

import pytest
from sqlalchemy import select

from bot.market_research_storage import MarketResearchStore
from bot.storage import MarketStore
from bot.canonical_source_registry import CanonicalRootRegistry, SourceVersionRootBinding
from bot.canonical_registry_storage import CanonicalRegistryStore, CanonicalSourceVersionPin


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



@pytest.mark.asyncio
async def test_btc_snapshot_rejects_pin_mutation_inside_snapshot_transaction():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        strategy_id = "btc-pin-transaction-boundary"
        await store.open_paper_portfolio(
            strategy_id=strategy_id,
            initial_cash="0.1",
            base_currency="BTC",
            event_key="btc-pin-transaction-boundary-open",
            created_at=NOW,
        )
        research = MarketResearchStore(store.sessions)
        registry_store = CanonicalRegistryStore(store.sessions)
        await research.record_source_version(
            source_id="venue-tx", version=1, provider_id="venue-tx",
            upstream_ids=["exchange:venue-tx"], instrument_scope=["ETH/BTC", "SOL/BTC"],
            endpoint="https://venue-tx.example.test/spot", licence_class="review-only",
            declared_at=NOW,
        )
        registry = CanonicalRootRegistry(
            registry_version=1, canonical_roots=("exchange:venue-tx",),
            aliases=(), bindings=(SourceVersionRootBinding(
                source_id="venue-tx", source_version=1, provider_id="venue-tx",
                declared_root="exchange:venue-tx", canonical_root="exchange:venue-tx",
            ),),
        )
        await registry_store.persist_snapshot(registry, created_by="test", created_at=NOW)
        pin = await registry_store.pin_source_version(
            source_id="venue-tx", source_version=1, registry_version=1,
            registry_sha256=registry.sha256, pinned_by="test", pinned_at=NOW,
        )
        async with store.sessions() as session:
            async with session.begin():
                row = await session.scalar(select(CanonicalSourceVersionPin).where(
                    CanonicalSourceVersionPin.source_id == "venue-tx",
                    CanonicalSourceVersionPin.source_version == 1,
                ))
                row.pin_sha256 = "0" * 64

        valuation = {
            "status": "complete", "base_currency": "BTC",
            "observed_at": NOW.isoformat(), "cash_balance": "0.1",
            "market_value": "0.05", "unrealized_pnl": "0.01",
            "equity": "0.15", "live_execution_enabled": False,
            "position_count": 2, "valued_position_count": 2,
            "valued_positions": [
                {"asset": "ETH", "quorum_evidence": [{
                    "source_id": "venue-tx", "source_version": 1,
                    "canonical_source_version_pin_sha256": pin["pin_sha256"],
                    "canonical_root_registry_version": 1,
                    "canonical_root_registry_sha256": registry.sha256,
                    "declared_upstream_ids": ["exchange:venue-tx"],
                    "upstream_ids": ["exchange:venue-tx"], "price_btc": "0.02",
                }]},
                {"asset": "SOL", "quorum_evidence": [{
                    "source_id": "venue-tx", "source_version": 1,
                    "canonical_source_version_pin_sha256": pin["pin_sha256"],
                    "canonical_root_registry_version": 1,
                    "canonical_root_registry_sha256": registry.sha256,
                    "declared_upstream_ids": ["exchange:venue-tx"],
                    "upstream_ids": ["exchange:venue-tx"], "price_btc": "0.03",
                }]},
            ],
            "market_evidence": {"reports": {
                "ETH": {"selected_evidence": [{
                    "source_id": "venue-tx", "source_version": 1,
                    "canonical_source_version_pin_sha256": pin["pin_sha256"],
                    "canonical_root_registry_version": 1,
                    "canonical_root_registry_sha256": registry.sha256,
                    "declared_upstream_ids": ["exchange:venue-tx"],
                    "upstream_ids": ["exchange:venue-tx"], "price_btc": "0.02",
                }]},
                "SOL": {"selected_evidence": [{
                    "source_id": "venue-tx", "source_version": 1,
                    "canonical_source_version_pin_sha256": pin["pin_sha256"],
                    "canonical_root_registry_version": 1,
                    "canonical_root_registry_sha256": registry.sha256,
                    "declared_upstream_ids": ["exchange:venue-tx"],
                    "upstream_ids": ["exchange:venue-tx"], "price_btc": "0.03",
                }]},
            }},
        }
        with pytest.raises(ValueError, match="transaction boundary"):
            await store.record_paper_portfolio_valuation_snapshot(
                strategy_id=strategy_id, snapshot_key="a" * 64, valuation=valuation,
            )
        history = await store.get_paper_portfolio_valuation_history(strategy_id)
        assert history is None or history["snapshot_count"] == 0
    finally:
        await store.close()



@pytest.mark.asyncio
async def test_database_readiness_requires_canonical_registry_tables():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    try:
        async with store.engine.begin() as connection:
            await connection.exec_driver_sql("DROP TABLE canonical_source_version_pins")
            await connection.exec_driver_sql("DROP TABLE canonical_root_registry_snapshots")
        with pytest.raises(RuntimeError, match="Database schema is incomplete") as exc:
            await store.check_ready()
        message = str(exc.value)
        assert "canonical_root_registry_snapshots" in message
        assert "canonical_source_version_pins" in message
    finally:
        await store.close()
