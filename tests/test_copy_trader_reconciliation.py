from datetime import UTC, datetime
from decimal import Decimal

import pytest

from bot.copy_trader_reconciliation import (
    build_hyperliquid_reconciliation_report,
    build_hyperliquid_reconciliation_audit_payload,
    hyperliquid_accounting_semantics,
    build_hyperliquid_vault_reconciliation_coverage,
    classify_hyperliquid_ledger_update,
)
from bot.providers.hyperliquid import (
    HyperliquidAccountFamily,
    HyperliquidFill,
    HyperliquidFillHistory,
    HyperliquidLedgerHistory,
    HyperliquidLedgerUpdate,
    HyperliquidPortfolioHistory,
    HyperliquidPortfolioPoint,
    HyperliquidSubAccount,
    HyperliquidUserVaultEquities,
    HyperliquidUserVaultPosition,
    HyperliquidVaultDetails,
    HyperliquidVaultDiscovery,
)


ACCOUNT = "0x" + "1" * 40
OTHER_ACCOUNT = "0x" + "2" * 40
NOW = datetime(2026, 12, 17, tzinfo=UTC)


def _update(event_id: str, delta: dict, event_type: str | None = None) -> HyperliquidLedgerUpdate:
    return HyperliquidLedgerUpdate(
        venue="hyperliquid",
        account=ACCOUNT,
        event_id=event_id,
        timestamp=NOW,
        event_type=event_type or str(delta.get("type", "unknown")),
        delta=delta,
        raw_payload={"time": 1797465600000, "hash": f"0x{event_id}", "delta": delta},
        transaction_hash=f"0x{event_id}",
        source="hyperliquid_info_user_non_funding_ledger_updates",
    )


@pytest.mark.parametrize(
    ("delta", "category", "role"),
    [
        ({"type": "deposit", "usdc": "100"}, "external_cashflow_candidate", "inflow_candidate"),
        ({"type": "withdraw", "usdc": "20", "fee": "1"}, "external_cashflow_candidate", "outflow_candidate"),
        (
            {"type": "internalTransfer", "usdc": "30", "fee": "0.1", "user": ACCOUNT, "destination": OTHER_ACCOUNT},
            "transfer_scope_unresolved", "unresolved",
        ),
        (
            {"type": "subAccountTransfer", "usdc": "15", "user": ACCOUNT, "destination": OTHER_ACCOUNT},
            "transfer_scope_unresolved", "unresolved",
        ),
        (
            {"type": "spotTransfer", "amount": "2", "usdcValue": "10", "fee": "0.01", "user": ACCOUNT, "destination": OTHER_ACCOUNT},
            "transfer_scope_unresolved", "unresolved",
        ),
        (
            {"type": "accountClassTransfer", "usdc": "12", "toPerp": True},
            "internal_account_class_transfer", "internal",
        ),
        ({"type": "liquidation", "accountValue": "50"}, "liquidation_event", "not_cashflow"),
        ({"type": "vaultDeposit", "vault": OTHER_ACCOUNT, "usdc": "10"}, "vault_flow_unresolved", "unresolved"),
        (
            {"type": "vaultWithdraw", "vault": OTHER_ACCOUNT, "requestedUsd": "10", "commission": "1", "closingCost": "0.1", "basis": "8", "netWithdrawnUsd": "8.9"},
            "vault_flow_unresolved", "unresolved",
        ),
        ({"type": "vaultLeaderCommission", "user": ACCOUNT, "usdc": "2"}, "income_candidate", "income"),
        ({"type": "rewardsClaim", "amount": "0.5"}, "income_candidate", "income"),
        ({"type": "spotGenesis", "token": "PURR", "amount": "10"}, "initial_balance_unresolved", "unresolved"),
        ({"type": "futureNewType", "value": "1"}, "unresolved", "unresolved"),
    ],
)
def test_hyperliquid_ledger_event_classification_is_conservative(delta, category, role):
    result = classify_hyperliquid_ledger_update(_update("abc", delta))
    assert result.category == category
    assert result.cashflow_role == role
    assert result.verified_external_cashflow is False
    assert result.raw_delta == delta


