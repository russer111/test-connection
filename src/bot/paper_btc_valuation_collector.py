"""Build and persist BTC paper valuations from independent persisted spot evidence."""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Any

from bot.canonical_source_registry import CanonicalRootRegistry
from bot.canonical_registry_storage import CanonicalRegistryStore
from bot.btc_quorum_policy import BtcQuorumRiskPolicy
from bot.btc_quorum_policy_storage import BtcQuorumRiskPolicyStore
from bot.paper_btc_observation_adapter import build_btc_quorum_evidence
from bot.paper_btc_valuation import value_paper_positions_in_btc


async def collect_paper_btc_valuation_snapshot(
    *,
    store: Any,
    research_store: Any,
    strategy_id: str,
    canonical_root_registry: CanonicalRootRegistry | None = None,
    canonical_registry_store: CanonicalRegistryStore | None = None,
    approved_source_ids: set[str] | frozenset[str],
    observed_at: datetime | None = None,
    risk_policy: BtcQuorumRiskPolicy | None = None,
    risk_policy_store: BtcQuorumRiskPolicyStore | None = None,
    required_sources: int | None = None,
    max_quote_age_seconds: int | None = None,
    max_future_skew_seconds: int | None = None,
    max_deviation_bps: str | None = None,
    persist_snapshot: bool = True,
) -> dict[str, Any]:
    """Value the BTC paper ledger using only approved independent direct spot quorums.

    Incomplete source evidence or an incomplete position valuation never writes
    a snapshot. This is paper-only and does not create or submit transactions.
    """
    if not isinstance(persist_snapshot, bool):
        raise ValueError("persist_snapshot must be a boolean")
    now = observed_at or datetime.now(UTC)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("observed_at must be timezone-aware")
    now = now.astimezone(UTC)
    # Reconcile the materialized position table against the immutable fill journal
    # before using it for valuation. A manually inserted PaperPosition must never
    # become a trusted asset merely because market quotes happen to exist.
    portfolio = await store.get_paper_portfolio(strategy_id, event_limit=500)
    if portfolio is None:
        raise ValueError("paper portfolio does not exist")
    if portfolio.get("status") != "ACTIVE":
        raise ValueError("BTC paper valuation requires an active portfolio")
    if portfolio.get("base_currency") != "BTC":
        raise ValueError("only BTC-denominated paper portfolios are supported")
    if portfolio.get("live_execution_enabled") is not False:
        raise ValueError("paper portfolio must explicitly keep live execution disabled")
    events = portfolio.get("events")
    if not isinstance(events, list):
        raise ValueError("BTC paper ledger reconciliation failed: event_history_unavailable")
    if len(events) >= 500:
        return {
            "persisted": False,
            "reason": "paper_ledger_event_history_truncated",
            "evidence": None,
            "valuation": None,
            "live_execution_enabled": False,
        }
    journal_quantities: dict[str, Any] = {}
    for event in events:
        if not isinstance(event, dict) or event.get("event_type") != "FILL":
            continue
        asset = str(event.get("asset") or "").strip().upper()
        side = str(event.get("side") or "").strip().upper()
        try:
            quantity = Decimal(str(event.get("quantity")))
        except (TypeError, ValueError, InvalidOperation) as exc:
            raise ValueError("BTC paper ledger reconciliation failed: invalid_fill_quantity") from exc
        if (
            not asset or side not in {"BUY", "SELL"}
            or not quantity.is_finite() or quantity <= 0
        ):
            raise ValueError("BTC paper ledger reconciliation failed: invalid_fill")
        current = journal_quantities.get(asset, Decimal("0"))
        journal_quantities[asset] = current + quantity if side == "BUY" else current - quantity
        if journal_quantities[asset] < 0:
            raise ValueError(
                f"BTC paper ledger reconciliation failed: negative_journal_position:{asset}"
            )
    journal_assets = {asset for asset, quantity in journal_quantities.items() if quantity > 0}
    positions = portfolio.get("positions")
    if not isinstance(positions, list):
        raise ValueError("paper portfolio positions are malformed")
    materialized_assets = {
        str(position.get("asset") or "").strip().upper()
        for position in positions if isinstance(position, dict)
    }
    mismatches = sorted(journal_assets.symmetric_difference(materialized_assets))
    if mismatches:
        raise ValueError(
            "BTC paper ledger reconciliation failed: position_presence_mismatch:"
            + ",".join(mismatches)
        )
    if not isinstance(positions, list):
        raise ValueError("paper portfolio positions are malformed")

    assets = sorted({
        str(position.get("asset") or "").strip().upper()
        for position in positions
        if str(position.get("asset") or "").strip()
    })
    policy = None
    if assets:
        if not isinstance(risk_policy, BtcQuorumRiskPolicy):
            return {
                "persisted": False,
                "reason": "btc_quorum_risk_policy_unavailable",
                "evidence": None,
                "valuation": None,
                "live_execution_enabled": False,
            }
        if not risk_policy.approved_for_production:
            return {
                "persisted": False,
                "reason": "btc_quorum_risk_policy_not_approved_for_production",
                "evidence": None,
                "valuation": None,
                "live_execution_enabled": False,
            }
        policy_store = risk_policy_store
        if policy_store is None and hasattr(store, "sessions"):
            policy_store = BtcQuorumRiskPolicyStore(store.sessions)
        if not isinstance(policy_store, BtcQuorumRiskPolicyStore):
            return {
                "persisted": False,
                "reason": "btc_quorum_risk_policy_store_unavailable",
                "evidence": None,
                "valuation": None,
                "live_execution_enabled": False,
            }
        persisted_policy = await policy_store.verify_policy(
            policy_id=risk_policy.policy_id,
            policy_version=risk_policy.policy_version,
            policy_sha256=risk_policy.sha256,
            require_production=True,
        )
        if persisted_policy != risk_policy:
            return {
                "persisted": False,
                "reason": "btc_quorum_risk_policy_missing_or_changed",
                "evidence": None,
                "valuation": None,
                "live_execution_enabled": False,
            }
        overrides = {
            "required_sources": required_sources,
            "max_quote_age_seconds": max_quote_age_seconds,
            "max_future_skew_seconds": max_future_skew_seconds,
            "max_deviation_bps": max_deviation_bps,
        }
        policy_values = {
            "required_sources": risk_policy.required_sources,
            "max_quote_age_seconds": risk_policy.max_quote_age_seconds,
            "max_future_skew_seconds": risk_policy.max_future_skew_seconds,
            "max_deviation_bps": risk_policy.max_deviation_bps,
        }
        for name, supplied in overrides.items():
            if supplied is not None and str(supplied) != str(policy_values[name]):
                return {
                    "persisted": False,
                    "reason": "btc_quorum_risk_policy_override_mismatch",
                    "field": name,
                    "evidence": None,
                    "valuation": None,
                    "live_execution_enabled": False,
                }
        required_sources = risk_policy.required_sources
        max_quote_age_seconds = risk_policy.max_quote_age_seconds
        max_future_skew_seconds = risk_policy.max_future_skew_seconds
        max_deviation_bps = risk_policy.max_deviation_bps
        policy = risk_policy

    # Cash-only BTC portfolios need no market quorum and do not receive a policy pin.
    required_sources = required_sources if required_sources is not None else 3
    max_quote_age_seconds = max_quote_age_seconds if max_quote_age_seconds is not None else 180
    max_future_skew_seconds = max_future_skew_seconds if max_future_skew_seconds is not None else 2
    max_deviation_bps = max_deviation_bps if max_deviation_bps is not None else "50"

    evidence = (
        await build_btc_quorum_evidence(
            research_store=research_store,
            canonical_root_registry=canonical_root_registry,
            canonical_registry_store=canonical_registry_store,
            assets=assets,
            approved_source_ids=approved_source_ids,
            observed_at=now,
            required_sources=required_sources,
            max_quote_age_seconds=max_quote_age_seconds,
            max_future_skew_seconds=max_future_skew_seconds,
            max_deviation_bps=max_deviation_bps,
        )
        if assets else {
            "status": "complete", "base_currency": "BTC", "reports": {},
            "live_execution_enabled": False, "valuation_snapshot_created": False,
        }
    )
    if evidence["status"] != "complete":
        return {
            "persisted": False,
            "reason": "btc_quote_quorum_incomplete",
            "evidence": evidence,
            "valuation": None,
            "live_execution_enabled": False,
        }

    quotes: list[dict[str, Any]] = []
    for asset in assets:
        report = evidence["reports"][asset]
        selected = report["selected_evidence"]
        if not selected:
            return {
                "persisted": False,
                "reason": "btc_quote_quorum_empty",
                "evidence": evidence,
                "valuation": None,
                "live_execution_enabled": False,
            }
        oldest_event = min(
            datetime.fromisoformat(item["event_time"].replace("Z", "+00:00"))
            for item in selected
        )
        quotes.append({
            "base_asset": asset,
            "quote_asset": "BTC",
            "price": report["median_price_btc"],
            "event_time": oldest_event.isoformat(),
            "market_type": "spot",
            # The aggregate is explicitly identified as a quorum; full constituent
            # lineage remains attached and is validated by the valuation function.
            "source_id": selected[0]["source_id"],
            "source_version": selected[0]["source_version"],
            "upstream_ids": sorted({
                upstream for item in selected for upstream in item["upstream_ids"]
            }),
            "quorum_evidence": selected,
            "required_sources": required_sources,
            "max_deviation_bps": report["max_deviation_bps"],
            "max_allowed_deviation_bps": report["max_allowed_deviation_bps"],
        })

    valuation = value_paper_positions_in_btc(
        cash_balance=portfolio.get("cash_balance"),
        positions=positions,
        quotes=quotes,
        approved_source_ids=approved_source_ids,
        canonical_root_registry=canonical_root_registry,
        observed_at=now,
        max_quote_age_seconds=max_quote_age_seconds,
        max_future_skew_seconds=max_future_skew_seconds,
    )
    valuation["market_evidence"] = evidence
    valuation["max_future_skew_seconds"] = max_future_skew_seconds
    if policy is not None:
        policy_attestation = {
            "policy_id": policy.policy_id,
            "policy_version": policy.policy_version,
            "policy_sha256": policy.sha256,
            "policy_scope": policy.policy_scope,
            "required_sources": policy.required_sources,
            "max_quote_age_seconds": policy.max_quote_age_seconds,
            "max_future_skew_seconds": policy.max_future_skew_seconds,
            "max_deviation_bps": policy.max_deviation_bps,
        }
        valuation["btc_quorum_policy"] = policy_attestation
        evidence["btc_quorum_policy"] = policy_attestation
    if valuation["status"] != "complete":
        return {
            "persisted": False,
            "reason": "btc_portfolio_valuation_incomplete",
            "evidence": evidence,
            "valuation": valuation,
            "live_execution_enabled": False,
        }

    if assets:
        # Re-verify persisted source-version pins immediately before a valuation
        # snapshot can be written. The adapter's earlier verification is not used as
        # a substitute for this persistence-boundary check.
        registry_store = canonical_registry_store
        if registry_store is None and hasattr(research_store, "sessions"):
            registry_store = CanonicalRegistryStore(research_store.sessions)
        if registry_store is None:
            return {
                "persisted": False,
                "reason": "canonical_registry_pin_store_unavailable",
                "evidence": evidence,
                "valuation": valuation,
                "live_execution_enabled": False,
            }
        if not isinstance(registry_store, CanonicalRegistryStore):
            raise ValueError("canonical_registry_store must be a CanonicalRegistryStore")
        for asset in assets:
            for item in evidence["reports"][asset]["selected_evidence"]:
                pin = await registry_store.verify_source_version_pin(
                    source_id=item["source_id"],
                    source_version=item["source_version"],
                )
                if (
                    pin is None
                    or pin.get("pin_sha256") != item.get("canonical_source_version_pin_sha256")
                    or pin.get("registry_version") != item.get("canonical_root_registry_version")
                    or pin.get("registry_sha256") != item.get("canonical_root_registry_sha256")
                    or pin.get("declared_roots") != item.get("declared_upstream_ids")
                    or pin.get("canonical_roots") != item.get("upstream_ids")
                ):
                    return {
                        "persisted": False,
                        "reason": "canonical_source_version_pin_changed_before_persistence",
                        "source_id": item.get("source_id"),
                        "evidence": evidence,
                        "valuation": valuation,
                        "live_execution_enabled": False,
                    }

    canonical = json.dumps(
        {"strategy_id": strategy_id, "valuation": valuation},
        sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    ).encode("utf-8")
    snapshot_key = hashlib.sha256(canonical).hexdigest()
    if not persist_snapshot:
        return {
            "persisted": False,
            "prepared": True,
            "snapshot_key": snapshot_key,
            "evidence": evidence,
            "valuation": valuation,
            "live_execution_enabled": False,
        }
    saved = await store.record_paper_portfolio_valuation_snapshot(
        strategy_id=strategy_id,
        snapshot_key=snapshot_key,
        valuation=valuation,
    )
    return {
        "persisted": True,
        "snapshot": saved,
        "evidence": evidence,
        "valuation": valuation,
        "live_execution_enabled": False,
    }
