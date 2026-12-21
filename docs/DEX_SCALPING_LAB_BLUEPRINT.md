# DEX Scalping Lab — deferred module blueprint

**Research date:** 2026-12-21  
**Status:** approved for documentation and future research only; implementation explicitly deferred.  
**Product area:** DEX-only spot scalping and execution research.  
**Repository:** `russer111/test-connection`  
**Working branch:** `feature/btc-paper-valuation-history`

## 1. Purpose and product decision

Add a separate portal module named **DEX Scalping Lab**. It will research, rank and paper-test short-horizon spot opportunities on established, high-liquidity decentralized exchanges and aggregators, with user-controlled wallets as the eventual execution model.

This is not a request to build a conventional high-frequency bot that maximizes trade count. Its objective is capital preservation first and only then a modest, repeatable **quote-currency-denominated** net return. It is an independent trading sleeve and is not required to convert profits back into BTC. The module must be willing to do nothing for long periods.

**Execution remains out of scope.** The first implementation stage, when eventually authorized by the roadmap gate, is read-only research and historical replay. The next stage is paper trading. Wallet connection, transaction construction, signing, broadcasting or autonomous execution are separate future security decisions and are not authorized by this document.

## 2. Scheduling and dependency gate

This module is deliberately placed behind all current core work. Do not start implementation, deploy workers, connect wallets, create signing infrastructure or allocate funds until all of the following are completed and accepted:

1. The primary trading core has completed its debugging, integration and operational acceptance; its data-quality, persistence, BTC valuation, risk and paper-ledger gates are verified.
2. The paused Transaction Security Guard (TSG) work has been explicitly resumed, completed and reviewed by the user.
3. The paused THOR AI HUB (AIH) work has been explicitly resumed, completed and reviewed by the user.
4. The user explicitly authorizes starting DEX Scalping Lab research implementation.

The order of TSG and AIH resumption is not fixed here; neither may be resumed by implication. This module must not delay or divert resources from the core. It is a documented future product direction, not an active sprint.

## 3. Operating principles

- DEX spot only in the initial scope. No CEX account/deposit dependency, no centralized exchange execution, no margin, no leverage, no perpetuals, no lending and no borrowing.
- Non-custodial architecture as the eventual target: assets remain in a user-controlled wallet; the portal must never request or store seed phrases or raw private keys.
- Read-only public data first; paper trading only after research-data quality is accepted.
- No live signing or broadcasting in the initial product. A later signer, if ever approved, must be isolated from analytics and strategy processes and require a separate explicit authorization.
- No withdrawal permissions, custodial balances, pooled user funds or discretionary asset management.
- Use only an allowlist of established protocols, chains, token contracts and pools that pass measurable liquidity, depth, history and security gates.
- Exclude newly launched, anonymous, low-liquidity, honeypot-like, fee-on-transfer, transfer-restricted and otherwise unverified tokens from the initial strategy universe.
- No trade is a valid result. If evidence is stale, sources disagree, execution cost is uncertain or the edge is marginal, reject the opportunity.
- Every decision must be explainable, reproducible and stored with its source lineage, timestamp, configuration and risk decision.
- Third-party bots and SDKs are research material only; review provenance, license, dependencies and security before considering reuse.

## 4. DEX landscape and initial protocol shortlist

DEX rankings move quickly and differ by methodology. DefiLlama's live DEX rankings expose 24-hour, 7-day and 30-day volume, while protocol coverage spans many chains. Rankings must therefore be refreshed periodically and must never be treated as a permanent allowlist. Volume alone is not proof of executable depth, organic activity or safety.

### Initial research candidates

| Ecosystem | Candidate venues / infrastructure | Role in the study | Important caveat |
|---|---|---|---|
| Solana | Jupiter, Raydium, Orca, Meteora | Jupiter as routing/quote layer; selected underlying AMMs as pool-level sources | Very fast market changes, priority fees, slot/block timing, token-launch and spoofed-liquidity risks |
| Ethereum and EVM L2s | Uniswap (v2/v3/v4 where applicable), PancakeSwap, Aerodrome/Velodrome | Major AMM venues and concentrated-liquidity pool research | Gas cost can dominate small trades; chain-specific deployments and contract versions must be verified |
| EVM routing / intent layer | 1inch, Uniswap Trading API / UniswapX, CoW Protocol | Compare executable routes, transaction simulation and intent-based execution models | Aggregator is not the underlying venue; quote quality, fees, resolver/filler behavior and settlement model differ |
| Cross-chain BTC-native extension | THORChain | Later research for BTC-denominated routes and connection to the accumulator | Not assumed suitable for sub-second scalping; outbound settlement/finality and route costs differ materially from same-chain swaps |