def test_hyperliquid_ledger_classification_flags_invalid_amount_and_type_mismatch():
    invalid = classify_hyperliquid_ledger_update(
        _update("bad", {"type": "deposit", "usdc": True})
    )
    assert invalid.category == "external_cashflow_candidate"
    assert "invalid_usdc" in invalid.issues
    assert invalid.amount_fields == {}

    mismatch = classify_hyperliquid_ledger_update(
        _update("mismatch", {"type": "withdraw", "usdc": "10", "fee": "0"}, "deposit")
    )
    assert mismatch.category == "unresolved"
    assert "event_type_mismatch" in mismatch.issues

    missing_type = classify_hyperliquid_ledger_update(
        _update("missing-type", {"usdc": "10"}, "deposit")
    )
    assert missing_type.category == "unresolved"
    assert "missing_or_invalid_delta_type" in missing_type.issues


def _portfolio() -> HyperliquidPortfolioHistory:
    return HyperliquidPortfolioHistory(
        account=ACCOUNT,
        observed_at=NOW,
        points=(
            HyperliquidPortfolioPoint(
                window="allTime", metric="account_value",
                timestamp=datetime(2026, 12, 15, tzinfo=UTC),
                value=Decimal("1000"),
                raw_payload={"timestamp_ms": 1797292800000, "value": "1000"},
            ),
            HyperliquidPortfolioPoint(
                window="allTime", metric="account_value",
                timestamp=datetime(2026, 12, 17, tzinfo=UTC),
                value=Decimal("1010"),
                raw_payload={"timestamp_ms": 1797465600000, "value": "1010"},
            ),
        ),
        windows=(),
        source="hyperliquid_info_portfolio",
        completeness="partial_until_transfers_funding_fills_and_equity_are_reconciled",
        ranking_eligible=False,
    )


def test_reconciliation_report_reports_coverage_not_verified_return():
    non_funding = HyperliquidLedgerHistory(
        events=(
            _update("deposit", {"type": "deposit", "usdc": "100"}),
            _update("withdraw", {"type": "withdraw", "usdc": "20", "fee": "1"}),
            _update(
                "internal",
                {"type": "internalTransfer", "usdc": "30", "fee": "0", "user": ACCOUNT, "destination": OTHER_ACCOUNT},
            ),
            _update("unknown", {"type": "newEvent", "value": "1"}),
        ),
        start_time_ms=1, end_time_ms=1797465600000, pages_fetched=1,
        complete=True, possible_truncation=False,
        source="userNonFundingLedgerUpdates", account=ACCOUNT,
    )
    funding = HyperliquidLedgerHistory(
        events=(_update("funding", {"type": "funding", "usdc": "-5"}, "funding"),),
        start_time_ms=1, end_time_ms=1797465600000, pages_fetched=1,
        complete=True, possible_truncation=False,
        source="userFunding", account=ACCOUNT,
    )
    fill = HyperliquidFill(
        venue="hyperliquid", account=ACCOUNT, event_id="fill-1",
        timestamp=NOW, symbol="BTC", side="buy", direction="Open Long",
        quantity=Decimal("1"), price=Decimal("10"), closed_pnl=Decimal("2"),
        fee=Decimal("0.1"), fee_token="USDC", transaction_hash="0xfill",
        raw_payload={"tid": "fill-1"},
        source="hyperliquid_info_user_fills_by_time",
    )
    fills = HyperliquidFillHistory(
        fills=(fill,), start_time_ms=1, end_time_ms=1797465600000,
        pages_fetched=1, pagination_complete=False, possible_truncation=True,
        api_history_limit=10000, history_cap_may_apply=True,
        estimated_request_weight=960, request_weight_budget=1000,
        history_cap_reached=False, source="userFillsByTime",
        stop_reason="request_weight_budget", account=ACCOUNT,
    )

    report = build_hyperliquid_reconciliation_report(
        portfolio_history=_portfolio(),
        non_funding_history=non_funding,
        funding_history=funding,
        fills_history=fills,
    )
    assert report.account_value_observations == 2
    assert report.observed_account_value_change == Decimal("10")
    assert report.candidate_external_inflow_usdc == Decimal("100")
    assert report.candidate_external_outflow_usdc == Decimal("20")
    assert report.candidate_net_external_flow_usdc is None
    assert report.internal_transfer_events == 1
    assert report.internal_transfer_scope_unresolved_events == 1
    assert report.account_family_scope_verified is False
    assert report.unresolved_ledger_events == 2
    assert report.funding_net_usdc == Decimal("-5")
    assert report.fills_closed_pnl_observed_sum == Decimal("2")
    assert report.fills_fee_observed_sum == Decimal("0.1")
    assert report.fills_history_cap_may_apply is True
    assert report.verified_return_available is False
    assert report.ranking_eligible is False
    assert "account_value_change_is_not_return" in report.flags
    assert "portfolio_graph_sampling_is_not_precise_accounting" in report.flags
    assert "account_value_includes_unrealized_pnl_and_vault_balances" in report.flags
    assert "funding_and_trading_fees_already_affect_account_balance" in report.flags
    assert "closed_pnl_may_already_include_closing_fill_fee" in report.flags
    assert "avoid_double_counting_funding_or_fees" in report.flags
    assert "internal_transfer_scope_not_verified" in report.flags
    assert "unresolved_non_funding_ledger_events" in report.flags


