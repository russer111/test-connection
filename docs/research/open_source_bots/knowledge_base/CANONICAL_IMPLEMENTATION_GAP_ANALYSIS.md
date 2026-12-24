# Canonical implementation gap analysis

**Review date:** 2026-12-25  
**Reviewed repository:** `russer111/test-connection`  
**Reviewed branch:** `foundation/modular-bot`  
**Reviewed HEAD:** `7f3bd1e2ee7af3b9585fd9c42fb181267efe221d`  
**Scope:** read-only source and test review of selected risk, portfolio, order-book, market-data, paper-ledger and THORChain modules. This is not a full security audit and no production code was changed.

## 1. Executive summary

The canonical branch already contains substantial safety scaffolding. It is not accurate to say the platform lacks risk controls or order-book sequence validation: it has a multi-state fail-closed paper risk policy, persisted risk audit, accounting reconciliation, an atomic single-fill ledger transaction, Binance Spot snapshot bridging and sequence-gap rejection, freshness checks, exponential reconnect supervision, and a paper-only controller.

However, this does not yet amount to a complete multi-asset/multi-currency trading platform or realistic execution simulator. The highest-priority gaps are:

1. **Shared capital across strategies is not reserved atomically.** Current paper portfolios are keyed per strategy and use one cash currency. The ledger reads portfolio/position rows without an explicit row lock or conditional balance update before writing a fill. Separate simultaneous intents could race; this must be verified with concurrency tests and corrected before strategies share capital.
2. **Risk authorization is not transactionally bound to the exact fill at the persistence layer.** The controller creates an intent fingerprint, and the risk event stores it, but `record_paper_fill` checks event ID/key, NORMAL state, strategy and allow-entry flag without comparing the persisted fingerprint to the fill's exact asset/side/quantity/price/fee/quote. Add DB-level binding so bypassing the controller cannot reuse a valid NORMAL event for a different fill.
3. **Portfolio and paper accounting are USD/single-quote-currency only.** `portfolio.py` rejects any base currency except USD; paper ledger enforces one base-currency cash account and paper fill quote must equal that base. This conflicts with the agreed multi-currency core and prevents proper BTC-, USDC-, ETH- or other quote-currency subledgers and cross-currency NAV.
4. **THORChain quote API returns raw JSON without a validated quote contract.** `quote_swap` checks basic required strings and positive amount but does not reject bool/non-int amount, validate streaming parameters, parse expected output/fees/slippage/expiry/route fields, or calculate a normalized all-in cost. Tests currently cover only retry on a transient 503.
5. **Paper fills are deterministic/immediate, not execution-realistic.** No queue priority, partial fills, time-to-fill, cancel ambiguity, latency, market impact or pool-state movement model is present in the guarded mock engine. Strategy performance must not be interpreted as executable live expectancy until these are modeled.

## 2. Positive controls already implemented

| Area | Verified implementation | Assessment |
|---|---|---|
| Risk policy | `risk_policy.py`: NORMAL / DEFENSIVE / PROTECT / EMERGENCY / BLOCKED; finite numeric validation; unhealthy controls block | Good foundation; paper-only |
| Risk runtime | `risk_runtime.py`: journal preflight; decision audit; append failure downgrades to BLOCKED | Good fail-closed persistence adapter |
| Risk + accounting integration | `paper_controller.py`: reconciles ledger before risk evaluation; binds market evidence; persists risk before paper fill | Good control chain |
| Paper ledger | `storage.py:record_paper_fill`: single DB transaction updates cash, position and append-only fill event; duplicate event keys checked | Correct atomic unit for one fill; concurrency caveat below |
| Reconciliation | `paper_reconciliation.py`: rebuilds cash, positions and realized P&L from event journal; verifies payload hashes and risk authorization | Strong paper-accounting control; needs stress and long-history tests |
| Market data quality | `market_data_quality.py`: source, symbol, timestamp, heartbeat/sample freshness, trade coverage and market-observation fingerprint checks | Strong fail-closed evidence envelope; BTC gate is source-specific |
| Binance Spot order book | `orderbook_stream.py`: buffer before snapshot, bridge `U/u`, reject gaps, ignore duplicates, parse Decimal levels, atomic diff apply, reject crossed/empty book, stale/future event checks | Good venue-specific sequence control; no universal cross-venue abstraction yet |
| Stream supervision | `collector.py:run_order_book_symbol`: discard/rebuild on exception, degraded heartbeat, exponential backoff up to 30s | Reconnect/resnapshot behavior present |
| Portfolio valuation | `portfolio.py`, `paper_valuation.py`: explicit provider identity and freshness; withhold complete NAV when any quote missing/stale/invalid | Good conservative valuation; USD-only limitation |
| Live execution boundary | THORChain client is read-only; paper broker/controller simulate only; live flag explicitly rejected | Correctly disabled; no authorization to add live sends |

