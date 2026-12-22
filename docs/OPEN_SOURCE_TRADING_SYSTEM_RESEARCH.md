# Open-source trading systems research ledger

Status: active research; no third-party engine is approved for adoption.
Last reviewed: 2026-12-22
Project branch: `feature/btc-paper-valuation-history`

## Purpose and hard boundaries

This ledger records engineering ideas that may help our own THORChain-focused BTC accumulation and Paper Trading system. It is not a plan to replace our architecture with another bot.

Rules:
- Do not transplant a whole project, strategy, connector, or execution stack.
- Treat upstream documentation and marketing claims as leads, not proof.
- Before code reuse, inspect the exact upstream repository, commit/tag, license, dependency tree, security posture, and relevant implementation/tests.
- Reimplement small ideas behind our own contracts where that is safer than importing code.
- Evaluate every idea against THORChain mechanics: AMM pool reserves and nonlinear price impact, route hops, protocol/network fees, swap latency/finality, failed/refunded swaps, and final BTC-denominated outcome.
- Research and Paper environments only. No wallet keys, signing, transaction broadcast, live orders, or live execution.
- A candidate is not "adopted" until an independent project test demonstrates its value and failure behavior.

## Evaluation statuses

- `UNREVIEWED`: identified, not yet assessed.
- `CANDIDATE`: plausible fit; needs deeper source/code inspection.
- `TESTING`: isolated implementation or experiment underway.
- `ACCEPTED`: design decision approved for our codebase, not necessarily implemented.
- `INTEGRATED`: implemented in our code and independently tested.
- `REJECTED`: not suitable; retain rationale.
- `DEFERRED`: potentially useful but lower priority than core reliability.

## Initial candidate register

| Upstream | Idea to investigate | Potential fit in our system | Main caveat / validation required | Initial status |
|---|---|---|---|---|
| NautilusTrader | Deterministic event-driven core; explicit message/event contracts; separation of data, risk, portfolio and execution boundaries; consistent event ordering between historical replay and simulation | Improve reproducibility of BTC evidence, Paper observations, recovery and future historical replay | Its general venue/order model is not a THORChain swap model. Preserve provider-specific sequence, timestamps, lineage and AMM route semantics. Do not import its runtime. | CANDIDATE |
| Hummingbot | Connector boundary contracts; order-book snapshot/delta lifecycle; stream recovery and state handling; modular executors | Strengthen market-data adapters and stream health for order-book depth and trades; possibly later evaluate isolated DEX connector concepts | CLOB order lifecycle is not equivalent to THORChain AMM swaps. Inspect Gateway/connector code separately; verify current license, dependencies and security. | CANDIDATE |
| Freqtrade | DataProvider and caching; reproducible backtesting/dry-run; explicit protections such as drawdown/stop guards; strategy result analytics | Research data cache, deterministic historical experiments, drawdown controls and paper-only strategy evaluation | Candle-based assumptions may hide intrabar path, liquidity and AMM price impact. Rebuild protections against our BTC-denominated ledger and THORChain costs. | CANDIDATE |
| OctoBot | Typed async producer-consumer channels; event-triggered evaluation; modular plugin/tentacle contracts; deterministic channel draining in backtests | Reduce polling where event streams exist; isolate source adapters/evaluators; preserve causal order in replay | Async scheduling can create nondeterminism if ordering/backpressure is undefined. Validate bounded queues, cancellation, duplicate delivery and recovery. | CANDIDATE |
| Jesse | Multi-timeframe strategy research and trade analytics | Explore research notebooks/analytics and consistent multi-timeframe feature alignment | Verify exact current APIs and source implementation; avoid look-ahead bias, candle alignment errors and assumptions that omit pool depth/fees. | UNREVIEWED |

## First-pass architecture conclusions

1. **Highest-priority idea to study: deterministic event/replay contracts.** We already persist observations and harden idempotency/reconciliation. The next useful step is to define an explicit event envelope (source identity, upstream lineage, event time, receive time, sequence/cursor, schema version, payload digest) and replay rules. Do not add a new bus until the current data flow proves it needs one.
2. **Second: market-data stream recovery.** Study snapshot/delta reconciliation, sequence-gap detection, bounded buffering, stale-stream state, and recovery barriers. Our system must never silently bridge an order-book gap or treat a recovered stream as continuous without proof.
3. **Third: reproducible simulation.** Historical replay and Paper mode should share valuation and cost semantics. A THORChain simulator must model pool reserve changes, route hops, slip/fees, latency/finality and failed/refunded swaps—not merely candle close prices.
4. **Fourth: risk protections.** Evaluate drawdown, stale-data, liquidity-depth, source-divergence and volatility circuit breakers in BTC terms. They must be observable, testable, and fail closed; no thresholds are approved by this document.
5. **Plugin architecture is not automatically a benefit.** Keep core contracts small and trusted. Any third-party extension must be isolated, pinned, reviewed and unable to access signing or live execution capabilities.

