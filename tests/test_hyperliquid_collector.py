from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from bot.providers.hyperliquid import HyperliquidUserVaultEquities, HyperliquidVaultDiscovery
from bot.hyperliquid_collector import (
    collect_hyperliquid_once,
    parse_configured_accounts,
    run_collection,
)

ROOT = "0x" + "1" * 40
SUB = "0x" + "2" * 40
VAULT = "0x" + "3" * 40


class FakeClient:
    def __init__(self):
        self.calls = []
        self.family = SimpleNamespace(members=(ROOT, SUB))

    async def get_user_account_family(self, address):
        self.calls.append(("family", address))
        return self.family

    async def get_user_fills_by_time_paginated(self, address, **kwargs):
        self.calls.append(("fills", address))
        return SimpleNamespace(account=address, pagination_complete=False)

    async def get_user_funding_history_paginated(self, address, **kwargs):
        self.calls.append(("funding", address))
        return SimpleNamespace(account=address, complete=False)

    async def get_user_non_funding_ledger_updates_paginated(self, address, **kwargs):
        self.calls.append(("ledger", address))
        return SimpleNamespace(account=address, complete=True, events=())

    async def get_user_portfolio_history(self, address):
        self.calls.append(("portfolio", address))
        return SimpleNamespace(account=address)

    async def get_user_vault_discovery(self, address, **kwargs):
        self.calls.append(("vaults", address))
        observed_at = datetime.now(UTC)
        equities = HyperliquidUserVaultEquities(
            account=address,
            positions=(),
            observed_at=observed_at,
            source="hyperliquid_info_user_vault_equities",
            completeness="point_in_time_equity_snapshot_not_historical_return",
        )
        return HyperliquidVaultDiscovery(
            account=address,
            equities=equities,
            details=(),
            details_complete=True,
            stop_reason=None,
            observed_at=observed_at,
        )


class FakeStore:
    def __init__(self):
        self.calls = []

    async def save_hyperliquid_account_family(self, family):
        self.calls.append(("family", family))
        return 1

    async def save_hyperliquid_collection_source_snapshot(self, account, source_key, source):
        self.calls.append(("source_snapshot", account, source_key, source))
        return {
            "account_family": 1, "fills": 2, "funding": 3,
            "non_funding_ledger": 4, "portfolio": 5, "vault_discovery": 6,
        }[source_key] + (0 if account == ROOT else 10)

    async def save_hyperliquid_reconciliation_run(self, payload):
        self.calls.append(("audit", payload))
        return len([call for call in self.calls if call[0] == "audit"])

    async def begin_hyperliquid_collection_cycle(self, cycle_id, root_account, *, started_at):
        self.calls.append(("cycle_begin", cycle_id, root_account, started_at))
        return cycle_id

    async def finish_hyperliquid_collection_cycle(
        self, cycle_id, *, status, finished_at, cycle_payload
    ):
        self.calls.append(("cycle_finish", cycle_id, status, finished_at, cycle_payload))
        return cycle_id

    async def save_hyperliquid_fill_history(self, account, history, *, return_ingestion_id=False):
        self.calls.append(("fills", account, history, return_ingestion_id))
        return 101 if return_ingestion_id else 1

    async def save_hyperliquid_ledger_page(
        self, account, history, *, complete, return_ingestion_id=False
    ):
        self.calls.append(("ledger", account, complete, history, return_ingestion_id))
        return (201 if history.account == ROOT else 202) if return_ingestion_id else 1

    async def save_hyperliquid_portfolio_history(self, history, *, return_ingestion_id=False):
        self.calls.append(("portfolio", history, return_ingestion_id))
        return 301 if return_ingestion_id else 1

    async def save_hyperliquid_vault_discovery(self, discovery):
        self.calls.append(("vaults", discovery))
        return {"equities": 0, "details": 0, "ingestion_id": 401}


def test_parse_configured_accounts_normalizes_and_rejects_duplicates():
    assert parse_configured_accounts(f" {ROOT[:2]}{ROOT[2:].upper()}, {SUB} ") == (ROOT, SUB)
    with pytest.raises(ValueError, match="duplicate"):
        parse_configured_accounts(f"{ROOT},{ROOT[:2]}{ROOT[2:].upper()}")
    with pytest.raises(ValueError):
        parse_configured_accounts("0x1234")