## 3. Prioritized findings

### P0 — resolve before any multi-strategy shared-capital paper run or future live execution

#### GAP-001: No shared portfolio-level atomic reservation

**Evidence**
- `src/bot/storage.py`: `PaperPortfolio` is keyed by `strategy_id`; `record_paper_fill` reads portfolio and position rows then updates them in a transaction.
- Fill transaction validates available virtual cash, but selected code does not show `SELECT ... FOR UPDATE`, a compare-and-swap balance update, or a portfolio-wide reservation table.
- `PaperExecutionController.execute_once` performs risk evaluation and then records the fill in separate transactions.
- The portfolio is per strategy, so strategies do not currently compete against one shared capital pool.

**Risk:** two concurrent strategy intents can both pass a stale cash/exposure snapshot; a risk authorization can also become stale between risk event and fill persistence. A transaction around one fill does not itself serialize different intents.

**Required work**
1. Define a shared portfolio/account ID independent of strategy ID.
2. Reserve cash, position and gross/net exposure atomically under a database transaction/row lock or conditional update.
3. Persist reservation intent and expiry; release/consume it exactly once.
4. Enforce portfolio-level and strategy-level caps together.
5. Add concurrent async tests: two strategies spend same remaining cash, same asset concentration, simultaneous buy/sell, duplicate intent, transaction rollback, PostgreSQL isolation behavior.
6. Reconcile reservations after restart; unknown reservation state blocks new risk.

**Status:** NOT IMPLEMENTED / HIGH CONFIDENCE from selected source review.

#### GAP-002: Persisted risk decision is not bound to the exact persisted fill

**Evidence**
- `paper_controller.py` computes `_intent_fingerprint(proposal, market, fill_event_key)` and passes it into `evaluate_and_record_risk_decision`.
- `risk_runtime.py` persists `intent_fingerprint` in risk payload.
- `storage.py:record_paper_fill` checks that the referenced risk event exists, is NORMAL, belongs to the strategy and permits simulated entries. It does not compare the stored fingerprint to the exact fill payload being committed.

**Risk:** the storage method's own invariant is weaker than the controller-level invariant. A future alternate caller or refactor could pair a valid NORMAL authorization with a different fill payload.

**Required work**
1. Recompute the canonical fingerprint inside the storage transaction from strategy, venue, symbol, side, quantity, reference price, fee, slippage, quote identity, market observation fingerprint and fill key.
2. Compare to the persisted risk-event fingerprint before cash/position mutation.
3. Include the authorization profile version and market-data evidence fingerprint in the binding.
4. Add tampering tests for each individual field and for cross-strategy/cross-market reuse.

**Status:** NOT IMPLEMENTED at persistence boundary / HIGH CONFIDENCE.

### P1 — required before credible multi-asset/multi-currency strategy comparison

#### GAP-003: Multi-currency accounting and portfolio construction

**Evidence**
- `src/bot/portfolio.py:load_portfolio_positions` accepts only `base_currency == USD`.
- `PaperPortfolio` stores one base currency and one cash balance.
- `record_paper_fill` requires quote currency to equal portfolio base currency.
- `paper_ledger.py` explicitly documents that multi-currency cash balances and cross-currency valuation are unsupported.

**Risk:** the current architecture cannot faithfully compare strategies whose natural quote currencies differ, or track separate USD/USDT/USDC/BTC/ETH balances and conversion legs. It can encourage accidental conversion of every strategy's result into USD before measuring native-currency risk.

**Required work**
1. Add per-currency cash subledgers, not one mixed float balance.
2. Model FX/crypto conversion as explicit two-sided ledger events with fees and timestamps.
3. Keep native-currency P&L and translated reporting P&L separate.
4. Add FX/peg depeg source-quality gates and conversion freshness.
5. Reconcile each currency independently; prohibit implicit conversion.
6. Add tests for multi-quote positions, cross-currency fills, conversion fee and partial conversion failure.

**Status:** EXPLICITLY UNSUPPORTED IN CURRENT IMPLEMENTATION / HIGH CONFIDENCE.

#### GAP-004: THORChain quote response contract and economics are not normalized

**Evidence**
- `src/bot/providers/thorchain.py:quote_swap` passes input parameters to THORNode and returns the raw dictionary.
- Amount check is `amount_base_units <= 0`, without strict integer/non-bool validation.
- Optional streaming parameters are passed without local range/relationship validation.
- `tests/test_thorchain.py` contains a single transient-503 retry test; no quote-schema, expiry, fee, route, minimum-output or amount-bound tests were found in the selected test file.

