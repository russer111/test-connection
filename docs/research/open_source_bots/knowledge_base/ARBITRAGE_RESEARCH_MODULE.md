# Multi-Asset Arbitrage Research Module

**Status:** approved research direction; documentation only; not implemented or enabled for live execution.  
**Date:** 2026-12-25  
**Branch:** `research/knowledge-base-expansion`  
**Parent project:** THORCHAIN BTC ACCUMULATOR / multi-asset Crypto Intelligence & Capital Protection Platform

## 1. Purpose and boundaries

Create a dedicated, modular research and paper-trading direction for identifying executable price discrepancies across crypto assets, trading pairs, DEXs and (where legally and technically appropriate) venues.

The goal is not to maximize the number of alerts or chase headline spreads. The goal is to establish whether a route can be executed with fresh, independently validated data, sufficient liquidity, bounded downside and positive net results after all costs.

The cash-based USDT arbitrage pattern described in the 25 Dec 2026 discussion is explicitly **out of scope for live strategy development**. This module excludes cash exchange loops, opaque cash counterparties, third-party bank transfers, account rotation, structuring, and any attempt to evade AML/KYC or source-of-funds controls. The research focus is cashless crypto-to-crypto and crypto-to-stablecoin markets on appropriately accessible venues.

No real orders, wallet signing, transaction broadcast, automatic execution or movement of user funds is authorized by this document. The first implementation stages are read-only data collection, offline analysis and paper simulation. Any future live execution requires a separate explicit user authorization and legal/security readiness review.

## 2. Strategy families

### 2.1 Stablecoin-quoted spot arbitrage

Examples: SOL/USDC, SOL/USDT, ETH/USDC, ETH/USDT. Compare executable buy and sell routes across pools or venues. Do not treat a displayed mid-price or last trade as an executable quote.

### 2.2 Non-stablecoin pair / relative-value round trips

Examples: SOL/ETH, ETH/BTC-representations, SOL/RAY, SOL/JUP. Measure the complete closed cycle in the starting asset:

- Asset A -> Asset B -> Asset A.
- Compare final quantity of A with initial quantity.
- Include both swap fees, price impact, slippage, network costs and any route-specific charges.
- Separately mark the result to an independent reference currency (for example USD or BTC) so that an increase in the starting asset is not confused with an increase in total portfolio value.

A two-leg A/B then B/A conversion is not automatically arbitrage. It is profitable only when the executable round trip returns more A after every cost, or when it forms part of a separately justified relative-value strategy with explicit inventory and exit risk.

### 2.3 Triangular and multi-hop arbitrage

Examples: USDC -> SOL -> ETH -> USDC; BTC-representation -> WETH -> SOL -> BTC-representation. Search cycles over a graph of executable markets. Validate the entire route at the intended size, not each edge independently at unrelated sizes or timestamps.

### 2.4 Cross-DEX / cross-venue arbitrage

Compare pools or order books within one chain or across supported venues. Cross-venue strategies must account for inventory location, withdrawal/deposit availability, venue limits and rebalancing costs. Do not assume assets can be transferred instantly after a signal.

### 2.5 Cross-chain opportunities

Research separately. Model bridge/settlement delay, finality, bridge or issuer risk, wrapped-asset basis, failed/partial transfers, liquidity on both sides, and the possibility that the spread disappears before the destination asset arrives. Cross-chain routes are not treated as atomic unless the specific protocol demonstrably provides atomic semantics.

## 3. Asset representation policy: native BTC vs tokenized BTC

Native BTC on Bitcoin L1 is not suitable for repeated low-latency DEX round trips where Bitcoin confirmation/transfer time is part of every cycle. Keep native BTC primarily as a holding/valuation asset and a separate source of market data.

For smart-contract DEX research, evaluate tokenized BTC representations only as distinct assets, not as interchangeable BTC:
- WBTC;
- cbBTC;
- tBTC;
- BTCB or other chain-specific representations only after separate review.

For each representation record its exact chain and contract address, issuer/custody or mint/burn model, redemption path, reserve attestations, freeze/blacklist powers, bridge dependencies, liquidity, pool depth, depeg history and jurisdiction/availability constraints. Never merge balances or prices across representations without an explicit conversion and risk model. A ticker alone is not an asset identity.

