# Reusable trading-systems knowledge base

**Status:** isolated research branch; reference and prototype material only.  
**Created:** 2026-12-25  
**Branch:** `research/knowledge-base-expansion`  
**Parent:** `foundation/modular-bot`

## Why this exists

This is the project's durable technical reference library. It is intended to reduce repeated broad web searches by preserving:
- project and component identity;
- upstream source paths and exact inspected revisions/blob SHAs;
- what was actually observed in source vs documentation;
- license and security constraints;
- reusable design patterns and their limits;
- original, isolated test prototypes;
- local validation requirements and adoption decisions.

It is not a cache of arbitrary copied repositories, and it is not permission to integrate any external code. The goal is to preserve *knowledge and provenance*, not to vendor entire third-party projects.

## Contents

- [Portfolio optimization and portfolio-level risk](PORTFOLIO_OPTIMIZATION.md)
- [Position sizing, execution costs and defensive controls](POSITION_SIZING_AND_EXECUTION_RISK.md)
- [Source provenance, license and security ledger](SOURCE_PROVENANCE_AND_LICENSES.md)
- [DEX swap safety, THORChain economics and arbitrage controls](DEX_SWAP_SAFETY_AND_ARBITRAGE.md)
- [Order submission ambiguity and reconciliation safety](ORDER_SUBMISSION_AND_RECONCILIATION.md)
- [Risk guards and circuit breakers](RISK_GUARDS_AND_CIRCUIT_BREAKERS.md)
- [Order-book integrity and manipulation-resistant signals](ORDER_BOOK_INTEGRITY_AND_MANIPULATION_SIGNALS.md)
- [Market-data storage and deterministic replay](MARKET_DATA_STORAGE_AND_REPLAY.md)
- [Research synthesis and adoption priorities](RESEARCH_SYNTHESIS_AND_ADOPTION_PRIORITIES.md)
- [Canonical implementation gap analysis](CANONICAL_IMPLEMENTATION_GAP_ANALYSIS.md)
- [Risk intent fingerprint reference model](RISK_INTENT_FINGERPRINT_REFERENCE_MODEL.md)
- [Risk authorization to ledger-fill binding gap](RISK_AUTHORIZATION_TO_LEDGER_BINDING_GAP.md)
- [Concurrent paper-fill accounting gap](CONCURRENT_PAPER_FILL_ACCOUNTING_GAP.md)
- [Concurrent idempotency replay gap](CONCURRENT_IDEMPOTENCY_REPLAY_GAP.md)
- [Market-data quorum comparability gap](MARKET_DATA_QUORUM_COMPARABILITY_GAP.md)
- [Atomic shared-capital reservation design](ATOMIC_SHARED_CAPITAL_RESERVATIONS.md)
- [THORChain quote validation and economics](THORCHAIN_QUOTE_VALIDATION_AND_ECONOMICS.md)
- [Multi-currency ledger and valuation design](MULTI_CURRENCY_LEDGER_AND_VALUATION.md)
- [Paper execution simulation gap analysis](PAPER_EXECUTION_SIMULATION_GAP_ANALYSIS.md)
- [Independent market-data quorum integration](MULTI_SOURCE_MARKET_DATA_QUORUM_INTEGRATION.md)
- [Authoritative risk-input provenance and exposure](AUTHORITATIVE_RISK_INPUTS_AND_EXPOSURE.md)
- [Capital-protection signal integration](CAPITAL_PROTECTION_SIGNAL_INTEGRATION.md)
- [Market-data quorum gate prototype](prototypes/market_data_quorum_gate.py)
- [Market-data quorum gate tests](prototypes/test_market_data_quorum_gate.py)
- [Paper execution model prototype](prototypes/paper_execution_model.py)
- [Paper execution model tests](prototypes/test_paper_execution_model.py)
- [THORChain quote guard prototype](prototypes/thorchain_quote_guard.py)
- [THORChain quote guard tests](prototypes/test_thorchain_quote_guard.py)
- [Risk intent fingerprint prototype](prototypes/risk_intent_fingerprint.py)
- [Risk intent fingerprint unit tests](prototypes/test_risk_intent_fingerprint.py)
- [Original order-book integrity prototype](prototypes/order_book_integrity.py)
- [Unit tests for order-book integrity](prototypes/test_order_book_integrity.py)
- [Original isolated risk-budget prototype](prototypes/risk_budget.py)
- [Unit tests for the prototype](prototypes/test_risk_budget.py)
- [Structured machine-readable catalog](catalog.json)
- [Research and revalidation policy](RESEARCH_MAINTENANCE_POLICY.md)
- [Upstream revalidation — 25 Dec 2026](UPSTREAM_REVALIDATION_2026-12-25.md)

