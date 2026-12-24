# Historical replay and execution simulation audit

**Review date:** 25 Dec 2026  
**Branch:** research/knowledge-base-expansion  
**Purpose:** decide what historical data and simulator fidelity are required before paper strategy results can be trusted. No software installed or test executed.

## Executive decisions

- Use a staged validation ladder: bars for early signal research; trades/L1 for spread-aware screening; L2/L3 + event replay for execution-sensitive validation.
- Never describe OHLCV-only backtests as execution-accurate.
- Historical replay does not automatically model the market impact caused by our hypothetical order.
- Simulated orders must consume shared displayed liquidity when multiple orders use the same historical book; otherwise results can reuse the same depth repeatedly.
- Queue position, feed latency, order-entry latency, response latency, partial fills, fees, and cancellations must be modeled separately.
- A fast approximate backtest is useful for filtering, but it cannot replace high-fidelity replay.

## 1. Data granularity determines what can be claimed

NautilusTrader documentation ranks execution detail: L3 market-by-order, L2 market-by-price, L1 quotes, trades, then bars. Bars cannot establish intrabar event order, spread, depth or queue position. Even recorded L2/L3 books do not reveal how a hypothetical order would itself have changed the market.

Sources:
- https://nautilustrader.io/docs/latest/concepts/backtesting/data-and-venues/
- https://nautilustrader.io/docs/latest/concepts/backtesting/

Project rule:
- OHLCV: signal discovery and broad historical screening only.
- Trades + L1: spread and basic adverse-move screening; not queue-accurate.
- L2: depth-walk and partial liquidity modeling; queue position still approximate.
- L3: better queue reconstruction when order IDs and event completeness exist.
- Missing/gapped L2/L3: downgrade the claim and block strategies whose edge depends on exact depth/queue.

## 2. Fill models and liquidity consumption

NautilusTrader fill-model docs explain:
- L2/L3 books supply actual recorded levels/sizes and can be walked by the matching engine.
- L1 requires additional slippage/eligibility assumptions.
- Default fill assumptions can be optimistic: a touched limit order can be considered eligible with probability 1 and L1 slippage can default to zero.
- Historical book data is immutable; without liquidity consumption, multiple simulated orders can reuse the same displayed quantity. The engine provides a liquidity-consumption option to track consumed displayed size.
- Randomized fill models need a fixed seed for reproducibility.

Sources:
- https://nautilustrader.io/docs/latest/concepts/backtesting/fill-models/
- https://nautilustrader.io/docs/latest/concepts/backtesting/fill-prices-and-matching/

Project requirements:
- Never inherit permissive default fill assumptions without explicitly overriding and documenting them.
- Use side-aware depth walking and partial fills; no fill beyond recorded eligible liquidity.
- Track liquidity consumed across all simulated strategies sharing the same venue/instrument/time slice.
- Prevent reuse of a single displayed order-book quantity by parallel strategies.
- Record fill-model version, parameters, random seed, data version and replay engine version in every run manifest.
- Model fee schedule by venue, maker/taker status, fee currency, tier and timestamp.
- If L1 or bar data is used, apply conservative slippage distributions calibrated from separate observed execution data; don't claim it reproduces queue behavior.

## 3. Latency and queue position

HftBacktest separates feed latency, order-entry latency and order-response latency. It supports interpolated latency models from observed samples. Its documentation also explicitly warns that market-data replay does not alter the simulated market and therefore does not model market impact; the user order is assumed small enough not to affect the market. Some partial-fill behavior can remain unrealistic for the same reason.

Sources:
- https://hft.readthedocs.io/en/latest/latency_models.html
- https://hft.readthedocs.io/en/latest/order_fill.html
- https://hft.readthedocs.io/en/latest/

