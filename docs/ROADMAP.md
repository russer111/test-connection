# Roadmap

## Project-wide economic objective and currency model
The platform-wide objective is to grow the initial capital through sufficiently researched, risk-controlled opportunities across assets, pairs, venues and quote currencies. BTC accumulation is the dedicated objective of the THORChain BTC Accumulator module only; it is not a universal objective for all strategies. Other modules may trade and account in USDC, USDT or other approved native quote/settlement assets. The platform may evaluate temporary rotation between BTC and stablecoins in either direction when the complete expected benefit exceeds conversion costs and risks. Strategy P&L and drawdown remain in native accounting currency; consolidated USD/BTC-equivalent views are a separate reporting/risk layer. No forced BTC conversion is assumed. See [Capital Growth and Multi-Currency Trading Objective](CAPITAL_GROWTH_AND_MULTI_CURRENCY_TRADING_OBJECTIVE.md).

## Phase 0 — foundation
- modular package layout, typed contracts, configuration and paper-only risk gate
- tests for configuration, stale-data rejection and risk limits
- no private keys, deposits, withdrawals or live order placement

## Current core engineering gate — BTC Paper Observer integrity hardening

**Position-bearing atomic persistence is implemented and CI-verified; production activation remains disabled.** The observer now validates journaled positions, the approved quorum policy, canonical source pins and raw observations inside the same transaction that writes the valuation snapshot, exact policy pin and observer-cycle row. SQLite rollback/replay coverage and a targeted PostgreSQL position-bearing observer-versus-fill concurrency test have passed CI.

The remaining core work is adversarial hardening: complete replay-payload and indexed-field verification for the standalone BTC snapshot writer, add tests for full-ledger/position-table mismatch and policy-pin replay tampering, and complete an independent lock-order/deadlock review. Preserve the existing fail-closed behavior and Paper Trading only; do not activate production scheduling, live execution or deployment as part of this milestone.

Implementation evidence and the historical audit trail are recorded in [BTC Paper Observer Position Atomicity](BTC_PAPER_OBSERVER_POSITION_ATOMICITY_PLAN.md).

## Phase 1 — THORChain data MVP
- Midgard: pools, pool stats, swap history and actions for analytics
- THORNode: network state and quote endpoint for current swap estimates
- BTC accumulation signal: target allocation, configurable cadence/threshold, quote-aware minimum order size
- Telegram alerts and a minimal web status page
- replay historical data and run a 2–4 week paper forward test

## Phase 2 — Intelligence foundation and market history
- typed source/event/observation/signal contracts, source registry and provenance
- historical BTC, THORChain and tracked-asset OHLCV; chart API and data-health checks
- fundamental profiles and versioned knowledge base
- no predictive claims until point-in-time datasets and out-of-sample validation exist

## Phase 3 — news and event monitoring
- RSS/Atom, official API, webhook and WebSocket adapters with source health tracking
- deduplication, event clustering, source-confidence labels and correction tracking
- portal news/event feed and Telegram high-severity alerts
- primary-source corroboration for critical security, chain and exchange events

## Phase 4 — analytics and historical pattern research
- multi-timeframe indicators, volatility/regime detection, event studies and historical analogs
- sample counts, uncertainty, realistic fees/slippage and walk-forward validation
- store forecasts, evidence, invalidation conditions and outcomes for calibration

## Deferred Phase 4.4 — Technical Market Intelligence (TMI)

**Status:** design documented; implementation is deferred until the current BTC Paper Observer atomicity gate and the relevant market-data reliability/storage gates are complete. This entry does not authorize parallel collectors, paid data subscriptions or strategy activation.

- Build a versioned technical-feature engine for trend/moving averages, momentum, volatility, volume/participation, market structure, Fibonacci zones and objectively defined chart patterns.
- Provide multi-timeframe chart analysis with source provenance, live-vs-closed candle state, freshness, gaps, venue and estimated-data labels.
- Use TradingView Lightweight Charts as the initial renderer candidate; calculate indicators on the controlled server and feed charts only through our API. Recheck licensing before adopting any proprietary chart library.
- Treat Fibonacci, candlestick and chart patterns as hypotheses; compare them with non-Fibonacci/random baselines and require objective pivot confirmation timestamps.
- Combine independent evidence families without double-counting correlated indicators; relative strength versus BTC is optional context, alongside order-flow quality and venue-specific execution economics.
- Validate each strategy in its native quote/accounting currency with point-in-time data, chronological holdouts, walk-forward tests, multiple-testing controls and realistic fees/slippage/latency. Use BTC-denominated benchmarks for the THORChain accumulator only; use quote-asset-appropriate baselines for other strategies.
- Send only explainable candidates into the existing risk-gated Paper Trading pipeline. No live execution, leverage or automated transaction signing.

Detailed specification: [Technical Market Intelligence plan](TECHNICAL_MARKET_INTELLIGENCE_PLAN.md).

## Phase 5 — central capital-protection layer
- independent deterministic risk engine shared by all strategies and LP managers
- stale/conflicting-data circuit breakers, exposure/liquidity limits, scoped/global pause and kill switch
- portfolio risk cockpit, stress scenarios and simulated protective proposals
- fault-injection tests for price gaps, depegs, exploits, chain halts and provider outages

## Phase 6 — volatility discovery and execution research
- universe filtering by liquidity, age, volume, spread and venue availability
- realized volatility (multiple windows), ATR, volume z-score, spread/depth and price impact
- alerts only; no automatic scalping until fills and fees are modelled
- WebSocket order book/trade streams, partial fills, latency and queue-position assumptions

