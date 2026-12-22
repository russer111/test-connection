"""Opt-in collector runners for independent public Spot L2 feeds.

These runners are callable but are not wired into application startup. They
persist each validated observation before reporting a healthy source state.
"""
from __future__ import annotations

from collections.abc import Awaitable, Callable

from bot.independent_orderbook_observations import (
    coinbase_exchange_l2_observation,
    kraken_spot_v2_l2_observation,
)
from bot.independent_orderbook_transports import (
    BookTransportSample,
    CoinbaseExchangeL2BatchTransport,
    KrakenSpotV2BookTransport,
    supervise_public_transport,
)
from bot.market_data_evidence import L2BookObservation
from bot.storage import MarketStore

HealthCallback = Callable[
    [str, str, str, str | None, int | None],
    Awaitable[None],
]


async def _run_independent_l2_collector(
    *,
    store: MarketStore,
    instrument: str,
    provider_id: str,
    run_once: Callable[[str, Callable[[BookTransportSample], Awaitable[None]]], Awaitable[None]],
    adapt: Callable[[BookTransportSample], L2BookObservation],
    on_health: HealthCallback,
) -> None:
    if not callable(on_health):
        raise ValueError("on_health callback is required")

    async def on_sample(sample: BookTransportSample) -> None:
        observation = adapt(sample)
        row_id = await store.save_independent_spot_book_observation(observation)
        # Healthy is emitted only after the immutable observation is persisted.
        await on_health(provider_id, instrument, "healthy", None, row_id)

    async def on_state(state: str, detail: str | None) -> None:
        await on_health(provider_id, instrument, state, detail, None)

    await supervise_public_transport(
        lambda: run_once(instrument, on_sample),
        on_state,
    )


async def run_coinbase_exchange_l2_collector(
    *,
    store: MarketStore,
    product_id: str,
    on_health: HealthCallback,
    transport: CoinbaseExchangeL2BatchTransport | None = None,
) -> None:
    """Run Coinbase public level2_batch collection until cancelled."""
    client = transport or CoinbaseExchangeL2BatchTransport()
    await _run_independent_l2_collector(
        store=store,
        instrument=product_id,
        provider_id="coinbase_exchange",
        run_once=client.run_once,
        adapt=coinbase_exchange_l2_observation,
        on_health=on_health,
    )


async def run_kraken_spot_v2_l2_collector(
    *,
    store: MarketStore,
    symbol: str,
    on_health: HealthCallback,
    transport: KrakenSpotV2BookTransport | None = None,
) -> None:
    """Run Kraken public Spot v2 book collection until cancelled."""
    client = transport or KrakenSpotV2BookTransport()
    await _run_independent_l2_collector(
        store=store,
        instrument=symbol,
        provider_id="kraken_spot",
        run_once=client.run_once,
        adapt=kraken_spot_v2_l2_observation,
        on_health=on_health,
    )