**Risk:** callers can misinterpret a structurally incomplete, stale or economically non-comparable quote. Raw API response is not a risk approval.

**Required work**
1. Add strict request types: integer base units (reject bool), canonical asset identifiers, validated destination format and streaming constraints.
2. Parse into a versioned typed quote object; reject missing/negative/non-finite amounts.
3. Validate quote timestamp/expiry and re-fetch before any future user-approved swap.
4. Normalize inbound/outbound fees, liquidity/swap fee, affiliate fee, network fee, expected output, recommended minimum, hard min-out and refund risk.
5. Simulate conservative execution and price impact; calculate net received in both source and destination currencies.
6. Add recorded fixtures and malformed/stale/expired/zero-output tests. Keep read-only.

**Status:** PARTIAL / HIGH CONFIDENCE.

#### GAP-005: Paper execution realism is not sufficient for strategy promotion

**Evidence**
- `DeterministicMockPaperEngine` proposes a fixed quantity.
- `PaperBroker` creates a paper fill after checks; no queue/latency/partial-fill model appears in selected controller/broker contract.
- No selected controller API models cancel-pending ambiguity or venue acknowledgements.

**Risk:** optimistic immediate fills can overstate profitability, especially in thin pools, small-cap tokens, wide spreads, and depth-dependent strategies.

**Required work**
1. Add conservative fill models by venue and order type.
2. Include spread crossing, queue position, latency, partial fills, cancel latency, market impact, fees and minimum notional.
3. For THORChain, replay pool reserve changes, swap fee, streaming intervals, outbound delay and refund outcomes.
4. Compare optimistic/base/stress fill models; strategy promotion must use base/stress results.
5. Persist model version and assumptions with every simulated fill.

**Status:** PARTIAL / HIGH CONFIDENCE.

#### GAP-006: Market data remains Binance-centric; no independent execution-quality failover

**Evidence**
- `docs/INDEPENDENT_MARKET_DATA_AND_INTEGRITY.md` says the BTC quality gate requires Binance and `binance_spot_diff_depth`.
- CoinGecko and DeFiLlama are broad quote/catalogue/stablecoin context, not independent tick-level L2 failover.
- Current Binance Spot order-book stream is carefully sequence-checked, but it is one venue.

**Risk:** a venue outage, local API degradation, venue-specific anomaly or bad constituent market can suppress or distort the reference evidence. A second dashboard that republishes Binance data is not independent.

**Required work**
1. Add one genuinely independent raw venue feed plus an independent benchmark/reference-rate family.
2. Keep raw source lineage and timestamps; do not merge sources into an opaque average.
3. Compare venue spread, mid-price divergence, trade coverage and depth independently.
4. Require minimum independent-source quorum by strategy and asset liquidity tier.
5. Treat source disagreement as BLOCKED/DEGRADED, not as permission to pick the convenient quote.

**Status:** PARTIAL / EXPLICITLY DOCUMENTED LIMITATION.

#### GAP-007: Depth integrity is venue-specific and needs formal adapter contract

**Evidence**
- Binance Spot implementation has correct `U/u` snapshot-bridge and gap checks, with resync in collector supervisor.
- Current data-quality envelope binds sample ID, source venue/symbol and observation fingerprint, but selected code is not a reusable native-sequence/checksum adapter contract for multiple exchanges/DEX feeds.

**Required work**
1. Define per-venue snapshot, sequence, checksum, heartbeat, timestamp and resync contract.
2. Ensure invalid book state cannot publish a healthy sample after gap/disconnect.
3. Add replay fixtures for duplicate, gap, out-of-order, snapshot race, crossed book, stale/future event, queue overflow and reconnect.
4. Preserve raw messages separately from sampled depth metrics.

**Status:** Binance Spot control IMPLEMENTED; multi-venue abstraction PARTIAL.

### P2 — optimization and scale after P0/P1

#### GAP-008: Research data storage benchmark not yet performed

Parquet/Arrow is not implemented as an approved analytical data path. Current SQL store remains the operational source. Benchmark row groups, compression, partition cardinality, tiny-file compaction, read/write CPU/RAM, replay determinism and numeric/timestamp fidelity before selecting any format.

#### GAP-009: Risk thresholds and risk inputs need calibration/lineage

