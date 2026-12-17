# Sequence-Synchronised Market Liquidity & Order Book Intelligence

## Current implementation

The portal now maintains Binance Spot local order books for `BTCUSDT` and `RUNEUSDT` by default. Configure `ORDERBOOK_SYMBOLS` to change the watchlist. Collection is read-only and uses public endpoints; no exchange key is required.

### Correct local-book construction

1. Open `<symbol>@depth@100ms` and buffer diff-depth events before requesting the REST snapshot.
2. Build the initial book from the snapshot's `lastUpdateId`.
3. Discard buffered events whose final update ID `u` is not newer than the snapshot.
4. The first applied event must bridge `lastUpdateId + 1` inside its `[U, u]` range.
5. For later events, ignore already-applied updates, apply overlapping/next updates, and reject any event whose `U` is greater than the current update ID plus one.
6. Apply absolute quantities; a zero quantity deletes that price level.
7. On a gap, malformed event, disconnect or failed bridge, discard the local book and rebuild from a fresh REST snapshot. No stale book is silently retained as live.

This follows Binance Spot's documented diff-depth snapshot-bridging procedure. It intentionally does not import Futures or Alpha-market sequence rules.

## Sampling, persistence and API

- A synchronized summary is sampled every 15 seconds per symbol.
- Rolling analysis compares ±0.5% bid/ask depth with the previous sample and the one-hour median. It remains in warm-up until at least 200 samples span at least 45 minutes, at least 75% of expected 15-second samples are present, and no gap exceeds 45 seconds. A provisional drop greater than 50% is then flagged for human review. A vanished visible wall (matched within 5 bps against the prior sample) with notional at least $50,000 also triggers human review. Current visible large orders are matched across the rolling window to estimate persistence.
- The dashboard and watchdog surface depth-collapse review flags. These are deliberately heuristic and uncalibrated; a disappearance does not prove spoofing or manipulation.
- The sample contains spread, mid-price, cumulative USD depth at ±0.1%, ±0.5%, ±1%, bid/ask imbalance, visible large-order heuristic and indicative buy/sell execution simulation.
- Samples are persisted in `order_book_samples` by Alembic migration `0007_orderbook_samples`.
- Retention is 30 days; the collector prunes expired samples during normal operation.
- `GET /v1/market/orderbook/{symbol}` prefers the latest synchronized sample. Before the first sample, it may show an explicitly labelled REST snapshot only. A sample older than 30 seconds is labelled stale.
- `GET /v1/market/orderbook/{symbol}/history?hours=24` returns the sampled time series.
- The watchdog monitors the BTCUSDT order-book source and raises a system alert when it is unknown, degraded or stale.

## Capital protection

The BTCUSDT order-book input is now part of the protection snapshot. It is healthy only when a recent sequence-synchronised sample exists. Missing, stale, or unsynchronised data adds `sequence_synchronised_centralized_order_book_depth_and_exit_cost` to the missing-input list. This does not make the overall system trade-ready: the risk snapshot still has other mandatory missing controls and `new_risk_allowed=false`, `execution_authorized=false`.

Freshness limit (30 seconds), sampling interval (15 seconds), history warm-up requirements, 5 bps wall matching tolerance, $50,000 vanished-wall threshold and 50% depth-collapse threshold are operational/provisional heuristics, not statistically calibrated risk thresholds. Future-dated samples are stale. No automatic sell, buy, rebalancing or signing has been introduced.

## Interpretation limits

- REST snapshot depth is capped by the exchange response; levels outside the initial snapshot are not known until subsequently updated.
- Public orders can be cancelled, spoofed, moved or consumed. A visible wall is not a firm bid or ask.
- Modeled VWAP/slippage excludes fees, latency, hidden liquidity, queue priority, market impact and venue outages.
- A 30-day sample series is useful for describing depth/spread regimes, but it does not by itself prove future liquidity or calibrate safe trade sizes.
- Binance Spot depth is only one venue. Cross-exchange aggregation and independent price/volume confirmation remain future work.
- THORChain CLP liquidity remains a separate DEX model based on pool reserves and swap quotes; it is not represented as a CEX order book.

## Official protocol reference

- Binance Spot WebSocket Streams: https://developers.binance.com/docs/binance-spot-api-docs/web-socket-streams
- Diff-depth streams and snapshot bridging: https://github.com/binance/binance-spot-api-docs/blob/master/web-socket-streams.md

## Operational gate before production

Run the full CI suite, apply migration 0007, confirm both symbols have fresh synchronized samples in the dashboard and watchdog, inspect the 30-day history, and test reconnect/sequence-gap recovery in a controlled environment. Do not treat GitHub CI smoke tests as proof of production network stability.