@pytest.mark.asyncio
async def test_collector_fetches_and_persists_each_source_for_explicit_family():
    client, store = FakeClient(), FakeStore()
    result = await collect_hyperliquid_once(
        store, client, accounts=(ROOT,), lookback_days=30, max_pages=2,
        now=datetime(2026, 12, 18, tzinfo=UTC),
    )
    assert result["roots"] == 1
    assert result["accounts_discovered"] == 2
    assert result["accounts_collected"] == 2
    assert result["family_snapshots_saved"] == 2
    assert result["fill_ingestions_saved"] == 2
    assert result["funding_ingestions_saved"] == 2
    assert result["non_funding_ledger_ingestions_saved"] == 2
    assert result["portfolio_ingestions_saved"] == 2
    assert result["vault_ingestions_saved"] == 2
    assert result["source_failures"] == 0
    # Fake histories are deliberately insufficient for a full report; the
    # collector must surface the audit failure rather than fabricate an audit.
    assert result["audit_failures"] == 2
    assert result["audit_runs_saved"] == 0
    cycle_finishes = [call for call in store.calls if call[0] == "cycle_finish"]
    assert len(cycle_finishes) == 1
    assert cycle_finishes[0][2] == "partial"
    assert len(cycle_finishes[0][4]["accounts"]) == 2
    assert all(item["status"] == "partial" for item in cycle_finishes[0][4]["accounts"])
    source_snapshots = [call for call in store.calls if call[0] == "source_snapshot"]
    assert len(source_snapshots) == 12
    assert {call[2] for call in source_snapshots} == {
        "account_family", "fills", "funding", "non_funding_ledger",
        "portfolio", "vault_discovery",
    }
    assert ("fills", ROOT) in client.calls and ("fills", SUB) in client.calls
    assert any(c[0] == "fills" and c[1] == ROOT for c in store.calls)
    assert any(c[0] == "ledger" and c[1] == ROOT for c in store.calls)
    assert all(not getattr(c[2], "ranking_eligible", False) for c in store.calls if c[0] == "fills")


@pytest.mark.asyncio
async def test_collector_never_expands_scope_when_family_discovery_fails():
    class BrokenFamily(FakeClient):
        async def get_user_account_family(self, address):
            raise RuntimeError("scope unavailable")

    client, store = BrokenFamily(), FakeStore()
    result = await collect_hyperliquid_once(store, client, accounts=(ROOT,))
    assert result["source_failures"] == 1
    assert result["accounts_collected"] == 0
    assert len(client.calls) == 0
    cycle_finishes = [call for call in store.calls if call[0] == "cycle_finish"]
    assert len(cycle_finishes) == 1
    assert cycle_finishes[0][2] == "failed"
    assert cycle_finishes[0][4]["errors"][0]["code"] == "RuntimeError"


@pytest.mark.asyncio
async def test_collector_family_cap_is_explicitly_reported():
    client, store = FakeClient(), FakeStore()
    client.family = SimpleNamespace(members=(ROOT, SUB, VAULT))
    result = await collect_hyperliquid_once(
        store, client, accounts=(ROOT,), max_family_accounts=2
    )
    assert result["accounts_discovered"] == 3
    assert result["accounts_collected"] == 2
    assert result["accounts_skipped_by_family_cap"] == 1


@pytest.mark.asyncio
async def test_collector_rejects_naive_clock_and_bool_limits():
    client, store = FakeClient(), FakeStore()
    with pytest.raises(ValueError, match="timezone-aware"):
        await collect_hyperliquid_once(
            store, client, accounts=(ROOT,), now=datetime(2026, 12, 18)
        )
    with pytest.raises(ValueError):
        await collect_hyperliquid_once(store, client, accounts=(ROOT,), max_pages=True)

@pytest.mark.asyncio
async def test_overlapping_explicit_roots_do_not_collect_same_family_member_twice():
    class OverlappingFamilies(FakeClient):
        async def get_user_account_family(self, address):
            self.calls.append(("family", address))
            return SimpleNamespace(members=(ROOT, SUB) if address == ROOT else (SUB,))

    client, store = OverlappingFamilies(), FakeStore()
    result = await collect_hyperliquid_once(
        store, client, accounts=(ROOT, SUB)
    )
    assert result["roots"] == 2
    assert result["family_snapshots_saved"] == 2
    assert result["accounts_discovered"] == 3
    assert result["accounts_collected"] == 2
    assert result["fill_ingestions_saved"] == 2
    assert result["audit_failures"] == 2
    assert [call for call in client.calls if call[0] == "fills"] == [
        ("fills", ROOT), ("fills", SUB)
    ]


@pytest.mark.asyncio
async def test_collector_isolates_source_failure_and_continues_other_sources():
    class OneSourceFails(FakeClient):
        async def get_user_portfolio_history(self, address):
            self.calls.append(("portfolio", address))
            if address == ROOT:
                raise RuntimeError("portfolio endpoint unavailable")
            return SimpleNamespace(account=address)

    client, store = OneSourceFails(), FakeStore()
    result = await collect_hyperliquid_once(
        store, client, accounts=(ROOT,)
    )
    assert result["source_failures"] == 1
    assert result["fill_ingestions_saved"] == 2
    assert result["portfolio_ingestions_saved"] == 1
    assert result["vault_ingestions_saved"] == 2