def test_reconciliation_report_rejects_mixed_account_histories():
    fills = HyperliquidFillHistory(
        fills=(), start_time_ms=1, end_time_ms=2, pages_fetched=0,
        pagination_complete=True, possible_truncation=False,
        api_history_limit=10000, history_cap_may_apply=True,
        estimated_request_weight=0, request_weight_budget=1000,
        history_cap_reached=False, source="userFillsByTime",
        stop_reason=None, account=OTHER_ACCOUNT,
    )
    with pytest.raises(ValueError, match="different accounts"):
        build_hyperliquid_reconciliation_report(
            portfolio_history=_portfolio(),
            non_funding_history=None,
            funding_history=None,
            fills_history=fills,
        )


def test_reconciliation_report_withholds_totals_from_incomplete_histories():
    non_funding = HyperliquidLedgerHistory(
        events=(_update("deposit", {"type": "deposit", "usdc": "100"}),),
        start_time_ms=1, end_time_ms=1797465600000, pages_fetched=1,
        complete=False, possible_truncation=True,
        source="userNonFundingLedgerUpdates", stop_reason="max_pages", account=ACCOUNT,
    )
    funding = HyperliquidLedgerHistory(
        events=(_update("funding", {"type": "funding", "usdc": "-5"}, "funding"),),
        start_time_ms=1, end_time_ms=1797465600000, pages_fetched=1,
        complete=False, possible_truncation=True,
        source="userFunding", stop_reason="max_pages", account=ACCOUNT,
    )
    report = build_hyperliquid_reconciliation_report(
        portfolio_history=_portfolio(),
        non_funding_history=non_funding,
        funding_history=funding,
        fills_history=None,
    )
    assert report.candidate_external_inflow_usdc == Decimal("100")
    assert report.candidate_net_external_flow_usdc is None
    assert report.funding_net_usdc is None
    assert report.non_funding_history_complete is False
    assert report.funding_history_complete is False
    assert "non_funding_ledger_history_incomplete" in report.flags
    assert "funding_history_incomplete" in report.flags


