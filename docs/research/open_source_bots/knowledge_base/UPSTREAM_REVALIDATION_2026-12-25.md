# Upstream revalidation — 25 Dec 2026

**Branch:** `research/knowledge-base-expansion`  
**Purpose:** Record mutable upstream changes discovered while closing the ecosystem audit. This is a documentation-only research update. No external package was installed or executed; no production code, DB, CI, deployment, secrets, wallets or live execution changed.

## 1. Freqtrade current release and backtesting semantics

Sources checked:
- Release page: https://github.com/freqtrade/freqtrade/releases
- Current stable backtesting docs: https://www.freqtrade.io/en/stable/backtesting/
- Current stable protection docs: https://www.freqtrade.io/en/stable/plugins/
- 2026.10 developer docs: https://www.freqtrade.io/en/2026.10/developer/

Observed:
- The release page lists **2026.10**, dated 30 Oct 2026. Release notes include order-book WebSocket support, further decoupling of the bot from RPC messaging, per-strategy-instance parameter values, and removal of Python 3.11 support.
- Backtesting docs say fees are included, but reproducibility can be lost when dynamic pairlists rely on current market conditions; a generated static pairlist is recommended for reproducible tests.
- Protections are supported in backtesting only when explicitly enabled with `--enable-protections`.
- Protections lock future entries; they are not a substitute for position-level risk management.

Project implication:
- Before any future comparison, pin Freqtrade release/commit and compatible Python version. Do not select Python 3.11 solely because our own project supports >=3.11; the upstream release now says it dropped 3.11.
- Any strategy benchmark must freeze the historical universe/pairlist and explicitly enable protections. Preserve fee assumptions and report them.
- Existing source finding remains: the inspected callback exception fallback to default stake is rejected as a capital-protection pattern. New release discovery does not invalidate that pinned-source observation; re-check the exact current implementation before any further claim.

Confidence: DOC-VERIFIED for current docs/release metadata; not a full current-release source audit.

## 2. Hummingbot Strategy V2 and connector architecture

Sources checked:
- Strategy overview: https://hummingbot.org/strategies/
- Strategy V2 architecture: https://hummingbot.org/strategies/v2-strategies/
- Arbitrage Executor: https://hummingbot.org/strategies/v2-strategies/executors/arbitrage-executor/
- Connector overview: https://hummingbot.org/connectors/
- GitHub repository: https://github.com/hummingbot/hummingbot

Observed:
- Current official docs recommend Strategy V2 for new strategies.
- V2 separates finite-lifecycle Executors (Position, DCA, Grid, TWAP, XEMM, LP), long-running Scripts, and modular Controllers that orchestrate multiple executors.
- Controllers can run multiple independent strategies in one bot instance; LP Executor can be combined with an LP rebalancer controller.
- Market Data Provider exposes candles, order books and trades.
- Connectors are not merely read-only data adapters: they can also place/cancel orders and provide liquidity. Gateway supports AMM/DEX interactions through SDKs and REST interfaces.
- Arbitrage Executor describes simultaneous two-market order legs and fee-aware profitability; this is not atomic cross-venue execution. Partial fill or failure on one leg leaves residual leg risk.

Project implication:
- Reuse the *architectural vocabulary* only as a reference: finite task executor vs long-running strategy supervisor vs venue adapter.
- Keep our own CEX adapters strictly read-only; do not adopt Hummingbot's CEX execution capability.
- For DEX/LP, model quote, approval, transaction, confirmation, refund and reconciliation states separately; no wallet signing/broadcast is authorized.
- Before any source-level comparison with the current V2 implementation, pin a current immutable commit and inspect exact executor/controller tests. The previously audited Hummingbot commit remains a historical pinned sample, not proof about today's source.

Confidence: DOC-VERIFIED for current V2 concepts; source-level current revision audit pending.

## 3. Protocol-specific quote freshness: THORChain vs Uniswap

Sources checked:
- THORChain Swap Guide: https://dev.thorchain.org/swap-guide/quickstart-guide.html
- Uniswap API FAQ: https://developers.uniswap.org/docs/trading/swapping-api/faqs
- Uniswap routing: https://developers.uniswap.org/docs/trading/swapping-api/concepts/swap-routing

Observed:
- THORChain docs state quotes are valid for 10 minutes, inbound addresses must never be cached, and quote endpoints are rate-limited to 1 request/second/IP. They recommend requesting a fresh quote immediately before transaction submission. Streaming swaps are default unless disabled/tuned, and can reduce slip at the cost of longer completion/capital exposure.
- Uniswap API docs recommend refreshing quotes older than 30 seconds before broadcasting, using a deadline, and note that quote simulation does not guarantee eventual on-chain success because gas/slippage can change after simulation.
- Uniswap routing can select among AMM and UniswapX paths; cross-chain swaps can use bridge/chained-action flows and are not a single atomic swap.

