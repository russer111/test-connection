# Source provenance, licensing and security ledger

**Last reviewed:** 2026-12-25  
This is a research snapshot, not legal advice. License obligations depend on exact files, versions, dependencies, modifications, linking/distribution and hosted-service model.

## Exact source files inspected in this pass

| Project | File | Blob SHA | What was verified | License note |
|---|---|---|---|---|
| PyPortfolioOpt | `pypfopt/efficient_frontier/efficient_frontier.py` | `04e9d627deee532cbbdc366785809034f2b3f663` | Weight bounds, covariance/return validation, objective and solver structure | MIT advertised; verify exact LICENSE and dependency licenses |
| PyPortfolioOpt | `pypfopt/objective_functions.py` | `b7d14ce1dcd4793bbf4f550e34f6a4af4d8457ad` | Variance, return, Sharpe, L2, quadratic utility, transaction-cost and tracking-error objectives | Same as above |
| cvxportfolio | `cvxportfolio/constraints/constraints.py` | `9b12ffe722de5973c28269dd6b66ed98303b373a` | Long-only, leverage, factor, weight, participation and turnover constraints | GPL-3.0 in inspected file header |
| cvxportfolio | `cvxportfolio/risks.py` | `0ba7c9d8ed48e072c44105ea308d20c4d0715279` | Covariance risk model, factorization, PSD projection and time-varying forecasts | GPL-3.0 in inspected file header |
| EA31337 | `README.md` | `07229ea1ad1c84e4559ad06d9ceacce269aabd55` | Project architecture claims, multi-timeframe strategies, risk/stop features, demo/backtest guidance | GPL-3.0 stated in README |

## Official project links

- PyPortfolioOpt: https://github.com/PyPortfolio/PyPortfolioOpt
- skfolio: https://github.com/skfolio/skfolio
- cvxportfolio: https://github.com/cvxgrp/cvxportfolio
- EA31337: https://github.com/EA31337/EA31337
- EarnForex Position Sizer: https://github.com/EarnForex/PositionSizer
- Zipline Reloaded: https://github.com/stefan-jansen/zipline-reloaded
- NautilusTrader backtest engine: https://github.com/nautechsystems/nautilus_trader/blob/develop/crates/backtest/README.md

## Source review boundaries

- PyPortfolioOpt: two concrete source files inspected; no full test suite or runtime execution.
- cvxportfolio: two concrete source files inspected; no full test suite or runtime execution.
- EA31337: README inspected, not the full MQL strategy/position-sizing implementation.
- skfolio: official repository description and docs-level discovery only; source implementation not inspected.
- Zipline Reloaded: discovery only in this pass; exact implementation files not yet located/inspected.
- NautilusTrader: docs/source docs inspected in prior research; no new runtime tests performed here.
- This is not a security audit. No dependency tree, release artifact, build script, network behavior or binary was executed.

## Licensing policy

1. Preserve exact repository, commit/tag, blob SHA, file path and license text when any code is considered.
2. Do not assume a repository's GitHub license badge covers every file, dataset, model, submodule or dependency.
3. GPL/AGPL and custom commercial terms require a compatibility review before copying, linking, distributing or operating a derivative.
4. vectorbt's Commons Clause means it is not equivalent to unrestricted Apache-2.0 for all commercial/hosted uses.
5. StockSharp's custom proprietary license means it is a design reference, not an open-source code source.
6. RQAlpha's custom commercial restrictions require separate review.
7. When practical, prefer independent reimplementation of general ideas over copying implementation code. Still retain attribution to the source of the idea and check patents/other rights where relevant.
8. New original prototype code in this folder is authored for this project; do not mix it with copied third-party code.

## Security review checklist before any external code is tested

- Pin an immutable commit SHA; no moving `main`, `master`, `develop` or `latest` references in a test manifest.
- Inspect install/build scripts, setup hooks, post-install commands and native extensions.
- Inspect outbound network calls, telemetry, update checks, subprocesses and filesystem access.
- Search for dynamic execution (`eval`, `exec`), deserialization hazards, shell construction and unsafe pickle use.
- Search for private-key, seed phrase, API-key and credential access; reject unexpected key custody.
- Inspect authentication, authorization, webhook and API routes.
- Inspect retry loops, unbounded queues, unbounded caches and memory/disk growth.
- Inspect error handling, fail-open defaults and exception suppression.
- Inspect decimal/float conversions and tick/lot rounding.
- Inspect tests for failure paths, not just happy paths.
- Run only in a disposable sandbox with no secrets, no wallet, no production database and outbound network disabled unless the test specifically requires a controlled mock.
- Capture hashes, test outputs, resource consumption and cleanup results.

## Rejected patterns / warnings

