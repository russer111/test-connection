# DEX aggregation, arbitrage and LP lifecycle audit

**Review date:** 25 Dec 2026  
**Branch:** research/knowledge-base-expansion  
**Status:** documentation research; no installations, signing, transaction broadcast or live wallets.

## Executive decision

For this platform, DEX routing and arbitrage are initially **read-only opportunity discovery + paper simulation**. CEX adapters remain read-only. No live signing/broadcast is authorized. Do not copy one aggregator's execution semantics as a universal abstraction: protocols differ in quote expiry, partial completion, refund, finality, approvals and recovery.

## 1. Aggregators and route splitting

### 1inch
Official overview describes route discovery across multiple liquidity sources, route splitting and a minimum output condition; it also describes intent-based resolver execution. A split route can reduce price impact compared with consuming one pool, but parts can execute at different prices and the final effective price is the weighted result.

Sources:
- https://1inch.com//learn/dex-aggregator
- https://help.1inch.com/en/articles/16881469-understanding-partial-fills-and-split-routes-in-your-swap

**Adoption:** REFERENCE ONLY for route comparison, split allocation and effective-price accounting. Require route-level legs and aggregate realized output; don't infer atomic all-or-nothing completion unless the specific protocol guarantees it.

### 0x Swap API
Official quickstart describes indicative /price, allowance setup, firm /quote, then transaction submission. Quote responses include token amounts as integer strings, min buy amount, fee details, allowance/balance issues and simulation status. Docs warn to use the exact allowance target returned; never approve the Settler contract, and only use AllowanceHolder or Permit2 as indicated. simulationIncomplete=true means validation is incomplete, not proof of failure or safety.

Sources:
- https://docs.0x.org/docs/introduction/quickstart/swap-tokens-with-0x-swap-api
- https://docs.0x.org/docs/introduction/api-issues

**Adoption:** REFERENCE ONLY for a staged quote/validation model and API issue taxonomy. Our future adapters must keep raw integer amount strings/base units and validate spender allowlists; no approvals or execution in the current scope.

### Uniswap API
Official integration guide recommends refreshing quotes older than 30 seconds before broadcast, using a deadline and validating transaction payloads. Simulation is a validation aid, not a guarantee of later on-chain success. The docs also describe atomicity requirements where bridge funding and swap execution must happen in one transaction; splitting funding and execution across transactions or swallowing a failed call can leave funds exposed.

Sources:
- https://developers.uniswap.org/docs/trading/swapping-api/start-building/integration-guide
- https://developers.uniswap.org/docs/trading/swapping-api/faqs

**Adoption:** REFERENCE ONLY. Quote TTL must be protocol/route-specific; enforce deadline and re-quote preflight. Distinguish quote simulation, transaction simulation, broadcast, inclusion and finality.

## 2. Cross-chain lifecycle and refunds

### THORChain
Official developer documentation describes five transaction phases: inbound confirmation, observation/consensus, confirmation counting/finality, outbound delay/queueing and outbound confirmation. Wait time varies with source/destination chain, amount and network load and can range from seconds to hours. A failed transaction is refunded, with source-chain outbound fee; minimum recommended input and gas buffer must be considered.

Sources:
- https://dev.thorchain.org/concepts/delays.html
- https://dev.thorchain.org/swap-guide/fees-and-wait-times.html
- https://swap.thorchain.org/developers/webhooks

**Adoption:** MUST MODEL distinct states: quote-created, deposit-address-issued, inbound-seen, inbound-confirmed, observed, consensus/finality, swap-processing, outbound-scheduled, outbound-broadcast, outbound-confirmed, refund-pending, refund-broadcast, refund-confirmed, unresolved. Never mark complete from inbound confirmation alone. Never cache inbound addresses. Track tx IDs and chain-specific confirmations; poll near source-chain block cadence, not aggressively.

### Chainflip
Official swapping docs describe minimum accepted price and maximum oracle-slippage protection. A retry duration in blocks can cause a refund if the swap cannot meet protection. DCA chunks execute over time; a failed chunk can be retried, and on retry exhaustion the failed and remaining chunks can be refunded while earlier chunks remain successfully swapped. Therefore one parent swap can contain both successful and refunded portions.

Sources:
- https://docs.chainflip.io/protocol/swapping-basics
- https://docs.chainflip.io/protocol/failed-transfer-recovery

**Adoption:** REFERENCE ONLY for explicit refund address, bounded retry duration, min-price/oracle-slippage guards and per-chunk accounting. Model each chunk independently and aggregate the parent operation only from immutable child outcomes. A failed egress transfer may require separate fallback recovery; do not assume refund is automatic or immediate.

## 3. Concentrated-liquidity positions