Project implication:
- Quote freshness is protocol/route-specific; do not implement one global TTL for every DEX.
- Store quote creation/expiry, route/protocol, fee currencies, minimum output, slippage bounds and simulation metadata.
- Require a new quote at the final preflight. Never reuse a THORChain inbound address.
- Model streaming completion time and capital lock-up as risk/cost, not just price improvement.
- This remains a paper-only design requirement; no signing or broadcasting.

Confidence: DOC-VERIFIED from official protocol documentation.

## 4. Audit status update

This revalidation confirms that a static list of bots is not enough: upstream strategy frameworks, release compatibility, backtest reproducibility and protocol-specific quote semantics change over time.

Still required before declaring the ecosystem audit complete:
1. Pin and inspect current Hummingbot V2 executor/controller source + tests for only the components relevant to our architecture.
2. Pin and inspect the current Freqtrade release's order-book WebSocket and strategy/backtest paths; retain the earlier pinned negative risk-callback finding as historical evidence until revalidated.
3. Close the remaining DEX/AMM/LP research matrix (especially route simulation, transaction lifecycle, liquidity position accounting and recovery states) using official protocol sources and narrowly scoped source review.
4. Finish the cross-project license/security/maintenance matrix. Do not claim a full upstream security audit; the target is a documented suitability review of selected source components, dependencies and install/build behavior.
5. Produce a final adoption matrix: use as-is / reimplement independently / reference only / reject / not applicable.

No installations or user-machine tests begin until the final research and staged test plan are reviewed.


## 5. Hummingbot LP Executor — pinned source and recovery-test review

Pinned upstream commit: `3351adad0a09f6a57a202219d3e52fe794672421` (master HEAD observed via GitHub API on 25 Dec 2026; commit date 18 Nov 2026).

Exact files inspected:
- `hummingbot/strategy_v2/executors/lp_executor/lp_executor.py` — blob `50935952453caafde86241d1759a2855452f63eb`.
- `hummingbot/connector/gateway/gateway.py` — blob `640a3f0891ee63c747f37ddff02960f749032166`.
- `controllers/generic/lp_rebalancer/lp_rebalancer.py` — blob `645cc592cc40bdfd95e31d4336c522dd5cfb8103`.
- `test/hummingbot/strategy_v2/executors/lp_executor/test_recovery_paths.py` — blob `421786f686af3dd080a7e609e4172d34f39aa18e`.
- `test/hummingbot/strategy_v2/executors/lp_executor/test_slippage_escalation.py` — blob `5df024f670429681775ee734931cd3cf5bca08e0`.
- `test/hummingbot/strategy_v2/executors/arbitrage_executor/test_arbitrage_executor.py` — blob `e2e24f8fe2edce8c22680a14bca83d628798349c`.

### Positive patterns verified in selected source/tests

1. **Do not retry an open when the position may already have landed.** If the LP position address exists after an open failure, the executor routes to CLOSING rather than placing a second deposit. It retries an open only for a specifically classified slippage failure, which the implementation treats as a preflight rejection or reverted transaction.
2. **Recover position identity conservatively.** If Gateway response metadata is unavailable after a confirmed open, it lists live wallet positions in the configured pool. It adopts a lone position; with multiple positions it requires exactly one bounds match. Ambiguity or listing failure returns no identity and escalates for manual reconciliation rather than guessing which position to close.
3. **Do not confuse transient errors with a missing on-chain position.** Gateway's fresh position lookup only returns `None` for position-specific “not found/closed/does not exist” text with acceptable status; generic 404, server errors and transport failures are raised. The code comment explicitly identifies the dangerous failure mode: callers interpret `None` as “already closed”.
4. **Close retry behavior is more defensive than open retry behavior.** Close failures remain in CLOSING, use exponential backoff capped at 30 seconds, rebuild the request using fresh chain state, and do not silently mark the position closed. Slippage tolerance widens only when the error is classified as slippage and never beyond the configured cap.
5. **Retry exhaustion remains visible.** If a live position still exists after the close retry budget, the executor records an involuntary POSITION_HOLD and an unclosed-position marker carrying the position address. This is a recovery/manual-intervention state, not a successful close.
6. **LP rebalancing is a controller/executor split.** The controller computes bounds/rebalance decisions; LPExecutor owns one position lifecycle; Gateway handles chain/protocol operations. This is a useful separation of responsibilities.

### Important limitations and adoption cautions

- This inspected LP implementation is centered on Gateway integrations such as Solana AMM/CLMM providers (examples include Orca/Meteora/Raydium); it is not a THORChain swap implementation and cannot be transplanted into the BTC accumulator.
- The Gateway data models for AMM/CLMM pool price, fee percentage and token amounts use Python `float` fields in the inspected source. Converting those values to `Decimal(str(value))` later does not restore precision already lost at float parsing. This is a precision/accounting warning for exact token amounts and fees; an independent decimal/string boundary is required in our own design.
- The LP position address recovery logic assumes the wallet's position listing is sufficiently complete and current. A single returned position is adopted by count alone; the selected tests verify that behavior, but do not prove every chain/provider's listing consistency.
- A retry after a close error is not automatically safe in a general protocol. The inspected connector path claims to rebuild from fresh on-chain state and preflight a close that already landed; this must be verified for each DEX/provider before adoption.
- The code has a marker for stranded positions and manual recovery, but this is not equivalent to a durable, independent cross-chain accounting ledger with complete principal/fee/valuation history.
- Only selected files/tests were inspected. No upstream tests were executed in this review, no dependencies installed, no live chain or wallet accessed, and no complete security audit performed.