Risk policy is fail-closed and deliberately requires explicit profiles. However, the actual max asset exposure and daily loss values are supplied by caller, not derived inside the policy from an authoritative shared multi-currency portfolio snapshot. Profile thresholds are not empirically calibrated in this review. Keep conservative fixed guardrails, record input provenance and avoid optimizer-owned thresholds.

#### GAP-010: Historical data and strategy evaluation require broader robustness matrix

Current evaluation hard gates are a useful foundation. Before promotion, expand tests for no-lookahead, survivorship/universe changes, missing candles, stale prices, warmup/recursive indicator convergence, regime splits, walk-forward/holdout separation, multiple-testing/data-snooping, delisted tokens, fees, slippage, queue and liquidity constraints.

## 4. Recommended engineering sequence

1. **P0.1:** add fingerprint enforcement in storage transaction and adversarial tests.
2. **P0.2:** introduce shared portfolio identity and atomic reservation primitives; concurrency tests on PostgreSQL semantics before paper strategies share capital.
3. **P1.1:** define multi-currency ledger/accounting schema proposal and migration plan; no migration until reviewed.
4. **P1.2:** implement typed read-only THORChain quote normalization and fixture-based validation.
5. **P1.3:** upgrade paper fill simulation with queue/latency/partial-fill/cancel and DEX pool movement.
6. **P1.4:** add second independent market-data venue and source-quorum gates.
7. **P2:** benchmark analytical storage and expand strategy robustness evaluation.

## 5. Boundaries

- This document is a source review, not a penetration test or full audit.
- No changes were made to `foundation/modular-bot`, production code, migrations, database, Railway, secrets, wallets or runtime settings.
- No CEX execution or wallet signing/broadcast is introduced or authorized.
- AIH and AI Model Intelligence/Orchestration remain paused.
- Do not merge this research branch into canonical without explicit approval.
- The next code change should be isolated to one P0 invariant, with tests and a reviewed PR; no broad refactor.


#### GAP-002 research prototype: canonical intent-to-fill binding

An isolated reference model was added under `prototypes/risk_intent_fingerprint.py`, with adversarial tests in `prototypes/test_risk_intent_fingerprint.py` and design notes in `RISK_INTENT_FINGERPRINT_REFERENCE_MODEL.md`.

The model canonicalizes an immutable intent payload (portfolio, strategy, venue, market, side, base/quote assets, Decimal quantity/limit price/max fee, fee asset and quote version) into sorted JSON and SHA-256. A fill is accepted only when the authorization fingerprint matches the recomputed intent; identity fields match exactly; fill quantity does not exceed authorized quantity; BUY/SELL execution price respects the authorized limit; and fee does not exceed the authorized cap. Boolean and non-finite monetary values are rejected.

**Validation status: NOT YET EXECUTED.** The files are committed, but no local runtime or CI result has yet been obtained. The test matrix is present; do not label it passing until executed.

**Critical limitation:** this is an in-memory reference model, not a production security boundary. Production must recompute and compare the fingerprint inside the same DB transaction as fill persistence, lock or conditionally update the authorization and cumulative fill/fee totals, enforce unique venue fill identity, and version canonicalization. A digest is not authentication or access control. This prototype does not prove PostgreSQL concurrency safety.

No canonical branch, production DB/schema, Railway, secrets, wallets or live execution changed.


#### GAP-001 research design: atomic shared-capital reservations

Created `ATOMIC_SHARED_CAPITAL_RESERVATIONS.md` after reviewing current PostgreSQL documentation for row-level locks, transaction isolation, serialization failures, unique constraints and `ON CONFLICT` behavior.

Recommended first candidate: one stable shared portfolio row as the serialization point; `SELECT ... FOR UPDATE`; re-read authoritative balances after lock acquisition; acquire asset/currency locks in deterministic order; verify GAP-002 fingerprint in the same transaction; enforce limits with conditional balance updates; persist a unique `(portfolio_id, intent_id)` reservation; atomically consume/release with ledger changes.

Reservation lifecycle explicitly distinguishes RESERVED, CONSUMED, RELEASED and UNKNOWN. Unknown external side effects must keep capital reserved until authoritative reconciliation; timeout is not proof of no side effect. For current paper-only operation, reservation and simulated fill can be committed together.

**Validation status:** design-only. No disposable PostgreSQL instance or concurrency tests were run. The required 10-case concurrency matrix is documented. No production schema, migration or DB was touched.


### Deeper verification against canonical storage boundary (25 Dec 2026)

