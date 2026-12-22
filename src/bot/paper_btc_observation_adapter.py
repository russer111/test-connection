"""Build auditable BTC quote quorum evidence from persisted raw spot observations.

This adapter is read-only. It does not create valuation snapshots or enable the
BTC observer; it only resolves registered source-version lineage and assesses
independent, fresh direct ASSET/BTC observations.
"""
from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any, Iterable

from bot.canonical_source_registry import (
    CanonicalRootRegistry,
    UnknownOrUnreviewedRootError,
)
from bot.canonical_registry_storage import CanonicalRegistryStore
from bot.market_data_sources import (
    MarketDataObservation,
    SourceLineage,
    assess_independent_quorum,
)


async def build_btc_quorum_evidence(
    *,
    research_store: Any,
    canonical_root_registry: CanonicalRootRegistry | None = None,
    canonical_registry_store: CanonicalRegistryStore | None = None,
    assets: Iterable[str],
    approved_source_ids: set[str] | frozenset[str],
    observed_at: datetime | None = None,
    required_sources: int = 3,
    max_quote_age_seconds: int = 180,
    max_future_skew_seconds: int = 2,
    max_deviation_bps: Decimal | str = Decimal("50"),
    per_asset_limit: int = 500,
) -> dict[str, Any]:
    """Return one fail-closed lineage/quorum report per requested asset."""
    if canonical_root_registry is not None and not isinstance(
        canonical_root_registry, CanonicalRootRegistry
    ):
        raise ValueError("canonical_root_registry must be a CanonicalRootRegistry")
    now = observed_at or datetime.now(UTC)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("observed_at must be timezone-aware")
    now = now.astimezone(UTC)
    if type(max_quote_age_seconds) is not int or max_quote_age_seconds < 1:
        raise ValueError("max_quote_age_seconds must be positive")
    if type(max_future_skew_seconds) is not int or max_future_skew_seconds < 0:
        raise ValueError("max_future_skew_seconds must be non-negative")
    if type(required_sources) is not int or required_sources < 1:
        raise ValueError("required_sources must be positive")
    if type(per_asset_limit) is not int or not 1 <= per_asset_limit <= 10000:
        raise ValueError("per_asset_limit must be between 1 and 10000")
    try:
        deviation_limit = Decimal(str(max_deviation_bps))
    except Exception as exc:
        raise ValueError("max_deviation_bps must be a positive finite decimal") from exc
    if (
        not deviation_limit.is_finite()
        or deviation_limit <= 0
        or deviation_limit > Decimal("10000")
    ):
        raise ValueError("max_deviation_bps must be positive, finite, and at most 10000 bps")
    registry_store = canonical_registry_store
    if registry_store is None and hasattr(research_store, "sessions"):
        registry_store = CanonicalRegistryStore(research_store.sessions)
    if registry_store is not None and not isinstance(registry_store, CanonicalRegistryStore):
        raise ValueError("canonical_registry_store must be a CanonicalRegistryStore")
    normalized_assets = sorted(set(str(asset).strip().upper() for asset in assets if str(asset).strip()))
    if not normalized_assets or any("/" in asset for asset in normalized_assets):
        raise ValueError("assets must contain base asset symbols only")
    approved = {str(item).strip() for item in approved_source_ids if str(item).strip()}
    instruments = [f"{asset}/BTC" for asset in normalized_assets]
    by_instrument: dict[str, list[dict[str, Any]]] = {}
    cutoff = now - timedelta(seconds=max_quote_age_seconds)
    for instrument in instruments:
        # Apply the bound independently per instrument so a busy pair cannot
        # consume the evidence window for another requested asset.
        rows = await research_store.get_recent_spot_observations(
            [instrument], since=cutoff, limit=per_asset_limit,
        )
        by_instrument[instrument] = [
            row for row in rows if str(row.get("instrument") or "").upper() == instrument
            and row.get("market_type") == "spot"
        ]

    reports: dict[str, Any] = {}
    pin_cache: dict[tuple[str, int], dict[str, Any] | None] = {}
    for asset in normalized_assets:
        instrument = f"{asset}/BTC"
        candidate_by_source: dict[str, MarketDataObservation] = {}
        candidate_rows_by_source: dict[str, dict[str, Any]] = {}
        rejected: list[dict[str, str]] = []
        for row in by_instrument[instrument]:
            source_id = str(row.get("source_id") or "")
            if source_id not in approved:
                rejected.append({"source_id": source_id, "reason": "source_not_approved"})
                continue
            if instrument not in row.get("instrument_scope", []):
                rejected.append({"source_id": source_id, "reason": "instrument_scope_mismatch"})
                continue
            if row.get("lineage_integrity_valid") is not True:
                rejected.append({"source_id": source_id, "reason": "source_lineage_integrity_failed"})
                continue
            if row.get("observation_integrity_valid") is not True:
                rejected.append({"source_id": source_id, "reason": "observation_integrity_failed"})
                continue
            if canonical_root_registry is None:
                rejected.append({"source_id": source_id, "reason": "canonical_root_registry_unavailable"})
                continue
            try:
                source_version = row["source_version"]
                if type(source_version) is not int or source_version < 1:
                    raise ValueError("persisted source_version must be a positive integer")
                resolution = canonical_root_registry.resolve(
                    source_id=source_id,
                    source_version=source_version,
                    provider_id=str(row["provider_id"]),
                    declared_roots=tuple(row["upstream_ids"]),
                )
                if registry_store is None:
                    rejected.append({
                        "source_id": source_id,
                        "reason": "canonical_registry_pin_store_unavailable",
                    })
                    continue
                pin_key = (source_id, source_version)
                if pin_key not in pin_cache:
                    pin_cache[pin_key] = await registry_store.verify_source_version_pin(
                        source_id=source_id, source_version=source_version,
                    )
                pin = pin_cache[pin_key]
                if pin is None:
                    rejected.append({
                        "source_id": source_id,
                        "reason": "canonical_source_version_pin_missing_or_invalid",
                    })
                    continue
                if (
                    pin["registry_version"] != resolution.registry_version
                    or pin["registry_sha256"] != resolution.registry_sha256
                    or pin["declared_roots"] != list(resolution.declared_roots)
                    or pin["canonical_roots"] != list(resolution.canonical_roots)
                ):
                    rejected.append({
                        "source_id": source_id,
                        "reason": "canonical_source_version_pin_mismatch",
                    })
                    continue
                row = {
                    **row,
                    "canonical_source_version_pin_sha256": pin["pin_sha256"],
                }
                candidate = MarketDataObservation(
                    source_id=source_id,
                    lineage=SourceLineage(
                        provider_id=str(row["provider_id"]),
                        upstream_ids=resolution.canonical_roots,
                        instrument=instrument,
                        market_type=str(row["market_type"]),
                        endpoint=str(row["endpoint"]),
                    ),
                    event_time=row["event_time"],
                    received_at=row["received_at"],
                    persisted_at=row["persisted_at"],
                    price=Decimal(str(row["price"])),
                    raw_payload_sha256=str(row["payload_hash"]),
                    sequence_id=row.get("sequence_id"),
                    trade_id=row.get("trade_id"),
                    revision=int(row.get("revision", 0)),
                )
                previous = candidate_by_source.get(source_id)
                previous_row = candidate_rows_by_source.get(source_id)
                # Resolve equal event timestamps deterministically using the
                # append-only observation id, so the latest persisted revision wins.
                candidate_order = (candidate.event_time, int(row.get("id", 0)))
                previous_order = (
                    (previous.event_time, int(previous_row.get("id", 0)))
                    if previous is not None and previous_row is not None else None
                )
                if previous_order is None or candidate_order > previous_order:
                    candidate_by_source[source_id] = candidate
                    candidate_rows_by_source[source_id] = row
            except UnknownOrUnreviewedRootError:
                rejected.append({"source_id": source_id, "reason": "canonical_root_unresolved"})
            except (KeyError, TypeError, ValueError) as exc:
                rejected.append({"source_id": source_id, "reason": f"invalid_persisted_evidence:{type(exc).__name__}"})

        candidates = list(candidate_by_source.values())
        assessment = assess_independent_quorum(
            candidates,
            now=now,
            required_sources=required_sources,
            max_age_seconds=max_quote_age_seconds,
            max_future_skew_seconds=max_future_skew_seconds,
        )
        selected = [item for item in candidates if item.source_id in assessment.selected_source_ids]
        deviation_ok = (
            assessment.max_deviation_bps is not None
            and assessment.max_deviation_bps <= deviation_limit
        )
        eligible = assessment.eligible and deviation_ok
        reports[asset] = {
            "instrument": instrument,
            "status": "eligible" if eligible else "blocked",
            "reason": None if eligible else (
                "insufficient_independent_sources" if not assessment.eligible
                else "price_dispersion_exceeds_limit"
            ),
            "required_sources": required_sources,
            "max_quote_age_seconds": max_quote_age_seconds,
            "max_future_skew_seconds": max_future_skew_seconds,
            "independent_source_count": assessment.independent_source_count,
            "selected_source_ids": list(assessment.selected_source_ids),
            "excluded": [
                {"source_id": source_id, "reason": reason}
                for source_id, reason in assessment.excluded
            ] + rejected,
            "median_price_btc": str(assessment.median_price) if eligible else None,
            "max_deviation_bps": (
                str(assessment.max_deviation_bps)
                if assessment.max_deviation_bps is not None else None
            ),
            "max_allowed_deviation_bps": str(deviation_limit),
            "selected_evidence": [
                {
                    "source_id": item.source_id,
                    "source_version": int(candidate_rows_by_source[item.source_id]["source_version"]),
                    "provider_id": str(candidate_rows_by_source[item.source_id]["provider_id"]),
                    "event_key": str(candidate_rows_by_source[item.source_id]["event_key"]),
                    "instrument": instrument,
                    "event_time": item.event_time.isoformat(),
                    "price_btc": str(item.price),
                    "upstream_ids": list(item.lineage.upstream_ids),
                    "declared_upstream_ids": list(candidate_rows_by_source[item.source_id]["upstream_ids"]),
                    "canonical_root_registry_version": canonical_root_registry.registry_version,
                    "canonical_root_registry_sha256": canonical_root_registry.sha256,
                    "canonical_source_version_pin_sha256": candidate_rows_by_source[item.source_id].get(
                        "canonical_source_version_pin_sha256"
                    ),
                    "payload_sha256": item.raw_payload_sha256,
                    "revision": item.revision,
                }
                for item in selected
            ],
            "observed_at": now.isoformat(),
            "canonical_root_registry": (
                {
                    "version": canonical_root_registry.registry_version,
                    "sha256": canonical_root_registry.sha256,
                } if canonical_root_registry is not None else None
            ),
            "valuation_enabled": False,
        }
    return {
        "status": "complete" if all(item["status"] == "eligible" for item in reports.values()) else "blocked",
        "base_currency": "BTC",
        "reports": reports,
        "required_sources": required_sources,
        "max_quote_age_seconds": max_quote_age_seconds,
        "max_future_skew_seconds": max_future_skew_seconds,
        "max_deviation_bps": format(deviation_limit, "f"),
        "live_execution_enabled": False,
        "valuation_snapshot_created": False,
    }