This shortlist is a research starting point, not a final integration commitment. Hyperliquid is not included in the initial scope because its current core use case and market structure include perpetual trading; a separate spot-only suitability review would be required before consideration. Pump.fun and newly launched-token venues are excluded from the initial capital-preservation universe.

### Venue admission and retention policy

A protocol/chain/pool is eligible only after a measured review of:
- sustained 30-day and 7-day spot volume, not one-day spikes;
- TVL and, more importantly, executable depth at the intended trade size;
- pool age, liquidity concentration and distribution across independent LPs;
- actual swap fees, price impact and route availability;
- chain reliability, congestion, reorg/finality model and RPC/provider diversity;
- verified contract addresses, audits, upgrade/admin/hook permissions and incident history;
- token contract risk, holder concentration, transfer restrictions and liquidity withdrawal patterns;
- data coverage, source disagreement, latency and historical completeness;
- route simulation success and realized quote-to-execution quality in paper/observation mode.

The universe should be small and curated. A protocol may be popular yet a particular pool or token pair can still be unsafe or too thin. Admission is per chain, contract version, token and pool—not just by brand name.

## 5. Data and market-structure subsystem

The module must not rely on a single aggregator quote as its entire market model.

### Required observations

- On-chain pool state: reserves or concentrated-liquidity ranges, active liquidity, tick/price state, fee tier, pool address and block/slot.
- Independent reference prices and route quotes from more than one suitable source where available.
- Swap/trade events, pool updates, volume, buy/sell flow and liquidity changes.
- Token metadata and verified contract identity.
- Gas/priority-fee estimates, network congestion and transaction inclusion/finality observations.
- Quote request/response timestamps, source identity, raw-payload hash, latency and error/timeout history.
- Transaction simulation result and route details where the provider supports them.
- Realized outcome evidence from completed public transactions for later quote-quality calibration.

### Data-quality requirements

- Preserve event time, receive time and persistence time separately.
- Validate block/slot progression, provider continuity and reorg/fork behavior.
- Reject stale pool states, impossible reserves, malformed values, missing fee data and inconsistent token decimals.
- Keep source-specific health and latency; do not merge sources into a misleading single green status.
- Store raw observations immutably with normalized records and versioned parsing logic.
- Distinguish a quote, a simulated transaction, a submitted transaction and a finalized swap. They are not equivalent evidence.
- Measure quote-to-realized-output error by venue, route, pair, trade size, volatility regime and latency bucket.

## 6. Candidate strategy families (research hypotheses only)

No strategy is approved as profitable. The following are hypotheses to evaluate, not automatic trading instructions:

1. **Short-horizon momentum / continuation:** detect unusual trade flow and price acceleration only when depth confirms the move and net execution costs remain acceptable.
2. **Liquidity-imbalance / microstructure:** observe concentrated-liquidity changes, pool reserve shifts, aggressive swap flow and short-lived dislocations; reject signals based on one source or one anomalous block.
3. **Mean reversion after temporary dislocation:** only for established, liquid pairs with independent reference prices and enough depth to exit.
4. **Cross-pool / cross-aggregator price divergence:** compare routes across approved pools and aggregators, but count an opportunity only if both legs are executable, inventory is available and all network/transaction costs are included.
5. **Quote-asset inventory and rotation:** evaluate whether moving inventory among approved pairs improves expected net results after conversion costs, quote-asset exposure, liquidity and exit risk. Any cross-chain movement remains a separate, human-reviewed operation.

Avoid strategies whose expected edge depends on front-running, sandwiching, exploiting users, manipulating pools, wash trading, toxic MEV or unverified private order flow. No strategy should assume that a quoted price will still exist when a transaction lands.

## 7. Net edge and trade economics

The decision metric is conservative **net result in the pair's quote asset** (for example USDC or USDT), with native-asset and per-chain accounting. USD/BTC equivalents are portfolio-level reporting views for risk aggregation only; they are not trade-conversion targets.

At minimum, the model must include:
- input and output token amounts at conservative executable prices;
- pool/venue fees and aggregator/platform fees;
- gas, priority fees, validator tips or other inclusion costs;
- price impact and slippage under actual size;
- quote age and expected price movement during transaction latency;
- failed/reverted transaction costs and retry risk;
- token transfer taxes or restrictions (preferably reject such assets);
- MEV/sandwich exposure and route-specific execution quality;
- any conversion between quote assets that is actually required by the proposed route; do not assume or require conversion back to BTC;
- inventory, portfolio concentration and exit liquidity;
- uncertainty margin and a minimum expected edge threshold.

