# Risk protection patterns — what “insurance” can and cannot mean

**Research date:** 2026-12-24  
**Purpose:** convert upstream patterns into a layered risk-control design for the multi-asset platform. This document contains design proposals only; no risk engine or trading behavior has been changed.

## 1. First principle: there is no guaranteed insurance against a bad trade

A stop loss, trailing stop, circuit breaker, hedge, liquidity check or portfolio limit reduces a particular class of risk. None guarantees a maximum loss under all conditions.

Examples of failure:
- a market gaps through a stop price;
- a venue rejects, delays or loses connectivity to a cancellation/exit;
- a stop-market order executes at a much worse price than expected;
- a limit order never fills;
- an exchange reports stale or incomplete order state;
- a DEX pool price moves during execution or the route has insufficient depth;
- a smart contract, bridge, oracle or protocol fails;
- several supposedly independent assets become correlated during stress;
- a strategy continues entering while existing positions are already losing.

Therefore the term “insurance” should be replaced in design documents by precise names: **pre-trade limit, exposure cap, entry circuit breaker, exit trigger, hedge, reconciliation, emergency pause, or protocol-risk control**.

## 2. Layered protection model

| Layer | What it prevents / detects | Upstream references | Proposed platform behavior |
|---|---|---|---|
| Data quality gate | stale, gapped, crossed, malformed or incomplete market data | Hummingbot OrderBookTracker; NautilusTrader DataEngine; vn.py event/data model | Reject new signals when source health or book completeness is not qualified |
| Pre-trade risk gateway | oversized, unaffordable, duplicated or rate-excessive action | NautilusTrader RiskEngine; StockSharp risk rule taxonomy | Central ALLOW / REDUCE / REJECT / PAUSE decision before any execution adapter |
| Per-asset / per-strategy lock | repeated losses or repeated failures concentrated in one pair/strategy | Freqtrade StoplossGuard and CooldownPeriod | Pause only the affected scope when evidence supports a local problem |
| Portfolio drawdown circuit breaker | account equity drawdown beyond tolerance | Freqtrade MaxDrawdown; LEAN MaximumDrawdownPercentPortfolio; WonderTrader dynamic drawdown monitor | Stop new entries; optionally reduce exposure; severe stop requires operator reset |
| Concentration / correlated exposure cap | excessive exposure to one asset, venue, protocol, quote currency or correlated cluster | LEAN sector exposure model; StockSharp NetExposureLimit | Cap absolute notional and net exposure at multiple aggregation levels |
| Order lifecycle reconciliation | unknown, orphaned, duplicated or stale orders | Hummingbot ClientOrderTracker; Nautilus execution reconciliation | Persist every intent and status transition; retry read-only reconciliation before classifying terminal |
| Execution realism / post-trade quality | unrealistic fill assumptions, queue position, latency, partial fills, adverse selection | HFTBacktest; WonderTrader MatchEngine; LEAN; Backtrader | Include realistic fee, slippage, queue, latency and partial-fill models in paper/backtest |
| Emergency control | severe loss, compromised feed, inconsistent ledger, venue outage | Nautilus trading-state gateway; LEAN risk model; StockSharp rule framework | Separate pause-new-entries, cancel-open-orders, controlled-exit and full stop; each action logged and verified |

## 3. Pre-trade gateway checks

The risk gateway should evaluate every proposed action before an execution adapter can receive it. Initial implementation should be read-only / signal-only and return a decision object; execution stays disabled.

Recommended checks:

1. **Capital available:** sufficient unreserved quote/base balance after fees and existing reservations.
2. **Maximum notional:** hard cap per action and per instrument.
3. **Maximum position:** current position + proposed amount cannot exceed asset/module/portfolio limits.
4. **Concentration:** aggregate exposure across same asset, wrapped assets, correlated tokens, same venue, same protocol and same quote currency.
5. **Price collar:** proposed reference price must be within a configured band around a trusted reference; reject when sources disagree too much.
6. **Book quality:** quote age, sequence continuity, snapshot completeness, spread, depth and estimated market impact must pass.
7. **Order rate:** limit repeated submits, cancels and modifications in a rolling time window.
8. **Duplicate intent:** deterministic idempotency key prevents duplicate requests after timeout/retry.
9. **Strategy health:** strategy must be enabled, validated, within loss budget and not under a circuit breaker.
10. **Venue/protocol health:** connector status, RPC/chain health, pool state, contract status and gas/fee assumptions must pass.
11. **Loss budget:** per-trade risk, daily loss, rolling drawdown and total portfolio drawdown remain within limits.
12. **Execution model:** estimated net edge after fees, slippage, price impact and uncertainty remains positive with a safety margin.

Each rejection should include stable machine-readable reason codes and a human-readable explanation.

## 4. Circuit breakers: do not confuse entry lock with position exit

Upstream Freqtrade protections primarily create pair/global locks that block new entries after closed trade events. LEAN's portfolio drawdown model emits liquidation targets for supplied targets and comments that a manual restart is needed. These are not equivalent to an exchange-side guaranteed stop.

The platform should represent four independent controls:

- **PAUSE_ENTRIES:** no new exposure; existing positions remain monitored.
- **CANCEL_PENDING:** request cancellation of unfilled open orders; verify each result.
- **REDUCE_OR_EXIT:** generate controlled exit/hedge intents; no claim of success until fills are reconciled.
- **HARD_STOP:** disable all strategy actions and require explicit operator intervention.