def _verified_family() -> HyperliquidAccountFamily:
    raw_subaccount = {
        "name": "sub", "subAccountUser": OTHER_ACCOUNT, "master": ACCOUNT,
        "clearinghouseState": {}, "spotState": {},
    }
    return HyperliquidAccountFamily(
        requested_account=ACCOUNT,
        role="user",
        master_account=ACCOUNT,
        members=(ACCOUNT, OTHER_ACCOUNT),
        subaccounts=(HyperliquidSubAccount(
            address=OTHER_ACCOUNT, master=ACCOUNT, name="sub",
            clearinghouse_state={}, spot_state={}, raw_payload=raw_subaccount,
        ),),
        scope_verified=True,
        observed_at=NOW,
        source="userRole+subAccounts",
        completeness="master_and_all_reported_subaccounts_observed",
        raw_role_payload={"role": "user"},
        raw_subaccounts_payload=(raw_subaccount,),
    )


def test_internal_transfer_is_confirmed_only_when_both_addresses_are_in_verified_family():
    update = _update(
        "internal-family",
        {"type": "internalTransfer", "usdc": "30", "fee": "0", "user": ACCOUNT, "destination": OTHER_ACCOUNT},
    )
    unresolved = classify_hyperliquid_ledger_update(update)
    assert unresolved.category == "transfer_scope_unresolved"

    confirmed = classify_hyperliquid_ledger_update(update, _verified_family())
    assert confirmed.category == "internal_transfer_confirmed"
    assert confirmed.cashflow_role == "internal"
    assert confirmed.verified_external_cashflow is False


def test_reconciliation_can_exclude_verified_internal_transfers_from_candidate_external_flow():
    non_funding = HyperliquidLedgerHistory(
        events=(
            _update("deposit", {"type": "deposit", "usdc": "100"}),
            _update("withdraw", {"type": "withdraw", "usdc": "20", "fee": "1"}),
            _update(
                "internal",
                {"type": "internalTransfer", "usdc": "30", "fee": "0", "user": ACCOUNT, "destination": OTHER_ACCOUNT},
            ),
        ),
        start_time_ms=1, end_time_ms=1797465600000, pages_fetched=1,
        complete=True, possible_truncation=False,
        source="userNonFundingLedgerUpdates", account=ACCOUNT,
    )
    report = build_hyperliquid_reconciliation_report(
        portfolio_history=_portfolio(),
        non_funding_history=non_funding,
        funding_history=HyperliquidLedgerHistory(
            events=(), start_time_ms=1, end_time_ms=1797465600000,
            pages_fetched=1, complete=True, possible_truncation=False,
            source="userFunding", account=ACCOUNT,
        ),
        fills_history=None,
        account_family=_verified_family(),
    )
    assert report.account_family_scope_verified is True
    assert report.internal_transfer_events == 1
    assert report.internal_transfer_scope_unresolved_events == 0
    assert report.candidate_net_external_flow_usdc == Decimal("80")
    assert report.verified_return_available is False
    assert "internal_transfer_scope_not_verified" not in report.flags


def _vault_discovery() -> HyperliquidVaultDiscovery:
    vault = "0x" + "3" * 40
    observed_at = NOW
    position = HyperliquidUserVaultPosition(
        account=ACCOUNT, vault_address=vault, equity=Decimal("123.45"),
        observed_at=observed_at,
        raw_payload={"vaultAddress": vault, "equity": "123.45"},
    )
    equities = HyperliquidUserVaultEquities(
        account=ACCOUNT, positions=(position,), observed_at=observed_at,
        source="hyperliquid_info_user_vault_equities",
        completeness="point_in_time_equity_snapshot_not_historical_return",
    )
    detail = HyperliquidVaultDetails(
        vault_address=vault, leader=OTHER_ACCOUNT, name="Vault",
        description="", user=ACCOUNT, apr=Decimal("0.1"),
        leader_fraction=Decimal("0.05"), leader_commission=Decimal("0.1"),
        max_distributable=Decimal("100"), max_withdrawable=Decimal("90"),
        is_closed=False, allow_deposits=True, always_close_on_withdraw=False,
        follower_state={"vaultEquity": "123.45"}, relationship=None,
        portfolio=(), followers=(), observed_at=observed_at,
        raw_payload={"vaultAddress": vault, "leader": OTHER_ACCOUNT, "name": "Vault"},
    )
    return HyperliquidVaultDiscovery(
        account=ACCOUNT, equities=equities, details=(detail,),
        details_complete=True, stop_reason=None, observed_at=observed_at,
    )