A positive quoted spread is not an edge. A trade is eligible only if conservative net expected value remains positive after all known costs and a safety margin. If costs cannot be bounded, the proposal is rejected. Paper fills must model latency, failed inclusion, partial route failure where relevant, and adverse price movement; instant fills at mid-price are prohibited.

## 8. Capital-protection and transaction-security controls

The DEX module must consume the central deterministic risk engine; it must not create a parallel risk authority or override global pause.

Required controls:
- per-trade notional cap, per-token cap, per-chain cap and total DEX exposure cap;
- daily loss and rolling drawdown limits; consecutive-loss cooldown;
- minimum pool depth and maximum price-impact limits for the exact order size;
- maximum quote age, route simulation age and block/slot lag;
- independent reference-price deviation limits;
- chain congestion, RPC disagreement, sequencer/validator outage and finality circuit breakers;
- protocol/token/pool denylist and emergency pause on exploit, admin change or abnormal liquidity withdrawal;
- strict approval minimisation: exact-amount approvals where possible, no unlimited approvals by default, and approval revocation monitoring;
- transaction simulation and human-readable decoded transaction intent before any future signature;
- allowlisted chain ID, router/program, contract addresses, token mints, recipient and spend limits;
- explicit expiry/deadline and minimum-received constraints;
- reject unknown instructions, unexpected delegate/authority changes, unexpected recipients or unexplained calldata;
- independent wallet policy and signer boundary, with no seed phrase or raw private key ever sent to the portal;
- append-only audit log of proposal, risk decision, simulation, approval, signature request, transaction ID and settlement evidence if a later live phase is separately approved.

A wallet connection alone must not grant trading authority. Read-only wallet observation and transaction signing must be separate capabilities. A transaction that cannot be fully decoded and validated is rejected.

## 9. Portal experience

DEX Scalping Lab should have these pages/panels:

- **DEX Universe:** eligible chains, protocols, venues, tokens and pools with volume, TVL, executable depth, fees, data freshness and security status.
- **Market Scanner:** ranked candidates with spread, flow, volatility, depth imbalance, price impact and source agreement.
- **Route Comparator:** direct pool vs aggregator routes; input/output, fees, gas, price impact, expected net result and quote timestamp.
- **Strategy Research:** hypotheses, parameters, dataset version, replay results, walk-forward tests and failure cases.
- **Paper Desk:** simulated positions, fills, fees and equity in each pair's quote asset, per-chain inventory and drawdown, plus separate USD/BTC-equivalent portfolio reporting and rejection reasons.
- **Risk Cockpit:** per-chain/protocol/token exposure, stale-data flags, circuit breakers, pause state and audit history.
- **Execution Review (future, disabled):** decoded transaction plan, contract/program allowlist checks, simulation, exact approvals, min received and human approval. This page must not be built as an active signer before a separate security decision.

Every signal should show why it appeared, what evidence supports it, what invalidates it, what costs were assumed and why the risk gate accepted or rejected it.

## 10. Testing and graduation gates

1. **Protocol and contract research:** verify official documentation, source repositories, contract/program addresses, version history, licenses, audits and incident record.
2. **Historical data validation:** quantify gaps, reorgs, source disagreement, stale data and survivorship/selection bias.
3. **Deterministic replay:** reproduce candidate signals and route economics from immutable point-in-time observations.
4. **Adversarial tests:** stale quotes, sudden pool withdrawals, malicious token metadata, fee-on-transfer behavior, RPC disagreement, reorg, congestion, failed simulation, sandwich movement and price impact shocks.
5. **Paper forward test:** run without signing or broadcasting; compare quotes with public realized swaps and conservative latency assumptions.
6. **Statistical acceptance:** adequate sample size and observation window, out-of-sample and walk-forward performance, net return and drawdown in each quote asset, tail loss, turnover, exposure, failed-trade rate and cost attribution. Also report consolidated USD/BTC-equivalent portfolio risk without treating those reporting conversions as trades.
7. **Independent security review:** threat model, contract/program allowlist, wallet permissions, transaction decoder, signer isolation, supply-chain and incident runbook.
8. **Separate user decision:** no progression to any live wallet signing or broadcasting without a new, explicit, narrowly scoped approval.

