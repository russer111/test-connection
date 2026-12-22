# Whale Intelligence: wallet performance and positioning research plan

Status: design specification only. No live wallet ingestion, paid data provider, trade execution, or production signal is enabled by this document.

## Purpose

Build a read-only research module that discovers observable large and consistently skilled crypto participants, reconstructs their positions where the underlying venue exposes enough data, measures historical performance without look-ahead, and tests whether their actions add predictive value to BTC and other market forecasts.

The module is an auxiliary evidence source. It must never independently authorize risk, override the risk engine, or trigger real transactions. The project remains capital-preservation-first and Paper Trading only.

## Core research hypothesis

Wallet activity may contain useful information about future price direction, but wallet size and historical win rate alone are insufficient. The testable hypothesis is:

> After accounting for fees, funding, slippage, liquidity, market regime, exposure, and selection bias, a defined cohort of wallets with persistent risk-adjusted skill and/or informative position changes may provide incremental predictive value over the existing market-data baseline.

Insider-information explanations are not assumed. Observed performance can arise from skill, automation, hedging, execution advantage, luck, incomplete visibility, or off-chain positions. The system must not label a wallet as an insider.

## Scope and separation

Track separate data domains; never combine unlike exposures into a fictitious position:

1. On-chain spot and DeFi activity: transfers, swaps, LP deposits/withdrawals, lending collateral, borrow/repay, bridge activity.
2. Venue-native perpetual positions: fills, open positions, realized/unrealized PnL, leverage, funding, liquidations, account equity, where public APIs permit.
3. Centralized-exchange public information: public trader/leaderboard data only where legitimately accessible; no private account data or credentials.
4. Entity and address labels: exchange, custodian, market maker, fund, protocol, bridge, router, contract, bot, unknown, and confidence/provenance.

An on-chain token transfer is not automatically a buy/sell. A wallet's visible long/short on one venue is not its total market exposure. Spot holdings do not prove a directional trade. CEX cold-wallet balances are not individual trader positions.

## Candidate sources to evaluate

- Hyperliquid public API: venue-native fills, positions and account state; useful for reconstructing per-address perpetual exposure. Validate exact endpoint semantics, historical retention, rate limits and data completeness against official docs before integration.
- Nansen Smart Money: candidate for labelled-wallet discovery and performance metadata. Treat labels and PnL as vendor-derived claims; independently validate a sample.
- Hyperdash: candidate for Hyperliquid cohort/leaderboard/position discovery. Third-party API; verify commercial terms, pricing, freshness, reproducibility and data rights before use.
- Bitquery: candidate for indexed perpetual fills, positions, funding and liquidation data across supported venues. Verify venue coverage and field semantics.
- Public chain RPCs and explorers: independent transaction-level verification, with chain-specific parsers and archival limitations.
- Dune and public datasets: research/validation and candidate discovery, not assumed real-time feeds.

No paid subscription or provider commitment is authorized by this plan. Prefer official public APIs and self-verifiable data first. Provider outage, missing history or stale data must be visible and must not silently fall back to fabricated values.

## Wallet discovery and identity quality

Maintain a versioned wallet registry with:
- address, chain, venue, first/last observed timestamps;
- entity label and label source, confidence, evidence and last verification;
- wallet type and exclusion reason;
- linked-address hypotheses as edges with confidence, evidence and method;
- discovery source, collection timestamp and raw-record hashes.

Do not merge addresses into one entity solely because they transact together or share a funding source. Keep raw addresses separate; entity clustering is a probabilistic overlay. Never treat a labelled exchange/custodian/contract/bridge as a discretionary trader. Keep unknown wallets in a separate cohort until reviewed.

## Performance measurement

For venue-native derivatives, reconstruct position lifecycle from fills and snapshots, then calculate:
- realized PnL and mark-to-market unrealized PnL;
- net PnL after trading fees and funding, with slippage model shown separately;
- ROI against a clearly defined equity or risk-capital denominator;
- win rate with trade definition stated (round-trip, position lifecycle, or daily mark);
- average win/loss, payoff ratio, expectancy, profit factor;
- maximum drawdown, downside deviation, volatility, Sharpe/Sortino where sample permits;
- exposure, leverage, liquidation distance, concentration and time in market;
- holding-time distribution, turnover and trade frequency;
- performance by asset, direction, market regime and time horizon.

