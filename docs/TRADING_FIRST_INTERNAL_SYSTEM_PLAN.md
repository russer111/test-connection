# Trading-First Internal System Plan

**Decision date:** 2026-12-23  
**Status:** Proposed execution baseline — supersedes the public-portal-first delivery priority  
**Repository:** `russer111/test-connection`  
**Working branch:** `feature/btc-paper-valuation-history`

## 1. Corrected objective

The immediate product is **not** the public portal or Android application. It is the owner's private trading and research system needed to:

1. observe real markets across THORChain and selected other chains;
2. discover and rank trade candidates across assets, pairs, DEXs and quote currencies;
3. validate market/token/route quality and estimate the complete cost of a trade;
4. run reproducible Paper Trading against live market observations and fresh executable quotes;
5. identify which strategies have positive, repeatable net expectancy after all costs;
6. move to a small, isolated, manually approved real-money pilot as soon as objective safety and evidence gates are met.

The platform-wide objective remains risk-adjusted growth of capital across multiple assets and currencies. THORChain BTC Accumulator is a separate strategy/module; BTC is not the accounting or profit target for every strategy. P&L is recorded in each strategy's native quote currency, with optional portfolio-level reporting equivalents.

**Profit is an objective, not a promise.** No strategy moves to real capital because a backtest, a few winning trades, or a signal win-rate looks attractive.

## 2. Priority change

The earlier public-portal-first plan is no longer the execution priority. The public-facing product, monetization, broad Android UI, AIH, AI orchestration, TMI expansion, Whale Intelligence, Copy Trading execution, DEX Scalping Lab and automated LP management are deferred. Their research and existing code/docs are preserved.

The internal operator interface should be only as large as needed to inspect data quality, candidates, quotes, Paper Trading, risk decisions, positions, P&L and system health. Reuse the current FastAPI/static portal; do not rebuild the frontend.

## 3. Minimum internal trading system

Build and validate one integrated path:

`market discovery → source validation → canonical market state → quote/route evaluation → strategy candidate → central risk gate → Paper broker → append-only ledger → P&L and monitoring`

Required capabilities:

### A. Market and asset observation

- Canonical identity is `chain_id + contract/mint address` (or protocol-native asset identifier), never symbol alone.
- Store raw observations immutably with provider, endpoint, source timestamp, receive timestamp, block/slot, sequence/version where applicable, payload hash and quality flags.
- Normalize prices, decimals, units, pools, routes, fees and quote currencies.
- Record stale data, gaps, provider disagreement, reorgs, sequence breaks and rate limits as explicit quality states.
- Track liquidity and executable depth at the intended trade size, not only reported TVL or 24h volume.
- Separate discovery/reference prices from executable quotes. A chart price is not an executable price.

### B. Initial chain/provider scope

Do not attempt every chain at once. Build pluggable adapters, then begin with:

1. **THORChain** — mandatory first route family: Midgard for pool/swap/volume history and THORNode or a fresh quote endpoint for protocol state and swap quotes.
2. **Solana** — read-only Jupiter quote adapter first; quote requests without a taker can be used without constructing a transaction.
3. **One EVM network** — choose Base or Arbitrum only after a short liquidity, gas-cost, token coverage and data-provider assessment. Start with read-only route quotes (for example 0x) and independent pool data.

The first EVM network is a measured choice, not a permanent architecture constraint. Add more chains only when the data/quote adapter, monitoring and Paper execution model are ready. Keep the system multi-chain by design.

### C. Candidate and token discovery

Use a broad discovery source to find pools and candidates, then independently verify important facts. Candidate ranking should consider:
- liquidity and depth at our actual intended order size;
- pool age, volume quality, trade count and concentration;
- price impact and route availability in both directions;
- token contract/mint identity and verified metadata;
- mint/freeze/upgrade authorities where applicable;
- transfer restrictions, taxes, honeypot-like behaviour and sellability;
- holder concentration, deployer/creator concentration and related wallets where data is available;
- pool ownership/LP concentration and liquidity withdrawal risk;
- source agreement and observation freshness.

A provider's score or “verified” label is a clue, not proof of safety. Unknown or contradictory critical facts mean **no trade**, not a guessed safe result. Do not initially chase brand-new micro-cap launches or illiquid pump tokens.

### D. Quote and cost engine

Every candidate trade must be evaluated using a fresh, size-specific quote. Calculate:
- buy and sell route outputs, not just spot price;
- DEX/protocol/liquidity fees;
- network gas/inbound/outbound fees and priority fees;
- aggregator/integrator fees;
- slippage and price impact at actual size;
- bridge/cross-chain costs and delay where relevant;
- failed/reverted/refunded transaction costs;
- expected adverse price movement during execution;
- opportunity cost and time-in-position.

