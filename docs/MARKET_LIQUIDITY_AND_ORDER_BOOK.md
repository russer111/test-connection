# Market Liquidity & Order Book Intelligence

## Scope and status

The read-only market panel supports Binance Spot markets selected in the portal (currently BTCUSDT and RUNEUSDT). The collector reconstructs a bounded local book from diff-depth WebSocket events, bridges the stream to a REST snapshot, validates update-ID continuity, and reconnects/resynchronises after a sequence gap or stale feed. Samples are persisted for historical liquidity analysis.

The API may fall back to a REST depth snapshot when no recent sequence-synchronised sample exists. Such a response is explicitly labelled `snapshot_only`; it must not be confused with the validated stream sample, and stale or unavailable data remains unknown.

## Units: quote asset, not assumed USD

All depth notionals, visible wall notionals, and simulated order sizes are expressed in the market pair's actual quote asset. For example, BTCUSDT and RUNEUSDT depth is in **USDT**, not USD. The response exposes `quote_currency` and uses `depth_quote`, `bid_quote`, and `ask_quote` fields. The analytics layer does not apply an implicit 1:1 conversion between USDT, USDC, or USD.

Unknown or ambiguous quote-asset suffixes are rejected. Historical rows created under the former `depth_usd` naming are not silently reinterpreted as USD or migrated into quote-asset history; the new quote-asset history must warm up on correctly labelled samples.

## Metrics

- Best bid/ask, mid-price and spread in basis points.
- Cumulative bid/ask notional depth within 0.1%, 0.5% and 1% of mid-price, denominated in quote asset.
- Bid/ask depth imbalance for each band.
- Large visible order clusters, flagged heuristically against the sampled median level notional.
- Indicative buy/sell VWAP, fill ratio and slippage for 10k/50k/100k units of quote asset.
- Historical visible-wall persistence, wall disappearance and depth-collapse review signals, qualified only after a dense, ordered history window.

## Safety and interpretation

Displayed orders can be cancelled, spoofed, moved or consumed before execution. Visible depth is not guaranteed executable liquidity. Simulated fills use only the displayed book and exclude fees, latency, hidden liquidity, queue priority, partial-fill timing and market impact. A snapshot or a synchronized sample is not an execution guarantee or a trading instruction.

History-based wall/depth signals are descriptive heuristics, not proof of spoofing or manipulation. They do not independently authorize or trigger trades. No live risk threshold or execution permission is changed by this research endpoint.

## DEX distinction

THORChain pools are continuous-liquidity pools, not CEX order books. Their asset/RUNE depth and swap quote/slippage remain a separate liquidity model and must not be added to CEX quote-asset depth.
