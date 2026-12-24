# Adoption matrix and project-specific evaluation plan

**Date:** 2026-12-24  
**Status:** evaluation queue only. No code change is authorized by this matrix.

## Candidate ideas

| Upstream practice | Source | Potential benefit | Project fit | Decision now | Required proof |
|---|---|---|---|---|---|
| Incremental historical download; fetch missing ranges only | Freqtrade | Reduce repeated API work and duplicated history | High | Audit existing collectors first | Coverage-gap tests and before/after network/storage metrics |
| Feather/Parquet for analytical history | Freqtrade, NautilusTrader | Better compression and analytical scans | High | Benchmark prototype only | Same dataset: bytes, write/read speed, CPU, RAM, exact decimals/timestamps |
| Separate OLTP ledger from historical analytical datasets | Freqtrade, NautilusTrader | Avoid bloating transactional DB | High | Architecture candidate | Schema and migration plan; query and restore benchmark |
| Streaming writer and bounded segment promotion | NautilusTrader | Reduce unbounded in-memory accumulation and make archive units | High for L2/trades | Prototype after current compact-L2 PR is understood | Crash recovery, atomicity, checksums, replay equality, disk overhead |
| Atomic `.part` then rename completed dataset | OctoBot | Prevent partial files appearing complete | High | Adopt as design rule for offline datasets | Fault-injection test during write/rename |
| Immutable data cache keyed by instrument/time range/version | OctoBot | Faster repeated backtests | High | Evaluate | Cache invalidation, bounded memory, replay correctness |
| Sampled order-book snapshots with configurable depth/interval | Hummingbot | Efficient long-term liquidity analytics | High | Design proposal | Compare against raw L2, quantify lost signal and storage savings |
| Venue-native snapshot/diff sequence gates | Hummingbot | Avoid corrupt books after gaps/reconnects | Critical | Preserve/strengthen current strict adapters | Per-venue fixture matrix, gap/replay tests, fail-closed checks |
| No-lookahead analysis | Freqtrade | Detect false strategy edge | Critical | Add to future strategy CI | Intentionally leaking fixture must fail |
| Recursive indicator stability analysis | Freqtrade | Validate warmup and indicator convergence | High | Add to strategy research checklist | Different warmup lengths, threshold stability |
| Detailed drawdown/underwater and trade P&L distribution | Jesse | Better risk visibility than net profit/win rate | High | Analytics backlog candidate | Reconcile metrics with raw paper-trade ledger |
| Same causal pipeline for live and replay | OctoBot | Reduce research/live logic divergence | High | Architectural candidate | Deterministic replay and identical normalized event outputs |
| Lower precision numeric feature frames | Freqtrade | Lower RAM and possibly disk footprint | Conditional | Do not copy yet | Error bounds and decision-equivalence tests; never use for financial ledger |


| Pair/global loss locks after stop-out streaks | Freqtrade StoplossGuard / CooldownPeriod | Reduce repeated entries after local failure | High | Candidate; audit current risk rules first | Pair/global scope, lock reason, restart persistence, unlock policy |
| Portfolio high-water drawdown circuit breaker | Freqtrade MaxDrawdown, LEAN drawdown model, WonderTrader risk monitor | Limit account-level drawdown | Critical | Design proposal only | Realized + unrealized equity, intraday/rolling windows, controlled exit, operator reset |
| Central pre-trade risk gateway with capital reservations | NautilusTrader RiskEngine | Prevent oversized, duplicate or unaffordable actions | Critical | Architecture candidate | Reservation lifecycle, idempotency, exact precision, reject-path tests |
| Exposure caps across asset, protocol, venue and quote currency | LEAN sector model, StockSharp NetExposureLimit | Limit concentration and correlated losses | High | Candidate | Pending orders included; multi-strategy shared-capital tests |
| Persistent order-state reconciliation | Hummingbot ClientOrderTracker, Nautilus execution reports | Recover unknown/partial/lost orders safely | Critical | Audit current implementation first | Timeout, partial fill, restart, duplicate event and unknown-state tests |
| Provider-specific rate-limit and ban handling | CCXT BaseExchange, AKShare shared HTTP layer | Avoid request storms and improve feed uptime | High | Candidate for collector audit | Shared venue budget, retry idempotency, backoff+jitter, ban circuit-breaker tests |
| Conservative queue and historical latency models | HFTBacktest | Avoid optimistic paper/backtest fills | High for L2 execution research | Offline prototype only | Compare adverse/probabilistic queue models and real latency distributions |
| Tail-risk and drawdown analytics (CVaR, CDaR, EDaR, risk contribution) | Riskfolio-Lib | Better downside and concentration measurement | High | Analytics candidate | Reconcile input returns, rolling out-of-sample, benchmark comparison |
| Research-agent evidence reports with no execution authority | TradingAgents, Vibe-Trading | Structured research summaries and source traceability | Low now | Defer; AI modules paused | Human review, source provenance, uncertainty, no tool path to execution |