No fixed profit target is promised. A module that fails to demonstrate a robust edge remains a research/scanner tool or is shelved.

## 11. Third-party architecture and source study

Study, do not wholesale install:
- Jupiter Swap API v2: routing competition, quote-only mode, assembled transactions, managed landing, fees and route quality.
- Uniswap Trading API: route discovery, transaction construction, balance/allowance checks, gas estimate and transaction monitoring.
- 1inch: Pathfinder routing, split routes, Fusion intent execution, MEV protections and security controls.
- CoW Protocol: intent/solver model and settlement architecture (future source review required before selection).
- Raydium, Orca and Meteora: pool state, concentrated-liquidity mechanics, swap event streams and program/contract boundaries.
- THORChain: BTC-native cross-chain swap mechanics and finality/refund/outbound economics.

The existing Hummingbot/NautilusTrader source study remains useful for event processing, connector boundaries, state ownership, telemetry and reproducible research. Their CEX order-management abstractions must not be copied as a DEX transaction engine.

Every candidate codebase/SDK requires exact-version pinning, license review, dependency and install-script inspection, secret/network-access tracing, static analysis and isolated tests before any integration. Never run third-party bot code with a wallet or secrets available during the audit.

## 12. Initial technical architecture proposal

Keep the module behind the existing platform boundaries:

- DEX adapters: protocol-specific read-only RPC, WebSocket, quote and analytics interfaces.
- Normalizer: chain-aware asset/pool identifiers, decimals, event/block metadata and provenance.
- Market-state store: immutable raw evidence plus validated pool/trade/quote snapshots.
- Scanner: venue-neutral feature and candidate generation; no transaction signing.
- Route evaluator: compare direct pools and aggregators using executable-size economics.
- Strategy research: deterministic replay and versioned experiments.
- Paper broker: simulated DEX swaps with latency, fees, failed inclusion and adverse movement.
- Risk adapter: submit proposals to the central risk engine; no bypass.
- Portal/API: display evidence, costs, decisions and audit records.

A later transaction builder/signer would be a separately isolated capability and is not part of this architecture's first implementation.

## 13. Research sources checked on 2026-12-21

- DefiLlama DEX rankings and volume methodology/dashboard: https://defillama.com/dexs
- Uniswap Trading API integration guide: https://developers.uniswap.org/docs/trading/swapping-api/start-building/integration-guide
- Uniswap quote API and route simulation: https://developers.uniswap.org/docs/api-reference/aggregator_quote
- Uniswap routing and simulation explanation: https://support.uniswap.org/hc/en-us/articles/46932289118733-How-does-routing-work
- 1inch DEX aggregation and route economics: https://1inch.com/blog/post/what-is-a-dex-aggregator
- 1inch security and MEV protections: https://1inch.com/security
- 1inch risk management whitepaper: https://1inch.com/assets/1inch-risk-management-whitepaper.pdf
- Jupiter Swap API v2 documentation/source: https://github.com/jup-ag/docs/blob/main/swap/index.mdx
- Jupiter order/execute flow: https://github.com/jup-ag/docs/blob/main/swap/order-and-execute.mdx
- Jupiter custom Metis route/build guide: https://developers.jup.ag/docs/guides/how-to-build-a-custom-swap-with-metis
- Jupiter quote-to-execution gap and latency/MEV discussion: https://developers.jup.ag/blog/why-you-dont-get-what-you-were-quoted
- THORChain aggregator architecture: https://dev.thorchain.org/aggregators/aggregator-overview.html
- 2026 CoinGecko CEX & DEX Trading Activity Report: https://assets.coingecko.com/reports/2026/Coingecko-2026-CEX-DEX-Trading-Activity-Report.pdf

## 14. Research interpretation and limitations

The current DefiLlama ranking is a moving snapshot and must be rechecked at implementation time. The 2026 CoinGecko report describes the broader market and is not a guarantee of liquidity in a particular pool. Aggregator documentation describes provider capabilities and design claims; it does not independently prove realized execution quality for our wallet, route, size or latency. Security claims, audits and MEV protections reduce specific risks but do not make protocols risk-free.

This document is a product/architecture blueprint, not a completed security audit, legal opinion, profitability validation or authorization to trade. No third-party code was copied, installed or executed. No wallet was connected, no transaction was built/signed/broadcast, no deployment was made and no funds were used.


## 15. Revised capital model: independent multi-chain DEX trading sleeve

