"""Provider-neutral persistence bridge for the public OKX Spot feed.

One supervisor owns one explicitly configured instrument. Both book and trade
observations are persisted separately before the instrument is reported healthy.
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Awaitable, Callable

from bot.okx_spot_adapter import (
    OKXSpotBTCUSDTAdapter,
    okx_l2_observation_to_venue_evidence_payload,
    okx_trade_observation_to_storage_payload,
)
from bot.okx_spot_stream import OKXSpotStreamSupervisor
from bot.storage import MarketStore

OKX_PROVIDER_ID = "okx_spot"


def _identity(instrument: str) -> tuple[str, str, str]:
    if (
        not isinstance(instrument, str)
        or not instrument.isascii()
        or instrument.count("-") != 1
        or instrument != instrument.upper()
    ):
        raise ValueError("OKX instrument must be explicit uppercase BASE-QUOTE")
    base, quote = instrument.split("-", 1)
    if (
        not base or not quote or not base.isalnum() or not quote.isalnum()
        or base == quote
    ):
        raise ValueError("OKX instrument must be explicit uppercase BASE-QUOTE")
    return instrument, base, quote


HealthCallback = Callable[[str, str, str, str | None, int | None], Awaitable[None]]


async def run_okx_spot_evidence_collector(
    *,
    store: MarketStore,
    instrument: str,
    on_health: HealthCallback,
    supervisor: OKXSpotStreamSupervisor | None = None,
) -> None:
    """Run one read-only OKX Spot stream until cancelled; persistence gates health."""
    normalized, _, _ = _identity(instrument)
    if not callable(on_health):
        raise ValueError("on_health callback is required")

    channel_ready = {"book": False, "trades": False}
    last_persisted_row_id: int | None = None

    async def report_ready_if_complete() -> None:
        if channel_ready["book"] and channel_ready["trades"]:
            await on_health(
                OKX_PROVIDER_ID, normalized, "healthy", None,
                last_persisted_row_id,
            )

    async def on_book(observation: Any) -> None:
        nonlocal last_persisted_row_id
        payload = okx_l2_observation_to_venue_evidence_payload(observation)
        last_persisted_row_id = await store.save_venue_spot_l2_evidence(payload)
        channel_ready["book"] = True
        await report_ready_if_complete()

    async def on_trade(observation: Any) -> None:
        nonlocal last_persisted_row_id
        payload = okx_trade_observation_to_storage_payload(observation)
        last_persisted_row_id = await store.save_venue_spot_trade_evidence(payload)
        channel_ready["trades"] = True
        await report_ready_if_complete()

    async def on_session_start() -> None:
        nonlocal last_persisted_row_id
        channel_ready["book"] = False
        channel_ready["trades"] = False
        last_persisted_row_id = None
        await on_health(
            OKX_PROVIDER_ID, normalized, "starting",
            "Waiting for a fresh book snapshot and persisted trade event", None,
        )

    client = supervisor or OKXSpotStreamSupervisor(
        adapter=OKXSpotBTCUSDTAdapter(instrument=normalized),
        on_book=on_book,
        on_trade=on_trade,
        on_session_start=on_session_start,
    )
    if supervisor is not None:
        client.on_book = on_book
        client.on_trade = on_trade
        client.on_session_start = on_session_start
    await client.run_forever()