For spot/on-chain, reconstruct token inventory using explicit lot accounting (FIFO or weighted average, versioned and disclosed), include swaps and transfers where ownership continuity is supported, and mark unknown cost basis as unknown. Do not count transfers between suspected self-owned addresses as trades. Separate realized from unrealized PnL. Exclude airdrops, OTC, bridge movements and LP accounting from simple win-rate calculations unless their cost basis and economic meaning can be reconstructed.

A single win rate is never a sufficient quality measure. A 75–90% historical win rate is a candidate-screening clue only, not a hard requirement. A high hit rate with rare catastrophic losses must rank poorly.

## Minimum evidence and anti-bias controls

- Use rolling out-of-sample evaluation; freeze each cohort/ranking at time t and score only subsequent outcomes.
- Store the full candidate universe, including failed, inactive and delisted wallets. Do not preserve only winners.
- Apply minimum trade count, minimum active months and minimum notional/liquidity thresholds; publish sample size and uncertainty.
- Correct for multiple testing and winner's curse when screening thousands/millions of wallets.
- Measure persistence across 30/90/180-day and longer windows, not only the best recent interval.
- Include inactive wallets and survivorship exits in cohort reports.
- Separate discovery data from evaluation data where possible; prevent future labels and future transactions from leaking into historical ranks.
- Use timestamped point-in-time snapshots and retain raw data/provenance for reproducibility.
- Compare against simple baselines: buy-and-hold, market momentum, funding/oi-only, random matched wallets and risk-matched benchmark portfolios.
- Include fees, funding, spread, slippage, latency and capacity constraints before declaring an edge.
- Report confidence intervals and the number of wallets/periods tested. Do not publish a 75–90% claim without a defined denominator and sample.

## Signal construction

For each asset and horizon, produce separate features:
- cohort net directional exposure and its change;
- number and notional share of independently verified skilled wallets on each side;
- concentration (is one address dominating?);
- synchronized entry/exit across independent entities;
- position additions/reductions, not merely current long/short state;
- leverage and liquidation proximity;
- wallet skill score and data-confidence score;
- venue, chain and source coverage/freshness.

Do not infer a market-wide long/short signal from a single exchange cohort. Keep venue-specific measures separate, then combine only in a higher-level model with explicit coverage weights.

A candidate wallet score should combine risk-adjusted net performance, consistency, drawdown, sample size, recency decay and data confidence. The score must be calibrated on out-of-sample forward prediction, not hand-tuned to maximize historical win rate. Cohort consensus should be weighted by both evidence quality and independent entity count, not raw wallet count or raw USD notional alone.

## Validation protocol

Evaluate whether whale features improve the existing baseline forecast:
- horizons: 15m, 1h, 4h, 24h and 7d;
- outcomes: forward return, direction, realized volatility and adverse excursion;
- metrics: incremental out-of-sample log loss/Brier score for direction, calibration, precision/recall at fixed coverage, net strategy expectancy after costs, drawdown and turnover;
- ablations: baseline without whale features vs baseline plus each feature family;
- regime slices: trend, range, high volatility, low liquidity, major news and funding stress;
- lead/lag analysis: distinguish leading behavior from reaction to price moves;
- delayed-observation simulation: test realistic API polling and alert latency.

A feature is not promoted because it correlates with price in-sample. Require repeated out-of-sample improvement across multiple windows and no material degradation in capital-risk metrics. Keep it informational until evidence passes.

## Fail-closed data quality

Every observation carries source, venue/chain, native instrument, address, event time, receive time, sequence/block identifiers, snapshot/delta status, parser version, raw payload hash and quality flags.

Mark data degraded when:
- stale, missing, duplicated, out-of-order or future-dated;
- a sequence gap or reorg is unresolved;
- position reconstruction is incomplete;
- cost basis or entity identity is uncertain;
- provider coverage/rate limit is exceeded;
- venue status or market mapping is ambiguous.

Never convert unknown exposure to zero. Never silently interpolate positions. Low-confidence or degraded wallet data must not contribute to an actionable directional feature.

## Phased implementation