### Deeper findings: order-book recovery and risk protections

#### NautilusTrader — generic book model vs venue adapter recovery
- Generic order-book docs: https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/concepts/order_book.md
- Delta contract: https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/concepts/data/order_book_delta.md
- Binance adapter recovery: https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/binance.md
- OKX adapter recovery: https://github.com/nautechsystems/nautilus_trader/blob/develop/docs/integrations/okx.md
- Important nuance: the generic book model documents that out-of-order deltas may be applied while metadata sequence/time high-water marks do not regress. That behavior must NOT be copied as our trust rule: a stale or reordered delta can still corrupt the economic meaning of a depth snapshot.
- More useful candidate: the venue-specific Binance recovery procedure buffers deltas, obtains a REST snapshot, discards updates covered by the snapshot, verifies continuity, and restarts recovery on a sequence gap. OKX docs describe suppressing incremental output during recovery and resuming only after an accepted replacement snapshot.
- Proposed adaptation: our market-data adapter should expose explicit states such as `UNSYNCED`, `BUFFERING`, `SNAPSHOT_PENDING`, `SYNCED`, `GAP_DETECTED`, `STALE`; never publish a tradable/usable depth view unless it is synchronized. Persist gap/recovery counters and source sequence metadata.
- THORChain caveat: THORChain pool state is not a CEX order book. This pattern is only for external CEX/reference depth feeds used as context, not as the source of truth for pool execution price.
- Status: CANDIDATE; specific adapter docs reviewed, implementation behavior still requires code inspection and tests.

#### Freqtrade — protections are useful concepts, not drop-in controls
- Protections docs: https://github.com/freqtrade/freqtrade/blob/develop/docs/includes/protections.md
- Candidate concepts include stop-loss streak guard, maximum drawdown lockout, cooldown and low-profit-pair lockouts. Docs state that protections require explicit enablement in backtesting; they are not automatically reflected in a backtest by merely defining them.
- Proposed adaptation: define our own BTC-denominated circuit breakers around portfolio drawdown, stale/failed market evidence, source divergence, low pool depth, abnormal price impact and repeated failed/refunded swap simulations. Each breaker should emit an immutable reason/evidence record and have explicit recovery criteria.
- Do not copy candle-based thresholds or default percentages. Thresholds must be separately researched, reviewed and tested on our own data; none are approved by this note.
- Status: CANDIDATE; docs reviewed, exact source implementation/security audit pending.

#### Jesse — multi-timeframe look-ahead control
- Routing docs: https://docs.jesse.trade/docs/routes.html
- Candidate: encode data-availability time separately from candle-open/close time; a strategy may consume a higher-timeframe candle only after that candle is complete and available. Add adversarial tests around timeframe boundaries and late-arriving candles.
- Caveat: any claimed framework guarantee must be tested independently against our own timestamp and replay contracts.
- Status: CANDIDATE; docs reviewed, source code and license audit pending.

## Required review record for each candidate

Before accepting an idea, add:
- upstream canonical repository and exact source URL;
- reviewed tag/commit and review date;
- license and attribution obligations;
- relevant source files and tests inspected;
- dependency/security findings (including transitive dependencies);
- the specific problem in our code that it addresses;
- THORChain-specific semantic differences;
- failure modes and threat model;
- small isolated experiment and expected measurable result;
- independent tests, including adversarial/replay/concurrency cases;
- decision, owner, and follow-up commit/PR.

## Source-backed findings — first documentation pass (2026-12-22)

This is a documentation-level review of official documentation/repository metadata, not a source-code security audit.