- Never copy untrusted dynamic formula evaluation or `eval`-based strategy execution into a service handling user input.
- Never import or store wallet seed phrases/private keys in the analytics process.
- Never treat a stoploss trigger as proof of a completed exit.
- Never use sampled market events as the authoritative audit/replay stream.
- Never trust average per-venue drawdown as a substitute for combined portfolio drawdown.
- Never trust a solver's returned weights until independently checked against all hard limits.


## Additional pinned source revisions (25 Dec 2026)

| Project | Pinned commit | File | Blob SHA | Notes |
|---|---|---|---|---|
| skfolio | `f12502222bce8f38522a54537272beee593bdd20` | `src/skfolio/optimization/convex/_mean_risk.py` | `56b2f3792b046537e548d99a6a18aef0f3f00e0f` | BSD-3-Clause SPDX; MeanRisk objectives and constraints |
| skfolio | same | `docs/user_guide/backtesting_and_evaluation.rst` | `004f72450629e7d93de521035ef92dca4d8a76a4` | target vs drifted holdings; compounding semantics |
| cvxportfolio | `351c782b9b8b395c1a5f886b77e0d55f1bc9396e` | `cvxportfolio/costs.py` | `4477807cbf6d17cb9ed2a4925eeffaf7bfd9e246` | transaction cost / market impact source; GPL-3.0 |
| cvxportfolio | same | `cvxportfolio/simulator.py` | `2db444754a937780764ed2974d972c57e0b6eed7` | volume participation cap and simulator; GPL-3.0 |
| cvxportfolio | same | `cvxportfolio/policies.py` | `426b44ff29f10d460e30cfed342e7d042fad02a6` | policy interface and multi-period optimization |
| Zipline Reloaded | `main` README snapshot | `README.md` | `b0b6e2ad8215e4dbc4c9571d60a14f6b9e439bb7` | README says maintenance fixes only; new features moved to ML4T Backtest |

The cvxportfolio revision is GPL-3.0 in the inspected source headers. Zipline README snapshot is a moving-branch observation; pin a release/commit before any deeper source work.


## DEX and arbitrage source/documentation evidence (25 Dec 2026)

| Project | Source | Revision / SHA | Review result |
|---|---|---|---|
| Hummingbot | `hummingbot/strategy_v2/executors/arbitrage_executor/arbitrage_executor.py` | blob `140b546dc5afdfbc421c1c8eeb3e233bde3ffa68` on moving `master` | Amount-aware quotes, quote conversion, fee/gas estimates, balance checks, two-leg market orders and tracked-order completion; SOURCE-VERIFIED, must pin commit before reuse |
| THORChain | Swap Quickstart / Swap Guide | Official docs pages accessed 25 Dec 2026 | 1e8 units, quote expiry, quote rate limit, fee components, recommended minimum and streaming semantics; DOC-VERIFIED |
| Uniswap | Swaps / Routing / Swap Protection docs | Official docs pages accessed 25 Dec 2026 | min output/max input, deadline, route simulation, gas-aware routing, private swap protection; DOC-VERIFIED |

Hummingbot executor is not approved for integration or execution. Its use of concurrent two-leg market orders is a leg-risk example, not a guarantee of atomic arbitrage.


## NautilusTrader order and reconciliation deep audit (25 Dec 2026)

Pinned revision: `d0439428ccd48fc9440e75405822e468923edfcd`.

| File | Blob SHA | Review |
|---|---|---|
| `crates/risk/src/engine/mod.rs` | `fbfff3a0c23ddc201c14ba441e7c0b1e7a5b9d51` | SOURCE-VERIFIED: per-order balance/position reservations and risk checks |
| `crates/execution/src/reconciliation/mod.rs` | `530e4886c97ab16e0475c9d2e13e052577a69118` | SOURCE-VERIFIED: order/fill/position reconciliation entry points and dedup |
| `docs/concepts/execution/policies.md` | `7820c764d91489c8a12da50932a494d72cdc3691` | DOC-VERIFIED: retry idempotency, async persistence gap, startup policy |
| `docs/concepts/execution/reconciliation_runtime.md` | `5807db4c9114c1cdd2f60cdc21825d422c6429ec` | DOC-VERIFIED: in-flight recovery and bounded retry behavior |
| `docs/concepts/execution/reconciliation_startup.md` | `b3dc08916b363370640e0c228c4aa919a69b32b3` | DOC-VERIFIED: startup position reconciliation and fail-closed behavior |

Source review is limited to these files and does not constitute a complete audit. No upstream code copied.


## Freqtrade protection source and test audit (25 Dec 2026)

Pinned commit: `98b7264b67284b0d5b50d6886e88d46528e5be31`.

