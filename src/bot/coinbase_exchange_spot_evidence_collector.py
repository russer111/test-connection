"""Persistence bridge for Coinbase Exchange public Spot market data.

Opt-in only. A source is reported healthy only after book and trade evidence
have been persisted and a Coinbase heartbeat confirms the observed trade cursor.
The failover policy remains separately disabled until persisted integrity checks
are implemented and reviewed.
"""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Awaitable, Callable

from bot.coinbase_exchange_spot_adapter import (
    coinbase_l2_observation_to_venue_evidence_payload,
    coinbase_trade_observation_to_storage_payload,
)
from bot.coinbase_exchange_spot_transport import CoinbaseExchangeSpotWebSocketTransport
from bot.independent_orderbook_transports import supervise_public_transport
from bot.storage import MarketStore

COINBASE_PROVIDER_ID = "coinbase_exchange"
HealthCallback = Callable[[str, str, str, str | None, int | None], Awaitable[None]]


def _validate_market(instrument: str, base_asset: str, quote_asset: str) -> str:
    values = (instrument, base_asset, quote_asset)
    if any(
        not isinstance(value, str) or not value or value != value.strip().upper()
        for value in values
    ):
        raise ValueError("Coinbase instrument and assets must be uppercase non-empty strings")
    if base_asset == quote_asset or instrument != base_asset + quote_asset:
        raise ValueError("Coinbase instrument must exactly match BASE+QUOTE")
    return f"{base_asset}-{quote_asset}"


async def run_coinbase_exchange_spot_evidence_collector(
    *,
    store: MarketStore,
    instrument: str,
    base_asset: str,
    quote_asset: str,
    on_health: HealthCallback,
    transport: CoinbaseExchangeSpotWebSocketTransport | None = None,
    stop_event: asyncio.Event | None = None,
    on_native_book=None,
) -> None:
    """Collect and persist one Coinbase Spot market; never routes or places orders."""
    product_id = _validate_market(instrument, base_asset, quote_asset)
    if not callable(on_health):
        raise ValueError("on_health callback is required")
    client = transport or CoinbaseExchangeSpotWebSocketTransport()

    channel_ready = {"book": False, "trades": False}
    heartbeat_confirmed = False
    last_checkpoint_id: int | None = None

    async def report_health() -> None:
        if channel_ready["book"] and channel_ready["trades"] and heartbeat_confirmed:
            await on_health(COINBASE_PROVIDER_ID, instrument, "healthy", None, last_checkpoint_id)

    async def on_book(observation) -> None:
        if observation.instrument != instrument:
            raise ValueError("Coinbase L2 observation instrument mismatch")
        payload = coinbase_l2_observation_to_venue_evidence_payload(observation)
        await store.save_venue_spot_l2_evidence(payload)
        channel_ready["book"] = True
        await report_health()

    async def on_trades(batch, received_at: datetime, raw_payload_sha256: str) -> None:
        nonlocal heartbeat_confirmed
        heartbeat_confirmed = False
        for observation in batch:
            if observation.instrument != instrument:
                raise ValueError("Coinbase trade instrument mismatch")
            payload = coinbase_trade_observation_to_storage_payload(observation)
            if payload["raw_payload_sha256"] != raw_payload_sha256:
                # One callback currently contains one raw match frame. Refuse to
                # persist if transport and adapter disagree about frame provenance.
                raise ValueError("Coinbase raw trade frame digest mismatch")
            payload["received_at"] = received_at.isoformat()
            await store.save_venue_spot_trade_evidence(payload)
        if batch:
            channel_ready["trades"] = True
            # A newly persisted match is expected to precede its next heartbeat.
            # Do not flap the service state on every trade; the heartbeat callback
            # below is the authoritative cursor-health transition.
            if heartbeat_confirmed:
                await report_health()

    async def on_heartbeat(
        sequence: int, last_trade_id: int, observed_trade_id: int | None,
        received_at: datetime, cursor_confirmed: bool, raw_payload: dict,
    ) -> None:
        nonlocal heartbeat_confirmed, last_checkpoint_id
        checkpoint = {
            "provider_id": COINBASE_PROVIDER_ID,
            "instrument": instrument,
            "market_type": "spot",
            "endpoint_id": "coinbase_exchange_public_ws",
            "sequence": sequence,
            "last_trade_id": last_trade_id,
            "observed_trade_id": observed_trade_id,
            "cursor_confirmed": cursor_confirmed,
            "received_at": received_at.isoformat(),
            "persisted_at": datetime.now(received_at.tzinfo).isoformat(),
            "heartbeat_payload": dict(raw_payload),
        }
        last_checkpoint_id = await store.save_venue_spot_stream_checkpoint(checkpoint)
        heartbeat_confirmed = cursor_confirmed
        await report_health()

    async def run_once() -> None:
        nonlocal last_checkpoint_id, heartbeat_confirmed
        channel_ready["book"] = False
        channel_ready["trades"] = False
        heartbeat_confirmed = False
        last_checkpoint_id = None
        if stop_event is None:
            await client.run_once(
                product_id, on_book, on_trades, on_heartbeat,
                on_native_book=on_native_book,
            )
        else:
            await client.run_once(
                product_id, on_book, on_trades, on_heartbeat, stop_event=stop_event,
                on_native_book=on_native_book,
            )

    async def on_state(state: str, detail: str | None) -> None:
        await on_health(COINBASE_PROVIDER_ID, instrument, state, detail, None)

    if stop_event is None:
        await supervise_public_transport(run_once, on_state)
    else:
        await supervise_public_transport(run_once, on_state, stop_event=stop_event)