Re-read the canonical files at `foundation/modular-bot` (exact paths under `src/bot/`):
- `src/bot/paper_controller.py` blob `30296f0fc84523a387e5c9ed79cd1627ecd71b9d`
- `src/bot/risk_runtime.py` blob `4291375492486ca8845b574c73e6fa2d30923dcd`
- `src/bot/paper.py` blob `67c6fb894dd3f8c893135e33aba05f8405df4a24`
- `src/bot/paper_ledger.py` blob `3b3c6de77197afcefbdcb89f209d51cc66a969fb`
- `src/bot/storage.py` blob `4041df2d5db7f4ea1afd2e987ab64d9941886c3b`
- tests `tests/test_paper_controller.py` blob `c061a32cbace4eee1192f8a073528672721e9175`; `tests/test_paper_ledger.py` blob `849d2ec81348b08c703e2231ba89e663ddddd438`.

Confirmed behavior:
1. Controller computes `_intent_fingerprint(proposal, market, fill_event_key)` and passes it into risk runtime. Risk runtime stores it as `payload.intent_fingerprint` in the persisted risk event.
2. PaperBroker checks audit persistence, risk event key, strategy identity, market evidence binding, venue/symbol and policy state. It does **not** compare the persisted fingerprint with the proposal/fill attributes.
3. `MarketStore.record_paper_fill` loads the risk event by ID + key, checks NORMAL state, strategy and allow_new_simulated_entries, but does **not** read/compare `risk_event.payload.intent_fingerprint`. Its fill payload/hash covers strategy, asset, quote currency, side, quantity, price, fee and risk event identity, but the fingerprint is absent.
4. Existing controller test demonstrates that reusing the same risk key with changed order or fill key is rejected at risk-event persistence. This is not a direct test of the fill-storage boundary comparing the persisted fingerprint. A new valid risk key produces a new risk event, so the exact-intent invariant still needs to be enforced where the ledger accepts a fill.

**Refined GAP-002:** fingerprint generation and audit persistence already exist in canonical code. Do not duplicate them. The missing control is a verified comparison at the paper-fill persistence boundary (and a test that deliberately calls the ledger with a valid NORMAL risk event but mismatched persisted fingerprint/attributes). This remains a defense-in-depth gap, not evidence that the current controller's normal sequential path can be trivially altered between calls.

### Deeper verification of GAP-001: current paper-ledger concurrency

In `MarketStore.record_paper_fill`, the transaction:
- reads `PaperPortfolio` with `session.get(PaperPortfolio, strategy)` (no `with_for_update`);
- reads `PaperPosition` using a normal `select(...)` (no `with_for_update`);
- computes cash/position values in Python from the rows read;
- writes absolute ORM attribute values and inserts a ledger event;
- has a unique `event_key`, which protects replay of the same key but not two distinct intent keys.

No explicit row lock, conditional balance update, version check or portfolio-wide serialization token was present in the reviewed method. Under PostgreSQL Read Committed, two distinct transactions can read the same cash/position state and both pass the precondition; subsequent ORM updates may overwrite one another's calculated state while both ledger events commit. This is a credible lost-update/overspend risk to reproduce with two PostgreSQL sessions; it is **not yet a reproduced exploit**. SQLite's write-lock behavior is not a substitute for PostgreSQL concurrency validation.

**Refined GAP-001:** P0 for any concurrent paper strategies or shared portfolio; test the current method under real PostgreSQL before assuming safety. Current paper portfolios are keyed by strategy, so shared-capital cross-strategy contention is not yet a current shared-pool feature; the demonstrated concern is concurrent writes to the same strategy portfolio and the future shared-pool design.


### GAP-004 — THORChain quote validation and economics

Reviewed canonical src/bot/providers/thorchain.py and tests/test_thorchain.py at pinned blob SHAs recorded in THORCHAIN_QUOTE_VALIDATION_AND_ECONOMICS.md. Retry/backoff exists, but quote_swap returns raw JSON after minimal request checks. Runtime validation of integer base units (including bool rejection), streaming argument bounds, expiry, expected output, fees, recommended minimum input, dust threshold, slippage, chain halt state and quote/request binding is incomplete. Only one existing test covers a transient 503 retry.

Official THORChain docs specify 1e8 base units, a 10-minute quote validity window, quote endpoint 1 req/sec/IP, multiple fee components, recommended minimum input/dust threshold, streaming estimates and chain pause/halt checks. Inbound addresses must not be cached. Prefer bounded liquidity_tolerance_bps; do not treat an unbounded-slip quote as risk-approved.

Added read-only prototype prototypes/thorchain_quote_guard.py and 13 tests. Local Python 3.13 isolated harness: 13/13 passed. **Qualification:** local runtime could not clone GitHub due network/DNS restriction; the test harness was reconstructed from fetched committed source/test content, so not a byte-for-byte checkout and not CI. No canonical implementation changed.


