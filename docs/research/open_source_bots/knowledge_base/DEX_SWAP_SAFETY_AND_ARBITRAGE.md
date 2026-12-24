# DEX swap safety, THORChain economics and arbitrage controls

**Research date:** 2026-12-25  
**Status:** read-only research. No wallet, signer, transaction builder or execution route was enabled.

## Why this module is separate

Our platform distinguishes CEX market data from DEX opportunity discovery/execution. A DEX swap is not an order-book market order: pool state, route, price impact, network fees, outbound delay and transaction expiry all matter. THORChain BTC accumulation is a dedicated module, but the wider platform may evaluate many assets and quote currencies.

## THORChain official documentation findings

### Quote fields and units

Sources:
- [THORChain Swap Quickstart](https://swap.thorchain.org/developers/quickstart)
- [THORChain Developer Swap Guide](https://dev.thorchain.org/swap-guide/quickstart-guide.html)
- [THORChain fees](https://dev.thorchain.org/concepts/fees.html)

Documented core conventions:
- Assets use `CHAIN.SYMBOL` notation, for example `BTC.BTC`.
- Core quote amount fields use integer base units at 1e8 precision; 100,000,000 represents one whole asset unit.
- The quote includes estimated output, fees, slip/price-impact information, recommended minimum input and time-sensitive inbound details/expiry.
- Quotes are indicative and expire. Re-fetch immediately before any user-authorized transaction workflow; never reuse an old inbound address, memo or quote.
- The public swap quote endpoints are rate-limited (the developer guide documents 1 request/second/IP for quote endpoints); throttle and debounce requests rather than retrying rapidly into 503 responses.

**Project requirement:** store both raw integer/string protocol units and normalized decimal presentation, with asset precision metadata. Never convert a 1e8 integer amount to binary float for authoritative calculations.

### Fee decomposition

THORChain documentation distinguishes:
1. inbound source-chain network fee;
2. liquidity/swap fee, related to pool slip;
3. optional affiliate/integrator fee;
4. destination-chain outbound fee.

The fees are not necessarily all deducted from the same asset or at the same stage. The docs describe fee ordering, including a different affiliate-fee ordering for streaming swaps. Total fee components should be converted to a common numeraire for net-profit calculations, while preserving original fee asset and amount for audit.

Important:
- The quote should include the selected affiliate/integrator parameters if those will be present in a future transaction; otherwise the quote can understate actual cost.
- Failed/refunded swaps can still incur source-chain outbound/refund costs.
- The docs recommend using `recommended_min_amount_in` from the quote. The fee guide also warns that minimums can change with network parameters and gas.
- The fee guide recommends a substantial buffer (at least 4x in its refund/minimum-outbound-fee discussion) to avoid fee insufficiency during gas spikes. Treat this as a conservative protocol-specific minimum check, not as a universal trading size rule.
- The swap quote can return errors explaining an insufficient amount and recommended minimum.

**Project requirement:** calculate net edge only after every fee component is normalized and reconciled; reject a route if any required fee is missing, stale or not convertible. Include the possible refund fee in worst-case economics.

### Streaming swaps

Source: [Streaming Swaps](https://dev.thorchain.org/swap-guide/streaming-swaps.html)

The documentation describes two independent parameters:
- interval: time/block spacing between sub-swaps, allowing arbitrageurs to rebalance pool state between chunks;
- quantity: number/size of sub-swaps, reducing each sub-swap's pool slip.

Streaming can improve execution for patient swaps by splitting a large trade into smaller pool interactions, but it extends completion time and adds market exposure while the swap is in progress. The docs state a maximum stream length of 14,400 blocks (up to 24 hours, network-dependent).

**Project requirement:** compare single-shot vs streaming quotes on *net final output*, total network/outbound costs, expected completion time, price risk during the stream and capital lock-up. A better quoted output is not automatically better risk-adjusted execution if the capital remains exposed longer.

## DEX/AMM defensive execution patterns from Uniswap documentation

Sources:
- [Understanding swaps](https://developers.uniswap.org/docs/get-started/concepts/traders/swaps)
- [Routing](https://support.uniswap.org/hc/en-us/articles/46932289118733-How-does-routing-work)
- [Swap protection](https://support.uniswap.org/hc/en-us/articles/18814993155853-What-is-swap-protection)
- [Sandwich attacks](https://support.uniswap.org/hc/en-us/articles/19387081481741-What-is-a-sandwich-attack)

Documented integration-level controls:
- minimum output for exact-input trades;
- maximum input for exact-output trades;
- transaction deadline / expiry;
- explicit price-impact and slippage-tolerance checks;
- route simulation before returning a quote;
- compare multiple paths/pools and include network cost when ranking routes;
- private transaction submission / swap-protection mechanisms may reduce exposure to public-mempool front-running and sandwich attacks where the chain/provider supports them.

These are not universal protections. A private transaction path does not guarantee no MEV, no failed transaction, no adverse execution or no provider trust risk. A strict slippage bound may cause a revert instead of a bad fill; too-wide tolerance can allow an unacceptable execution.

**Project requirement:** treat slippage tolerance as a hard worst-acceptable execution bound, not a knob to raise automatically until transactions succeed. If a quote fails the bound, reject/requote or ask the user; do not silently widen it.

## Hummingbot ArbitrageExecutor source review

- Repository: https://github.com/hummingbot/hummingbot
- File: `hummingbot/strategy_v2/executors/arbitrage_executor/arbitrage_executor.py`
- Blob SHA: `140b546dc5afdfbc421c1c8eeb3e233bde3ffa68`
- Source: https://github.com/hummingbot/hummingbot/blob/master/hummingbot/strategy_v2/executors/arbitrage_executor/arbitrage_executor.py
- Confidence: **SOURCE-VERIFIED** for this file only. The branch reference is moving `master`; pin a release/commit before any future revalidation.
- License: Hummingbot project is Apache-2.0 according to earlier license review; verify exact license at pinned revision before reuse.

Observed behavior:
- Tracks separate buy and sell orders using `TrackedOrder`.
- Validates token/pair compatibility and checks available balances before starting.
- Fetches amount-aware resulting prices from both connectors in parallel.
- Converts differing quote assets through a rate oracle.
- Computes a profitability percentage, estimates fees on each side and AMM gas cost, and compares current profitability to a configured threshold.
- Places both legs as market orders once the threshold is exceeded.
- Uses a shutdown/closing state and checks whether both tracked orders are filled before marking the arbitrage complete.
- The base executor has retry/failure handling and a position-hold concept for unresolved exposure (reviewed previously).

Cautions:
- Concurrent two-leg market orders can still produce leg risk: one side may fill while the other fails, partially fills or is delayed.
- The profitability calculation is an estimate based on amount-aware quotes and estimated fees; it does not guarantee the final realized P&L.
- Quote-asset conversion, gas conversion and fee-token valuation are additional dependencies that can become stale or unavailable.
- The executor is designed to place orders. Our project must not enable or import its execution behavior; use only the risk checklist and paper-simulation concepts.
- This CEX/DEX cross-market pattern is not approved as a CEX execution path. CEXs remain read-only in our platform.

## Proposed DEX preflight state machine

A future DEX paper simulator should move through explicit states:

1. `DISCOVERY` — candidate route found from fresh pool/quote data.
2. `QUOTE_VALIDATION` — quote freshness, asset identifiers, decimals, network, destination, amount and expiry validated.
3. `ECONOMICS` — normalize inbound, liquidity, affiliate, outbound, gas and refund costs; compute net output in a common numeraire.
4. `LIQUIDITY` — simulate price impact against current pool reserves/depth and test size sensitivity.
5. `PROTECTION` — enforce minimum output, maximum input, slippage ceiling, route expiry and any supported private-submission policy.
6. `RISK_GATE` — enforce per-asset, strategy, chain and aggregate portfolio budgets; reserve risk atomically.
7. `PAPER_EXECUTION` — model delay, partial/failure/refund scenarios and capital lock-up without signing or broadcasting.
8. `RECONCILIATION` — compare expected vs realized/simulated amounts, fee assets, status and timestamps.
9. `AUDIT` — persist quote payload hash, route, fee breakdown, expiry, model version, decision and rejection reason.

Any stale quote, unavailable fee, expired memo/address, halted chain/pool, insufficient recommended amount, unsupported asset, unbounded slippage, missing liquidity state or inconsistent network status must fail closed.

## DEX test scenarios

- Quote expires before the simulated execution point.
- Inbound address or memo changes between quote and prepare stage.
- Source-chain gas spikes after quote.
- Destination outbound fee rises or refund fee consumes a meaningful share.
- Pool reserves change before the transaction is included.
- Streaming route takes longer than expected or fails partway.
- Quote omits affiliate parameters that a future integration would use.
- Slippage exceeds the hard limit; swap should reject rather than widen tolerance.
- Route simulation fails or route is no longer eligible.
- Private transaction relay is unavailable; policy must not silently downgrade if private submission was required.
- Partial/failed cross-market arbitrage leaves one leg exposed.
- Rate oracle for quote conversion is stale or unavailable.
- Duplicate quote or prepare request; idempotency and audit must prevent duplicate intent.

## Adoption decision

**Adopt as design requirements:** quote freshness, exact amount units, complete fee normalization, recommended-minimum validation, expiry checks, hard slippage/output limits, route simulation, liquidity-aware sizing and explicit streaming risk.

**Prototype only:** THORChain streaming-vs-single-swap quote comparison and DEX paper-execution state machine.

**Not approved:** transaction signing, broadcasting, wallet key storage, live arbitrage, automatic slippage widening, or CEX execution.