### Project disposition

**REFERENCE ONLY / DESIGN PATTERNS CANDIDATE.** Reuse the ideas of conservative identity recovery, distinct open-vs-close retry policies, fresh-state reconciliation, and explicit stranded-position state. Do not copy the executor or Gateway. For our DEX modules, design our own protocol-neutral position/transaction lifecycle with Decimal/base-unit exact accounting, durable intent and event evidence, provider-specific idempotency/recovery rules, and manual intervention when identity/state is ambiguous.

Confidence: SOURCE-VERIFIED for the selected pinned files; TEST-REVIEWED for the selected test source only (not executed).


## 6. Freqtrade 2026.10 — current order-book WebSocket source review

Pinned release tag: `2026.10`, commit `4cf0351e08d26e96a6429ef48103b726bb230cf8` (release page date 30 Oct 2026).

Exact files inspected:
- `freqtrade/exchange/exchange_ws.py` — blob `bff0fc585cbd6f5a762aa4c0fdaa6653466f04bf`.
- `freqtrade/exchange/exchange.py` — blob `2225e5a708512aeb004e9d389bbf9712bd8e554e`.
- `freqtrade/freqtradebot.py` — blob `1087e90854d4b3233e05f23c9b80098538626b57`.
- `freqtrade/strategy/strategy_wrapper.py` — blob `dd4827ec8b486773b4a638e99db68f51d427dc6e`.
- `tests/exchange/test_exchange_ws.py` — blob `9d00449614116aab7ba5048b348c5d72de3dc16a`.
- `tests/exchange_online/test_ccxt_ws_compat.py` — blob `546c50e418a57a236eed76e0d2ceee877fb52926`.

### Findings

1. **Order-book WebSocket cache and freshness gate.** ExchangeWS subscribes with CCXT Pro `watch_order_book`, maintains a per-pair refresh timestamp, returns a copied/truncated snapshot, and marks a book stale when no refresh arrives within the configured age. The caller falls back to REST when the WebSocket loop is unavailable, the snapshot copy fails/times out, or the cache is stale.
2. **Thread/event-loop isolation.** The cached snapshot is copied on the WebSocket event-loop thread; a lock protects freshness state. Snapshot timeout cancels the outstanding copy rather than leaving an abandoned task. Tests exercise thread-loop scheduling, timeout, cancellation, stale detection, cleanup and REST fallback.
3. **Important boundary: freshness is not sequence integrity.** The inspected `exchange_ws.py` contains no explicit sequence-continuity or checksum validation; its order-book representation is `float` price/amount tuples and it delegates stream semantics to CCXT Pro and venue-specific implementations. The selected unit tests do not assert gap detection/resnapshot/checksum behavior. The online compatibility test checks CCXT WebSocket operation, not a full sequence-gap fault-injection matrix. This is not proof that CCXT Pro lacks venue-specific protection; it means this Freqtrade layer does not establish that guarantee itself.
4. **Failover is useful but not equivalent to a safe execution gate.** REST fallback prevents an exception or stale WebSocket cache from being returned as a fresh book, but a separate consumer still needs to know which source produced the data, when it was observed, whether the REST response itself is fresh, and whether venue-native sequence/checksum state is valid.
5. **Current release preserves the previously observed sizing fallback.** In `freqtradebot.py`, `custom_stake_amount` is wrapped with `default_retval=stake_amount`; `strategy_safe_wrapper` returns the configured default after callback exceptions. This confirms the earlier negative design observation in this pinned release: a sizing callback exception can fall back to the proposed stake instead of fail-closed rejection. Do not copy this behavior into our risk gateway.
6. **Numeric representation.** Freqtrade's `OrderBook` type uses float tuples. That is acceptable as a library's market-data representation only with careful downstream boundaries; our canonical raw evidence and authoritative accounting must preserve source strings/decimal values rather than promote binary floats into ledger data.

### Project disposition

**REFERENCE ONLY.** Useful patterns: explicit WebSocket freshness, atomic snapshot copy, bounded timeout/cancellation, cleanup of stale subscriptions and REST fallback. Missing requirements for our system: native venue sequence/checksum verification, source lineage and quality flags, exact decimal parsing, deterministic raw-event replay and a fail-closed policy when REST/WS evidence cannot be validated.

The release tag and selected source files were inspected; no Freqtrade tests were executed in this research pass, no package installed, no exchange connected and no secrets used. This is not a full security audit of Freqtrade or CCXT Pro.