Uniswap v3/v4 positions have a full lifecycle: mint, increase/decrease liquidity, collect accrued fees, burn/close. When price exits the chosen range, liquidity is inactive and stops earning fees; inventory composition shifts toward one token and may become entirely one-sided. v3/v4 fees accrue as claimable balances associated with the position and must be collected; fee tiers/dynamic fees differ by version.

Sources:
- https://developers.uniswap.org/docs/liquidity/overview
- https://developers.uniswap.org/docs/get-started/concepts/liquidity-providers/concentrated-liquidity
- https://developers.uniswap.org/docs/get-started/concepts/fees

**Adoption:** REFERENCE ONLY. Our LP ledger must separately track principal inventory, accrued-but-uncollected fees, collected fees, gas, deposits/withdrawals, token conversion, position range, active/inactive status, and valuation timestamp. Do not treat fee APR as guaranteed return. Rebalancing requires a full close/withdraw + swap + new mint cost/risk model, not just range recentering.

## 4. Canonical project architecture requirements

1. **Read-only market discovery:** quote/pool/route data only; source, timestamp, block height, chain ID, protocol and raw payload hash retained.
2. **Normalized quote envelope:** input/output asset identities, decimals, exact base-unit amounts, min output, all fee currencies, gas estimate, route legs, pool IDs, quote timestamp, expiry/deadline, block reference, slippage policy, simulation status, source revision.
3. **Protocol-specific lifecycle adapter:** each protocol defines its states, finality rules, retry policy, refund semantics, transaction identity and reconciliation endpoint.
4. **No global quote TTL:** THORChain, Uniswap and RFQ/intent systems have different validity rules. Revalidate at the last preflight.
5. **No unsafe retry:** if a request may have been accepted/broadcast, state becomes UNKNOWN/UNRESOLVED; query by stable transaction/order identity before any retry. Retry only when protocol-specific idempotency/rejection evidence is proven.
6. **Partial execution ledger:** child legs/chunks are immutable; account for executed, pending, failed and refunded portions separately. Parent operation status is derived from child states.
7. **Exact money representation:** parse token amounts as integer base units / decimal strings; no binary float in balances, fees, fills, P&L or ledger.
8. **Risk-adjusted arbitrage:** calculate net edge after pool fees, protocol/integrator fees, gas, bridge/network fees, expected price impact, slippage, adverse price movement, capital lock time, refund probability/cost and residual exposure. A displayed spread is not an executable profit.
9. **LP accounting:** separate principal, uncollected fees, collected fees, inventory drift, impermanent loss/opportunity cost, gas and valuation uncertainty.
10. **Manual recovery:** ambiguous transaction/position identity or provider outage means unresolved/manual intervention, never guess or silently mark complete.

## 5. Proposed paper-test matrix (not yet run)

- Stale quote at preflight; reject and request a new quote.
- Quote simulation incomplete; block paper execution unless explicitly classified and approved by policy.
- Route with multiple pool legs; compare sum of leg outputs/fees to aggregate quote.
- Partial route/chunk execution; preserve successful and pending/refunded child states.
- THORChain inbound observed but outbound not scheduled; remain pending.
- THORChain refund with source-chain outbound fee; reconcile exact returned amount.
- Chainflip DCA where early chunks succeed and later chunks refund.
- Chain reorg / delayed confirmation / RPC outage; do not double count or retry blindly.
- LP price exits range; mark inactive and update token inventory.
- LP fee accrual vs fee collection; ensure no double counting.
- Close transaction timeout but position still exists; retain unresolved/position-hold.
- Duplicate event replay; exact idempotency only.
- Token decimal mismatch / very large base-unit values; exact arithmetic.
- Fee currency differs from quote/base currency; convert only with timestamped FX evidence.
- Net arbitrage edge becomes negative after gas, fees and slippage; block signal.

## 6. Scope and limitations

This review is based on current official documentation, not a complete source-code audit of 1inch, 0x, Uniswap, THORChain or Chainflip. No packages, contracts, SDKs or test suites were installed or executed. No wallet, private key, approval, signing or broadcast was used. All execution behavior remains hypothetical/paper-only until separate implementation, security review and user authorization.

## 7. Current disposition

- 1inch: REFERENCE ONLY — routing/split route/effective price.
- 0x: REFERENCE ONLY — staged quote, validation issues, allowance safety.
- Uniswap API: REFERENCE ONLY — quote freshness, deadline, simulation and atomicity.
- THORChain: PROTOCOL-SPECIFIC ADAPTER CANDIDATE — state machine and refund/fee semantics; existing project focus.
- Chainflip: REFERENCE ONLY — bounded slippage/retry, DCA chunk and refund modeling.
- Concentrated LP: FUTURE EXPERIMENTAL MODULE — full position accounting and rebalancing required; not in initial trading scope.
