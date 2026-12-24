# Component adoption shortlist — 25 Dec 2026

**Decision status:** research recommendation only. No package is approved for installation or production integration by this document.
**Architecture constraints:** multi-asset/multi-currency platform; CEXs are read-only; DEX discovery and future execution are separate; no live signing/broadcast; preserve capital and fail closed.

## 1. Executive decision

For the next implementation/test phase, prefer the existing modular Python platform and a small set of direct, documented data adapters. Do not introduce a full external trading framework, paid historical L2 subscription, wallet gateway or optimizer until a concrete gap and test requirement justify it.

The shortlist is deliberately conservative:
- **Use now as data-source candidates:** official Binance public market-data endpoints/archive; THORChain Midgard for analytics and THORNode for protocol-critical state.
- **Keep as optional integration candidates:** CCXT for read-only normalization across additional CEXs; CoinMarketCap commercial API for asset metadata/market overview after terms review.
- **Use as design/test references:** NautilusTrader, Hummingbot core, HftBacktest, Freqtrade, skfolio, Riskfolio-Lib, Apache Arrow/Parquet.
- **Defer or reject for current scope:** Hummingbot Gateway hot-wallet boundary; paid CoinAPI/Kaiko L2 archives; Coin Metrics Community in a commercial product; GPL/custom/proprietary code reuse without legal approval.

## 2. Component shortlist

| Layer | Candidate | License / commercial status | Recommendation | Main reason / gate |
|---|---|---|---|---|
| CEX read-only data | Official Binance Spot REST + WebSocket + Public Data archive | API/archive terms must be reviewed for display and redistribution; public endpoints do not imply unrestricted redistribution rights | **Preferred initial source** | Direct official interface; free public history for candles/trades; no CEX credentials needed. Must retain sequence validation, rate budgets and explicit data gaps. |
| Multi-CEX read-only normalization | CCXT | MIT in prior research; re-check exact revision and dependency licenses | **Optional, later** | Useful if several CEX feeds are actually required. Keep adapter strictly read-only; do not enable trading methods or exchange credentials. Direct native adapter may be simpler for first venue. |
| THORChain analytics | Midgard public API | Protocol API documentation; provider/operator terms and availability must be checked | **Preferred THORChain analytics source** | Pool depth, price, swap, fee, liquidity and historical time series. Indexed data only; not the source of truth for critical protocol state. |
| THORChain protocol state | THORNode | Node/API operator policies and network limits apply | **Required companion source for critical checks** | Verify protocol-critical state and transaction lifecycle; respect public node capacity or consider own node only if justified. |
| Asset metadata / market overview | CoinMarketCap API | Commercial rights depend on selected plan; current FAQ limits standalone redistribution and describes one product/user scope | **Optional, after contract review** | Useful metadata and discovery, not execution-grade market evidence. No scraping or public raw-data proxy. |
| Community on-chain/market metrics | Coin Metrics Community | Non-commercial Creative Commons use; paid Pro is separate | **Exclude from commercial production unless licensed** | Community API is useful for learning, but terms and rate limits do not fit commercial data service by default. |
| Historical OHLCV/trades | Binance Public Data | Commercial redistribution rights not established in this review | **Preferred low-cost research dataset** | Good starting history for supported Binance symbols; venue-specific; does not replace order-book archive. |
| Historical L2/L3 | Own forward collector | Original project data; exchange terms still apply | **Preferred initial L2 strategy** | Capture snapshots/diffs with sequence and timestamp lineage for a narrow symbol universe. Do not invent missing history. |
| Historical L2/L3 vendor | CoinAPI / Kaiko | Paid contracts; downstream use and redistribution require explicit license | **Defer** | High-resolution data available, but CoinAPI L2 price indication (~$500/month) and Kaiko custom enterprise pricing exceed the current low-cost test approach. |
| Paper/backtest engine | Existing project simulator + independent prototypes | Original project code | **Keep as baseline** | Fix accounting, data integrity, freshness, concurrency and realistic execution assumptions before bringing in a large engine. |
| High-fidelity trading engine | NautilusTrader | LGPL-3.0; optional HyperSync build includes MPL-2.0 component | **Evaluate later, do not integrate yet** | Strong event-driven, risk, reconciliation and replay architecture; Rust-native complexity and license review needed. Use pinned docs/source as design evidence for now. |
| DEX connector architecture | Hummingbot core | Official framework repositories use Apache-2.0 or MIT; exact component/dependency must be pinned | **Design reference / possible isolated adapter study** | Useful modular connectors and executor patterns. Do not treat multi-leg arbitrage as atomic. |
| Wallet / transaction gateway | Hummingbot Gateway | Apache/MIT component family, but Gateway stores wallet private keys and exposes fund-moving endpoints | **Rejected for current portal process** | Hot-wallet threat boundary conflicts with read-only analytics and no live execution. A future signer must be isolated and separately authorized. |
| Bar-based bot/backtest patterns | Freqtrade | GPL-3.0-only | **Reference only; no source copy** | Useful protection/backtest concepts, but license and known fail-open callback patterns make direct reuse inappropriate. |
| Queue/latency simulation | HftBacktest | License must be rechecked at pinned revision before any code reuse | **Research reference only** | Separates feed/entry/response latency and queue models; historical replay does not change the market and therefore cannot fully model market impact. |
| Portfolio optimization | skfolio / Riskfolio-Lib | BSD-3-Clause / BSD-3-Clause in prior source research; verify exact versions and dependency graph | **Optional research dependencies** | Suitable for offline portfolio research only after exact constraints and Decimal boundary checks; solver outputs are not authorization. |
| Portfolio optimization | PyPortfolioOpt | MIT in prior research; verify exact revision and transitive licenses | **Optional, not needed yet** | Lightweight optimization candidate; no reason to add before risk/ledger foundations are stable. |
| Portfolio optimization | cvxportfolio | GPL-3.0 | **Do not copy into proprietary code without legal review** | Useful modeling reference; license makes it a poor default integration candidate. |
| Analytical storage | Apache Arrow / Parquet | Apache-2.0 | **Candidate for closed historical market data** | Good columnar archive after benchmarks. Keep authoritative money/ledger/accounting in PostgreSQL with exact numeric types. |
| Primary OLTP ledger | PostgreSQL | PostgreSQL License | **Preferred** | Transactions, constraints and row locks for authoritative state. Must test actual concurrency semantics on PostgreSQL, not infer from SQLite. |