## Recommended order of work

### A. Audit before building
1. Inventory all current DB tables, indexes, approximate row counts and physical file sizes.
2. Identify which datasets are operational truth, raw evidence, analytical history, derived caches and disposable CI data.
3. Map each table/file to write rate, read patterns, retention requirements and recovery requirements.
4. Measure current DB growth using the completed 15-minute feed soak as a known baseline (~264 MiB SQLite DB, ~49.4 MiB compressed artifact).
5. Find existing retention/compaction/indexing work before adding duplicate mechanisms.

### B. Low-risk candidates
- Incremental gap-only historical downloads, if not already present.
- Bounded in-memory caches with explicit TTL/size and immutable dataset version keys.
- Atomic publication of completed offline data files.
- Stronger data manifests, provenance and integrity checks.
- No-lookahead and warmup-stability tests when strategies are introduced.

### C. Higher-impact storage prototype
Prototype one representative segment of L2/trade history in Parquet/Arrow or another compressed segmented format. Compare against current compact-L2 representation:
- total bytes and compression ratio;
- append/flush cost and peak RAM;
- query latency for 1m/15m/1h windows;
- ability to reconstruct exact book state;
- timestamp and decimal fidelity;
- checksum/hash-chain validation;
- crash recovery and partial segment handling;
- restore and replay equality.

Do not migrate the main DB or remove existing evidence based only on a favorable compression ratio.

### D. Explicit non-goals
- Do not import full Freqtrade/Hummingbot/Jesse/NautilusTrader/OctoBot source trees into the application.
- Do not enable live CEX trading.
- Do not grant engines access to production credentials, host Docker socket, primary DB or GitHub credentials.
- Do not replace current strict venue sequence checks with generic permissive normalization.
- Do not apply lossy float conversion to prices, quantities, balances, fees or P&L.
- Do not prune order-book evidence before verifying compaction/replay and backup.
- Do not make Railway deployments or incur paid infrastructure cost for this research pass.

## Current project context
The latest successful market-data soak used isolated SQLite for 15 minutes and generated about 264 MiB of database data and a ~49.4 MiB compressed artifact. This is a strong reason to benchmark compact archival formats and tiered retention, but not enough by itself to decide which data can safely be discarded.

The existing compact-L2 work is a separate draft PR. Its current failing test is an expectation mismatch: the malformed Kraken fixture uses `quantity` instead of native `qty`, and the strict adapter rejects it earlier than the test expects. Do not weaken the parser to satisfy that incorrect fixture. Fix the test expectation in its own branch and rerun CI before any integration decision.

## Approval gate
Each future implementation must have:
- an exact upstream source/release/commit reference and license review;
- a written project-specific change proposal;
- tests including failure and recovery cases;
- measured before/after results;
- full CI success;
- independent backup verification;
- explicit user approval for merges or changes affecting execution, production data or infrastructure.