The user's clarified direction supersedes the earlier BTC-only return assumption in this blueprint. DEX Scalping Lab may trade and account in USDC, USDT or another approved chain-native quote asset. It does **not** need to convert each winning trade back into BTC. BTC accumulation remains the separate core strategy. The two modules share portfolio-level risk visibility, but do not share an execution mandate.

### Capital segregation

- Define a dedicated DEX risk sleeve as a hard cap on capital allocated to this module; the cap is a percentage and an absolute amount, configurable by the user after paper evidence exists.
- Keep the main BTC accumulator allocation outside this sleeve. Never automatically top up the scalping sleeve from the BTC reserve or from another portfolio module.
- Use separate, user-controlled wallets/sub-wallets per chain and strategy. Do not mix long-term holdings with active trading inventory.
- Maintain separate accounting for each chain and quote asset: starting equity, realized/unrealized P&L, fees, gas, failed swaps, open inventory, drawdown and available balance.
- Keep a small native-token gas reserve outside the strategy's tradable notional. If gas reserve is insufficient, the bot stops opening positions; it must not silently sell core assets to refill it.
- Do not bridge funds automatically during a trading session. Cross-chain rebalancing is a separate, human-approved operation with its own bridge, finality and counterparty risk assessment.
- No automatic capital recycling across strategies. Profits remain in the sleeve until a scheduled risk review; withdrawals back to the main portfolio are user-controlled.
- A hard global stop disables new entries across all chains. Chain-specific stops can disable one venue without affecting the core BTC accumulator.

### Suggested rollout limits (proposal, not authorization)

- Stage 0: 0% real capital; read-only and historical research.
- Stage 1: 0% real capital; paper trading with a virtual sleeve and realistic costs.
- Stage 2: only after statistical acceptance, independent security review and a new explicit user decision, consider a very small pilot. A conservative starting hypothesis for review is 0.5–1.0% of liquid portfolio capital in total across the DEX sleeve, not per chain. This is a discussion range, not a recommendation or permission to fund it.
- Within any future sleeve, cap a single position initially at no more than 5–10% of sleeve equity, with lower limits for volatile/long-tail tokens. Limits must be calibrated from liquidity, volatility, stop distance and loss budget rather than treated as universal safe values.
- Stop the session on a pre-defined daily loss, rolling drawdown, consecutive execution failures, source-quality degradation or abnormal chain/protocol event. Do not increase limits to recover losses.

No capital allocation is active or implied by this document. The user must choose and explicitly authorize any real allocation later.

### Quote assets and pair families

- **Primary accounting/quote assets:** USDC and USDT, with exact chain-specific contract/mint addresses verified from issuer and chain sources. Treat bridged/wrapped variants as distinct assets; do not assume same-chain tickers are interchangeable.
- **Solana:** begin with SOL/USDC and SOL/USDT as liquid reference markets. Research established ecosystem tokens such as JUP and RAY; BONK and WIF may be considered only in a separate high-volatility tier with much stricter depth, holder and contract screening. Jupiter routes should be compared against underlying Raydium, Orca and Meteora pools where data allows.
- **Base:** begin with ETH/USDC and major stablecoin routes; research AERO and other tokens only if pool depth, route quality and verified contract controls pass. Aerodrome and Uniswap are the main venue candidates.
- **BNB Smart Chain:** begin with BNB/USDT and BNB/USDC; research CAKE and other liquid ecosystem tokens after contract, holder and pool review. PancakeSwap is the primary venue candidate.
- **TRON:** TRX/USDT is the natural reference pair; study SunSwap V3/V4 and selected SUN/JST pools only if real executable depth and fee/energy economics justify it. TRON is a secondary venue for this module, not automatically a cheap high-frequency venue.
- **TON:** TON/USDT is the reference pair; STON.fi first, DeDust second. TONCO may be monitored. Current aggregate DEX turnover is materially smaller than Solana/Base/BSC, so TON remains observation-only until individual pools prove enough depth for the intended order size.
- **Ethereum mainnet:** keep for research and occasional larger-notional route comparison, not default small-ticket scalping. High DEX turnover does not cancel the gas-cost disadvantage on small trades.
- Other networks (Arbitrum, Polygon, Avalanche, Near, Monad, etc.) enter only through periodic measured rankings and full admission review; no chain is included solely because it advertises low fees.

Token examples above are research candidates, not endorsements, buy recommendations or a fixed allowlist. The production watchlist must be generated dynamically from verified contract identities, sustained volume, executable depth, trade count, liquidity distribution, source agreement and security gates. Exclude new launches by default; any later exception requires a separate high-risk sandbox with a tiny isolated paper budget and must never leak into the normal strategy universe.

