"""Fail-closed BTC-denominated mark-to-market for paper portfolios.

Only direct, explicitly identified spot ASSET/BTC quotes are accepted. USD prices
and inferred ticker conversions are deliberately not supported here.
"""
from __future__ import annotations

import re
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation, localcontext
from typing import Any, Mapping, Sequence

from bot.canonical_source_registry import CanonicalRootRegistry


def _positive_decimal(value: Any, label: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a finite positive decimal") from exc
    if not result.is_finite() or result <= 0:
        raise ValueError(f"{label} must be a finite positive decimal")
    return result


def _aware_timestamp(value: Any) -> datetime:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("quote timestamp must be ISO-8601") from exc
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("quote timestamp must be timezone-aware")
    return value.astimezone(UTC)


def value_paper_positions_in_btc(
    *,
    cash_balance: Decimal | str | int,
    positions: Sequence[Mapping[str, Any]],
    quotes: Sequence[Mapping[str, Any]],
    approved_source_ids: set[str] | frozenset[str],
    canonical_root_registry: CanonicalRootRegistry | None = None,
    observed_at: datetime | None = None,
    max_quote_age_seconds: int = 180,
    max_future_skew_seconds: int = 0,
) -> dict[str, Any]:
    """Value each position only from a fresh direct spot ASSET/BTC observation.

    Quote fields: base_asset, quote_asset, price, event_time, market_type,
    source_id, source_version, upstream_ids. Exactly one approved quote per asset
    is required. Any incomplete position makes total equity unavailable.
    """
    if canonical_root_registry is not None and not isinstance(
        canonical_root_registry, CanonicalRootRegistry
    ):
        raise ValueError("canonical_root_registry must be a CanonicalRootRegistry")
    now = observed_at or datetime.now(UTC)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("observed_at must be timezone-aware")
    now = now.astimezone(UTC)
    if type(max_quote_age_seconds) is not int or max_quote_age_seconds < 1:
        raise ValueError("max_quote_age_seconds must be a positive integer")
    if type(max_future_skew_seconds) is not int or max_future_skew_seconds < 0:
        raise ValueError("max_future_skew_seconds must be a non-negative integer")
    cash = Decimal(str(cash_balance))
    if not cash.is_finite() or cash < 0:
        raise ValueError("cash_balance must be finite and non-negative")

    by_asset: dict[str, list[Mapping[str, Any]]] = {}
    for quote in quotes:
        asset = str(quote.get("base_asset") or "").strip().upper()
        if asset:
            by_asset.setdefault(asset, []).append(quote)

    valued: list[dict[str, Any]] = []
    missing: list[str] = []
    market_value = Decimal("0")
    unrealized_pnl = Decimal("0")
    for position in positions:
        asset = str(position.get("asset") or "").strip().upper()
        matches = by_asset.get(asset, [])
        if not asset or len(matches) != 1:
            missing.append(asset or "UNKNOWN_ASSET")
            continue
        quote = matches[0]
        source_id = str(quote.get("source_id") or "").strip()
        source_version = quote.get("source_version")
        upstream_ids = quote.get("upstream_ids")
        quorum_evidence = quote.get("quorum_evidence")
        quorum_valid = False
        if isinstance(quorum_evidence, list) and quorum_evidence:
            evidence_sources: set[str] = set()
            evidence_upstreams: set[str] = set()
            evidence_prices: list[Decimal] = []
            registry_versions: set[int] = set()
            registry_digests: set[str] = set()
            evidence_valid = True
            for evidence in quorum_evidence:
                if not isinstance(evidence, Mapping):
                    evidence_valid = False
                    break
                evidence_source = str(evidence.get("source_id") or "").strip()
                evidence_version = evidence.get("source_version")
                evidence_provider = evidence.get("provider_id")
                evidence_upstream = evidence.get("upstream_ids")
                declared_upstream = evidence.get("declared_upstream_ids")
                registry_version = evidence.get("canonical_root_registry_version")
                registry_digest = evidence.get("canonical_root_registry_sha256")
                source_pin_digest = evidence.get("canonical_source_version_pin_sha256")
                evidence_time = evidence.get("event_time")
                if (
                    not evidence_source or evidence_source not in approved_source_ids
                    or evidence_source in evidence_sources
                    or not isinstance(evidence_version, int) or isinstance(evidence_version, bool)
                    or evidence_version < 1
                    or not isinstance(evidence_provider, str) or not evidence_provider.strip()
                    or canonical_root_registry is None
                    or not isinstance(evidence_upstream, list) or not evidence_upstream
                    or any(
                        not isinstance(item, str)
                        or re.fullmatch(r"[a-z][a-z0-9_-]*:[a-z0-9][a-z0-9._-]{0,62}", item) is None
                        for item in evidence_upstream
                    )
                    or len(set(evidence_upstream)) != len(evidence_upstream)
                    or not isinstance(declared_upstream, list) or not declared_upstream
                    or any(not isinstance(item, str) or not item.strip() for item in declared_upstream)
                    or type(registry_version) is not int or registry_version < 1
                    or not isinstance(registry_digest, str)
                    or re.fullmatch(r"[0-9a-f]{64}", registry_digest) is None
                    or not isinstance(source_pin_digest, str)
                    or re.fullmatch(r"[0-9a-f]{64}", source_pin_digest) is None
                    or not set(evidence_upstream).isdisjoint(evidence_upstreams)
                    or not isinstance(evidence_time, str)
                ):
                    evidence_valid = False
                    break
                try:
                    resolution = canonical_root_registry.resolve(
                        source_id=evidence_source,
                        source_version=evidence_version,
                        provider_id=evidence_provider,
                        declared_roots=tuple(declared_upstream),
                    )
                    if (
                        resolution.registry_version != registry_version
                        or resolution.registry_sha256 != registry_digest
                        or resolution.canonical_roots != tuple(evidence_upstream)
                    ):
                        evidence_valid = False
                        break
                    evidence_prices.append(_positive_decimal(evidence.get("price_btc"), "quorum evidence price"))
                    evidence_timestamp = _aware_timestamp(evidence_time)
                    evidence_age = (now - evidence_timestamp).total_seconds()
                    if evidence_age < -max_future_skew_seconds or evidence_age > max_quote_age_seconds:
                        evidence_valid = False
                        break
                except ValueError:
                    evidence_valid = False
                    break
                evidence_sources.add(evidence_source)
                evidence_upstreams.update(evidence_upstream)
                registry_versions.add(registry_version)
                registry_digests.add(registry_digest)
            try:
                required = quote.get("required_sources", 1)
                reported_deviation = Decimal(str(quote.get("max_deviation_bps")))
                if not reported_deviation.is_finite() or reported_deviation < 0:
                    raise ValueError("quorum max deviation must be finite and non-negative")
                max_allowed = _positive_decimal(quote.get("max_allowed_deviation_bps"), "quorum deviation limit")
                median_price = _positive_decimal(quote.get("price"), "quorum median price")
                ordered_prices = sorted(evidence_prices)
                middle = len(ordered_prices) // 2
                evidence_median = (
                    ordered_prices[middle] if len(ordered_prices) % 2
                    else (ordered_prices[middle - 1] + ordered_prices[middle]) / Decimal("2")
                ) if ordered_prices else None
                calculated_deviation = (
                    max((abs(item - evidence_median) / evidence_median * Decimal("10000")
                         for item in ordered_prices), default=Decimal("0"))
                    if evidence_median is not None and evidence_median > 0 else None
                )
                quorum_valid = (
                    evidence_valid and isinstance(required, int) and not isinstance(required, bool)
                    and required >= 1 and len(evidence_sources) >= required
                    and len(registry_versions) == 1 and len(registry_digests) == 1
                    and type(source_version) is int and source_version >= 1
                    and isinstance(upstream_ids, list)
                    and len(set(upstream_ids)) == len(upstream_ids)
                    and sorted(upstream_ids) == sorted(evidence_upstreams)
                    and source_id in evidence_sources
                    and source_version == next(
                        item.get("source_version") for item in quorum_evidence
                        if isinstance(item, Mapping) and item.get("source_id") == source_id
                    )
                    and calculated_deviation is not None and calculated_deviation <= max_allowed
                    and reported_deviation == calculated_deviation
                    and evidence_median == median_price
                )
            except (TypeError, ValueError):
                quorum_valid = False
        single_source_valid = (
            source_id in approved_source_ids
            and isinstance(source_version, int) and not isinstance(source_version, bool)
            and source_version >= 1
            and isinstance(upstream_ids, list) and bool(upstream_ids)
            and all(isinstance(item, str) and item.strip() for item in upstream_ids)
        )
        provenance_valid = (
            quorum_valid if "quorum_evidence" in quote else single_source_valid
        )
        if (
            str(quote.get("quote_asset") or "").strip().upper() != "BTC"
            or str(quote.get("market_type") or "").strip().lower() != "spot"
            or not provenance_valid
        ):
            missing.append(asset)
            continue
        try:
            price = _positive_decimal(quote.get("price"), "quote price")
            quoted_at = _aware_timestamp(quote.get("event_time"))
        except ValueError:
            missing.append(asset)
            continue
        age = (now - quoted_at).total_seconds()
        if age < -max_future_skew_seconds or age > max_quote_age_seconds:
            missing.append(asset)
            continue
        quantity = _positive_decimal(position.get("quantity"), "position quantity")
        average_cost = _positive_decimal(position.get("average_cost"), "average_cost")
        with localcontext() as context:
            context.prec = 80
            value = quantity * price
            cost_basis = quantity * average_cost
            pnl = value - cost_basis
            market_value += value
            unrealized_pnl += pnl
        valued.append({
            "asset": asset, "instrument": f"{asset}/BTC", "quantity": str(quantity),
            "price_btc": str(price), "market_value_btc": str(value),
            "cost_basis_btc": str(cost_basis), "unrealized_pnl_btc": str(pnl),
            "source_id": source_id, "source_version": source_version,
            "upstream_ids": list(upstream_ids), "quote_timestamp": quoted_at.isoformat(),
            "quorum_evidence": list(quorum_evidence) if quorum_valid else None,
            "canonical_root_registry": (
                {
                    "version": next(iter(registry_versions)),
                    "sha256": next(iter(registry_digests)),
                } if quorum_valid else None
            ),
            "required_sources": int(quote.get("required_sources", 1)) if quorum_valid else 1,
            "quote_age_seconds": int(age), "market_type": "spot", "status": "fresh",
        })

    complete = not missing
    with localcontext() as context:
        context.prec = 80
        equity = cash + market_value
    return {
        "status": "complete" if complete else ("unavailable" if not valued and positions else "partial"),
        "observed_at": now.isoformat(), "base_currency": "BTC",
        "cash_balance": str(cash),
        "market_value": str(market_value) if complete else None,
        "unrealized_pnl": str(unrealized_pnl) if complete else None,
        "equity": str(equity) if complete else None,
        "valued_positions": valued, "unvalued_assets": sorted(set(missing)),
        "position_count": len(positions), "valued_position_count": len(valued),
        "max_quote_age_seconds": max_quote_age_seconds,
        "max_future_skew_seconds": max_future_skew_seconds,
        "live_execution_enabled": False,
        "accounting_note": "BTC-denominated fees are already included in weighted-average cost basis.",
    }