## 3. What not to install yet

1. No full bot framework (NautilusTrader, Hummingbot or Freqtrade) until the project has stable interfaces and an explicit engine adoption proposal.
2. No Hummingbot Gateway or other wallet custody/signing service in the public API/collector environment.
3. No CoinAPI/Kaiko subscription before a small, measurable historical-depth requirement and written licensing quote.
4. No Coin Metrics Community data in paid/commercial features without a separate commercial license.
5. No optimization package until the platform has authoritative multi-currency holdings, cash, exposure, fees and valuation snapshots.
6. No third-party strategy execution language or dynamic formula evaluation; user-supplied strategy expressions must be parsed into a constrained AST/DSL, never executed as arbitrary Python.
7. No live order path, wallet key, CEX order endpoint or transaction broadcaster.

## 4. Adoption gates

A candidate may move from reference to test only when all are true:
- exact upstream commit/tag and source blob hashes are recorded;
- exact license and all transitive dependency licenses are reviewed for the intended distribution model;
- release artifact provenance and checksums are available or independently verified;
- install/build scripts, subprocesses, filesystem/network access, secrets and deserialization paths are inspected;
- package is tested in a disposable sandbox with no secrets, wallet or production DB;
- failure-path tests, bounded resource behavior and cleanup are verified;
- integration is behind a narrow adapter and cannot bypass the risk/ledger boundary;
- test results and benchmark are committed to a separate research document;
- explicit approval is obtained before any production integration or merge.

## 5. Recommended sequence

1. Finish provider license and API contract checks for Binance, THORChain, and any future CoinMarketCap plan.
2. Prepare deterministic fixtures for OHLCV, trades, Midgard pool history and sequence-valid L2 snapshot/diff streams.
3. Finish the Windows 10 + local PostgreSQL test-stand plan; preserve enough RAM/CPU for the user's normal light PC use and avoid disturbing the secondary Windows SSD.
4. Run existing project tests in an isolated environment, then add PostgreSQL concurrency and rollback acceptance cases for paper ledger gaps.
5. Benchmark data storage formats on representative records before adopting Parquet or a new time-series database.
6. Only then make an explicit proposal for any new dependency or framework.

## 6. Source documents

- Security and software-supply-chain audit — this folder's SECURITY_AND_SUPPLY_CHAIN_AUDIT_2026-12-25.md
- Historical market-data providers, coverage and usage rights — this folder's HISTORICAL_MARKET_DATA_PROVIDERS_AND_RIGHTS.md
- Source provenance, licensing and security ledger — this folder's SOURCE_PROVENANCE_AND_LICENSES.md
- Historical replay and execution simulation audit — this folder's HISTORICAL_REPLAY_AND_EXECUTION_SIMULATION_AUDIT.md
- DEX aggregation, arbitrage and LP lifecycle audit — this folder's DEX_AGGREGATION_ARBITRAGE_AND_LP_LIFECYCLE.md
- MEV, liquidity integrity and execution quality audit — this folder's MEV_LIQUIDITY_INTEGRITY_AND_EXECUTION_QUALITY.md

## 7. Limits

This is a research shortlist, not a legal opinion, software certification, runtime benchmark or integration approval. Provider prices and terms can change. No packages were installed, no accounts or keys were connected, no tests were run by this document, and no production code was changed.