## Confidence labels

Use these labels consistently:
- **SOURCE-VERIFIED** — exact upstream source file fetched and inspected; record the blob SHA and URL.
- **DOC-VERIFIED** — official documentation inspected, but implementation not inspected.
- **INFERRED** — engineering conclusion derived from observed behavior; not an upstream claim.
- **UNVERIFIED** — candidate or hypothesis that still needs source/test confirmation.
- **REJECTED** — unsafe, incompatible or license-ineligible for the intended use.

A repository homepage, star count or marketing feature list is never enough to label an implementation SOURCE-VERIFIED.

## Project guardrails

1. CEXs remain read-only market-data and analytics sources. No CEX order placement.
2. DEX discovery and execution are distinct from CEX ingestion.
3. No wallet key custody, signing, transaction broadcast or live execution in this research work.
4. No third-party package is installed or executed by this research task.
5. No external code is copied into production. The prototype in this folder is original, dependency-free reference code.
6. Money, balances, prices, quantities, fees, fills and P&L must retain exact decimal representation in authoritative records.
7. Risk models may use statistical floats internally, but outputs must be validated, bounded, explainable and translated to venue-valid decimal quantities before any future order path.
8. No strategy is accepted on gross returns alone. Fees, spread, slippage, latency, partial fills, liquidity, data gaps, tail loss and drawdown must be modeled.
9. Fail closed when data is stale, incomplete, out of sequence, malformed or not reproducible.
10. AIH and AI Model Intelligence/Orchestration remain paused. No provider, API key, agent or AI spend is authorized.

## How to use this library

Before a new implementation:
1. Search this folder and existing project docs for the relevant concept.
2. Check whether the upstream repository has changed since the pinned revision.
3. Read the exact source file and its tests; verify license at the exact revision.
4. Compare the pattern with our own implementation before proposing a change.
5. Write an isolated prototype with deterministic tests.
6. Benchmark and failure-test it on recorded/demo data.
7. Submit a separate adoption proposal. Do not merge or deploy without explicit approval.

## Important limitation

The library reduces repeated discovery work; it does not eliminate the need to re-check volatile facts. API semantics, exchange behavior, licenses, vulnerabilities and upstream maintenance status can change. Revalidate those at the point of use.

- [DEX aggregation, arbitrage and LP lifecycle audit](DEX_AGGREGATION_ARBITRAGE_AND_LP_LIFECYCLE.md)

- [MEV, liquidity integrity and execution quality audit](MEV_LIQUIDITY_INTEGRITY_AND_EXECUTION_QUALITY.md)

- [Historical replay and execution simulation audit](HISTORICAL_REPLAY_AND_EXECUTION_SIMULATION_AUDIT.md)

- [Security and software-supply-chain audit — 25 Dec 2026](SECURITY_AND_SUPPLY_CHAIN_AUDIT_2026-12-25.md)

- [Historical market-data providers, coverage and usage rights — 25 Dec 2026](HISTORICAL_MARKET_DATA_PROVIDERS_AND_RIGHTS.md)

- [Conservative component adoption shortlist — 25 Dec 2026](COMPONENT_ADOPTION_SHORTLIST.md)

- [Local Windows 10 + PostgreSQL test stand plan — 25 Dec 2026](WINDOWS_POSTGRESQL_TEST_STAND_PLAN.md)

- [Multi-asset arbitrage research module — 25 Dec 2026](ARBITRAGE_RESEARCH_MODULE.md)