Project requirements:
- Keep feed latency (exchange event -> local receive), decision/compute delay, order-entry delay, venue acknowledgement delay and fill-report delay as distinct distributions.
- Use local and exchange timestamps; measure clock offset/uncertainty and reject impossible timestamp orderings.
- Calibrate latency distributions from collected public feed timings and, only in a separately authorized environment, harmless non-executable requests; no order placement is in scope now.
- Queue model must account for volume ahead, cancellations ahead, trades at price, order priority and hidden/iceberg uncertainty where data supports it.
- Treat queue position as a range/uncertainty distribution if L3 identity is unavailable.
- Do not use HftBacktest's accelerated mode for final evidence if its speedups disable queue estimation, order-response latency or partial fills.

## 4. Market impact is a separate missing dimension

A replay engine can walk historical depth but the historical book remains unchanged by the simulated order. This can overstate fills for strategies whose order size is material relative to the book.

Project requirements:
- Estimate participation rate relative to observed volume/depth.
- For material order sizes, apply a conservative market-impact model calibrated independently; report sensitivity bands rather than one precise prediction.
- If the system cannot estimate impact reliably, cap simulated order size to a conservative fraction of depth/volume and mark the run as low confidence.
- For multi-leg DEX/CEX reference arbitrage, simulate DEX pool state changes and route impact; CEX remains a read-only reference, not an execution leg.
- Never extrapolate market impact from a single static depth snapshot.

## 5. Multi-fidelity validation ladder

| Level | Data | Use | Claims allowed |
|---|---|---|---|
| A | OHLCV bars | Signal exploration | Directional hypothesis only |
| B | Trades + L1 | Spread-aware screening | Approximate cost sensitivity |
| C | L2 + event replay | Depth/partial-fill simulation | Conditional execution estimate |
| D | L3 + latency + queue | High-fidelity maker/queue research | Better queue-aware estimate, still no market impact guarantee |
| E | Forward paper shadow | Live feed + no orders | Operational signal/data quality |
| F | Small live pilot | Only after separate explicit authorization and security gates | Realized execution evidence |

A strategy may not graduate based on Level A/B profitability alone if its edge depends on tight spread, order-book imbalance, arbitrage timing, maker queue or partial fills.

## 6. Proposed acceptance tests (not run)

- Two simultaneous simulated strategies cannot consume the same displayed depth twice.
- Large marketable order walks multiple L2 levels and produces correct partial remainder.
- Limit order at touched price is not automatically filled at 100% probability unless policy explicitly chooses that assumption.
- Fixed random seed reproduces the same run.
- Different seed produces a sensitivity distribution, not an altered source dataset.
- Feed/entry/response latencies are applied at distinct stages.
- Delayed response after venue-side fill leaves state pending/unknown until reconciliation.
- L2 sequence gap invalidates book and forces a resnapshot.
- L3 queue model accounts for volume ahead and cancels/trades where evidence exists.
- Market-impact stress test degrades edge as participation rises.
- Missing depth forces lower-fidelity label or blocks depth-dependent strategy.
- Fee tier and fee currency changes alter net P&L exactly.
- Bar-only test report explicitly states no queue/depth/market-impact fidelity.
- Replay can be restarted and yields identical fills, balances and hashes.
- No lookahead: strategy cannot read events whose exchange timestamp is later than decision time.
- Parallel strategy replay uses shared capital and shared market liquidity reservations where required.

## 7. Disposition of candidate frameworks

- NautilusTrader: DESIGN REFERENCE / candidate high-fidelity simulation engine; inspect exact pinned release and test compatibility before considering adoption. Pay attention to default fill assumptions and explicit liquidity-consumption configuration.
- HftBacktest: REFERENCE ONLY for tick replay, queue and latency concepts; explicit market-impact limitation makes it insufficient alone for size-sensitive strategies.
- Freqtrade: REFERENCE ONLY for bar-based strategy screening; its documented candle assumptions are too optimistic for execution-sensitive arbitrage unless supplemented by separate execution simulation.

No framework is approved for direct integration in this audit.

## 8. Scope and limitations

Documentation review only. No packages installed, no upstream tests executed, no market feed/account connected and no order sent. This does not constitute a benchmark or empirical calibration of latency, market impact or queue behavior.