| File | Blob SHA | Review |
|---|---|---|
| `freqtrade/plugins/protections/stoploss_guard.py` | `4a7271cfecb5fb703ea03425d9bd387de59e41e6` | SOURCE-VERIFIED |
| `freqtrade/plugins/protections/max_drawdown_protection.py` | `b528e2892579a9522259735384b9e44f4dd9cc10` | SOURCE-VERIFIED |
| `tests/plugins/test_protections.py` | `2c8ef2c2d26630dbf248353f3e0fe81c4f3920b2` | TEST-VERIFIED |

Selected implementation and test paths only. GPL-3.0 restrictions apply to source reuse; no code copied.


## Position sizing, order-book integrity and storage review (25 Dec 2026)

### Freqtrade stake callback failure semantics

Pinned commit: `98b7264b67284b0d5b50d6886e88d46528e5be31`.
- `freqtrade/freqtradebot.py` — `dd174e20ea68c8cde41ba2476b79e29f387bfbdc`: `custom_stake_amount` is wrapped with `default_retval=stake_amount`.
- `freqtrade/strategy/strategy_wrapper.py` — `dd4827ec8b486773b4a638e99db68f51d427dc6e`: wrapper returns the configured default after callback exceptions.
- `tests/freqtradebot/test_freqtradebot.py` — `852441259706fc081c5728c4fefec6a915ead037`: explicit division-by-zero callback test confirms entry proceeds with the proposed stake fallback.
- `freqtrade/strategy/interface.py` — `8e8460f60849273f022e286f6e7d451f5d1b50a3`: callback and position-adjustment contract.
- License: GPL-3.0. No source copied. Finding is a negative design example: our risk gateway must fail closed.

### Hummingbot order-book integrity

Pinned commit: `3351adad0a09f6a57a202219d3e52fe794672421`.
- `hummingbot/core/data_type/order_book_tracker.py` — `5292380f04f91d3fba2ec377eada4f3ed16b54ed`.
- `hummingbot/core/data_type/order_book_message.py` — `a158f4eb82ea6918ee80ae86eaebe284f454b8e2`.
- `hummingbot/core/data_type/order_book.pyx` — `8142e432913935456b2dea8fdcb0b5859cb5359e`.
- `test/hummingbot/core/data_type/test_order_book_tracker.py` — `a2217afc35eb3a2179c406e7c868eb2f93589434`.
- License: Apache-2.0 (reconfirm exact revision and dependency obligations before reuse).
- Selected core tracker checks stale diffs relative to snapshot UID and tracks feed/latency metrics, but its generic `apply_diffs` path does not impose a universal contiguous sequence contract. Adapter-specific sequence/checksum validation is mandatory. This is a scoped observation, not a finding that every Hummingbot connector is unsafe.

### Apache Arrow / Parquet

Pinned commit: `eaeda98717406b0a312af4433412153993ea7192`.
- `python/pyarrow/parquet/core.py` — `6721eab9a06b5cc6feef947949d69e227db12b18`.
- Apache-2.0 source header.
- Official docs reviewed: Parquet writer, dataset API, partitioned datasets. Findings: row-group statistics support pruning but create metadata; record-batch iterables enable bounded-memory writes; partition cardinality/tiny files are workload-sensitive; compression and row-group settings need benchmarks.

No third-party source copied. No packages installed. No production data/storage configuration changed.


### Hummingbot Binance Spot adapter follow-up (25 Dec 2026)

Pinned Hummingbot commit: `3351adad0a09f6a57a202219d3e52fe794672421`.
- `hummingbot/connector/exchange/binance/binance_api_order_book_data_source.py` — `fd937ae4ea8fe52646e4ae96572c4e126ec3fa7c`.
- `hummingbot/connector/exchange/binance/binance_order_book.py` — `ad2a0f11b60b5e9f2a0a2a53329a95ad7f6a5b56`.
- `test/hummingbot/connector/exchange/binance/test_binance_api_order_book_data_source.py` — `ce1d56fb8ca97a860a009f67996d991e5326d48e`.
- `test/hummingbot/connector/exchange/binance/test_binance_order_book.py` — `8f216c3c49973a7ee94029716b08356a9ec9f097`.

The parser maps Binance Spot `U` and `u` into `first_update_id` and `update_id`; selected parser tests assert field mapping. No sequence-gap recovery gate was observed in the selected adapter + previously reviewed generic tracker path. Binance's official Spot docs specify snapshot buffering and resnapshot when `U > local_update_id + 1`: https://github.com/binance/binance-spot-api-docs/blob/master/web-socket-streams.md

This is a scoped integration-risk observation for the selected connector revision and tests, not a general statement about all Hummingbot connectors. No code copied.
