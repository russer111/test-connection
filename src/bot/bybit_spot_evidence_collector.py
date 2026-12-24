"""Provider-neutral persistence bridge for the Bybit V5 public Spot feed.

This module is opt-in and does not change application startup. It persists each
venue-local book/trade sample before reporting that channel healthy.
"""
from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Awaitable, Callable

from bot.bybit_spot_transport import (
    BybitSpotWebSocketTransport,
    BookTransportSample,
)
from bot.storage import MarketStore
from bot.independent_orderbook_transports import supervise_public_transport

BYBIT_PROVIDER_ID = "bybit_spot"
BYBIT_BOOK_SOURCE_ID = "bybit_spot_l2"
BYBIT_TRADE_SOURCE_ID = "bybit_spot_trades"
BYBIT_ENDPOINT_ID = "bybit_v5_public_spot_ws"
BYBIT_UPSTREAM_IDS = ["exchange:bybit"]


def _identity(instrument: str, base_asset: str, quote_asset: str) -> tuple[str, str, str]:
    values = (instrument, base_asset, quote_asset)
    if any(not isinstance(value, str) or not value or value != value.strip().upper() for value in values):
        raise ValueError("instrument and assets must be non-empty uppercase strings")
    if instrument not in {base_asset + quote_asset, f"{base_asset}-{quote_asset}", f"{base_asset}/{quote_asset}"}:
        raise ValueError("instrument must exactly match the configured base and quote assets")
    if base_asset == quote_asset:
        raise ValueError("base and quote assets must differ")
    return instrument, base_asset, quote_asset


def _digest(payload: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False,
    ).encode("utf-8")).hexdigest()


def build_bybit_l2_evidence(
    sample: BookTransportSample,
    *,
    base_asset: str,
    quote_asset: str,
    persisted_at: datetime | None = None,
) -> dict[str, Any]:
    """Build the exact append-only L2 repository schema from a validated Bybit frame."""
    book = sample.book
    instrument, base, quote = _identity(book.instrument, base_asset, quote_asset)
    persisted = persisted_at or datetime.now(UTC)
    normalized_book = {
        "instrument": instrument,
        "sequence_id": str(book.update_id),
        "bids": [[format(price, "f"), format(quantity, "f")] for price, quantity in book.bids],
        "asks": [[format(price, "f"), format(quantity, "f")] for price, quantity in book.asks],
    }
    normalized_digest = _digest(normalized_book)
    observation_payload = {
        "bids": normalized_book["bids"],
        "asks": normalized_book["asks"],
    }
    return {
        "provider_id": BYBIT_PROVIDER_ID,
        "source_id": BYBIT_BOOK_SOURCE_ID,
        "instrument": instrument,
        "base_asset": base,
        "quote_asset": quote,
        "market_type": "spot",
        "endpoint_id": BYBIT_ENDPOINT_ID,
        "upstream_ids": list(BYBIT_UPSTREAM_IDS),
        "sequence_semantics": "bybit_update_id_and_cross_sequence",
        "sequence_id": str(book.update_id),
        "sequence_metadata": {
            "update_id": book.update_id,
            "cross_sequence": book.cross_sequence,
        },
        "event_time": book.event_time,
        "received_at": sample.received_at,
        "snapshot_received_at": sample.snapshot_received_at,
        "persisted_at": persisted,
        "snapshot_payload_sha256": sample.snapshot_payload_sha256,
        "raw_payload_sha256": sample.raw_payload_sha256,
        "normalized_book_sha256": normalized_digest,
        "previous_evidence_sha256": sample.previous_evidence_sha256,
        "evidence_sha256": sample.evidence_chain_sha256,
        "evidence_hash_semantics": "bybit_spot_l2_snapshot_ws_event_chain_v1",
        "applied_event_count": sample.update_event_count,
        "observation_payload": observation_payload,
    }


