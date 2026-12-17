from unittest.mock import AsyncMock

import httpx
import pytest

from bot.storage import MarketStore
from bot.watchdog import AlertManager, assess_health, check_once


def healthy_status():
    return {
        "storage": "ready",
        "collector": {"status": "healthy", "age_seconds": 12},
        "news_collector": {"status": "healthy", "age_seconds": 30},
        "stablecoins": {"status": "healthy"},
        "protocol_incidents": {"status": "healthy"},
        "portfolio": {"status": "healthy"},
        "market_data": {
            "bitcoin_1m": {"status": "healthy", "age_seconds": 10},
            "thorchain_pools": {"status": "healthy", "age_seconds": 20},
            "orderbook_btcusdt": {"status": "healthy", "age_seconds": 5},
            "orderbook_runeusdt": {"status": "healthy", "age_seconds": 5},
        },
    }


def test_assess_health_detects_api_database_and_collector_faults():
    issues = assess_health(503, {
        "storage": "degraded",
        "collector": {"status": "stale", "age_seconds": 240},
        "news_collector": {"status": "degraded", "age_seconds": 40},
        "stablecoins": {"status": "review_required"},
        "protocol_incidents": {"status": "review_required"},
        "portfolio": {"status": "stale"},
        "market_data": {
            "bitcoin_1m": {"status": "stale"},
            "thorchain_pools": {"status": "unknown"},
            "orderbook_btcusdt": {"status": "review_required"},
            "orderbook_runeusdt": {"status": "stale"},
        },
    })
    assert "API/database readiness check failed" in issues
    assert "Database storage state: degraded" in issues
    assert "Market collector state: stale" in issues
    assert "News collector state: degraded" in issues
    assert "Stablecoin monitor state: review_required" in issues
    assert "Protocol incident monitor state: review_required" in issues
    assert "Portfolio valuation state: stale" in issues
    assert "Market data bitcoin_1m state: stale" in issues
    assert "Market data thorchain_pools state: unknown" in issues
    assert "Market data orderbook_btcusdt state: review_required" in issues
    assert "Market data orderbook_runeusdt state: stale" in issues


def test_assess_health_requires_a_real_collector_heartbeat():
    issues = assess_health(200, {
        "storage": "ready",
        "collector": {"status": "unknown", "age_seconds": None},
        "news_collector": {"status": "unknown", "age_seconds": None},
        "stablecoins": {"status": "unknown"},
        "protocol_incidents": {"status": "unknown"},
        "portfolio": {"status": "unknown"},
        "market_data": {
            "bitcoin_1m": {"status": "unknown"},
            "thorchain_pools": {"status": "unknown"},
            "orderbook_btcusdt": {"status": "unknown"},
            "orderbook_runeusdt": {"status": "unknown"},
        },
    })
    assert issues == [
        "Market collector state: unknown",
        "News collector state: unknown",
        "Stablecoin monitor state: unknown",
        "Portfolio valuation state: unknown",
        "Protocol incident monitor state: unknown",
        "Market data bitcoin_1m state: unknown",
        "Market data thorchain_pools state: unknown",
        "Market data orderbook_btcusdt state: unknown",
        "Market data orderbook_runeusdt state: unknown",
    ]


@pytest.mark.asyncio
async def test_alert_manager_deduplicates_faults_and_sends_recovery():
    notifier = AsyncMock()
    alerts = AlertManager(notifier)
    fault = ["Market collector state: stale"]
    await alerts.update(fault)
    await alerts.update(fault)
    assert notifier.send.await_count == 1
    await alerts.update([])
    assert notifier.send.await_count == 2
    assert "восстановлена" in notifier.send.await_args.args[0]


@pytest.mark.asyncio
async def test_check_once_reports_unreachable_api_and_database():
    transport = httpx.MockTransport(lambda request: httpx.Response(503))
    notifier = AsyncMock()
    alerts = AlertManager(notifier)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        issues = await check_once(client, alerts)
    assert "API/database readiness check failed" in issues
    assert "System status endpoint is unavailable" in issues
    notifier.send.assert_awaited_once()