1. **Research inventory and schemas:** source matrix, legal/terms review, wallet registry, raw event envelope, position and performance definitions.
2. **Offline historical prototype:** start with one venue with public per-address perpetual fills/positions (Hyperliquid is the first candidate), use archived/reproducible data, no production ingestion.
3. **Independent validation:** compare reconstructed PnL/positions against official venue account views or independently published reference data for a stratified sample.
4. **Point-in-time backtest:** prevent look-ahead and survivorship bias; include transaction costs and delayed observations.
5. **Read-only collector:** only after parser, sequence, persistence and recovery tests; no secrets or trading endpoints.
6. **Paper Trading feature:** expose cohort consensus and wallet-skill evidence as a small-weight auxiliary factor; log every contribution and abstention reason.
7. **Promotion gate:** only promote after long-running paper evaluation shows stable incremental value and no unacceptable drawdown impact.

## Security and project boundaries

- No trading, signing, order placement, withdrawal or private account endpoints.
- No exchange credentials required for public wallet monitoring.
- Do not deanonymize people or assert real-world identities from wallet behavior.
- Respect provider terms, API rate limits, privacy and applicable law.
- No production secrets in the Android APK; all collection, history, scoring and model logic remain server-side.
- No paid data source, live deployment, PR merge or spending is authorized by this document.

## Initial research conclusion

This is a promising research direction but not a proven trading edge. Public research and vendor tooling show that wallet discovery and performance reconstruction are feasible. Evidence also shows that copying leaderboard winners can fail after costs, while wallet clustering, incomplete exposure and survivorship bias can make apparent performance misleading. The project's objective is therefore to test incremental predictive value, not to copy whales.


## Research references

These sources informed the initial assessment. Vendor descriptions are treated as claims to validate, not independent proof of performance.

- Nansen, Smart Money methodology and wallet labels: https://academy.nansen.ai/articles/2132837-smart-money-101
- Nansen, PnL tracking, realized/unrealized PnL and win-rate definitions: https://nansen.ai/post/understanding-nansens-pnl-tracking-a-guide-for-crypto-traders
- QuantumFlow, Hyperliquid wallet study and out-of-sample copy experiment (published 6 November 2026): https://quantumflow.tech/learn/hyperliquid-whale-tracking/
- Carnegie Mellon CHI 2024, *Stranger Danger? Investor Behavior and Incentives on Cryptocurrency Copy-Trading Platforms*: https://www.andrew.cmu.edu/user/nicolasc/publications/Kawai-CHI24.pdf
- Gemayel & Preda, *Herding in the cryptocurrency market: A transaction-level analysis*, Journal of International Financial Markets, Institutions and Money (March 2024): https://www.sciencedirect.com/science/article/pii/S1042443123001750
- Hyperdash, Hyperliquid trader leaderboard and position API overview (third-party provider; validate terms and coverage): https://hyperdash.com/learn/hyperliquid-leaderboard-api
- Bitquery, perpetual DEX data and field coverage: https://docs.bitquery.io/docs/perpetuals/
- Deep Blue Alpha, 369-wallet Ethereum PnL snapshot study (independent research; methodology and selection limitations apply): https://deepbluealpha.io/research/ethereum-whale-wallet-profitability-pnl-study


## Hyperliquid-first source assessment (23 December 2026)

Official Hyperliquid documentation exposes public read-only account state for perps (`clearinghouseState`), spot balances (`spotClearinghouseState`), user fills/history, funding and non-funding ledger updates through the Info API. WebSocket subscriptions include `userFills`, `userEvents`, `userFundings`, and account/asset state channels. This makes Hyperliquid a practical first venue for a narrowly scoped prototype, subject to endpoint retention and rate-limit tests.

Important history caveat: the official historical-data page says archive uploads are approximately monthly, are not guaranteed timely, and may be missing; it describes node fill datasets separately. Therefore, a new collector should begin recording a point-in-time event history as soon as it is implemented, rather than assuming a complete official archive exists.

Bitquery currently documents roughly 30 days of Hyperliquid trades, candles, funding and liquidations in its GraphQL API, with older data through Parquet/Data Store arrangements. Its stated coverage and retention are vendor claims and need a sample audit, terms review, cost check and independent reconciliation before use. Do not make a paid commitment at this stage.

Hyperliquid official references:
- Info API perps and account state: https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/perpetuals
- Info API spot balances: https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint/spot
- WebSocket subscriptions: https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/websocket/subscriptions
- Rate limits: https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/rate-limits-and-user-limits
- Historical data and archive caveats: https://hyperliquid.gitbook.io/hyperliquid-docs/historical-data
- Bitquery Hyperliquid historical coverage: https://docs.bitquery.io/docs/perpetuals/hyperliquid/hyperliquid-historical-data/
- Nansen API endpoint overview: https://docs.nansen.ai/api/overview