def test_vault_reconciliation_coverage_separates_current_equity_from_ledger_events():
    vault = "0x" + "3" * 40
    other_vault = "0x" + "5" * 40
    history = HyperliquidLedgerHistory(
        events=(
            _update("vault-deposit", {"type": "vaultDeposit", "vault": vault, "usdc": "100"}),
            _update("vault-withdraw", {
                "type": "vaultWithdraw", "vault": other_vault, "user": ACCOUNT,
                "requestedUsd": "50", "commission": "1", "closingCost": "0.1",
                "basis": "40", "netWithdrawnUsd": "48.9",
            }),
            _update("vault-commission", {
                "type": "vaultLeaderCommission", "user": ACCOUNT, "usdc": "2",
            }),
        ),
        start_time_ms=1, end_time_ms=1797465600000, pages_fetched=1,
        complete=True, possible_truncation=False,
        source="userNonFundingLedgerUpdates", account=ACCOUNT,
    )
    coverage = build_hyperliquid_vault_reconciliation_coverage(
        non_funding_history=history,
        vault_discovery=_vault_discovery(),
    )
    assert coverage.current_vault_position_count == 1
    assert coverage.current_vault_equity_total == Decimal("123.45")
    assert coverage.vault_details_count == 1
    assert coverage.vault_details_user_match_count == 1
    assert coverage.vault_details_complete is True
    assert coverage.vault_event_count == 3
    assert coverage.vault_events_with_current_position == 1
    assert coverage.vault_events_without_current_position == 2
    assert coverage.vault_event_type_counts == {
        "vaultDeposit": 1, "vaultWithdraw": 1, "vaultLeaderCommission": 1,
    }
    assert coverage.vault_events_reconciled is False
    assert coverage.verified_return_available is False
    assert coverage.ranking_eligible is False
    assert "current_position_match_is_not_historical_proof" in coverage.flags
    assert "vault_event_amounts_not_reconciled_to_equity_movements" in coverage.flags


def test_vault_reconciliation_coverage_requires_matching_account_and_sources():
    with pytest.raises(ValueError, match="exactly one Hyperliquid account"):
        build_hyperliquid_vault_reconciliation_coverage(
            non_funding_history=None, vault_discovery=None,
        )

    with pytest.raises(ValueError, match="different|exactly one"):
        build_hyperliquid_vault_reconciliation_coverage(
            non_funding_history=HyperliquidLedgerHistory(
                events=(), start_time_ms=1, end_time_ms=2, pages_fetched=0,
                complete=False, possible_truncation=True,
                source="userNonFundingLedgerUpdates", account=OTHER_ACCOUNT,
            ),
            vault_discovery=_vault_discovery(),
        )

    coverage = build_hyperliquid_vault_reconciliation_coverage(
        non_funding_history=None, vault_discovery=_vault_discovery(),
    )
    assert coverage.non_funding_history_complete is False
    assert "missing_non_funding_ledger_history" in coverage.flags
    assert coverage.verified_return_available is False

