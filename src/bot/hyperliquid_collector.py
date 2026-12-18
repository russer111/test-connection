"""Bounded, read-only Hyperliquid account-family ingestion.

Configured addresses are explicit roots. The collector never guesses a master
address, never submits transactions, and preserves each source's completeness
metadata rather than manufacturing a verified return.
"""
from __future__ import annotations

import asyncio
import logging
import os
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from bot.providers.hyperliquid import HyperliquidPublicDataClient
from bot.storage import MarketStore

logger = logging.getLogger("bot.hyperliquid_collector")


class RateLimitedHyperliquidClient(HyperliquidPublicDataClient):
    """Serialize Info requests with a conservative minimum inter-request delay."""

    def __init__(self, *args: Any, min_interval_seconds: float = 0.25, **kwargs: Any) -> None:
        if (
            isinstance(min_interval_seconds, bool)
            or not isinstance(min_interval_seconds, (int, float))
            or not 0.1 <= min_interval_seconds <= 5.0
        ):
            raise ValueError("min_interval_seconds must be between 0.1 and 5 seconds")
        super().__init__(*args, **kwargs)
        self.min_interval_seconds = float(min_interval_seconds)
        self._request_lock = asyncio.Lock()
        self._last_request_at = 0.0

    async def _post_info(self, payload: dict[str, Any]) -> Any:
        async with self._request_lock:
            elapsed = time.monotonic() - self._last_request_at
            delay = self.min_interval_seconds - elapsed
            if delay > 0:
                await asyncio.sleep(delay)
            try:
                return await super()._post_info(payload)
            finally:
                self._last_request_at = time.monotonic()


def parse_configured_accounts(raw: str | None = None) -> tuple[str, ...]:
    """Parse explicit owner-supplied addresses; reject duplicates and excess scope."""
    value = os.getenv("HYPERLIQUID_ACCOUNTS", "") if raw is None else raw
    if not isinstance(value, str):
        raise ValueError("HYPERLIQUID_ACCOUNTS must be a comma-separated string")
    from bot.providers.hyperliquid import HyperliquidPublicDataClient as Client

    accounts = tuple(
        Client.validate_address(item.strip())
        for item in value.split(",")
        if item.strip()
    )
    if len(accounts) > 10:
        raise ValueError("HYPERLIQUID_ACCOUNTS supports at most 10 explicit root addresses")
    if len(set(accounts)) != len(accounts):
        raise ValueError("HYPERLIQUID_ACCOUNTS contains duplicate addresses")
    return accounts


def _bounded_int(raw: str | int, *, name: str, minimum: int, maximum: int) -> int:
    if isinstance(raw, bool):
        raise ValueError(f"{name} must be an integer")
    try:
        value = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be an integer") from exc
    if str(value) != str(raw).strip() and not isinstance(raw, int):
        raise ValueError(f"{name} must be an integer")
    if not minimum <= value <= maximum:
        raise ValueError(f"{name} must be between {minimum} and {maximum}")
    return value