Compare more than one independent route/source where available. Persist the full quote and source metadata. A quote that is stale, expired, materially inconsistent or not reproducible is not executable evidence.

For THORChain specifically, preserve the streaming-swap option as a strategy parameter and compare it with a single swap using the complete quote/fee/time outcome. Never cache inbound addresses or reuse an expired quote: fetch a new quote and deposit instructions immediately before any separately approved manual action.

### E. Strategy lab

Start with a small number of falsifiable strategy families rather than many bots:
1. THORChain route/streaming-swap efficiency and relative-value opportunities;
2. trend/momentum on liquid multi-chain pairs;
3. cross-venue relative-value/price dislocation, only where both legs and settlement costs are measurable;
4. mean reversion only after the data set demonstrates it is worth testing.

A signal is a proposal, not an instruction to trade. Every strategy has its own parameters, native quote currency, risk budget, benchmark, version and immutable result history. Do not merge unrelated strategies into one P&L.

### F. Paper Trading realism

Paper Trading must consume live observations and fresh route quotes, not merely candle close prices. Model:
- quote expiry and route changes;
- realistic bid/ask and price impact;
- gas/priority fee variation;
- slippage and adverse selection;
- partial execution or failed route where applicable;
- chain confirmation/finality delay;
- token taxes/restrictions where applicable;
- capital reservation, concurrent positions and portfolio limits.

Backtests on candles are for screening only. Use chronological holdouts, walk-forward tests, point-in-time data, realistic costs and multiple-testing controls. Keep every attempted and failed strategy variant in the research record.

## 4. Safety and real-capital progression

### Stage 0 — read-only observation

No wallets, private keys, signing or transactions. Confirm source reliability, asset identity, quotes, route coverage, freshness and data storage.

### Stage 1 — shadow signals

Run candidate generation continuously against live data. Record what the bot would have done, the quote at signal time, subsequent executable quotes and why each candidate passed or failed the filters. No simulated fill yet if quote quality is insufficient.

### Stage 2 — Paper Trading

Enable the Paper broker only after quote/fee/market-state contracts are validated. Reconcile every simulated fill, fee, position and P&L movement with the append-only ledger. Run strategies separately and measure net expectancy, drawdown, exposure, turnover, fee burden, quote-to-fill slippage and failure rate.

A preliminary sample such as 100 closed trades may be useful for screening, but it is not proof of an edge. Advancement requires an agreed sample size appropriate to strategy frequency, a forward observation period, more than one market/liquidity condition, positive out-of-sample net expectancy and acceptable drawdown. Thresholds must be written before the test, not chosen after seeing results.

### Stage 3 — small manual live pilot

Only after explicit user approval and documented acceptance gates:
- separate, limited pilot capital and a dedicated wallet/account;
- bot remains read-only and generates a trade ticket with route, quote, fees, expiry, maximum size, invalidation conditions and risk rationale;
- user independently checks and signs/sends through a trusted wallet/interface;
- no private key, seed phrase or signing authority is placed in the bot, portal or Android APK;
- record transaction hash and reconcile actual fills, fees and realised P&L against the expected quote;
- hard stop on stale data, provider disagreement, abnormal slippage, drawdown limit, token safety uncertainty or ledger mismatch.

This is semi-manual execution, not autonomous trading. It is the shortest safer path to real execution evidence without rushing a signing system.

### Stage 4 — optional automation

Automated signing/order submission is outside the current scope. It requires a separate explicit decision, security design/review, isolated signer, transaction simulation, strict allowlists, spend/position caps, kill switch and independent audit. The previously paused Transaction Security Guard work remains paused unless the user explicitly resumes it. No transaction execution is activated by this plan.

## 5. Risk and evidence gates

Central risk gate must reject or mark UNKNOWN when:
- any required price, pool, route, fee or chain state is stale/missing;
- source identity or asset contract is ambiguous;
- independent sources materially disagree;
- liquidity/depth is insufficient for intended size;
- expected net edge does not exceed all estimated costs plus a safety margin;
- quote expiry, gas, slippage or execution delay invalidates the candidate;
- token sellability/contract permissions are uncertain;
- portfolio, position, concentration or drawdown limits would be breached;
- ledger, position or policy reconciliation fails.

Track at minimum:
- realised and unrealised P&L in native quote currency;
- net expectancy per trade and per unit of risk;
- max drawdown and time under water;
- fees/gas as a share of gross edge;
- expected vs realised slippage;
- fill/revert/refund rate;
- liquidity and concentration exposure;
- turnover, capital utilisation and holding time;
- performance by chain, venue, pair, strategy version and market regime.