A severe account-wide drawdown should normally trigger PAUSE_ENTRIES immediately. Cancel/exit behavior is a separate policy because blindly sending market exits into a thin book can worsen the loss.

## 5. Drawdown and loss budget

Track at least three distinct measures:

- **Realized P&L:** closed fills minus fees and other realized costs.
- **Unrealized P&L:** mark-to-market positions, including conservative liquidation estimates where relevant.
- **Equity drawdown:** current equity against start-of-day and high-water marks.

Store both:
- start-of-day equity and daily loss;
- rolling/high-water equity and peak-to-trough drawdown.

Use a tiered response rather than one threshold:
- warning: notify, increase monitoring, disallow risk-increasing size;
- reduce: lower max notional or position exposure;
- pause: stop new entries for affected scope;
- hard stop: disable all strategy activity and require human review.

Thresholds must be strategy-specific and calibrated on historical and paper data. No numeric defaults are recommended in this research note.

## 6. Exposure and correlation controls

A sector cap in LEAN is a useful starting idea, but crypto needs a broader exposure graph:

- same underlying asset across spot, wrapped tokens and derivatives;
- same protocol / chain / bridge;
- stablecoin and quote-currency concentration;
- same venue or liquidity provider;
- correlated assets / factor clusters;
- net long/short exposure and gross notional;
- concentration in one pool or one route.

The system should compute exposure both by current holdings and by proposed post-trade state. Include unfilled orders and reserved funds so multiple concurrent strategies cannot each assume the same capital is free.

## 7. Order reconciliation and recovery

Hummingbot's distinction between active, cached and lost orders is a useful state model. NautilusTrader also treats execution reports/reconciliation as a first-class concern.

Recommended persistent fields:
- internal intent ID and idempotency key;
- strategy/module and decision evidence ID;
- venue, chain/protocol and native instrument;
- client order ID and venue order ID;
- requested amount/price/type/time-in-force;
- submitted/acknowledged/updated timestamps;
- cumulative filled quantity and average fill price;
- per-fill IDs, fee asset and exact fee amount;
- cancel/reject/unknown reason;
- last reconciliation timestamp and source;
- final reconciliation status.

Do not mark an order terminal merely because one query returned “not found”. Use bounded retry/backoff, multiple read-only observations, stream updates and a final unresolved state. Keep unresolved state visible and prevent duplicate resubmission.

## 8. Execution and market-impact controls

For DEX/CEX market-data research, estimate:
- top-of-book spread;
- cumulative depth within price bands;
- VWAP/impact for intended size;
- depth imbalance and changes;
- stale depth and sequence gaps;
- estimated fees, gas, pool fees and route costs;
- expected fill fraction and time-to-fill;
- adverse selection after fills;
- slippage distribution by asset, venue, time and volatility regime.

For passive orders, test queue position with at least:
- conservative queue model: only trades at the price advance the queue;
- probabilistic model: some depth reductions may be cancellations behind the order;
- stress model: pessimistic latency and partial fills.

Never select a strategy solely because it performs well under optimistic queue assumptions.

## 9. DEX-specific protection

The wider platform can explore DEX opportunities, but every route requires its own risk envelope:

- pool liquidity and depth at the intended size;
- expected price impact and route-level slippage;
- pool fee and protocol fee;
- quote freshness and block/slot age;
- token contract risk, transfer taxes/blacklists/pausable controls where relevant;
- pool imbalance and liquidity withdrawal risk;
- chain congestion, gas and transaction replacement assumptions;
- MEV/sandwich exposure and minimum acceptable output;
- reorg/finality and transaction-state reconciliation;
- allowance/approval limits and signing isolation.

A quote is not a fill, a transaction broadcast is not a confirmation, and a confirmation is not proof that the intended economic outcome was achieved. No signing or broadcast is authorized by this research.

## 10. Monitoring and evidence

Risk decisions need durable event records:
- decision ID, timestamp and scope;
- portfolio state snapshot reference;
- data-quality state and feed ages;
- exact threshold values and calculated measures;
- accepted/rejected proposed exposure;
- triggered control and reason;
- resulting operator notification;
- recovery/clearance evidence.

Operational metrics can be sampled or aggregated; risk decisions, fills, fees, balances and raw evidence must not be sampled away.

## 11. Recommended validation tests

- stop-loss streak triggers pair-only and global locks as configured;
- a severe live-equity drawdown triggers before the next new entry;
- stale or incomplete order book prevents new signals;
- duplicate requests after timeout do not create duplicate intents;
- a partially filled order remains active and reconciles exact cumulative fills;
- an order missing from one query remains UNKNOWN until reconciliation policy resolves it;
- cancel failure does not falsely mark an order cancelled;
- exposure limits include pending orders and reserved capital;
- multiple strategies cannot double-spend shared capital;
- price/quantity precision beyond venue tick/lot is rejected, not silently rounded;
- DEX quote expiry and minimum-output constraints are checked;
- risk stop survives process restart and is not cleared by an in-memory reset;
- operator reset is audited and cannot occur automatically for a hard stop.

## 12. Adoption recommendation

Adopt the **architecture and test patterns** from Freqtrade, NautilusTrader, Hummingbot, LEAN and StockSharp's rule taxonomy. Prototype only after comparing against our current risk controls and tests.

Do not copy entire third-party risk engines, default thresholds or execution modules. Do not treat any single stop-loss, trailing stop, hedge or AI advisor as insurance. Keep the platform's capital-preservation objective and manual authorization boundary intact.
