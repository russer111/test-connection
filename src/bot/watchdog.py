"""Independent process watchdog for API, database readiness and collector heartbeat."""
from __future__ import annotations

import asyncio
import logging
import os
import time
from collections.abc import Mapping
from typing import Any

import httpx

from bot.notifications import TelegramNotifier
from bot.storage import MarketStore

logger = logging.getLogger("bot.watchdog")


def assess_health(ready_status: int | None, system_status: Mapping[str, Any] | None) -> list[str]:
    """Return actionable faults; an HTTP 200 from /health alone is not sufficient."""
    problems: list[str] = []
    if ready_status != 200:
        problems.append("API/database readiness check failed")
    if system_status is None:
        problems.append("System status endpoint is unavailable")
        return problems

    if system_status.get("storage") != "ready":
        problems.append(f"Database storage state: {system_status.get('storage', 'unknown')}")

    collector = system_status.get("collector") or {}
    collector_state = collector.get("status", "unknown")
    if collector_state != "healthy":
        problems.append(f"Market collector state: {collector_state}")
    age = collector.get("age_seconds")
    if isinstance(age, (int, float)) and age > 180 and collector_state != "stale":
        problems.append(f"Collector heartbeat is {int(age)} seconds old")

    news_collector = system_status.get("news_collector") or {}
    news_state = news_collector.get("status", "unknown")
    if news_state != "healthy":
        problems.append(f"News collector state: {news_state}")

    stablecoins = system_status.get("stablecoins") or {}
    stablecoin_state = stablecoins.get("status", "unknown")
    if stablecoin_state != "healthy":
        problems.append(f"Stablecoin monitor state: {stablecoin_state}")

    portfolio = system_status.get("portfolio") or {}
    portfolio_state = portfolio.get("status", "unknown")
    if portfolio_state != "healthy":
        problems.append(f"Portfolio valuation state: {portfolio_state}")

    incidents = system_status.get("protocol_incidents") or {}
    incident_state = incidents.get("status", "unknown")
    if incident_state != "healthy":
        problems.append(f"Protocol incident monitor state: {incident_state}")

    market_data = system_status.get("market_data") or {}
    for source in ("bitcoin_1m", "thorchain_pools", "orderbook_btcusdt", "orderbook_runeusdt"):
        source_state = (market_data.get(source) or {}).get("status", "unknown")
        if source_state != "healthy":
            problems.append(f"Market data {source} state: {source_state}")
    return problems


class AlertManager:
    """Persist alert transitions and deliver them through a retryable outbox."""

    def __init__(
        self, notifier: TelegramNotifier, store: MarketStore | None = None
    ) -> None:
        self.notifier = notifier
        self.store = store
        self.active_signature: tuple[str, ...] = ()

    async def _update_local(self, signature: tuple[str, ...]) -> None:
        if signature == self.active_signature or not getattr(self.notifier, "enabled", True):
            return
        if signature:
            delivered = await self.notifier.send(
                "🚨 THORCHAIN BTC ACCUMULATOR — SYSTEM ALERT\n"
                + "\n".join(f"• {problem}" for problem in signature)
            )
            if delivered:
                self.active_signature = signature
        elif self.active_signature:
            delivered = await self.notifier.send(
                "✅ THORCHAIN BTC ACCUMULATOR — система восстановлена. "
                "Проверьте портал перед принятием решений."
            )
            if delivered:
                self.active_signature = ()

    async def update(self, problems: list[str]) -> None:
        signature = tuple(sorted(set(problems)))
        if self.store is None:
            await self._update_local(signature)
            return

        fault_message = (
            "🚨 THORCHAIN BTC ACCUMULATOR — SYSTEM ALERT\n"
            + "\n".join(f"• {problem}" for problem in signature)
        )[:4000]
        recovery_message = (
            "✅ THORCHAIN BTC ACCUMULATOR — система восстановлена. "
            "Проверьте портал перед принятием решений."
        )[:4000]
        try:
            await self.store.record_watchdog_alert_transition(
                signature,
                fault_message=fault_message,
                recovery_message=recovery_message,
            )
        except Exception as exc:
            logger.error(
                "Durable watchdog outbox unavailable (%s); using process-local delivery",
                type(exc).__name__,
            )
            await self._update_local(signature)
            return

        # A missing Telegram configuration leaves events pending in the database.
        if not getattr(self.notifier, "enabled", True):
            return
        try:
            delivery_complete = True
            for _ in range(10):
                event = await self.store.claim_notification_outbox_event()
                if event is None:
                    break
                delivered = await self.notifier.send(event["message"])
                await self.store.complete_notification_outbox_event(
                    event["id"], delivered=delivered
                )
                if not delivered:
                    delivery_complete = False
                    break
            if delivery_complete:
                self.active_signature = signature
        except Exception as exc:
            # The claimed event's lease expires and makes it eligible for retry.
            logger.error(
                "Telegram outbox delivery deferred (%s)", type(exc).__name__
            )

async def check_once(client: httpx.AsyncClient, alerts: AlertManager) -> list[str]:
    """Poll readiness and detailed status; network failures become explicit alerts."""
    ready_status: int | None = None
    status_body: Mapping[str, Any] | None = None
    try:
        ready = await client.get("/ready")
        ready_status = ready.status_code
    except httpx.HTTPError:
        pass
    try:
        response = await client.get("/v1/system/status")
        if response.is_success:
            payload = response.json()
            if isinstance(payload, dict):
                status_body = payload
    except (httpx.HTTPError, ValueError):
        pass
    problems = assess_health(ready_status, status_body)
    await alerts.update(problems)
    return problems


async def run_watchdog() -> None:
    interval = max(10, int(os.getenv("WATCHDOG_INTERVAL_SECONDS", "30")))
    base_url = os.getenv("WATCHDOG_API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")
    store = MarketStore()
    try:
        if store.is_sqlite:
            await store.initialize()
        alerts = AlertManager(TelegramNotifier(), store=store)
        logger.info("System watchdog started; target=%s interval=%ss", base_url, interval)
        last_outbox_prune = 0.0
        async with httpx.AsyncClient(base_url=base_url, timeout=8) as client:
            while True:
                if time.monotonic() - last_outbox_prune >= 86400:
                    try:
                        deleted = await store.prune_notification_outbox(keep_days=90)
                        if deleted:
                            logger.info("Pruned %d sent notification outbox event(s)", deleted)
                    except Exception as exc:
                        logger.warning(
                            "Notification outbox retention pass failed (%s)",
                            type(exc).__name__,
                        )
                    last_outbox_prune = time.monotonic()
                try:
                    problems = await check_once(client, alerts)
                    if problems:
                        logger.warning("System watchdog detected %d issue(s)", len(problems))
                    else:
                        logger.info("System watchdog: all monitored checks are healthy")
                except Exception:
                    logger.exception("Unexpected watchdog cycle failure")
                await asyncio.sleep(interval)
    finally:
        await store.close()


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    asyncio.run(run_watchdog())


if __name__ == "__main__":
    main()