A high win rate alone is not an acceptance criterion.

## 6. Lowest-cost infrastructure

Use what already exists before buying anything:
- existing GitHub repo, CI and current FastAPI/Python code;
- existing Railway development project and PostgreSQL, after a safe branch/release-path reconciliation;
- one API process and one combined market-observer/strategy worker initially; avoid microservices, Kubernetes, Redis/Kafka and paid feeds until measurements prove they are necessary;
- public/read-only provider endpoints and free tiers for the first prototype, within documented rate limits and terms;
- local Docker/DEMO for repeatable integration tests; Railway for a small always-on internal observer only when its deployment branch is correct.

Do not add paid CoinGecko/market-data plans, paid RPC, AI providers or additional infrastructure until a measured coverage/latency gap blocks a specific test and the user approves the cost. Free-tier quotas, caching and availability are not production SLAs; record those limitations.

## 7. Immediate work sequence

1. **Release-path and branch safety:** reconcile the current working branch, Draft PR #34 and Railway's currently configured source branch. No merge/rebase/force-push/history rewrite. Do not deploy the large feature branch blindly.
2. **Code inventory:** map existing collectors, canonical market-data stores, quote adapters, strategy interfaces, Paper broker, risk gate and portal views to the required path. Mark each as working/tested, partial, missing or provider-blocked.
3. **THORChain first vertical slice:** live pool/asset state → fresh quote → fee/slippage/net-edge calculation → candidate record → shadow signal → Paper outcome → journal and report.
4. **Multi-chain observer:** add Solana quote-only adapter and one EVM quote-only adapter after choosing the EVM chain from liquidity/cost evidence. No signing.
5. **Candidate discovery and safety filters:** broad pool discovery, canonical token registry and independent safety checks.
6. **Paper strategy evaluation:** small pre-registered strategy set, walk-forward/forward tests and reproducible reports.
7. **Internal control screen:** only the pages needed to inspect data, signals, risk decisions, Paper portfolios, P&L and service health.
8. **Manual live pilot readiness review:** only after gates pass and user explicitly approves.

## 8. Delivery target

Planning estimate, not a guarantee:
- **1–2 weeks:** internal THORChain read-only/shadow pipeline and a reproducible quote/cost report, if the existing core components pass the inventory.
- **2–4 weeks:** first end-to-end THORChain Paper Trading strategy and journal, plus initial Solana/EVM quote observers if provider and integration work is straightforward.
- **4–8 weeks:** multi-chain internal Paper Trading lab with a small strategy set, monitoring and reproducible evidence; begin live manual-pilot readiness review if gates pass.

The calendar estimate must be revised after the code inventory. Strategy validation may take longer than implementation; a profitable strategy cannot be scheduled or guaranteed.

## 9. External technical references reviewed