async def collect_hyperliquid_once(
    store: Any,
    client: Any,
    *,
    accounts: tuple[str, ...],
    lookback_days: int = 365,
    max_pages: int = 8,
    max_family_accounts: int = 20,
    max_vault_details: int = 20,
    now: datetime | None = None,
) -> dict[str, int]:
    """Collect bounded public sources and audit exact immutable provider snapshots."""
    if not isinstance(accounts, tuple) or len(accounts) > 10:
        raise ValueError("accounts must be a tuple containing at most 10 explicit roots")
    normalized = tuple(HyperliquidPublicDataClient.validate_address(a) for a in accounts)
    if len(set(normalized)) != len(normalized):
        raise ValueError("duplicate Hyperliquid root account")
    if isinstance(lookback_days, bool) or not isinstance(lookback_days, int) or not 1 <= lookback_days <= 3650:
        raise ValueError("lookback_days must be between 1 and 3650")
    if isinstance(max_pages, bool) or not isinstance(max_pages, int) or not 1 <= max_pages <= 20:
        raise ValueError("max_pages must be between 1 and 20")
    if isinstance(max_family_accounts, bool) or not isinstance(max_family_accounts, int) or not 1 <= max_family_accounts <= 25:
        raise ValueError("max_family_accounts must be between 1 and 25")
    if isinstance(max_vault_details, bool) or not isinstance(max_vault_details, int) or not 1 <= max_vault_details <= 50:
        raise ValueError("max_vault_details must be between 1 and 50")
    observed_now = now or datetime.now(UTC)
    if observed_now.tzinfo is None or observed_now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    end_ms = int(observed_now.timestamp() * 1000)
    start_ms = int((observed_now - timedelta(days=lookback_days)).timestamp() * 1000)

    result = {
        "roots": len(normalized), "accounts_discovered": 0, "accounts_collected": 0,
        "family_snapshots_saved": 0, "fill_ingestions_saved": 0,
        "funding_ingestions_saved": 0, "non_funding_ledger_ingestions_saved": 0,
        "portfolio_ingestions_saved": 0, "vault_ingestions_saved": 0,
        "audit_runs_saved": 0, "audit_failures": 0, "source_failures": 0,
        "accounts_skipped_by_family_cap": 0,
    }

    async def run_source(label: str, account: str, operation: Any, persist: Any) -> tuple[Any, Any]:
        try:
            value = await operation()
            persisted = await persist(value)
            result[label] += 1
            return value, persisted
        except Exception as exc:
            result["source_failures"] += 1
            logger.warning("Hyperliquid %s failed for %s: %s", label, account, exc)
            return None, None

    collected_accounts: set[str] = set()
    for root in normalized:
        cycle_started_at = datetime.now(UTC)
        cycle_id = await store.begin_hyperliquid_collection_cycle(
            str(uuid.uuid4()), root, started_at=cycle_started_at
        )
        cycle_accounts: list[dict[str, Any]] = []
        cycle_errors: list[dict[str, str]] = []
        counters_before = {
            key: result[key] for key in (
                "accounts_discovered", "accounts_collected",
                "accounts_skipped_by_family_cap", "family_snapshots_saved",
                "audit_runs_saved", "audit_failures", "source_failures",
            )
        }
        try:
            family = await client.get_user_account_family(root)
            await store.save_hyperliquid_account_family(family)
            root_family_snapshot_id = None
            if root not in collected_accounts:
                root_family_snapshot_id = await store.save_hyperliquid_collection_source_snapshot(
                    root, "account_family", family
                )
                result["family_snapshots_saved"] += 1
        except Exception as exc:
            result["source_failures"] += 1
            logger.warning("Hyperliquid account-family discovery failed for %s: %s", root, exc)
            cycle_errors.append({"scope": "account_family", "code": type(exc).__name__})
            await store.finish_hyperliquid_collection_cycle(
                cycle_id, status="failed", finished_at=datetime.now(UTC),
                cycle_payload={
                    "schema_version": "1", "accounts": [], "errors": cycle_errors,
                    "summary": {
                        key: result[key] - counters_before[key] for key in counters_before
                    },
                },
            )
            # Do not infer or expand scope if family discovery failed.
            continue

        members = tuple(family.members)
        if not members or root not in members:
            result["source_failures"] += 1
            logger.error("Hyperliquid family response omitted requested root %s", root)
            cycle_errors.append({"scope": "account_family", "code": "root_missing_from_family"})
            await store.finish_hyperliquid_collection_cycle(
                cycle_id, status="failed", finished_at=datetime.now(UTC),
                cycle_payload={
                    "schema_version": "1", "accounts": [], "errors": cycle_errors,
                    "summary": {
                        key: result[key] - counters_before[key] for key in counters_before
                    },
                },
            )
            continue
        # Always include the explicitly configured root even when the provider
        # returns it after other family members and the bounded cap is reached.
        selected = (root, *tuple(member for member in members if member != root)[:max_family_accounts - 1])
        result["accounts_discovered"] += len(members)
        result["accounts_skipped_by_family_cap"] += max(0, len(members) - len(selected))
        if len(members) > len(selected):
            cycle_errors.append({"scope": "account_family", "code": "family_account_cap_reached"})

        for account in selected:
            if account in collected_accounts:
                cycle_accounts.append({
                    "account": account, "status": "skipped_duplicate",
                    "source_snapshot_refs": {
                        "account_family": None, "fills": None, "funding": None,
                        "non_funding_ledger": None, "portfolio": None, "vault_discovery": None,
                    },
                    "source_status": {
                        "account_family": "not_attempted", "fills": "not_attempted",
                        "funding": "not_attempted", "non_funding_ledger": "not_attempted",
                        "portfolio": "not_attempted", "vault_discovery": "not_attempted",
                    },
                    "audit_run_id": None, "coverage_flags": [],
                })
                continue
            collected_accounts.add(account)
            result["accounts_collected"] += 1
            family_snapshot_id: int | None = (
                int(root_family_snapshot_id) if account == root else None
            )
            if family_snapshot_id is None:
                try:
                    family_snapshot_id = await store.save_hyperliquid_collection_source_snapshot(
                        account, "account_family", family
                    )
                    result["family_snapshots_saved"] += 1
                except Exception as exc:
                    result["source_failures"] += 1
                    cycle_errors.append({
                        "scope": f"account_family:{account}",
                        "code": type(exc).__name__,
                    })
                    logger.warning(
                        "Hyperliquid account-family snapshot failed for %s: %s",
                        account, exc,
                    )
            refs: dict[str, int | None] = {
                "account_family": int(family_snapshot_id) if family_snapshot_id is not None else None,
                "fills": None,
                "funding": None,
                "non_funding_ledger": None,
                "portfolio": None,
                "vault_discovery": None,
            }
            source_status = {
                key: ("saved" if refs[key] is not None else "failed")
                for key in refs
            }
            async def persist_fills(history: Any, a: str = account) -> int:
                await store.save_hyperliquid_fill_history(a, history)
                return await store.save_hyperliquid_collection_source_snapshot(
                    a, "fills", history
                )

            fill_history, fill_id = await run_source(
                "fill_ingestions_saved", account,
                lambda a=account: client.get_user_fills_by_time_paginated(
                    a, start_time_ms=start_ms, end_time_ms=end_ms, max_pages=max_pages
                ),
                persist_fills,
            )
            if fill_id is not None:
                refs["fills"] = int(fill_id)
                source_status["fills"] = "saved"
            else:
                source_status["fills"] = "failed"
                cycle_errors.append({"scope": f"fills:{account}", "code": "source_fetch_or_persist_failed"})

            ledger_histories: dict[str, Any] = {}
            for ref_key, label, fetch in (
                ("funding", "funding_ingestions_saved", client.get_user_funding_history_paginated),
                ("non_funding_ledger", "non_funding_ledger_ingestions_saved",
                 client.get_user_non_funding_ledger_updates_paginated),
            ):
                async def persist_ledger(
                    value: Any, a: str = account, key: str = ref_key
                ) -> int:
                    await store.save_hyperliquid_ledger_page(
                        a, value, complete=value.complete
                    )
                    return await store.save_hyperliquid_collection_source_snapshot(
                        a, key, value
                    )

                history, snapshot_id = await run_source(
                    label, account,
                    lambda f=fetch, a=account: f(
                        a, start_time_ms=start_ms, end_time_ms=end_ms, max_pages=max_pages
                    ),
                    persist_ledger,
                )
                ledger_histories[ref_key] = history
                if snapshot_id is not None:
                    refs[ref_key] = int(snapshot_id)
                    source_status[ref_key] = "saved"
                else:
                    source_status[ref_key] = "failed"
                    cycle_errors.append({"scope": f"{ref_key}:{account}", "code": "source_fetch_or_persist_failed"})

            async def persist_portfolio(history: Any, a: str = account) -> int:
                await store.save_hyperliquid_portfolio_history(history)
                return await store.save_hyperliquid_collection_source_snapshot(
                    a, "portfolio", history
                )

            portfolio_history, portfolio_id = await run_source(
                "portfolio_ingestions_saved", account,
                lambda a=account: client.get_user_portfolio_history(a),
                persist_portfolio,
            )
            if portfolio_id is not None:
                refs["portfolio"] = int(portfolio_id)
                source_status["portfolio"] = "saved"
            else:
                source_status["portfolio"] = "failed"
                cycle_errors.append({"scope": f"portfolio:{account}", "code": "source_fetch_or_persist_failed"})

            async def persist_vaults(discovery: Any, a: str = account) -> int:
                await store.save_hyperliquid_vault_discovery(discovery)
                return await store.save_hyperliquid_collection_source_snapshot(
                    a, "vault_discovery", discovery
                )

            vault_discovery, vault_snapshot_id = await run_source(
                "vault_ingestions_saved", account,
                lambda a=account: client.get_user_vault_discovery(
                    a, max_vault_details=max_vault_details
                ),
                persist_vaults,
            )
            if vault_snapshot_id is not None:
                refs["vault_discovery"] = int(vault_snapshot_id)
                source_status["vault_discovery"] = "saved"
            else:
                source_status["vault_discovery"] = "failed"
                cycle_errors.append({"scope": f"vault_discovery:{account}", "code": "source_fetch_or_persist_failed"})

            audit_run_id: int | None = None
            coverage_flags: list[str] = []
            if any((portfolio_history, ledger_histories["non_funding_ledger"],
                    ledger_histories["funding"], fill_history)):
                try:
                    from bot.copy_trader_reconciliation import (
                        build_hyperliquid_reconciliation_audit_payload,
                        build_hyperliquid_reconciliation_report,
                        build_hyperliquid_vault_reconciliation_coverage,
                    )

                    report = build_hyperliquid_reconciliation_report(
                        portfolio_history=portfolio_history,
                        non_funding_history=ledger_histories["non_funding_ledger"],
                        funding_history=ledger_histories["funding"],
                        fills_history=fill_history,
                        account_family=family if family_snapshot_id is not None else None,
                    )
                    vault_coverage = build_hyperliquid_vault_reconciliation_coverage(
                        non_funding_history=ledger_histories["non_funding_ledger"],
                        vault_discovery=vault_discovery,
                        account=account,
                    )
                    payload = build_hyperliquid_reconciliation_audit_payload(
                        report,
                        source_snapshot_refs=refs,
                        generated_at=datetime.now(UTC),
                        vault_coverage=vault_coverage,
                    )
                    audit_run_id = await store.save_hyperliquid_reconciliation_run(payload)
                    coverage_flags = list(report.flags)
                    result["audit_runs_saved"] += 1
                except Exception as exc:
                    result["audit_failures"] += 1
                    cycle_errors.append({
                        "scope": f"reconciliation:{account}",
                        "code": type(exc).__name__,
                    })
                    logger.warning("Hyperliquid reconciliation audit failed for %s: %s", account, exc)
            else:
                result["audit_failures"] += 1
                cycle_errors.append({
                    "scope": f"reconciliation:{account}",
                    "code": "all_report_sources_failed",
                })
                logger.warning(
                    "Hyperliquid reconciliation audit skipped for %s: all report source fetches failed",
                    account,
                )
            account_status = (
                "completed"
                if audit_run_id is not None and all(value is not None for value in refs.values())
                else "partial"
            )
            cycle_accounts.append({
                "account": account,
                "status": account_status,
                "source_snapshot_refs": refs,
                "source_status": source_status,
                "audit_run_id": audit_run_id,
                "coverage_flags": coverage_flags,
            })

        cycle_status = (
            "failed" if not cycle_accounts
            else "completed" if not cycle_errors and all(
                item["status"] in {"completed", "skipped_duplicate"}
                for item in cycle_accounts
            )
            else "partial"
        )
        await store.finish_hyperliquid_collection_cycle(
            cycle_id, status=cycle_status, finished_at=datetime.now(UTC),
            cycle_payload={
                "schema_version": "1",
                "accounts": cycle_accounts,
                "errors": cycle_errors,
                "summary": {
                    key: result[key] - counters_before[key] for key in counters_before
                },
            },
        )
    return result