### GAP-003 — multi-currency paper ledger and valuation

Deeper source review confirms the current boundary: portfolio config permits only USD base currency; paper portfolio has one cash_balance; a fill is rejected unless market quote currency equals that portfolio's base currency; positions do not carry quote/cost currency; ledger cash_delta and realized_pnl have no first-class currency columns; equity snapshots and valuation are USD-only. This is an explicit current limitation, not a defect if the single-currency mode is intended.

Added MULTI_CURRENCY_LEDGER_AND_VALUATION.md with an architecture based on native currency cashbooks, settled/unsettled/reserved balances, immutable double-entry postings, explicit FX conversion events, per-currency cost basis, multi-hop conversion provenance and fail-closed NAV coverage. QuantConnect LEAN CashBook documentation is used as a design reference (not code copied). No schema or runtime changes.


## Audit checkpoint 25 Dec 2026 — source-boundary refinements and prototype validation

### GAP-002 refined
Canonical code already computes an intent fingerprint in PaperExecutionController and persists it in the risk event. The missing control is a comparison of that stored fingerprint with the exact fill attributes at PaperBroker/storage persistence boundary. record_paper_fill checks risk event ID/key, NORMAL state, strategy and allowed flag but does not inspect payload.intent_fingerprint. The current controller regression test for changed order with reused event key tests risk-event idempotency, not direct fingerprint comparison at the ledger boundary. A negative storage-boundary test is required.

### GAP-001 refined
record_paper_fill reads PaperPortfolio and PaperPosition without FOR UPDATE, computes updated cash/position in Python and writes absolute ORM values. Unique event_key only prevents duplicate same-key replay, not concurrent different intents. This is a credible lost-update/overspend risk under PostgreSQL Read Committed, not a reproduced exploit. Portfolios are currently strategy-keyed, so present risk is concurrent fills within one strategy; future shared portfolio increases scope. Environment had no psql/postgres/Docker/Podman/psycopg and outbound DNS was unavailable; real PostgreSQL concurrency tests remain pending.

### GAP-003
Confirmed USD-only paper portfolio config/valuation, one cash_balance per strategy, one quote currency per portfolio, no quote currency on position cost basis, and USD-only equity snapshots. Added MULTI_CURRENCY_LEDGER_AND_VALUATION.md with native-currency cashbooks, explicit FX events, multi-currency postings and fail-closed FX provenance. QuantConnect LEAN CashBook docs used as design reference only.

### GAP-004
Added THORCHAIN_QUOTE_VALIDATION_AND_ECONOMICS.md and read-only quote guard prototype. THORChain official docs: 1e8 base units; 10-minute quote lifetime; 1 quote request/sec/IP; fees in multiple currencies/steps; minimum input and dust; liquidity_tolerance_bps; streaming output/timing; no caching inbound addresses; halt/pause checks. Existing canonical provider has retry/backoff but returns raw quote JSON after minimal checks.

### Local isolated prototype tests
- GAP-002 intent fingerprint: 12/12 passed.
- GAP-004 THORChain quote guard: 15/15 passed.
- Combined local run: **27/27 passed** under Python 3.13.
- Qualification: repository checkout was unavailable due outbound DNS; harnesses were reconstructed from fetched committed source/test content. These are not byte-for-byte GitHub checkout tests and not CI. No PostgreSQL test was run.

### New research files
- THORCHAIN_QUOTE_VALIDATION_AND_ECONOMICS.md
- MULTI_CURRENCY_LEDGER_AND_VALUATION.md
- prototypes/thorchain_quote_guard.py
- prototypes/test_thorchain_quote_guard.py
- Updated ATOMIC_SHARED_CAPITAL_RESERVATIONS.md with canonical race comparison.

Catalog: 18 records. Research branch remains isolated; no merge. No canonical production code, DB schema/migration, Railway, secrets, wallets or live execution changed. GitLab external backup remains NOT CONFIRMED.


### GAP-005 — realistic paper execution

Reviewed canonical PaperBroker, RiskManager, MarketObservation, PaperExecutionController, market_liquidity analyzer and paper tests. PaperBroker checks spread and an estimated-slippage ceiling, but the fill notional/price uses proposal.reference_price; the estimated slippage is not applied to execution price. The deterministic mock uses last/mid. No L2 consumption, side-aware VWAP, partial fill, passive queue, latency distribution or cancel/replace ambiguity is modeled. Separate market_liquidity analyzer is explicitly REST snapshot-only and excludes fees/latency/impact; it is not the fill engine.