### Current chain landscape snapshot (2026-12-19/20)

DefiLlama's chain DEX volume snapshot ranks Base, Ethereum, Solana and BSC as the largest listed spot DEX ecosystems by 30-day turnover; TRON is materially smaller, and TON's DEX venues are much smaller still. The exact order varies by snapshot and methodology. This supports a practical first research order:
1. Solana — high activity and fast low base transaction fees, but priority fees, congestion, MEV and token-launch risk matter.
2. Base — meaningful spot volume and low L2 execution fees, but total transaction cost includes an Ethereum L1 security component.
3. BNB Smart Chain — substantial DEX activity and broad stablecoin liquidity; pool fee tiers and token/contract risk remain relevant.
4. TRON — stablecoin-heavy ecosystem and SunSwap, but contract energy/bandwidth and pool fee tiers must be included.
5. TON — active native DEX ecosystem but current tracked turnover and liquidity are too small to assume scalable scalping capacity.
6. Ethereum mainnet — very deep overall markets, but often uneconomic for small frequent swaps after full gas cost.

This is a research priority, not a fixed ranking or promise of low-cost execution. Measure actual end-to-end costs per route and order size at run time.

### Cost model update

The previous "convert result to BTC" requirement is removed from the strategy's per-trade gate. Instead:
- Evaluate net P&L in the pair's quote asset (USDC/USDT) and chain-native asset units.
- Maintain a separate portfolio-level valuation in a common reporting unit (USD and BTC equivalents) for risk aggregation only; reporting conversion is not an instruction to trade or convert.
- Include both entry and exit pool fees, aggregator/platform fees, gas/priority fees, price impact, slippage, latency/adverse selection, failed/reverted transaction costs and stablecoin depeg/issuer/bridge risk.
- Treat USDC and USDT as separate exposures and chain-specific token contracts as separate assets. Monitor peg deviation and issuer/bridge risk.
- The strategy may retain quote assets or rotate between approved pairs; any conversion of realized profits to BTC is optional, user-directed treasury management, not a mandatory strategy step.

### High-volatility token risk tier

Create three distinct universes:
- **Tier A — liquid core:** large, established tokens and stablecoin pairs with sustained depth and reliable pricing. Eligible for normal paper strategies.
- **Tier B — liquid volatile:** established ecosystem tokens with higher realized volatility but sufficient depth and exit liquidity. Smaller position limits, higher edge hurdle and shorter maximum holding period.
- **Tier C — speculative/new/meme:** new launches, thin pools, concentrated holders, uncertain authorities or highly unstable liquidity. Excluded from the normal scanner and all real-capital strategies by default. May be used only for offline research or isolated paper experiments.

For Tier B, require multiple independent price/flow sources, holder concentration checks, sellability simulation, pool-liquidity withdrawal alerts, maximum price impact and conservative stop/timeout logic. No single automated honeypot or audit badge is sufficient. Any unknown, upgradeable, pausable, blacklistable, fee-changing or transfer-restricted behavior is a rejection unless explicitly understood and accepted in a separately reviewed sandbox.

## 16. Additional sources for the revised model

- DefiLlama chain spot DEX volume rankings: https://defillama.com/dexs/chains
- DefiLlama Solana chain metrics: https://defillama.com/chain/solana
- DefiLlama BNB Chain metrics: https://defillama.com/chain/bsc
- DefiLlama TON DEX rankings: https://defillama.com/dexs/chain/ton
- Solana transaction fee documentation: https://solana.com/developers/docs/core/fees
- Base transaction fee components: https://www.base.org/payments
- PancakeSwap swap fee tiers: https://docs.pancakeswap.finance/trade/pancakeswap-exchange/trade
- SUN.io swap fee tiers: https://docs.sun.io/trade/trading-fee/
- TON transaction fee model: https://docs.ton.org/foundations/fees
- STON.fi AMM and pool model: https://help.ston.fi/hc/en-us/articles/28370513630364-How-does-STON-fi-work-as-an-AMM-protocol
- DeDust TON DEX activity and custom pool fees: https://t.me/s/dedust_en
- Token risk and honeypot-check limitations: https://docs.dexdata.org/guides/evm-honeypot-checks

The snapshot is time-sensitive and must be refreshed before implementation. Network fees are only one component of transaction cost; low nominal gas does not imply low round-trip cost or a profitable scalp.
