# License, security and adoption gate for third-party trading projects

**Date:** 2026-12-24  
**Purpose:** protect the platform and any future commercial portal from unsuitable dependencies, copied code, unsafe connectors and unverified claims.

## 1. License findings from source files / repository metadata

The repository's GitHub metadata is not sufficient by itself. The actual LICENSE file, per-file notices, bundled dependencies and the intended deployment/distribution model must be checked before code reuse.

| Project | License / notice observed | Initial handling |
|---|---|---|
| Freqtrade | GPL-3.0 | Do not embed or copy code into a proprietary/commercial platform without a specific GPL compatibility and distribution review. Concepts can be independently implemented. |
| Hummingbot | Apache-2.0 | Potentially reusable under Apache conditions; preserve notices, license and modification records; review bundled dependencies and connector-specific licenses. |
| NautilusTrader | LGPL-3.0 | Potentially usable with LGPL obligations; dynamic/static linking, modifications, distribution and SaaS/service architecture require legal review. |
| LEAN | Apache-2.0 | Potentially reusable under Apache conditions; review dependency and data licensing separately. |
| vn.py | MIT | Permissive at repository level; preserve copyright/license notice and audit dependencies/connectors. |
| QUANTAXIS | MIT | Permissive at repository level; preserve notice; review old dependencies and data-provider terms. |
| WonderTrader | MIT | Permissive at repository level; preserve notice; validate source correctness and stale parts before any reuse. |
| Hikyuu | Apache-2.0 | Potentially reusable under Apache conditions; inspect third-party notices and data plugins. |
| Jesse | MIT | Permissive at repository level; preserve notice and review optional services/dependencies. |
| OctoBot | GPL-3.0 | No direct code embedding without GPL compatibility review. |
| Superalgos | Apache-2.0 | Potentially reusable under Apache conditions; inspect modules, token/social components and data sources independently. |
| Backtrader | GPL-3.0 | Historical design reference; avoid embedding without GPL review; repository activity is stale. |
| HFTBacktest | MIT | Permissive at repository level; preserve notice; repository activity freshness needs recheck. |
| FinRL | MIT | Permissive at repository level; review model dependencies, datasets and data provider terms. |
| Qlib | MIT | Permissive at repository level; review data vendor terms and bundled packages. |
| QuantStats | Apache-2.0 | Potentially reusable under Apache conditions; validate outputs and statistical assumptions. |
| TradingAgents | Apache-2.0 | Potentially reusable under Apache conditions; external model/data providers may have separate terms and costs. |
| Vibe-Trading | MIT | Potentially reusable under MIT terms; verify every dependency/provider/data license and security boundary. Do not integrate while AI modules are paused. |
| EA31337 / framework | GPL-3.0 | Do not embed in a closed commercial platform without GPL review; also platform-specific MQL4/MQL5 implementation. |
| RQAlpha | Custom dual-use notice; GitHub API reports NOASSERTION | **Do not copy or derive from source for commercial use without written permission.** The source states commercial use and derivative/feature/code reference requires RiceQuant authorization; custom terms override conflicting Apache language. |
| vectorbt | Apache-2.0 with Commons Clause | **Not an ordinary permissive Apache license.** Commons Clause excludes selling the software or a product/service whose value derives substantially from its functionality. Not suitable as a core of a paid hosted analytics product without a separate commercial license or legal clearance. |
| StockSharp | StockSharp Custom License Notice | **Not open source.** The LICENSE explicitly calls the repository proprietary and directs users to StockSharp EULA. Research-only design reference; no code reuse absent written permission. |
| cvxportfolio | GPL-3.0 | Candidate for independent research; do not embed without GPL review. |
| Backtesting.py | AGPL-3.0 | Strong copyleft; no embedding or hosted use without a specific AGPL review. |
| Riskfolio-Lib | BSD-3-Clause | Permissive at repository level; preserve notices and inspect dependencies. |
| CCXT | MIT | Permissive at repository level; preserve notices and review exchange/data terms. |
| AKShare | MIT | Permissive at repository level; preserve notices and respect each provider's access/data terms. |

### Specific traps discovered

1. **StockSharp looked open source in some indexes but its current repository LICENSE says proprietary.** GitHub's API returned NOASSERTION; do not infer openness from public visibility.
2. **RQAlpha's Python modules contain a custom commercial-use restriction.** The top-level Apache language does not make the commercial-use restriction disappear.
3. **vectorbt's Commons Clause materially changes the normal Apache-2.0 expectation.** A hosted commercial analytics product may be within the restricted “Sell” definition; seek legal clearance or use an independently designed implementation.
4. **GPL projects are not automatically unusable**, but distributing modified/combined software or exposing a service can create obligations that need a real legal analysis. Do not make a blanket “GPL code can never be used” assumption.
5. Data rights are separate from software licenses. Exchange data, financial filings, vendor feeds, model APIs and backtest datasets may have separate redistribution and commercial-use limits.

## 2. Security and supply-chain review before adoption

No project was installed, built, run or given credentials during this research. Source review is not a full security audit. Before any dependency is introduced, record:

### Provenance
- exact repository, owner, branch, immutable commit SHA and release/tag;
- license at repository and file level;
- release signatures/checksums if available;
- project activity, maintainer response, open critical issues and security policy;
- exact package name, registry and package version;
- source-to-package correspondence.