Added PAPER_EXECUTION_SIMULATION_GAP_ANALYSIS.md and an isolated Decimal depth-consuming marketable-order simulator with 11 tests. Local Python 3.13 harness: 11/11 passed. Qualification: no byte-for-byte repository checkout and no CI due outbound DNS restriction. The prototype does not model passive queues or live execution. CEX read-only book simulation must remain separate from THORChain DEX quote simulation.


### GAP-006 — independent market-data quorum integration

The canonical market_data_sources.py already implements SourceLineage, MarketDataObservation and pairwise-disjoint upstream quorum with freshness/future-date filters; tests cover correlated aggregators, unknown lineage, stale/future data and dispersion. This should be reused, not rewritten.

The helper is not wired into the reviewed active path: MarketDataQualityReport binds a single MarketObservation; PaperExecutionController/risk_runtime do not call the quorum helper. QuorumAssessment.eligible only checks source count and does not gate max price dispersion. Duplicate source IDs use setdefault (first input wins), so conflicting revisions are input-order dependent. MarketDataObservation accepts float prices via Decimal(str(...)). Lineage is declared metadata, not authenticated proof.

Added MULTI_SOURCE_MARKET_DATA_QUORUM_INTEGRATION.md and an isolated fail-closed Decimal dispersion wrapper with 8 tests. Local Python 3.13 harness: 8/8 passed. Qualification: reconstructed from fetched source, not byte-for-byte checkout or CI. No canonical change.


### GAP-007 — authoritative risk-input provenance and freshness

The risk policy correctly fails closed for invalid/missing values and health flags; drawdown is derived from an equity curve; runtime probes journal health and PaperExecutionController performs ledger reconciliation. However daily_loss_pct and max_asset_exposure_pct are caller-supplied through PaperRiskContext and passed unchanged into the risk gate. RiskIntegration explicitly says these metrics are not inferred from the equity curve. RiskRuntime persists the numbers but not their source snapshot IDs/as-of/valuation coverage/calculation version. The equity curve validator checks order and positive values but no maximum age. RiskManager has no independent max-order-notional or reserved-exposure budget (GAP-001).

Added AUTHORITATIVE_RISK_INPUTS_AND_EXPOSURE.md with a typed immutable RiskInputSnapshot design, flow-adjusted daily loss, per-asset exposure from fresh marks, equity freshness, snapshot/ledger version binding and acceptance tests. Design-only; no code change.


### GAP-007 precision refinement
The canonical EquityPoint model stores equity as float and the drawdown calculator converts all values to float. PaperEquitySnapshot stores Decimal, so the future authoritative snapshot must preserve Decimal money values through valuation and only derive/report percentages after exact source calculations. Threshold boundary handling must be deterministic and versioned.

### Current isolated prototype validation summary
- risk intent fingerprint: 12 tests
- THORChain quote guard: 17 tests
- marketable paper execution model: 12 tests
- independent market-data quorum wrapper: 8 tests
- Combined local Python 3.13 reconstructed harness: **49/49 PASS**.
All results are local isolated harnesses reconstructed from fetched committed source/test content, not byte-for-byte GitHub checkout and not CI. No PostgreSQL concurrency test or canonical test suite run. No local Postgres/Docker/Podman/driver is available; outbound DNS unavailable.


### GAP-008 — capital-protection signal integration

risk_snapshot.py already calculates BTC short-window volatility/move, THORChain pool liquidity change, pool-vs-Binance oracle divergence, stablecoin depeg and keyword-triaged protocol news. Its aggregate snapshot intentionally always returns new_risk_allowed=false and execution_authorized=false. This is a good observability-only boundary.

The reviewed PaperRiskContext/RiskRuntime path does not consume or persist this aggregate snapshot. These calculations therefore do not currently influence paper risk decisions. Thresholds for oracle divergence/depeg are uncalibrated; stablecoin reserve attestations are not checked; news is keyword triage and human verification; float conversions are used in several signal calculations. Added CAPITAL_PROTECTION_SIGNAL_INTEGRATION.md with hard gates vs calibrated risk-state inputs vs human-review indicators. No production wiring.


### GAP-009 — risk authorization is not bound to ledger fill fields at storage boundary

Source-level review confirms that the controller calculates and persists an intent fingerprint, but the paper-ledger bridge does not pass it to storage. `MarketStore.record_paper_fill` verifies risk event ID/key, NORMAL state, strategy identity and allow flag; it does not compare the authorized fingerprint with the normalized asset, quote, side, quantity, price, fee or fill event key. The ledger payload hash only protects reuse of an already-created ledger event key; it does not bind a new fill event to the authorized order.

