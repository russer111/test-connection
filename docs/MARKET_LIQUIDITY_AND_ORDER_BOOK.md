# Market Liquidity & Order Book Intelligence

## Scope and status

The first read-only slice adds a Binance Spot depth snapshot endpoint and dashboard analytics for configured markets (initially BTCUSDT; RUNEUSDT can be queried explicitly). It is deliberately labelled `snapshot_only`: this is not yet a sequence-synchronised WebSocket local book and does not claim persistent wall tracking.

## Metrics

- Best bid/ask, mid-price and spread in basis points.
- Cumulative bid/ask notional depth within 0.1%, 0.5% and 1% of mid-price.
- Bid/ask depth imbalance for each band.
- Large visible order clusters, flagged heuristically against the sampled median level notional.
- Indicative buy/sell VWAP, fill ratio and slippage for $10k/$50k/$100k notional requests.

## Safety and interpretation

A REST snapshot is a point-in-time view. Orders can be cancelled, spoofed, moved or consumed immediately. These figures omit fees, latency, hidden liquidity and market impact. A snapshot is not executable liquidity. Stale/error responses must remain unknown and must never be treated as sufficient depth. No live risk threshold or execution permission is changed by this research endpoint.

## Next engineering gate

Implement Binance diff-depth WebSocket reconstruction with REST snapshot bridging and update-ID continuity checks; resynchronise on any sequence gap. Persist sampled summaries for historical wall persistence, replenishment and depth-collapse analysis. Only after feed-health tests and calibration may validated metrics become an input to the fail-closed capital-protection engine.

## DEX distinction

THORChain pools are continuous-liquidity pools, not CEX order books. Their asset/RUNE depth and swap quote/slippage must remain a separate liquidity model.