@pytest.mark.asyncio
async def test_check_once_accepts_healthy_system():
    def handler(request):
        if request.url.path == "/ready":
            return httpx.Response(200)
        return httpx.Response(200, json=healthy_status())

    transport = httpx.MockTransport(handler)
    notifier = AsyncMock()
    alerts = AlertManager(notifier)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        issues = await check_once(client, alerts)
    assert issues == []
    notifier.send.assert_not_awaited()



@pytest.mark.asyncio
async def test_alert_manager_retries_when_telegram_delivery_fails():
    notifier = AsyncMock()
    notifier.send.side_effect = [False, True]
    alerts = AlertManager(notifier)
    fault = ["Market collector state: stale"]
    await alerts.update(fault)
    assert alerts.active_signature == ()
    await alerts.update(fault)
    assert alerts.active_signature == tuple(fault)
    assert notifier.send.await_count == 2


@pytest.mark.asyncio
async def test_alert_manager_defers_fault_until_telegram_is_configured():
    notifier = AsyncMock()
    notifier.enabled = False
    alerts = AlertManager(notifier)
    fault = ["Market collector state: stale"]
    await alerts.update(fault)
    await alerts.update(fault)
    notifier.send.assert_not_awaited()
    assert alerts.active_signature == ()

    notifier.enabled = True
    await alerts.update(fault)
    notifier.send.assert_awaited_once()
    assert alerts.active_signature == tuple(fault)


@pytest.mark.asyncio
async def test_alert_manager_persists_pending_telegram_delivery_until_credentials_exist():
    store = MarketStore("sqlite+aiosqlite:///:memory:")
    await store.initialize()
    notifier = AsyncMock()
    notifier.enabled = False
    notifier.send.return_value = True
    alerts = AlertManager(notifier, store=store)
    fault = ["Market collector state: stale"]

    await alerts.update(fault)
    notifier.send.assert_not_awaited()
    rows = await store.get_notification_outbox_events(limit=10)
    assert len(rows) == 1
    assert rows[0].status == "pending"
    assert rows[0].attempts == 0

    notifier.enabled = True
    await alerts.update(fault)
    notifier.send.assert_awaited_once()
    rows = await store.get_notification_outbox_events(limit=10)
    assert rows[0].status == "sent"
    assert rows[0].attempts == 1

    # Identical active faults do not create or deliver duplicate messages.
    await alerts.update(fault)
    assert notifier.send.await_count == 1

    await alerts.update([])
    assert notifier.send.await_count == 2
    rows = await store.get_notification_outbox_events(limit=10)
    assert [row.event_type for row in rows] == ["fault", "recovery"]
    assert all(row.status == "sent" for row in rows)
    await store.close()


def test_watchdog_uses_shared_postgres_without_waiting_for_api_or_database_startup():
    from pathlib import Path
    import yaml

    compose = yaml.safe_load(Path("docker-compose.yml").read_text())
    watchdog = compose["services"]["watchdog"]
    assert watchdog["environment"]["DATABASE_URL"] == (
        "postgresql+asyncpg://portal:${POSTGRES_PASSWORD}@db:5432/portal"
    )
    # It must start independently to report API/database startup failures.
    assert "depends_on" not in watchdog


@pytest.mark.asyncio
async def test_alert_manager_falls_back_to_direct_telegram_when_outbox_storage_is_unavailable():
    class FailingStore:
        async def record_watchdog_alert_transition(self, *args, **kwargs):
            raise RuntimeError("database unavailable")

    notifier = AsyncMock()
    notifier.enabled = True
    notifier.send.return_value = True
    alerts = AlertManager(notifier, store=FailingStore())
    fault = ["API/database readiness check failed"]
    await alerts.update(fault)
    notifier.send.assert_awaited_once()
    assert alerts.active_signature == tuple(fault)
