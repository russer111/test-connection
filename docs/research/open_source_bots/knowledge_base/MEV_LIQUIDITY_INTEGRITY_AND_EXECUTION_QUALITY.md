# MEV, liquidity integrity and execution quality audit

**Review date:** 25 Dec 2026  
**Branch:** research/knowledge-base-expansion  
**Scope:** DEX MEV and sandwich risk, liquidity quality, CEX read-only order-book evidence, realistic paper simulation. No live execution.

## Executive decisions

1. CEX market data remains strictly read-only. CEX venues are reference prices/liquidity signals only, not execution venues.
2. DEX opportunities are discovery + paper simulation only. No signing, approval, broadcast or wallet integration is authorized.
3. Displayed depth, pool TVL and quoted output are not equivalent to executable or durable liquidity.
4. MEV protection is protocol/network/provider-specific. A private transaction path can reduce public-mempool exposure, but must not be represented as universal protection or a guaranteed fill.
5. The system must distinguish observed evidence from inferred manipulation. Spoofing/wash trading/sandwich labels are probabilistic signals, never definitive accusations from one snapshot.

## 1. MEV and sandwich risk

Ethereum's MEV documentation describes transaction ordering, inclusion and exclusion as sources of extractable value. Sandwich attacks use a victim trade's expected price impact, place a transaction before it and another after it, worsening the victim's execution. The docs also note that sandwiching is not atomic in the same way as some arbitrage bundles and carries risk.

Source: https://ethereum.org/developers/docs/mev/

Flashbots Protect describes private-mempool submission intended to hide transactions from frontrunning and sandwich bots, plus configurable privacy/speed/refund settings. It is an Ethereum-specific service path; its advertised benefits do not prove protection on other chains, all builders, all RPC paths or all transaction types.

Sources:
- https://docs.flashbots.net/flashbots-protect/overview
- https://docs.flashbots.net/flashbots-protect/quick-start

**Project requirements**
- Estimate victim-trade price impact before any hypothetical execution; use size-aware route simulation, not spot price.
- Treat public-mempool submission as a higher-risk execution environment.
- Record transaction path/provider and privacy mode as part of evidence; never assume private routing was actually used merely because configured.
- Model inclusion delay, block competition, priority fee/gas, revert probability and adverse price movement.
- Private routing is a mitigation candidate, not an authorization to execute or a guarantee of no sandwich/MEV.
- Keep MEV protection as a protocol-specific adapter capability. Do not silently downgrade to public RPC if the private route fails.
- In paper mode, simulate adverse execution scenarios and compare public vs private-path assumptions without broadcasting transactions.

## 2. Pool depth and price impact

Uniswap defines price impact as the price change caused directly by the trade; it depends on pool liquidity and trade size and changes as pool balances/supply-demand change.

Source: https://support.uniswap.org/hc/en-us/articles/40074715860365-What-is-price-impact

**Project requirements**
- Quote multiple candidate input sizes and retain amount-out / price-impact curve, not one scalar TVL.
- For concentrated liquidity, model liquidity available across the actual price range traversed, not total pool TVL.
- Store route legs, pool IDs, fee tier, block number/hash, quote time and exact base-unit amounts.
- Compute effective average execution price and worst marginal price for the requested size.
- Re-query/re-simulate at preflight; reject stale quote or changed block/route.
- Apply conservative haircuts to liquidity estimates and include gas/fees and residual inventory risk.
- Treat thin pools, shallow ranges, token taxes, transfer restrictions, unusual decimals and fee-on-transfer behavior as explicit unsupported/blocked conditions unless validated.

## 3. CEX read-only order-book evidence and integrity

Binance Spot WebSocket docs define diff-depth updates with first update ID U and final update ID u; the local book must be built from a snapshot plus buffered updates with the documented continuity rules. Binance also documents 10ms SBE depth stream and auto-culling behavior for best-bid/ask SBE events under load; auto-culling means stale queued best-bid/ask updates may be dropped rather than delivered late.

Sources:
- https://developers.binance.com/docs/binance-spot-api-docs/web-socket-streams
- https://github.com/binance/binance-spot-api-docs/blob/master/sbe-market-data-streams.md

**Project requirements**
- Separate BBO, partial depth snapshots, diff-depth stream and trade tape; they are not interchangeable evidence.
- Build local books only under venue-specific snapshot/buffer/sequence rules. On any gap, restart/resnapshot and mark book invalid until rebuilt.
- Record exchange event time, local receive time, processing time, update IDs, connection/session ID and snapshot ID.
- Monitor event lag, receive lag, queue backlog, reconnects, dropped/coalesced events and resnapshot count.
- For SBE auto-culling/BBO, do not infer every intermediate change was observed; it is a current-state signal, not a complete event history.
- Preserve raw message evidence separately from derived/sampled depth features.
- CEX book is a reference benchmark only in this project; never route an order to CEX.