## Phase 7 — arbitrage and DEX LP research
- centralized exchange triangular/cross-venue price checks
- DEX quote comparison, pool ranking, net-yield simulation and LP position tracking
- only call an edge actionable when net expected value remains positive after all costs and conservative safety margins
- inventory-aware execution simulation; cross-chain transfer arbitrage remains disabled until settlement and counterparty risks are modelled

## Phase 8 — production review
- independent security review, monitoring, backups, access control, deployment hardening
- explicit user approval and separate opt-in for any live execution or protective action
- start with tiny limits and exchange API keys without withdrawal permission
- live protection remains disabled until operational, security and recovery tests pass

## Deferred Phase 9 — DEX Scalping Lab (not active)

**Execution gate:** do not begin implementation until the core trading engine is debugged and accepted, the paused TSG and AIH work have each been explicitly resumed and completed, and the user separately authorizes this module. TSG and AIH remain paused until explicit resumption; this roadmap entry does not resume them.

- DEX spot only; no CEX account/deposit dependency, no leverage/perpetuals, no lending or borrowing.
- Start with read-only protocol/pool research, then deterministic replay, then paper trading. No wallet signer, transaction signing or broadcasting in the initial scope.
- Candidate ecosystems: Solana (Jupiter routing with selected Raydium/Orca/Meteora pools); Ethereum/EVM L2s (Uniswap, PancakeSwap, Aerodrome); route/intent research (1inch, UniswapX, CoW); later BTC-native route research through THORChain.
- Maintain a small allowlist based on rolling volume, executable depth, pool age, contract/token risk, chain reliability, data quality and realized quote quality—not brand popularity alone.
- Integrate with the central risk engine; require conservative net edge in the pair's quote asset (primarily USDC/USDT) after pool/platform fees, gas/priority fees, price impact, slippage, latency, MEV exposure and failure costs. BTC conversion is optional treasury management, not a strategy requirement.
- Operate from a separately capped DEX risk sleeve and segregated user-controlled per-chain wallets; never auto-top-up from the BTC reserve or bridge during a trading session.
- Research priority: Solana, Base and BNB Chain first; TRON secondary; TON observation-only until depth proves adequate; Ethereum mainnet mainly for larger-size route studies. Refresh priorities using rolling DEX volume and executable pool depth.
- Split assets into liquid-core, liquid-volatile and speculative/new tiers; new/thin/meme assets are excluded from real-capital strategies by default.
- Treat no-trade as a valid outcome; fail closed on stale/conflicting data, uncertain costs, unsafe token/pool, RPC disagreement or failed simulation.
- Require historical replay, adversarial tests, paper forward testing, statistical acceptance and independent security review before considering any separately approved live capability.

Blueprint: [DEX Scalping Lab](DEX_SCALPING_LAB_BLUEPRINT.md).

## Deferred Phase 4.5 — Whale Intelligence (future analytics research; not active)

**Execution gate:** defer implementation until the core trading engine and current market-data reliability/storage milestones are completed and the user explicitly prioritizes this module. This roadmap entry records scope only; it does not authorize parallel implementation or paid data services.

- Discover public wallets/accounts and maintain provenance, label confidence and entity-clustering evidence.
- Reconstruct positions and performance separately for on-chain spot/DeFi and venue-native derivatives; never infer a complete portfolio from one address or venue.
- Rank by risk-adjusted net performance, expectancy, drawdown, consistency, sample size and data confidence. A 75–90% win rate is only a candidate-discovery clue.
- Measure whether current position changes and independent cohort consensus add out-of-sample predictive value to the existing market-analysis baseline.
- Preserve point-in-time snapshots, unsuccessful/inactive candidates and raw evidence; control look-ahead, survivorship and multiple-testing bias.
- First venue candidate: Hyperliquid public read-only data, subject to historical coverage, semantics, rate-limit and independent reconciliation tests.
- Reuse the wallet registry, entity evidence and performance ledger as shared foundations with the future Copy Trading module, while keeping Whale Intelligence analytics and Copy Trading eligibility/execution logic strictly separate.
- No trade copying, signing, order placement, paid data provider, or production signal is enabled by this phase.

Detailed design: [WHALE_INTELLIGENCE_RESEARCH_PLAN.md](WHALE_INTELLIGENCE_RESEARCH_PLAN.md).

## Deferred Phase 4.6 — AI Model Intelligence & Orchestration (internal research/engineering capability)

**Status:** design documented; implementation deferred until the BTC Paper Observer integrity gate and relevant market-data/storage reliability gates are accepted. This is not the customer-facing AIH module; AIH remains paused.

- Maintain a dated catalogue of current hosted and open-weight models, exact versions, free quotas, API availability, licences, commercial-use terms, privacy/retention rules and regional availability.
- Benchmark multiple independent providers on sanitised project tasks: market research, source criticism, Russian-language reasoning, code generation/review, test design, security analysis and structured data extraction.
- Build reusable task contracts and model-specific prompts with bounded scope, evidence requirements, output schemas and acceptance criteria.
- Consider controlled, read-only delegation to approved providers only after manual evaluation demonstrates measurable value.
- Compare outputs and disagreements; do not treat model consensus as proof. Verify facts against primary sources and code through deterministic tests/CI.
- Keep secrets, exchange credentials, wallet material and production access out of prompts and model tools. Models cannot override risk gates, execute trades, merge changes or deploy.
- Record model/version, prompt version, data references, results, review, verification and cost/quota usage. Re-evaluate when providers or versions change.
- No paid API, provider account, autonomous code writes or production integration is authorized by this roadmap entry.

Detailed specification: [AI Model Intelligence & Orchestration](AI_MODEL_INTELLIGENCE_AND_ORCHESTRATION.md).