## 4. Initial research universe (candidates, not endorsements)

- Solana: SOL/USDC, SOL/USDT and liquid non-stable pairs such as SOL/RAY or SOL/JUP, subject to current depth and token verification.
- Base: ETH/USDC and eligible liquid token pairs.
- Arbitrum: ETH/USDC and eligible liquid token pairs.
- Ethereum: WETH and reviewed BTC representations; gas and liquidity may make small spreads uneconomic.
- TRON: investigate USDT transfer economics and eligible markets, but do not assume it is a preferred DEX arbitrage venue.
- THORChain: retain as a distinct native cross-chain swap/quote route; include inbound/outbound network costs, protocol liquidity fees, quote expiry, confirmation and refund states.

Solana, Base, Arbitrum and the listed pairs are starting research candidates only. Their current fees, liquidity, access, legal status and executable profitability must be measured at research time. Do not infer current profitability from chain speed or nominal network fees.

## 5. Data integrity and low-latency market-data architecture

Data quality is a safety gate, not a cosmetic metric.

Required inputs:
- WebSocket market streams where supported: order-book snapshots/deltas, trades, pool state/reserves and venue status.
- REST/quote APIs for initial snapshots, recovery, route discovery and independent verification.
- Per-event exchange timestamp, local receive timestamp, source, sequence/version, market/pool identity and raw payload reference.
- Order-book sequence/checksum validation; on gap, stale data, checksum mismatch or malformed update, invalidate the book and resnapshot before use.
- Independent source comparison where genuinely independent sources exist. Avoid counting multiple aggregators that depend on the same underlying pool/venue as independent confirmation.
- DEX executable quotes for the exact proposed input amount and route; distinguish indicative price, quote, simulation and confirmed execution.
- Clock synchronization and measured end-to-end data/quote/decision latency.

Fail closed: stale, missing, inconsistent, out-of-order or unverified market state must suppress the signal and block any execution path. Never silently carry forward a last-known book as current.

## 6. Quote and profitability validation

For each candidate route and exact input size calculate:
- executable input/output amounts and quote timestamp/expiry;
- pool or order-book depth and expected price impact;
- all swap/trading fees, gas/network fees, priority fees and aggregator/protocol charges;
- slippage bound and worst acceptable output;
- transfer, deposit, withdrawal and rebalancing charges where applicable;
- asset-specific costs and risks, including wrapped-token basis and bridge costs;
- expected completion time and probability of route failure/partial completion;
- capital utilization and inventory opportunity cost;
- gross spread, all-in net P&L in the starting asset, and independently marked portfolio P&L.

Use integer/fixed-point or exact decimal arithmetic for amounts and ledger values. Never use binary floating-point for balances, fills, fees or realized P&L.

A signal is eligible only when net expected value remains positive after conservative cost and slippage assumptions, data freshness is within a measured strategy-specific threshold, liquidity covers the intended size, and the route has a defined failure/exit policy. Thresholds must be empirically calibrated; do not hardcode a universal latency or spread threshold without tests.

## 7. Execution safety design (future only; not authorized or implemented)

- Prefer same-chain routes and pre-positioned inventory for early research because this avoids waiting for an inter-chain transfer after a signal. Pre-positioning creates inventory, custody, venue and rebalancing risk; it does not eliminate risk.
- Build a route state machine: prepared -> revalidated -> submitted -> partially filled/confirmed -> completed, failed, expired or recovery-required.
- Revalidate quote age, route, balances, permissions, limits and risk authorization immediately before any future submission.
- Apply per-order notional, per-asset exposure, per-venue exposure, daily loss and aggregate capital reservations.
- Bind risk authorization to the exact normalized asset(s), chain/contract, route, side, quantity, min output, maximum input, fees, quote expiry and idempotency key.
- Treat two independent swaps as non-atomic unless proven otherwise. Explicitly model first-leg success / second-leg failure and partial fills.
- Define bounded unwind/hedge policy before considering a route. Emergency unwind itself can lose money; no guarantee of recovery.
- On disconnect, stale state, sequence gap, unexpected fill, unknown submission outcome or reconciliation mismatch: halt new routes, preserve evidence, reconcile balances/orders and require safe recovery.
- Never assume exactly-once order submission. Use idempotent client identifiers where supported and reconcile ambiguous outcomes against venue state.
- Keep CEX connectivity read-only during research, consistent with the project-wide boundary. DEX signing/broadcast and all live execution remain disabled unless separately authorized.