def build_bybit_trade_evidence(
    trade: Any,
    *,
    instrument: str,
    base_asset: str,
    quote_asset: str,
    received_at: datetime,
    raw_payload_sha256: str,
    persisted_at: datetime | None = None,
) -> dict[str, Any]:
    """Build one provider-scoped normalized trade row; IDs are never global."""
    normalized_instrument, base, quote = _identity(instrument, base_asset, quote_asset)
    if trade.instrument != normalized_instrument or trade.provider != BYBIT_PROVIDER_ID:
        raise ValueError("Bybit trade does not match configured provider and instrument")
    if received_at.tzinfo is None or received_at.utcoffset() is None:
        raise ValueError("received_at must be timezone-aware")
    persisted = persisted_at or datetime.now(UTC)
    price = Decimal(str(trade.price))
    quantity = Decimal(str(trade.quantity))
    quote_quantity = price * quantity
    canonical = {
        "provider_id": BYBIT_PROVIDER_ID,
        "instrument": normalized_instrument,
        "market_type": "spot",
        "venue_trade_id": trade.trade_id,
        "side": trade.side,
        "price": format(price, "f"),
        "base_quantity": format(quantity, "f"),
        "quote_quantity": format(quote_quantity, "f"),
        "event_time": trade.event_time.isoformat(),
    }
    return {
        "provider_id": BYBIT_PROVIDER_ID,
        "source_id": BYBIT_TRADE_SOURCE_ID,
        "instrument": normalized_instrument,
        "base_asset": base,
        "quote_asset": quote,
        "market_type": "spot",
        "endpoint_id": BYBIT_ENDPOINT_ID,
        "upstream_ids": list(BYBIT_UPSTREAM_IDS),
        "venue_trade_id": trade.trade_id,
        "event_time": trade.event_time,
        "received_at": received_at,
        "persisted_at": persisted,
        "side": trade.side,
        "price": format(price, "f"),
        "base_quantity": format(quantity, "f"),
        "quote_quantity": format(quote_quantity, "f"),
        "raw_payload_sha256": raw_payload_sha256,
        "normalized_payload_sha256": _digest(canonical),
        "trade_payload": {
            "trade_id": trade.trade_id,
            "side": trade.side,
            "price": format(price, "f"),
            "base_quantity": format(quantity, "f"),
            "quote_quantity": format(quote_quantity, "f"),
        },
    }


HealthCallback = Callable[[str, str, str, str | None, int | None], Awaitable[None]]


async def run_bybit_spot_evidence_collector(
    *,
    store: MarketStore,
    instrument: str,
    base_asset: str,
    quote_asset: str,
    on_health: HealthCallback,
    transport: BybitSpotWebSocketTransport | None = None,
) -> None:
    """Run one Bybit Spot instrument until cancelled; persistence gates health."""
    _identity(instrument, base_asset, quote_asset)
    if not callable(on_health):
        raise ValueError("on_health callback is required")
    client = transport or BybitSpotWebSocketTransport()

    # A provider is not healthy until both its own book and its own trade
    # channel have produced persisted evidence during the current connection.
    channel_ready = {"book": False, "trades": False}
    last_persisted_row_id: int | None = None

    async def report_ready_if_complete() -> None:
        if channel_ready["book"] and channel_ready["trades"]:
            await on_health(
                BYBIT_PROVIDER_ID, instrument, "healthy", None,
                last_persisted_row_id,
            )

    async def on_book(sample: BookTransportSample) -> None:
        nonlocal last_persisted_row_id
        payload = build_bybit_l2_evidence(
            sample, base_asset=base_asset, quote_asset=quote_asset,
        )
        last_persisted_row_id = await store.save_venue_spot_l2_evidence(payload)
        channel_ready["book"] = True
        await report_ready_if_complete()

    async def on_trades(batch: tuple[Any, ...], received_at: datetime, raw_payload_sha256: str) -> None:
        nonlocal last_persisted_row_id
        for trade in batch:
            payload = build_bybit_trade_evidence(
                trade,
                instrument=instrument,
                base_asset=base_asset,
                quote_asset=quote_asset,
                received_at=received_at,
                raw_payload_sha256=raw_payload_sha256,
            )
            last_persisted_row_id = await store.save_venue_spot_trade_evidence(payload)
        if batch:
            channel_ready["trades"] = True
            await report_ready_if_complete()

    async def run_once() -> None:
        nonlocal last_persisted_row_id
        # A reconnect must re-establish both channels from fresh evidence.
        channel_ready["book"] = False
        channel_ready["trades"] = False
        last_persisted_row_id = None
        await client.run_once(instrument, on_book, on_trades)

    async def on_state(state: str, detail: str | None) -> None:
        await on_health(BYBIT_PROVIDER_ID, instrument, state, detail, None)

    await supervise_public_transport(run_once, on_state)