def test_reconciliation_audit_payload_binds_exact_sources_and_never_promotes_return():
    report = build_hyperliquid_reconciliation_report(
        portfolio_history=_portfolio(),
        non_funding_history=None,
        funding_history=None,
        fills_history=None,
    )
    refs = {
        "account_family": 11,
        "fills": 12,
        "funding": 13,
        "non_funding_ledger": 14,
        "portfolio": 15,
        "vault_discovery": 16,
    }
    vault_coverage = build_hyperliquid_vault_reconciliation_coverage(
        non_funding_history=None,
        vault_discovery=_vault_discovery(),
        account=ACCOUNT,
    )
    payload = build_hyperliquid_reconciliation_audit_payload(
        report, source_snapshot_refs=refs, generated_at=NOW,
        vault_coverage=vault_coverage,
    )
    assert payload["source_snapshot_refs"] == refs
    assert payload["vault_coverage"]["account"] == ACCOUNT
    assert payload["vault_coverage"]["current_vault_equity_total"] == "123.45"
    assert payload["vault_coverage"]["vault_events_reconciled"] is False
    assert payload["vault_coverage"]["verified_return_available"] is False
    assert payload["vault_coverage"]["ranking_eligible"] is False
    assert payload["account"] == ACCOUNT
    assert payload["classification"] == "coverage_only_unverified"
    assert payload["verified_return_available"] is False
    assert payload["ranking_eligible"] is False
    assert payload["report"]["verified_return_available"] is False
    assert payload["report"]["ranking_eligible"] is False
    assert payload["report"]["account_value_start"] == "1000"
    assert payload["report"]["accounting_semantics"] == hyperliquid_accounting_semantics()
    assert payload["report"]["accounting_semantics"]["portfolio_graph_precise_accounting"] is False
    assert payload["report"]["accounting_semantics"]["verified_return_available"] is False
    assert "missing_non_funding_ledger_history" in payload["report"]["flags"]


@pytest.mark.parametrize(
    "refs",
    [
        {},
        {"account_family": True, "fills": 12, "funding": 13, "non_funding_ledger": 14, "portfolio": 15, "vault_discovery": 16},
        {"account_family": 11, "fills": 12, "funding": 13, "non_funding_ledger": 14, "portfolio": 15, "vault_discovery": 0},
    ],
)
def test_reconciliation_audit_payload_rejects_invalid_source_refs(refs):
    report = build_hyperliquid_reconciliation_report(
        portfolio_history=_portfolio(),
        non_funding_history=None,
        funding_history=None,
        fills_history=None,
    )
    with pytest.raises(ValueError):
        build_hyperliquid_reconciliation_audit_payload(
            report, source_snapshot_refs=refs, generated_at=NOW
        )


def test_reconciliation_audit_payload_requires_timezone_aware_generated_at():
    report = build_hyperliquid_reconciliation_report(
        portfolio_history=_portfolio(),
        non_funding_history=None,
        funding_history=None,
        fills_history=None,
    )
    with pytest.raises(ValueError, match="timezone-aware"):
        build_hyperliquid_reconciliation_audit_payload(
            report,
            source_snapshot_refs={
                "account_family": None, "fills": None, "funding": None,
                "non_funding_ledger": None, "portfolio": 15, "vault_discovery": None,
            },
            generated_at=datetime(2026, 12, 17),
        )


def test_hyperliquid_accounting_semantics_prevent_double_counting_and_verified_return_claims():
    semantics = hyperliquid_accounting_semantics()
    assert semantics["semantics_source"] == "official_hyperliquid_documentation"
    assert len(semantics["source_urls"]) == 4
    assert semantics["portfolio_pnl_definition"] == "account_value + deposits - withdrawals"
    assert semantics["portfolio_graph_sampling"] == "every_15_minutes_and_on_deposits_withdrawals"
    assert semantics["portfolio_graph_precise_accounting"] is False
    assert semantics["account_value_includes_unrealized_pnl"] is True
    assert semantics["account_value_includes_vault_balances"] is True
    assert semantics["funding_payments_post_to_account_balance"] is True
    assert semantics["closing_fill_closed_pnl_includes_fee"] is True
    assert semantics["opening_fill_closed_pnl_is_fee_only"] is True
    assert semantics["add_funding_separately_to_account_value_change"] is False
    assert semantics["add_fill_fees_separately_to_closed_pnl_or_account_value_change"] is False
    assert semantics["verified_return_available"] is False
    assert semantics["ranking_eligible"] is False