### NautilusTrader
- Official overview: https://nautilustrader.io/docs/latest/concepts/overview/
- Official architecture: https://nautilustrader.io/docs/latest/concepts/architecture/
- Confirmed design features: event-driven architecture, message bus, explicit risk/portfolio components, adapters, and shared core concepts across backtest/sandbox/live contexts.
- Candidate: borrow the discipline of deterministic event ordering and explicit boundaries; test replay determinism in our own code.
- Caveat: official docs explicitly note that live behavior can differ due to venue, transport, timing, persistence, external activity and reconciliation. Our Paper replay must model those uncertainties rather than claim perfect live parity.
- License: not verified in this pass. No code reuse until exact repository license and target files are checked.
- Status: CANDIDATE; docs reviewed, source code and license audit pending.

### Hummingbot
- Official docs: https://hummingbot.org/docs/
- Official repository: https://github.com/hummingbot/hummingbot
- Repository metadata and LICENSE identify Apache-2.0 for the main Hummingbot repository. Confirm again for any companion repository/file before reuse.
- Current docs distinguish CLOB connectors and AMM DEX connectors and describe Gateway as middleware for DEX connectors.
- Candidate: inspect connector contracts, order-book lifecycle/recovery, and AMM adapter boundaries separately.
- Caveat: CLOB order books and order lifecycle are not equivalent to THORChain pool swaps. Gateway/AMM route semantics need independent review; do not infer THORChain support.
- Status: CANDIDATE; official docs and main-repository license checked, implementation/security review pending.

### Freqtrade
- Official backtesting docs: https://www.freqtrade.io/en/stable/backtesting/
- Current repository pyproject identifies `GPL-3.0-only`; LICENSE is GPLv3.
- Useful documented cautions: backtest fees are included; dynamic pairlists can depend on current conditions and make historical results non-reproducible, so a frozen/static historical universe is preferable for repeatable experiments.
- Candidate: adopt the reproducibility discipline (freeze universe, data version, fee model and run configuration) and evaluate protection concepts independently.
- Licensing caveat: GPL-3.0-only is a material copyleft consideration. Prefer independently reimplementing general ideas; do not copy Freqtrade code into our repository without explicit legal compatibility review.
- THORChain caveat: OHLCV backtests and exchange default fees do not model pool reserve curves, route hops, network/protocol fees or swap finality.
- Status: CANDIDATE; documentation and current license metadata checked, source-code review pending.

### Jesse
- Official multi-timeframe routing docs: https://docs.jesse.trade/docs/routes.html
- Docs explicitly warn that multi-timeframe strategies risk look-ahead bias and describe handling extra candles to avoid it, with a computational cost.
- Candidate: use strict timestamp/availability alignment and tests that prove a higher-timeframe candle was not visible before it closed.
- License: not verified in this pass. No code reuse until exact repository license and files are checked.
- Status: CANDIDATE; docs reviewed, source code and license audit pending.

### OctoBot
- Official architecture: https://www.octobot.cloud/en/guides/octobot-developers-environment/architecture
- Official backtesting package docs: https://oss.octobot.online/developers/packages/backtesting
- Docs describe producer-consumer async channels, event-triggered evaluation, and replaying historical data through the same channel infrastructure with ordered priorities.
- Candidate: study causal event ordering and deterministic channel draining; test queue bounds, backpressure, duplicate delivery, cancellation and recovery before considering any channel abstraction.
- License: not verified in this pass. No code reuse until exact repository license and files are checked.
- Status: CANDIDATE; docs reviewed, source code and license audit pending.

## Immediate research queue

1. NautilusTrader: inspect message/event contracts, deterministic replay, clock semantics, persistence/recovery and risk boundaries. Extract patterns only; no runtime adoption.
2. Hummingbot: inspect order-book snapshot/delta synchronization, sequence-gap recovery, connector data contracts and Gateway's AMM boundary. Keep CLOB and AMM semantics separate.
3. OctoBot: inspect async channel ordering, bounded queue/backpressure, cancellation and deterministic backtest scheduling.
4. Freqtrade: inspect DataProvider caching, dry-run accounting, backtest data integrity and protection implementation.
5. Jesse: inspect multi-timeframe alignment, data leakage prevention and analytics/statistics.
6. Compare each candidate against our existing code before proposing duplicate abstractions.

## Current implementation boundary

Our existing codebase remains authoritative. Recent work has focused on BTC Paper observer/portfolio consistency, replay integrity, idempotency, concurrency, immutable policy evidence and CI. This ledger does not claim that any upstream idea has already been implemented.

PR #34 must remain Draft and unmerged unless the user explicitly authorizes otherwise. AIH and TSG remain paused. No Railway spend or live execution is authorized.
