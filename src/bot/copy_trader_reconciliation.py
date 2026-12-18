"""Conservative Hyperliquid ledger classification and reconciliation coverage.

This module deliberately reports evidence and coverage only. It never labels a
candidate transfer as a verified external cash flow or computes a verified return.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from bot.providers.hyperliquid import (
    HyperliquidAccountFamily,
    HyperliquidFillHistory,
    HyperliquidLedgerHistory,
    HyperliquidLedgerUpdate,
    HyperliquidPortfolioHistory,
    HyperliquidVaultDiscovery,
)


@dataclass(frozen=True, slots=True)
class LedgerEventClassification:
    account: str
    event_id: str
    event_type: str
    category: str
    cashflow_role: str
    timestamp: datetime
    amount_fields: dict[str, Decimal]
    related_addresses: tuple[str, ...]
    token: str | None
    to_perp: bool | None
    issues: tuple[str, ...]
    verified_external_cashflow: bool
    source: str
    transaction_hash: str | None
    raw_delta: dict[str, Any]


@dataclass(frozen=True, slots=True)
class HyperliquidReconciliationReport:
    account: str
    as_of: datetime | None
    account_value_observations: int
    account_value_start: Decimal | None
    account_value_end: Decimal | None
    observed_account_value_change: Decimal | None
    candidate_external_inflow_usdc: Decimal | None
    candidate_external_outflow_usdc: Decimal | None
    candidate_net_external_flow_usdc: Decimal | None
    internal_transfer_events: int
    internal_transfer_scope_unresolved_events: int
    account_family_scope_verified: bool
    vault_events: int
    income_candidate_events: int
    liquidation_events: int
    unresolved_ledger_events: int
    funding_events: int
    funding_net_usdc: Decimal | None
    fills_count: int
    fills_closed_pnl_observed_sum: Decimal | None
    fills_fee_observed_sum: Decimal | None
    non_funding_history_complete: bool
    funding_history_complete: bool
    fills_pagination_complete: bool
    fills_history_cap_may_apply: bool
    fills_history_cap_reached: bool
    verified_return_available: bool
    ranking_eligible: bool
    flags: tuple[str, ...]




@dataclass(frozen=True, slots=True)
class HyperliquidVaultReconciliationCoverage:
    account: str
    current_vault_equity_observed_at: datetime | None
    current_vault_position_count: int
    current_vault_equity_total: Decimal | None
    vault_details_count: int
    vault_details_user_match_count: int
    vault_details_complete: bool
    non_funding_history_complete: bool
    vault_event_count: int
    vault_events_with_current_position: int
    vault_events_without_current_position: int
    vault_event_type_counts: dict[str, int]
    vault_events_reconciled: bool
    verified_return_available: bool
    ranking_eligible: bool
    flags: tuple[str, ...]


def hyperliquid_accounting_semantics() -> dict[str, Any]:
    """Return conservative accounting constraints from official Hyperliquid documentation."""
    return {
        "semantics_source": "official_hyperliquid_documentation",
        "source_urls": [
            "https://hyperliquid.gitbook.io/hyperliquid-docs/trading/portfolio-graphs",
            "https://hyperliquid.gitbook.io/hyperliquid-docs/trading/entry-price-and-pnl",
            "https://hyperliquid.gitbook.io/hyperliquid-docs/trading/funding",
            "https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint",
        ],
        "portfolio_pnl_definition": "account_value + deposits - withdrawals",
        "portfolio_graph_sampling": "every_15_minutes_and_on_deposits_withdrawals",
        "portfolio_graph_precise_accounting": False,
        "account_value_includes_unrealized_pnl": True,
        "account_value_includes_vault_balances": True,
        "funding_payments_post_to_account_balance": True,
        "closing_fill_closed_pnl_includes_fee": True,
        "opening_fill_closed_pnl_is_fee_only": True,
        "add_funding_separately_to_account_value_change": False,
        "add_fill_fees_separately_to_closed_pnl_or_account_value_change": False,
        "verified_return_available": False,
        "ranking_eligible": False,
    }


def _decimal_field(delta: dict[str, Any], name: str, issues: list[str], *, required: bool) -> Decimal | None:
    if name not in delta or delta[name] is None:
        if required:
            issues.append(f"missing_{name}")
        return None
    raw = delta[name]
    if isinstance(raw, bool):
        issues.append(f"invalid_{name}")
        return None
    try:
        value = Decimal(str(raw))
    except (InvalidOperation, TypeError, ValueError):
        issues.append(f"invalid_{name}")
        return None
    if not value.is_finite():
        issues.append(f"non_finite_{name}")
        return None
    return value


def classify_hyperliquid_ledger_update(
    update: HyperliquidLedgerUpdate,
    account_family: HyperliquidAccountFamily | None = None,
) -> LedgerEventClassification:
    """Classify known source event types without promoting candidates to verified flows."""
    delta = update.delta if isinstance(update.delta, dict) else {}
    issues: list[str] = []
    delta_type = delta.get("type")
    update_type = str(update.event_type or "")
    event_type = str(delta_type or update_type or "unknown")
    if not isinstance(delta_type, str) or not delta_type.strip():
        issues.append("missing_or_invalid_delta_type")
    if delta_type is not None and update_type and str(delta_type) != update_type:
        issues.append("event_type_mismatch")

    required_numeric: dict[str, tuple[str, ...]] = {
        "deposit": ("usdc",),
        "withdraw": ("usdc", "fee"),
        "internalTransfer": ("usdc", "fee"),
        "subAccountTransfer": ("usdc",),
        "liquidation": ("accountValue",),
        "vaultCreate": ("usdc",),
        "vaultDeposit": ("usdc",),
        "vaultDistribution": ("usdc",),
        "vaultWithdraw": ("requestedUsd", "commission", "closingCost", "basis", "netWithdrawnUsd"),
        "vaultLeaderCommission": ("usdc",),
        "spotTransfer": ("amount", "usdcValue", "fee"),
        "accountClassTransfer": ("usdc",),
        "spotGenesis": ("amount",),
        "rewardsClaim": ("amount",),
    }
    numeric_names = required_numeric.get(event_type, ())
    amount_fields: dict[str, Decimal] = {}
    for name in numeric_names:
        value = _decimal_field(delta, name, issues, required=True)
        if value is not None:
            amount_fields[name] = value

    categories = {
        "deposit": ("external_cashflow_candidate", "inflow_candidate"),
        "withdraw": ("external_cashflow_candidate", "outflow_candidate"),
        "internalTransfer": ("transfer_scope_unresolved", "unresolved"),
        "subAccountTransfer": ("transfer_scope_unresolved", "unresolved"),
        "spotTransfer": ("transfer_scope_unresolved", "unresolved"),
        "accountClassTransfer": ("internal_account_class_transfer", "internal"),
        "liquidation": ("liquidation_event", "not_cashflow"),
        "vaultCreate": ("vault_flow_unresolved", "unresolved"),
        "vaultDeposit": ("vault_flow_unresolved", "unresolved"),
        "vaultDistribution": ("vault_flow_unresolved", "unresolved"),
        "vaultWithdraw": ("vault_flow_unresolved", "unresolved"),
        "vaultLeaderCommission": ("income_candidate", "income"),
        "rewardsClaim": ("income_candidate", "income"),
        "spotGenesis": ("initial_balance_unresolved", "unresolved"),
    }
    category, cashflow_role = categories.get(event_type, ("unresolved", "unresolved"))
    if event_type not in categories:
        issues.append("unknown_event_type")
    if "event_type_mismatch" in issues or "missing_or_invalid_delta_type" in issues:
        category, cashflow_role = "unresolved", "unresolved"

    to_perp = delta.get("toPerp")
    if event_type == "accountClassTransfer" and not isinstance(to_perp, bool):
        issues.append("invalid_toPerp")
        to_perp = None
    related = tuple(
        str(delta[key]).lower()
        for key in ("user", "destination", "vault")
        if isinstance(delta.get(key), str) and delta[key].strip()
    )
    if event_type in {"internalTransfer", "subAccountTransfer", "spotTransfer"}:
        family_members = set(account_family.members) if account_family is not None else set()
        family_structure_verified = (
            account_family is not None
            and account_family.scope_verified
            and account_family.role == "user"
            and account_family.master_account == account_family.requested_account
            and account_family.requested_account in family_members
            and len(family_members) == len(account_family.members)
        )
        family_matches_event = (
            family_structure_verified
            and str(update.account).lower() in family_members
        )
        transfer_addresses = tuple(
            str(delta[key]).lower()
            for key in ("user", "destination")
            if isinstance(delta.get(key), str) and delta[key].strip()
        )
        event_type_is_consistent = not {
            "event_type_mismatch", "missing_or_invalid_delta_type"
        }.intersection(issues)
        if (
            event_type_is_consistent
            and family_matches_event
            and len(transfer_addresses) == 2
            and len(set(transfer_addresses)) == 2
            and set(transfer_addresses).issubset(family_members)
        ):
            category, cashflow_role = "internal_transfer_confirmed", "internal"
        else:
            category, cashflow_role = "transfer_scope_unresolved", "unresolved"
            if account_family is not None and account_family.scope_verified and not family_matches_event:
                issues.append("account_family_scope_mismatch")
    if event_type == "accountClassTransfer" and "invalid_toPerp" in issues:
        category, cashflow_role = "unresolved", "unresolved"
    token_value = delta.get("token")
    token = str(token_value) if isinstance(token_value, str) and token_value else None

    if not isinstance(update.timestamp, datetime) or update.timestamp.tzinfo is None or update.timestamp.utcoffset() is None:
        raise ValueError("Hyperliquid ledger event timestamp must be timezone-aware")
    if not str(update.event_id or "").strip():
        raise ValueError("Hyperliquid ledger event ID is required")
    return LedgerEventClassification(
        account=str(update.account).lower(),
        event_id=str(update.event_id),
        event_type=event_type,
        category=category,
        cashflow_role=cashflow_role,
        timestamp=update.timestamp.astimezone(UTC),
        amount_fields=amount_fields,
        related_addresses=related,
        token=token,
        to_perp=to_perp,
        issues=tuple(issues),
        verified_external_cashflow=False,
        source=str(update.source),
        transaction_hash=update.transaction_hash,
        raw_delta=dict(delta),
    )


def _funding_amount(update: HyperliquidLedgerUpdate) -> Decimal | None:
    delta = update.delta if isinstance(update.delta, dict) else {}
    if delta.get("type") != "funding":
        return None
    issues: list[str] = []
    return _decimal_field(delta, "usdc", issues, required=True)


def build_hyperliquid_reconciliation_report(
    *,
    portfolio_history: HyperliquidPortfolioHistory | None,
    non_funding_history: HyperliquidLedgerHistory | None,
    funding_history: HyperliquidLedgerHistory | None,
    fills_history: HyperliquidFillHistory | None,
    account_family: HyperliquidAccountFamily | None = None,
) -> HyperliquidReconciliationReport:
    """Summarize source coverage and candidate amounts; never calculate verified return."""
    histories = [
        item for item in (portfolio_history, non_funding_history, funding_history, fills_history)
        if item is not None
    ]
    def input_account(item: Any) -> str:
        account_value = getattr(item, "account", None)
        if account_value:
            return str(account_value).lower()
        for collection_name in ("events", "fills"):
            collection = getattr(item, collection_name, ())
            if collection:
                return str(getattr(collection[0], "account", "")).lower()
        return ""

    accounts = {input_account(item) for item in histories if input_account(item)}
    if len(accounts) > 1:
        raise ValueError("Hyperliquid reconciliation inputs refer to different accounts")
    account = next(iter(accounts), "")
    if not account:
        raise ValueError("At least one Hyperliquid history source is required")
    if account_family is not None and account not in {str(member).lower() for member in account_family.members}:
        raise ValueError("Hyperliquid account family does not include the reconciliation account")
    if account_family is not None and account_family.scope_verified and (
        account_family.role != "user"
        or account_family.master_account != account_family.requested_account
        or account_family.requested_account not in account_family.members
        or len(set(account_family.members)) != len(account_family.members)
    ):
        raise ValueError("Hyperliquid account-family verification metadata is inconsistent")
    if account_family is not None and not account_family.scope_verified and (
        account_family.master_account is not None
        or tuple(account_family.members) != (account_family.requested_account,)
    ):
        raise ValueError("Unverified Hyperliquid account family cannot claim additional members")
    account_family_scope_verified = bool(
        account_family is not None and account_family.scope_verified
    )

    flags: list[str] = [
        "external_flows_not_verified",
        "account_value_change_is_not_return",
        "unrealized_pnl_and_position_mark_changes_not_reconciled",
        "portfolio_graph_sampling_is_not_precise_accounting",
        "account_value_includes_unrealized_pnl_and_vault_balances",
        "funding_and_trading_fees_already_affect_account_balance",
        "closed_pnl_may_already_include_closing_fill_fee",
        "avoid_double_counting_funding_or_fees",
        "ranking_disabled_until_full_reconciliation",
    ]
    if account_family is not None and not account_family_scope_verified:
        flags.append("account_family_scope_not_verified")
    as_of = portfolio_history.observed_at if portfolio_history is not None else None
    account_points = []
    if portfolio_history is None:
        flags.append("missing_portfolio_history")
    else:
        account_points = sorted(
            (
                point for point in portfolio_history.points
                if point.window == "allTime" and point.metric == "account_value"
            ),
            key=lambda point: point.timestamp,
        )
        if portfolio_history.completeness != "complete":
            flags.append("portfolio_history_not_reconciled")
    if len(account_points) < 2:
        flags.append("insufficient_allTime_account_value_observations")
        equity_start = equity_end = equity_change = None
    else:
        equity_start = account_points[0].value
        equity_end = account_points[-1].value
        equity_change = equity_end - equity_start

    inflows: Decimal | None = None
    outflows: Decimal | None = None
    internal_count = internal_scope_unresolved_count = vault_count = income_count = liquidation_count = unresolved_count = 0
    non_funding_complete = False
    if non_funding_history is None:
        flags.append("missing_non_funding_ledger_history")
    else:
        non_funding_complete = non_funding_history.complete
        if not non_funding_complete:
            flags.append("non_funding_ledger_history_incomplete")
        inflows = Decimal("0")
        outflows = Decimal("0")
        candidate_flow_amounts_valid = True
        for update in non_funding_history.events:
            classification = classify_hyperliquid_ledger_update(update, account_family)
            if classification.category == "external_cashflow_candidate":
                amount = classification.amount_fields.get("usdc")
                if amount is None or classification.issues:
                    candidate_flow_amounts_valid = False
                    flags.append("invalid_candidate_external_flow_amount")
                elif classification.cashflow_role == "inflow_candidate":
                    inflows += amount
                elif classification.cashflow_role == "outflow_candidate":
                    outflows += amount
            elif classification.category in {"internal_transfer_confirmed", "internal_account_class_transfer"}:
                internal_count += 1
            elif classification.category == "transfer_scope_unresolved":
                internal_count += 1
                internal_scope_unresolved_count += 1
            elif classification.category == "vault_flow_unresolved":
                vault_count += 1
            elif classification.category == "income_candidate":
                income_count += 1
            elif classification.category == "liquidation_event":
                liquidation_count += 1
            if (
                classification.category in {
                    "unresolved", "initial_balance_unresolved", "vault_flow_unresolved",
                    "transfer_scope_unresolved",
                }
                or classification.issues
            ):
                unresolved_count += 1
            if classification.issues:
                flags.append("ledger_events_with_invalid_or_incomplete_fields")
        if unresolved_count:
            flags.append("unresolved_non_funding_ledger_events")
        if internal_scope_unresolved_count:
            flags.append("internal_transfer_scope_not_verified")
        if vault_count:
            flags.append("vault_flows_not_reconciled")
    net_external = (
        inflows - outflows
        if inflows is not None and outflows is not None
        and non_funding_complete
        and candidate_flow_amounts_valid
        and not internal_scope_unresolved_count and not vault_count and not unresolved_count
        else None
    )

    funding_complete = False
    funding_count = 0
    funding_total: Decimal | None = None
    if funding_history is None:
        flags.append("missing_funding_history")
    else:
        funding_complete = funding_history.complete
        if not funding_complete:
            flags.append("funding_history_incomplete")
        funding_total = Decimal("0")
        funding_amounts_valid = True
        for update in funding_history.events:
            amount = _funding_amount(update)
            if amount is None:
                funding_amounts_valid = False
                flags.append("invalid_funding_amount")
                continue
            funding_count += 1
            funding_total += amount
        if not funding_amounts_valid:
            funding_total = None
            funding_complete = False
        elif not funding_complete:
            funding_total = None

    fills_complete = False
    fills_cap_may_apply = False
    fills_cap_reached = False
    fills_count = 0
    fills_closed_pnl: Decimal | None = None
    fills_fees: Decimal | None = None
    if fills_history is None:
        flags.append("missing_fills_history")
    else:
        fills_complete = fills_history.pagination_complete
        fills_cap_may_apply = fills_history.history_cap_may_apply
        fills_cap_reached = fills_history.history_cap_reached
        fills_count = len(fills_history.fills)
        fills_closed_pnl = sum((fill.closed_pnl for fill in fills_history.fills), Decimal("0"))
        fills_fees = sum(
            (fill.fee for fill in fills_history.fills if fill.fee is not None),
            Decimal("0"),
        )
        if not fills_complete:
            flags.append("fills_history_incomplete")
        if fills_cap_may_apply:
            flags.append("fills_source_history_cap_may_apply")
        if fills_cap_reached:
            flags.append("fills_source_history_cap_reached")

    return HyperliquidReconciliationReport(
        account=account,
        as_of=as_of,
        account_value_observations=len(account_points),
        account_value_start=equity_start,
        account_value_end=equity_end,
        observed_account_value_change=equity_change,
        candidate_external_inflow_usdc=inflows,
        candidate_external_outflow_usdc=outflows,
        candidate_net_external_flow_usdc=net_external,
        internal_transfer_events=internal_count,
        internal_transfer_scope_unresolved_events=internal_scope_unresolved_count,
        account_family_scope_verified=account_family_scope_verified,
        vault_events=vault_count,
        income_candidate_events=income_count,
        liquidation_events=liquidation_count,
        unresolved_ledger_events=unresolved_count,
        funding_events=funding_count,
        funding_net_usdc=funding_total,
        fills_count=fills_count,
        fills_closed_pnl_observed_sum=fills_closed_pnl,
        fills_fee_observed_sum=fills_fees,
        non_funding_history_complete=non_funding_complete,
        funding_history_complete=funding_complete,
        fills_pagination_complete=fills_complete,
        fills_history_cap_may_apply=fills_cap_may_apply,
        fills_history_cap_reached=fills_cap_reached,
        verified_return_available=False,
        ranking_eligible=False,
        flags=tuple(dict.fromkeys(flags)),
    )


def build_hyperliquid_vault_reconciliation_coverage(
    *,
    non_funding_history: HyperliquidLedgerHistory | None,
    vault_discovery: HyperliquidVaultDiscovery | None,
    account: str | None = None,
) -> HyperliquidVaultReconciliationCoverage:
    """Report current vault exposure and ledger-event coverage without claiming reconciliation."""
    inferred_accounts: set[str] = set()
    if account:
        inferred_accounts.add(str(account).lower())
    if non_funding_history is not None:
        history_account = getattr(non_funding_history, "account", None)
        if history_account:
            inferred_accounts.add(str(history_account).lower())
        elif non_funding_history.events:
            inferred_accounts.add(str(non_funding_history.events[0].account).lower())
    if vault_discovery is not None:
        inferred_accounts.add(str(vault_discovery.account).lower())
        if str(vault_discovery.equities.account).lower() != str(vault_discovery.account).lower():
            raise ValueError("Hyperliquid vault discovery account mismatch")
    if len(inferred_accounts) != 1:
        raise ValueError("Vault coverage inputs must identify exactly one Hyperliquid account")
    resolved_account = next(iter(inferred_accounts))

    flags = [
        "vault_equity_is_current_holding_not_return",
        "vault_details_portfolio_is_vault_level_not_user_return",
        "vault_events_not_reconciled_to_equity_movements",
        "verified_return_and_ranking_disabled",
    ]
    position_addresses: set[str] = set()
    position_count = 0
    equity_total: Decimal | None = None
    equity_observed_at: datetime | None = None
    details_count = 0
    details_user_match_count = 0
    details_complete = False

    if vault_discovery is None:
        flags.append("missing_user_vault_equity_snapshot")
    else:
        equities = vault_discovery.equities
        equity_observed_at = equities.observed_at
        positions = tuple(equities.positions)
        position_count = len(positions)
        equity_total = Decimal("0")
        for position in positions:
            if str(position.account).lower() != resolved_account:
                raise ValueError("Hyperliquid vault position belongs to a different account")
            if (
                not isinstance(position.equity, Decimal)
                or not position.equity.is_finite()
                or position.equity < 0
            ):
                raise ValueError("Hyperliquid vault position equity is invalid")
            vault_address = str(position.vault_address).lower()
            if vault_address in position_addresses:
                raise ValueError("Duplicate vault position in Hyperliquid discovery")
            position_addresses.add(vault_address)
            equity_total += position.equity
        details = tuple(vault_discovery.details)
        details_count = len(details)
        if not isinstance(vault_discovery.details_complete, bool):
            raise ValueError("Hyperliquid vault details_complete must be boolean")
        details_complete = vault_discovery.details_complete
        if details_complete and (
            vault_discovery.stop_reason is not None or details_count != position_count
        ):
            raise ValueError("Complete Hyperliquid vault details have inconsistent coverage")
        if not details_complete and (
            not vault_discovery.stop_reason or details_count >= position_count
        ):
            raise ValueError("Incomplete Hyperliquid vault details lack a valid stop reason")
        detail_addresses: set[str] = set()
        for detail in details:
            vault_address = str(detail.vault_address).lower()
            if vault_address not in position_addresses or vault_address in detail_addresses:
                raise ValueError("Hyperliquid vault details do not match unique current positions")
            if detail.user is not None and str(detail.user).lower() != resolved_account:
                raise ValueError("Hyperliquid vault detail belongs to a different user")
            detail_addresses.add(vault_address)
            if detail.follower_state is not None or any(
                str(follower.user).lower() == resolved_account for follower in detail.followers
            ):
                details_user_match_count += 1
        if details_complete and detail_addresses != position_addresses:
            raise ValueError("Complete Hyperliquid vault details do not cover every current position")
        if not details_complete:
            if not vault_discovery.stop_reason or len(details) >= len(positions):
                raise ValueError("Incomplete Hyperliquid vault details lack a valid stop reason")
            flags.append("vault_details_incomplete")

    ledger_complete = False
    vault_events = []
    if non_funding_history is None:
        flags.append("missing_non_funding_ledger_history")
    else:
        ledger_complete = bool(non_funding_history.complete)
        if not ledger_complete:
            flags.append("non_funding_ledger_history_incomplete")
        for event in non_funding_history.events:
            delta = event.delta if isinstance(event.delta, dict) else {}
            event_type = str(delta.get("type") or event.event_type or "unknown")
            if event_type in {
                "vaultCreate", "vaultDeposit", "vaultDistribution",
                "vaultWithdraw", "vaultLeaderCommission",
            }:
                vault_events.append((event_type, str(delta.get("vault", "")).lower()))

    type_counts: dict[str, int] = {}
    matched = 0
    for event_type, vault_address in vault_events:
        type_counts[event_type] = type_counts.get(event_type, 0) + 1
        if vault_address and vault_address in position_addresses:
            matched += 1
    unmatched = len(vault_events) - matched
    if vault_events:
        flags.append("vault_event_amounts_not_reconciled_to_equity_movements")
    if matched:
        flags.append("current_position_match_is_not_historical_proof")
    if unmatched:
        flags.append("vault_event_vault_not_in_current_equity_snapshot")

    return HyperliquidVaultReconciliationCoverage(
        account=resolved_account,
        current_vault_equity_observed_at=equity_observed_at,
        current_vault_position_count=position_count,
        current_vault_equity_total=equity_total,
        vault_details_count=details_count,
        vault_details_user_match_count=details_user_match_count,
        vault_details_complete=details_complete,
        non_funding_history_complete=ledger_complete,
        vault_event_count=len(vault_events),
        vault_events_with_current_position=matched,
        vault_events_without_current_position=unmatched,
        vault_event_type_counts=type_counts,
        vault_events_reconciled=False,
        verified_return_available=False,
        ranking_eligible=False,
        flags=tuple(dict.fromkeys(flags)),
    )

def build_hyperliquid_reconciliation_audit_payload(
    report: HyperliquidReconciliationReport,
    *,
    source_snapshot_refs: dict[str, int | None],
    generated_at: datetime,
    vault_coverage: HyperliquidVaultReconciliationCoverage | None = None,
) -> dict[str, Any]:
    """Freeze a coverage report with exact source-ingestion IDs and no return claim."""
    if not isinstance(report, HyperliquidReconciliationReport):
        raise TypeError("report must be a HyperliquidReconciliationReport")
    if not isinstance(generated_at, datetime) or generated_at.tzinfo is None or generated_at.utcoffset() is None:
        raise ValueError("generated_at must be timezone-aware")
    allowed_sources = {
        "account_family", "fills", "funding", "non_funding_ledger",
        "portfolio", "vault_discovery",
    }
    if not isinstance(source_snapshot_refs, dict) or set(source_snapshot_refs) != allowed_sources:
        raise ValueError("source_snapshot_refs must contain exactly the six supported source keys")
    refs: dict[str, int | None] = {}
    for key, value in source_snapshot_refs.items():
        if value is not None and (
            isinstance(value, bool) or not isinstance(value, int) or value <= 0
        ):
            raise ValueError(f"{key} source snapshot reference must be a positive integer or null")
        refs[key] = value

    def decimal_text(value: Decimal | None) -> str | None:
        return str(value) if value is not None else None

    vault_coverage_payload: dict[str, Any] | None = None
    if vault_coverage is not None:
        if not isinstance(vault_coverage, HyperliquidVaultReconciliationCoverage):
            raise TypeError("vault_coverage must be a HyperliquidVaultReconciliationCoverage")
        if vault_coverage.account.lower() != report.account.lower():
            raise ValueError("vault coverage account does not match reconciliation report")
        if vault_coverage.verified_return_available is not False or vault_coverage.ranking_eligible is not False:
            raise ValueError("vault coverage cannot enable verified returns or ranking")
        vault_coverage_payload = {
            "account": vault_coverage.account.lower(),
            "current_vault_equity_observed_at": (
                vault_coverage.current_vault_equity_observed_at.astimezone(UTC).isoformat()
                if vault_coverage.current_vault_equity_observed_at else None
            ),
            "current_vault_position_count": vault_coverage.current_vault_position_count,
            "current_vault_equity_total": decimal_text(vault_coverage.current_vault_equity_total),
            "vault_details_count": vault_coverage.vault_details_count,
            "vault_details_user_match_count": vault_coverage.vault_details_user_match_count,
            "vault_details_complete": vault_coverage.vault_details_complete,
            "non_funding_history_complete": vault_coverage.non_funding_history_complete,
            "vault_event_count": vault_coverage.vault_event_count,
            "vault_events_with_current_position": vault_coverage.vault_events_with_current_position,
            "vault_events_without_current_position": vault_coverage.vault_events_without_current_position,
            "vault_event_type_counts": dict(vault_coverage.vault_event_type_counts),
            "vault_events_reconciled": False,
            "verified_return_available": False,
            "ranking_eligible": False,
            "flags": list(vault_coverage.flags),
        }

    report_payload = {
        "account": report.account,
        "as_of": report.as_of.astimezone(UTC).isoformat() if report.as_of else None,
        "account_value_observations": report.account_value_observations,
        "account_value_start": decimal_text(report.account_value_start),
        "account_value_end": decimal_text(report.account_value_end),
        "observed_account_value_change": decimal_text(report.observed_account_value_change),
        "candidate_external_inflow_usdc": decimal_text(report.candidate_external_inflow_usdc),
        "candidate_external_outflow_usdc": decimal_text(report.candidate_external_outflow_usdc),
        "candidate_net_external_flow_usdc": decimal_text(report.candidate_net_external_flow_usdc),
        "internal_transfer_events": report.internal_transfer_events,
        "internal_transfer_scope_unresolved_events": report.internal_transfer_scope_unresolved_events,
        "account_family_scope_verified": report.account_family_scope_verified,
        "vault_events": report.vault_events,
        "income_candidate_events": report.income_candidate_events,
        "liquidation_events": report.liquidation_events,
        "unresolved_ledger_events": report.unresolved_ledger_events,
        "funding_events": report.funding_events,
        "funding_net_usdc": decimal_text(report.funding_net_usdc),
        "fills_count": report.fills_count,
        "fills_closed_pnl_observed_sum": decimal_text(report.fills_closed_pnl_observed_sum),
        "fills_fee_observed_sum": decimal_text(report.fills_fee_observed_sum),
        "accounting_semantics": hyperliquid_accounting_semantics(),
        "non_funding_history_complete": report.non_funding_history_complete,
        "funding_history_complete": report.funding_history_complete,
        "fills_pagination_complete": report.fills_pagination_complete,
        "fills_history_cap_may_apply": report.fills_history_cap_may_apply,
        "fills_history_cap_reached": report.fills_history_cap_reached,
        "verified_return_available": False,
        "ranking_eligible": False,
        "flags": list(report.flags),
    }
    return {
        "schema_version": "1",
        "venue": "hyperliquid",
        "account": report.account.lower(),
        "generated_at": generated_at.astimezone(UTC).isoformat(),
        "source_snapshot_refs": refs,
        "report": report_payload,
        "vault_coverage": vault_coverage_payload,
        "verified_return_available": False,
        "ranking_eligible": False,
        "classification": "coverage_only_unverified",
    }
