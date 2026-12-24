"""Build compact L2 events directly from validated native WebSocket frames.

The caller must pass the exact decoded frame that produced the adapter observation.
This module is pure and intentionally does not open sockets or persist data.
"""
from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from typing import Any

from bot.market_data_evidence import L2BookObservation, canonical_payload_sha256
from bot.venue_l2_event_codec import (
    VenueL2Event,
    VenueL2ReplayError,
    make_snapshot_event,
    make_update_event,
)


def _json_safe_native(value: Any) -> Any:
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, Mapping):
        return {str(key): _json_safe_native(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe_native(item) for item in value]
    return value


def compact_event_from_native_frame(
    *,
    provider_id: str,
    frame: Mapping[str, Any],
    observation: L2BookObservation,
    connection_epoch: str,
    previous_event: VenueL2Event | None,
) -> VenueL2Event:
    """Convert one accepted native frame into the corresponding compact event.

    The observation must be the output of the existing provider adapter for this
    exact frame. Its raw digest and normalized provenance are cross-checked before
    an event is emitted. A new snapshot starts a new epoch.
    """
    if not isinstance(frame, Mapping) or not isinstance(observation, L2BookObservation):
        raise VenueL2ReplayError("native frame and validated observation are required")
    if provider_id not in {"coinbase_exchange", "kraken_spot"}:
        raise VenueL2ReplayError("unsupported provider")
    expected_source = {
        "coinbase_exchange": "coinbase_exchange_spot_l2",
        "kraken_spot": "kraken_spot_l2",
    }[provider_id]
    if observation.source_id != expected_source or observation.lineage.provider_id != provider_id:
        raise VenueL2ReplayError("observation provider lineage mismatch")
    if observation.lineage.market_type != "spot":
        raise VenueL2ReplayError("only Spot observations are supported")
    instrument = observation.instrument
    base_asset, quote_asset = observation.base_asset, observation.quote_asset
    event_time = observation.event_time.isoformat()
    received_at = observation.received_at.isoformat()
    raw_digest = observation.raw_payload_sha256

    if provider_id == "coinbase_exchange":
        if canonical_payload_sha256(dict(frame)) != raw_digest:
            raise VenueL2ReplayError("Coinbase raw frame digest does not match adapter observation")
        if frame.get("product_id") != f"{base_asset}-{quote_asset}":
            raise VenueL2ReplayError("Coinbase native frame product mismatch")
        kind = frame.get("type")
        if kind == "snapshot":
            if previous_event is not None:
                raise VenueL2ReplayError("new Coinbase snapshot requires a new connection epoch")
            return make_snapshot_event(
                provider_id=provider_id, instrument=instrument,
                base_asset=base_asset, quote_asset=quote_asset,
                connection_epoch=connection_epoch, event_time=event_time,
                received_at=received_at, raw_payload_sha256=raw_digest,
                bids=frame.get("bids"), asks=frame.get("asks"),
            )
        if kind != "l2update" or previous_event is None:
            raise VenueL2ReplayError("Coinbase update requires a preceding snapshot event")
        changes = frame.get("changes")
        if not isinstance(changes, list):
            raise VenueL2ReplayError("Coinbase changes must be a list")
        normalized = []
        for row in changes:
            if not isinstance(row, list) or len(row) != 3:
                raise VenueL2ReplayError("malformed Coinbase native change")
            side, price, quantity = row
            if side not in {"buy", "sell"}:
                raise VenueL2ReplayError("invalid Coinbase native side")
            normalized.append(("bid" if side == "buy" else "ask", price, quantity))
        return make_update_event(
            previous_event, event_time=event_time, received_at=received_at,
            raw_payload_sha256=raw_digest, changes=normalized,
        )

    data = frame.get("data")
    if frame.get("channel") != "book" or not isinstance(data, list) or len(data) != 1:
        raise VenueL2ReplayError("malformed Kraken native book envelope")
    item = data[0]
    if not isinstance(item, Mapping) or item.get("symbol") != f"{base_asset}/{quote_asset}":
        raise VenueL2ReplayError("Kraken native frame symbol mismatch")
    kind = frame.get("type")
    checksum = item.get("checksum")
    if canonical_payload_sha256(_json_safe_native(dict(item))) != raw_digest:
        raise VenueL2ReplayError("Kraken raw book item digest does not match adapter observation")
    if kind == "snapshot":
        if previous_event is not None:
            raise VenueL2ReplayError("new Kraken snapshot requires a new connection epoch")
        bids, asks = item.get("bids"), item.get("asks")
        if not isinstance(bids, list) or not isinstance(asks, list):
            raise VenueL2ReplayError("Kraken snapshot sides must be lists")
        def levels(rows: list[Any]) -> list[list[Any]]:
            result = []
            for row in rows:
                if not isinstance(row, Mapping) or set(row) != {"price", "qty"}:
                    raise VenueL2ReplayError("malformed Kraken snapshot level")
                result.append([row["price"], row["qty"]])
            return result

        return make_snapshot_event(
            provider_id=provider_id, instrument=instrument,
            base_asset=base_asset, quote_asset=quote_asset,
            connection_epoch=connection_epoch, event_time=event_time,
            received_at=received_at, raw_payload_sha256=raw_digest,
            bids=levels(bids), asks=levels(asks), checksum=checksum,
        )
    if kind != "update" or previous_event is None:
        raise VenueL2ReplayError("Kraken update requires a preceding snapshot event")
    changes = []
    for side_name, side in (("bid", item.get("bids")), ("ask", item.get("asks"))):
        if not isinstance(side, list):
            raise VenueL2ReplayError("Kraken update sides must be lists")
        for row in side:
            if not isinstance(row, Mapping):
                raise VenueL2ReplayError("malformed Kraken native level")
            changes.append((side_name, row.get("price"), row.get("qty")))
    return make_update_event(
        previous_event, event_time=event_time, received_at=received_at,
        raw_payload_sha256=raw_digest, changes=changes, checksum=checksum,
    )