- [THORChain connecting/data-source guide](https://dev.thorchain.org/concepts/connecting-to-thorchain.html) — Midgard, THORNode and RPC responsibilities.
- [THORChain swap quickstart](https://dev.thorchain.org/swap-guide/quickstart-guide.html) and [streaming swaps](https://dev.thorchain.org/swap-guide/streaming-swaps.html) — fresh quote, fee and streaming-swap considerations.
- [THORChain public quote/MCP quickstart](https://swap.thorchain.org/developers/quickstart) — read-only quote flow and source metadata.
- [CoinGecko API on-chain DEX data](https://www.coingecko.com/en/api/dex) and [endpoint overview](https://docs.coingecko.com/reference/endpoint-overview) — multi-network token/pool discovery and plan-dependent limits/caching.
- [Jupiter Swap API](https://github.com/jup-ag/docs/blob/main/swap/index.mdx) — Solana quote-only flow without a taker; production execution is a separate path.
- [0x Swap API quickstart](https://docs.0x.org/docs/introduction/quickstart/swap-tokens-with-0x-swap-api) and [API overview](https://docs.0x.org/api-reference/api-overview) — EVM route aggregation, quote, allowance and execution boundaries.

---
This plan reprioritizes delivery around the owner's private trading system. It does not enable live trading, signing, wallet custody, automatic order placement, paid data plans or additional infrastructure.

## 10. Initial code inventory — 2026-12-23

This is a repository-code inventory of the current Draft PR branch, not a production-runtime health claim.

| Area | Confirmed existing code | Current status against the internal trading path |
|---|---|---|
| THORChain market access | `providers/thorchain.py`: read-only Midgard pools/depth history and THORNode swap quote client with transient retry; `collector.py::collect_once` already fetches available pools and persists `ThorchainPoolSnapshot` rows | **Partial.** Pool snapshot collection is integrated, but its stored rows have limited provenance; the collector does not yet persist Midgard depth-history on its recurring path, THORNode quote evidence, a net-edge calculation or a THORChain strategy adapter. |
| THORChain quote contract | `thorchain_quote.py`: exact integer amount/fee parsing, expiry and minimum-input validation, fee reconciliation, raw response digest; inbound address and memo excluded | **Implemented as a pure primitive.** Not yet wired to strategy, risk, Paper, or evidence storage. CI run 2387 was queued/in progress at inventory time. |
| Asset/market discovery | CoinGecko catalogue, DEX Screener pair/token search, DeFiLlama stablecoin-price client | **Partial.** Useful discovery/reference inputs; not executable route quotes and not a verified canonical chain+contract token-safety registry. Stale fallback is explicitly marked by discovery clients and must not be used as execution evidence. |
| Multi-chain quote adapters | THORChain read-only quote client | **Missing for Solana and EVM.** No Jupiter or 0x adapter exists in the provider directory. No EVM network has yet been selected from measured liquidity/gas/coverage evidence. |
| Spot-price provenance | `market_data_sources.py`, canonical source registry and append-only research storage | **Partial.** Price-source lineage, raw-payload hashes, timestamps and independent-root quorum foundations exist. This does not establish route executability or L2 depth. |
| L2 order book / trade flow | Binance plus isolated Coinbase Exchange and Kraken Spot v2 evidence/transport adapters | **Partial / runtime gap.** Venue-specific evidence contracts exist. The quality gate documented in the resilience audit remains BTC/Binance-specific; independent venue adapters are not yet wired into signal calculations or the unified runtime. |
| Paper execution | `PaperExecutionController`, `PaperBroker`, persisted risk audit, append-only ledger, intent fingerprinting and reconciliation | **Existing guarded Paper foundation.** It accepts normalized BASE/QUOTE proposals but does not model THORChain routes, chain fees, quote expiry, partial/refund outcomes or cross-chain settlement. The ledger currently requires the quote currency to match the portfolio's single base-currency cash account. |
| Paper observers | USD mark observer and BTC-specific valuation observer/schedulers | **Partial.** These are callable/opt-in components; they are not a THORChain strategy worker or a general multi-chain Paper execution loop. |
| Strategy research | Hard-gate-first strategy eligibility/scoring and performance/evaluation modules | **Partial.** No integrated THORChain route/streaming strategy proposal pipeline was found. Ranking/scoring is not a trading signal and does not authorize a Paper fill. |
| Central risk | Persisted risk runtime, market quality checks, portfolio limits and accounting reconciliation | **Existing foundation, not quote-aware for THORChain.** Fresh quote, route, inbound/outbound fee conversion and net-edge evidence still need an explicit typed risk contract. |
| Runtime / deployment | FastAPI API, PostgreSQL, migrations, Compose and isolated DEMO setup | **Partial.** DEMO scaffolding is not a running market observer. The existing BTC observer schedulers are opt-in/disabled by default; no unified market→candidate→risk→Paper worker was confirmed. |
| CI / branch safety | Python CI workflow; PR #34 | CI for head `03cd875f12bf148ad97114cbedbf518bdafbd14e` was run 2387 and was **in progress** when this inventory was written. PR #34 remains Draft/open/unmerged and GitHub reports `mergeable=false`; do not merge or deploy this branch blindly. |

### Revised implementation order from the inventory

1. Finish and verify the THORChain quote-contract increment.
2. Add a read-only THORChain pool/quote observer that persists source identity, request parameters, event/receive timestamps, expiry, fee components, raw response digest and explicit quality status. Never persist reusable inbound-address/memo instructions.
3. Add a separate THORChain cost ledger: quoted output-side fees are already reflected in `expected_amount_out`; estimate inbound and possible refund costs separately, retain their native assets, and convert only through fresh independently sourced rates. Do not emit a net-edge value when any required conversion is unknown.
4. Add a route-aware candidate/shadow-signal contract; require fresh quotes for both the intended route and the exit/return route where the strategy needs one.
5. Connect only validated candidates to the existing Paper controller after defining chain-route fill, delay, failure/refund and native-quote accounting semantics. Do not coerce cross-chain fills into the existing single-currency spot ledger.
6. Only after THORChain evidence and Paper integration are stable, implement Solana/Jupiter quote-only, then select and implement one EVM quote-only adapter based on measured evidence.

This order deliberately closes the first end-to-end THORChain path before broadening chain coverage. No live execution, signing, wallet custody, paid provider or Railway deployment is authorized by the inventory.