@pytest.mark.asyncio
async def test_collector_audit_references_exact_immutable_source_snapshot_ids(monkeypatch):
    import bot.copy_trader_reconciliation as reconciliation

    from types import SimpleNamespace
    expected_report = SimpleNamespace(flags=())
    vault_accounts = []

    def build_report(**kwargs):
        assert kwargs["account_family"] is not None
        return expected_report

    def build_payload(report, *, source_snapshot_refs, generated_at, vault_coverage=None):
        assert report is expected_report
        assert generated_at.tzinfo is not None
        assert set(source_snapshot_refs) == {
            "account_family", "fills", "funding", "non_funding_ledger",
            "portfolio", "vault_discovery",
        }
        assert all(isinstance(value, int) and value > 0 for value in source_snapshot_refs.values())
        assert vault_coverage is not None
        assert vault_coverage.account in {ROOT, SUB}
        vault_accounts.append(vault_coverage.account)
        assert vault_coverage.verified_return_available is False
        return {"source_snapshot_refs": dict(source_snapshot_refs)}

    monkeypatch.setattr(
        reconciliation, "build_hyperliquid_reconciliation_report", build_report
    )
    monkeypatch.setattr(
        reconciliation, "build_hyperliquid_reconciliation_audit_payload", build_payload
    )

    client, store = FakeClient(), FakeStore()
    result = await collect_hyperliquid_once(store, client, accounts=(ROOT,))
    assert result["audit_runs_saved"] == 2
    assert set(vault_accounts) == {ROOT, SUB}
    assert result["audit_failures"] == 0
    cycle_finishes = [call for call in store.calls if call[0] == "cycle_finish"]
    assert len(cycle_finishes) == 1
    assert cycle_finishes[0][2] == "completed"
    assert all(item["status"] == "completed" for item in cycle_finishes[0][4]["accounts"])
    audits = [call[1] for call in store.calls if call[0] == "audit"]
    assert len(audits) == 2
    assert audits[0]["source_snapshot_refs"] == {
        "account_family": 1, "fills": 2, "funding": 3,
        "non_funding_ledger": 4, "portfolio": 5, "vault_discovery": 6,
    }
    assert audits[1]["source_snapshot_refs"] == {
        "account_family": 11, "fills": 12, "funding": 13,
        "non_funding_ledger": 14, "portfolio": 15, "vault_discovery": 16,
    }


@pytest.mark.asyncio
async def test_family_cap_never_excludes_explicit_root_when_provider_orders_it_later():
    class RootListedLast(FakeClient):
        async def get_user_account_family(self, address):
            self.calls.append(("family", address))
            return SimpleNamespace(members=(SUB, ROOT, VAULT))

    client, store = RootListedLast(), FakeStore()
    result = await collect_hyperliquid_once(
        store, client, accounts=(ROOT,), max_family_accounts=1
    )
    assert result["accounts_discovered"] == 3
    assert result["accounts_collected"] == 1
    assert result["accounts_skipped_by_family_cap"] == 2
    assert [call[1] for call in client.calls if call[0] == "fills"] == [ROOT]
    cycle = next(call for call in store.calls if call[0] == "cycle_finish")
    assert cycle[4]["accounts"][0]["account"] == ROOT
    assert cycle[2] == "partial"



@pytest.mark.asyncio
async def test_hyperliquid_run_collection_marks_partial_results_degraded(monkeypatch):
    class HeartbeatStore:
        is_sqlite = True

        def __init__(self):
            self.heartbeats = []

        async def initialize(self):
            return None

        async def update_service_heartbeat(self, service_name, status, **kwargs):
            self.heartbeats.append((service_name, status, kwargs))

        async def close(self):
            return None

    store = HeartbeatStore()
    monkeypatch.setenv("HYPERLIQUID_ACCOUNTS", ROOT)
    monkeypatch.setattr("bot.hyperliquid_collector.MarketStore", lambda: store)

    async def partial_result(*args, **kwargs):
        return {"source_failures": 1, "audit_failures": 2}

    monkeypatch.setattr("bot.hyperliquid_collector.collect_hyperliquid_once", partial_result)
    result = await run_collection()

    assert result["source_failures"] == 1
    assert [item[1] for item in store.heartbeats] == ["starting", "degraded"]
    assert store.heartbeats[-1][2]["mark_success"] is False
    assert "1 source failures" in store.heartbeats[-1][2]["last_error"]