This means a direct caller of the storage API can pair a valid NORMAL risk event for the same strategy with different fill fields under a new ledger event key, subject to cash/position checks. The ordinary controller route is stricter, but the persistence boundary does not independently enforce that authorization. This is a P1 paper-accounting integrity gap, not evidence of live-order exposure; the reviewed paper controller has no exchange/signing/live-order path.

Added `RISK_AUTHORIZATION_TO_LEDGER_BINDING_GAP.md` with exact source blob SHAs, scope, limitations and a repair/test proposal. No production code or schema changed. No executable reproduction, PostgreSQL test or CI run was performed.

### GAP-001 — concurrent paper fills can overwrite shared cash and position state

Source-level review of `MarketStore.record_paper_fill` confirms that the transaction reads `PaperPortfolio` and `PaperPosition` without `FOR UPDATE`, validates cash/quantity in Python, then writes absolute values calculated from those unlocked reads. The engine does not set an isolation level, so PostgreSQL normally uses Read Committed. Different event keys can therefore race on one strategy portfolio: two buys can both validate against the same cash snapshot and overwrite cash with stale values; two sells can both validate against the same position and oversell. These are credible interleavings, not yet reproduced PostgreSQL incidents.

The unique ledger event key prevents duplicate reuse of one key but does not serialize distinct fills. The read-only paper reconciliation can detect negative rebuilt cash, sell-exceeds-rebuilt-position and stored-vs-journal mismatch, but it does not prevent the race.

Recommended: lock the strategy portfolio row with `SELECT ... FOR UPDATE` before reading cash/position; require every writer to use the same lock order; keep the accounting transaction short; add compatible DB constraints and deterministic PostgreSQL multi-connection tests. For future shared capital across strategies, use a portfolio/account lock independent of strategy. Do not enable concurrent paper fills or shared-capital mode until tests pass.

Added `CONCURRENT_PAPER_FILL_ACCOUNTING_GAP.md` with exact source evidence, scenarios, official PostgreSQL references, repair proposal and a 10-case concurrency matrix. No production code or schema changed. No PostgreSQL concurrency test or CI run was performed.


### GAP-010 — concurrent identical idempotency replays can return transient persistence failures

Both `MarketStore.record_risk_event` and `MarketStore.record_paper_fill` use a SELECT-then-insert sequence protected by a unique `event_key` constraint. Sequential exact replays return the existing row, and changed content under the same key is rejected. Two simultaneous exact requests can both observe no row; one insert wins and the other can hit the unique constraint. The code does not catch that specific conflict, roll back, re-read in a fresh transaction, compare canonical payload, and return the winning ID. Risk runtime downgrades the losing request to BLOCKED; paper controller reports `paper_ledger_write_failed`.

For paper fills, the ledger insert and cash/position mutations are in one transaction, so the losing duplicate transaction should roll back its own accounting changes. The unique constraint therefore remains an important safety barrier; this finding is about retry reliability, not demonstrated duplicate accounting. Existing tests verify sequential replay and replay after SQLite restart, but not concurrent PostgreSQL requests.

Recommended: preserve unique constraints and atomic transaction; on the expected unique-key conflict, roll back the failed transaction, re-read in a fresh transaction, compare exact canonical payload/state, and return the existing ID only for a match. Reject changed content and retain a bounded retryable error if no committed row is found. Add deterministic two-connection PostgreSQL tests for same/different payload, fill accounting, risk event, portfolio open and commit ambiguity.

Added `CONCURRENT_IDEMPOTENCY_REPLAY_GAP.md`. Source-level only: no concurrent PostgreSQL reproduction, production code/schema change or CI run.



#### GAP-009 audit confirmation — authoritative risk inputs, freshness and order budget (2026-12-25)

The detailed follow-up is recorded in `AUTHORITATIVE_RISK_INPUTS_AND_EXPOSURE.md`. The review confirmed that the runtime accepts caller-supplied daily-loss and maximum-asset-exposure percentages without snapshot provenance; equity history is strictly chronological but not freshness-gated; and the active risk decision is not derived from the separately persisted valuation snapshot. A concrete existing test uses a 2026-12-01 hourly equity curve on the 2026-12-25 review date and still expects a NORMAL decision. The separate market-level RiskManager checks freshness/spread/slippage, while PaperBroker calculates notional but does not enforce a configured order-notional or remaining exposure budget. EquityPoint stores float, so future authoritative risk inputs must remain Decimal/base-unit exact until bounded policy metrics are derived.

**Status refinement:** source and test fixture confirm missing freshness/provenance enforcement; no live exploit or production incident reproduced. No code change. Keep P0/P1 priority for unattended paper operation and mandatory before any future live execution.