### Code and dependency security
- review install/build scripts, post-install hooks, shell commands and network downloads;
- inspect dependency lockfiles, transitive packages and known vulnerabilities;
- inspect secret handling, telemetry, external endpoints and update mechanisms;
- search for credential exfiltration, shell execution, arbitrary file reads/writes and unsafe deserialization;
- inspect API permission requirements and reject withdrawal/transfer permissions where not needed;
- isolate all connector/API keys; never expose secrets to strategy or research plugins;
- test outbound network destinations and redact credentials from logs.

### Trading-specific safety
- ensure no automatic withdrawal/transfer path exists;
- separate public read-only market-data keys from any future execution keys;
- validate order amount, price, tick/lot, fee, slippage and idempotency before any order path;
- persist order intent before sending;
- handle partial fills, timeouts, duplicate responses and unknown order state;
- ensure kill switch and risk gateway cannot be bypassed by a plugin or strategy;
- verify all error paths fail closed.

### Data and model safety
- reject future timestamps, duplicated events, invalid OHLC, non-monotonic sequence IDs and incomplete snapshots;
- preserve raw source evidence and normalization version;
- validate model inputs and prevent look-ahead leakage;
- require evidence links and uncertainty on AI research outputs;
- do not let an LLM-generated suggestion become an execution command;
- do not send private account data or secrets to an external model provider without explicit approval.

## 3. Adoption categories

- **A — candidate for independent implementation:** general architecture or idea is useful and can be reimplemented without copying restricted code.
- **B — prototype after license/security review:** code may be usable, but requires explicit dependency and legal review.
- **C — research only:** useful as a benchmark, but stale, specialized, or not directly relevant.
- **D — do not reuse without permission:** restrictive/proprietary license.

| Project | Category | Why |
|---|---|---|
| Freqtrade | A/B | excellent stop-loss streak and drawdown protection patterns; GPL code itself requires review |
| Hummingbot | A/B | strong order tracking, connector boundaries and telemetry; Apache-2.0 with dependency checks |
| NautilusTrader | A/B | central pre-trade risk and event-driven engine; LGPL review and architectural complexity |
| LEAN | A/B | drawdown/concentration risk models and execution realism; Apache-2.0 |
| vn.py | A/B | event-driven gateway and normalized object patterns; MIT, but Python float money types must not be copied |
| WonderTrader | A/C | dynamic drawdown and historical replay; MIT, C++ integration cost and source concerns require further testing |
| HFTBacktest | A/C | queue and latency simulation ideas; MIT but stale maintenance snapshot |
| Qlib | A/B | provider, calendar, cache and factor research patterns; MIT |
| Jesse | A/B | candle research and validation ideas; MIT |
| QuantStats | A/B | portfolio reporting/benchmark metrics; Apache-2.0 |
| QUANTAXIS | A/C | Chinese market data/factor stack; MIT, but full DataFrame materialization and older ecosystem need scrutiny |
| Hikyuu | A/B | data-load scoping and high-performance analysis; Apache-2.0 |
| FinRL | C | research-only DRL; no proven edge, high validation burden |
| TradingAgents | C | research assistant/evidence workflow only; AI modules paused |
| Vibe-Trading | C | potentially broad research benchmark; AI modules paused, provider/data claims require independent tests |
| OctoBot | C | useful UX/product reference; GPL and deeper code audit pending |
| Superalgos | C | visual data/strategy workflow reference; freshness and full code review pending |
| Backtrader | C | historical backtest and memory-saving design reference; stale and GPL |
| vectorbt | D/B | vectorized analytics idea useful, but Commons Clause makes commercial hosted use risky |
| RQAlpha | D | commercial code/derivative use requires explicit authorization |
| StockSharp | D | proprietary repository, not open source |
| EA31337 | C/D | GPL MQL EA; useful multi-timeframe advisor pattern, but not a direct platform fit |

## 4. Rules for any future implementation

1. Never add a third-party bot as a whole product just because it has many stars.
2. Prefer extracting a narrowly defined engineering pattern and implementing it independently behind our own interfaces.
3. Every source-code reuse request must include the exact file, commit SHA, license, attribution and distribution plan.
4. No production deployment until dependency review, security tests, paper tests, CI and backup verification pass.
5. Keep all external strategies and data providers sandboxed from the authoritative ledger.
6. CEXs remain read-only market-data/analytics sources; no CEX order execution.
7. DEX execution remains disabled until explicit user authorization; no signing or broadcast during this research.
8. AIH and AI Model Intelligence/Orchestration remain paused. No API keys, model providers, background agent tasks, paid requests or integrations.
9. Do not change Railway settings or spend Railway credits for research.
10. Record each adoption decision in the project architecture and CI before implementation.

## 5. Official source links for key license notices

- [RQAlpha risk module custom terms](https://github.com/ricequant/rqalpha/blob/master/rqalpha/mod/rqalpha_mod_sys_risk/mod.py)
- [StockSharp LICENSE](https://github.com/StockSharp/StockSharp/blob/master/LICENSE)
- [vectorbt Commons Clause LICENSE](https://github.com/polakowo/vectorbt/blob/master/LICENSE.md)
- [NautilusTrader LICENSE](https://github.com/nautechsystems/nautilus_trader/blob/develop/LICENSE)
- [Freqtrade LICENSE](https://github.com/freqtrade/freqtrade/blob/develop/LICENSE)
- [Hummingbot LICENSE](https://github.com/hummingbot/hummingbot/blob/master/LICENSE)
- [LEAN LICENSE](https://github.com/QuantConnect/Lean/blob/master/LICENSE)
- [HFTBacktest LICENSE](https://github.com/nkaz001/hftbacktest/blob/master/LICENSE)