async def _heartbeat_keepalive() -> None:
    """Keep process liveness visible between scheduled collection cycles."""
    while True:
        store = MarketStore()
        try:
            if store.is_sqlite:
                await store.initialize()
            else:
                await store.check_ready()
            record = await store.get_service_heartbeat("hyperliquid_collector")
            if record is not None:
                await store.update_service_heartbeat(
                    "hyperliquid_collector",
                    record.status,
                    last_error=record.last_error,
                )
        except Exception:
            logger.exception("Hyperliquid heartbeat refresh failed")
        finally:
            await store.close()
        await asyncio.sleep(30)


async def run_collection() -> dict[str, int]:
    accounts = parse_configured_accounts()
    if not accounts:
        logger.info("Hyperliquid collector idle: HYPERLIQUID_ACCOUNTS is not configured")
        return {
            "roots": 0, "accounts_discovered": 0, "accounts_collected": 0,
            "family_snapshots_saved": 0, "fill_ingestions_saved": 0,
            "funding_ingestions_saved": 0, "non_funding_ledger_ingestions_saved": 0, "portfolio_ingestions_saved": 0,
            "vault_ingestions_saved": 0, "audit_runs_saved": 0, "audit_failures": 0,
            "source_failures": 0, "accounts_skipped_by_family_cap": 0,
        }
    lookback = _bounded_int(os.getenv("HYPERLIQUID_LOOKBACK_DAYS", "365"),
                            name="HYPERLIQUID_LOOKBACK_DAYS", minimum=1, maximum=3650)
    pages = _bounded_int(os.getenv("HYPERLIQUID_MAX_PAGES", "8"),
                         name="HYPERLIQUID_MAX_PAGES", minimum=1, maximum=20)
    store = MarketStore()
    try:
        if store.is_sqlite:
            await store.initialize()
        else:
            await store.check_ready()
        await store.update_service_heartbeat(
            "hyperliquid_collector", "starting", started=True
        )
        try:
            async with httpx.AsyncClient(timeout=15.0) as http_client:
                client = RateLimitedHyperliquidClient(client=http_client)
                result = await collect_hyperliquid_once(
                    store, client, accounts=accounts, lookback_days=lookback, max_pages=pages
                )
            degraded = result["source_failures"] > 0 or result["audit_failures"] > 0
            await store.update_service_heartbeat(
                "hyperliquid_collector",
                "degraded" if degraded else "healthy",
                last_error=(
                    f'{result["source_failures"]} source failures; '
                    f'{result["audit_failures"]} audit failures'
                ) if degraded else None,
                mark_success=not degraded,
            )
            return result
        except Exception as exc:
            await store.update_service_heartbeat(
                "hyperliquid_collector",
                "degraded",
                last_error=f"{type(exc).__name__}: {exc}",
            )
            raise
    finally:
        await store.close()


def main() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    interval = _bounded_int(
        os.getenv("HYPERLIQUID_REFRESH_INTERVAL_SECONDS", "21600"),
        name="HYPERLIQUID_REFRESH_INTERVAL_SECONDS", minimum=900, maximum=86400,
    )
    async def loop() -> None:
        heartbeat_task = (
            asyncio.create_task(_heartbeat_keepalive())
            if os.getenv("HYPERLIQUID_ACCOUNTS", "").strip()
            else None
        )
        try:
            while True:
                try:
                    logger.info("Hyperliquid collection result: %s", await run_collection())
                except Exception:
                    logger.exception("Hyperliquid scheduled collection failed")
                await asyncio.sleep(interval)
        finally:
            if heartbeat_task is not None:
                heartbeat_task.cancel()
                try:
                    await heartbeat_task
                except asyncio.CancelledError:
                    pass
    asyncio.run(loop())


if __name__ == "__main__":
    main()