## 4. Manipulation and liquidity-quality signals

The following are candidate indicators, not proof of malicious intent:
- **Cancellation intensity:** cancelled displayed quantity / newly added quantity over short windows.
- **Order lifetime distribution:** unusually short-lived large displayed levels.
- **Depth persistence:** share of displayed size remaining across multiple observations.
- **Trade-to-book conversion:** fraction of displayed liquidity actually consumed by trades.
- **Depth imbalance:** bid/ask size imbalance at several distance bands from mid.
- **Refill rate:** speed/size of replenishment after marketable trades.
- **Price response:** whether large displayed levels meaningfully constrain subsequent price movement.
- **Cross-venue divergence:** reference price and executable depth diverge beyond a calibrated band.
- **Pool liquidity churn:** sudden deposit/withdrawal or range movement relative to recent baseline.
- **Concentrated-liquidity range concentration:** share of active liquidity near current price and how quickly it disappears across small price moves.
- **Trade-size survivability:** quote output and price impact after simulated removal of the largest liquidity contributors.

**Guardrails**
- A single cancellation burst is not enough to label spoofing.
- Do not infer identity or intent from public order-book events.
- Use robust rolling baselines by asset, venue, time-of-day and volatility regime.
- Mark signal confidence and data coverage; if data is incomplete or book invalid, return UNKNOWN rather than a manipulation score.
- Do not use order-book imbalance alone as a directional trade signal.

## 5. Realistic execution simulation

Paper execution must be stricter than a quote comparison:
1. Capture the exact market observation set and its timestamps.
2. Validate source quorum/comparability and book sequence integrity.
3. Estimate size-aware route output from current depth/pool state.
4. Apply fees, gas, price impact, slippage, latency and adverse price movement.
5. Model partial fills, unfilled residual, cancellation ambiguity, refunds and capital lock duration.
6. Reconcile simulated child legs and balances exactly.
7. Reject if net expected edge <= conservative risk/cost buffer.
8. Keep simulated fills distinguishable from observed exchange/chain fills.

Historical replay must preserve event order, source timestamps, sequence IDs, block height, quote validity and data gaps. Never use future information; do not reconstruct an unavailable L2 book from OHLCV bars and then call it execution-grade evidence.

## 6. Proposed paper test cases (not run)

- Large DEX trade with shallow pool depth: price impact exceeds edge; reject.
- Same pool TVL but different concentrated-liquidity ranges: outputs must differ.
- Quote changes after block update: preflight invalidates prior quote.
- Public-mempool adverse sandwich scenario: net edge becomes negative.
- Private route configured but provider unavailable: do not silently downgrade.
- Private route transaction not included: remain pending/unknown; no duplicate send.
- Binance snapshot arrives after buffered updates: apply only valid continuity chain.
- Sequence gap: invalidate local book and resnapshot.
- SBE auto-culling or event lag: mark event history incomplete; do not use as complete raw replay.
- Large displayed order repeatedly cancels without trades: raise low-confidence liquidity-quality signal, not definitive spoofing label.
- Large level is actually traded through: update trade-to-book conversion and persistence.
- Book reconnect/replay duplicates: no double application.
- CEX reference and DEX quote diverge: require fresh comparable observations; don't assume arbitrage.
- Depth disappears during simulated latency: recompute output and block if edge vanishes.
- Missing event/sequence evidence: fail closed for book-dependent signal.

## 7. Disposition

- Flashbots Protect: REFERENCE ONLY, Ethereum-specific private routing mitigation; no execution integration now.
- Ethereum MEV concepts: DESIGN REFERENCE.
- Binance Spot market streams: READ-ONLY DATA ADAPTER CANDIDATE; venue-specific sequence and timestamp guards mandatory.
- Liquidity-quality/manipulation features: EXPERIMENTAL ANALYTICS; confidence-scored, never treated as proof.
- Execution simulation: REQUIRED before any strategy can graduate from signal-only to a separately authorized paper/live stage.

## 8. Limits of this review

This is a documentation and architecture suitability review, not a complete security audit or empirical market-manipulation study. No upstream packages/tests were run, no chain RPC or exchange account was connected, no keys/wallets were used, and no transaction was signed or broadcast.