## 8. Required observability and evaluation metrics

Record every discovered opportunity, including rejected and missed signals:
- data age, source health, sequence/checksum status and cross-source dispersion;
- quote age, quote expiry and time from observation to decision;
- expected vs simulated/actual output and slippage;
- route latency, transaction confirmation/finality and failure state;
- fill rate, partial-fill rate, failed-route rate and recovery time;
- gross and net P&L in the starting asset and independent reference currency;
- fees by category, price impact, liquidity consumed and inventory utilization;
- rejected-signal reason and risk-gate decision;
- strategy, data, fee model, execution model and configuration versions.

Do not evaluate only successful fills. Include missed opportunities, rejected routes, failures, tail losses and capital idle time to avoid survivorship and selection bias.

## 9. Research and validation ladder

1. **Universe and contract verification:** identify exact chain, token contract, venue/pool and legal/availability constraints.
2. **Read-only data capture:** collect snapshots, deltas, trades, pool state and quote responses with timestamps and raw evidence.
3. **Data-quality tests:** stale data, sequence gaps, out-of-order events, checksum failure, reconnect/resnapshot, clock drift and duplicate events.
4. **Offline route replay:** reconstruct executable paths at historical sizes; avoid look-ahead and unrealistic simultaneous quotes.
5. **Cost and liquidity calibration:** benchmark gas, fees, price impact, partial fills, route expiry and rebalancing.
6. **Forward shadow mode:** observe live data and log signals without signing, submitting or moving funds.
7. **Paper execution:** model latency, failure, partial fills, adverse selection and recovery; compare simulated outcomes with observed quotes.
8. **Operational/security/legal review:** API terms, data licensing, jurisdictional access, custody, key isolation, transaction simulation, monitoring and incident response.
9. **Optional limited live pilot:** only after sustained evidence, explicit separate user approval, small risk budget and all safety gates. This is a future decision, not an implied authorization.

## 10. Candidate research adapters

Evaluate official documentation and current terms before adoption:
- Jupiter quote/swap APIs for Solana route discovery and quote validation;
- Uniswap routing/quote interfaces for EVM networks;
- 1inch Pathfinder/quote interfaces for EVM route discovery;
- venue-native WebSocket order books and REST snapshots for market integrity;
- THORChain quote/streaming-swap interfaces for native cross-chain route research.

These are candidate interfaces, not selected production dependencies. Review rate limits, quote semantics, transaction payloads, approval/allowance behavior, MEV exposure, data rights, API terms, security posture and version stability. Do not copy or integrate third-party code without the project's supply-chain/license review.

## 11. Project-wide non-negotiable constraints

- Capital preservation and risk control outrank headline yield and signal count.
- No cash-based USDT loops or AML-control evasion.
- No automatic live execution, signing or broadcasting without a separate explicit user authorization.
- CEX remains read-only for market data/analytics.
- All third-party code and dependencies require security, license and performance review before integration.
- Keep research documents and prototypes on the research branch; do not merge into `foundation/modular-bot` without explicit approval.
- Do not spend Railway credits or subscribe to paid data providers without a measured need and approval.
- No claim of implementation, testing or profitability until verified by actual tests and recorded evidence.

## 12. Initial research priorities

1. Solana same-chain two-leg and triangular routes, stablecoin and non-stablecoin pairs.
2. Base and Arbitrum same-chain routes, with explicit gas and liquidity comparison.
3. Cross-DEX price/quote comparison and order-book/pool depth validation.
4. Tokenized BTC representation risk/contract/issuer review before any WBTC/cbBTC/tBTC pair is admitted.
5. THORChain route economics as a separate cross-chain strategy.
6. Cross-chain bridges and inventory rebalancing only after same-chain methods are measured.

**Current status:** this document records an approved research direction only. No adapters, scanners, WebSocket collectors, wallets, keys, orders, transactions, paper execution or live execution were created or run as part of this documentation update.
