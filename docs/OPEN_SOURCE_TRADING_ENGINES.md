# Open-source trading engines: integration research and plan

**Status:** research / architecture decision; no third-party engine is installed or allowed to place live orders.
**Date:** 2026-12-18
**Target:** THORCHAIN BTC ACCUMULATOR, branch `foundation/modular-bot`.

## Executive decision

All external engines, connectors, plugins, dependencies, images and updates are subject to the project-wide [Third-party software security and performance intake policy](THIRD_PARTY_SECURITY_INTAKE.md). No candidate may be installed or run until its exact version passes provenance, source, dependency, security, performance, isolation and license review. Approval is version-scoped; upgrades require re-review. If evidence is incomplete, the candidate stays untrusted and is not executed.

Do not rewrite several trading bots in the main application and do not merge third-party source trees into the portal. Run selected engines as isolated, version-pinned services and integrate them through a narrow adapter contract. The portal remains the control plane, risk authority, audit log and unified reporting layer.

Initial candidates:
1. **Freqtrade** — first spot-strategy and dry-run candidate. Python; backtesting, hyperoptimization, Telegram/Web UI, dry-run; GPL-3.0. Validate the exact release, supported exchange notes and API hardening before use.
2. **Hummingbot** — first market-making and arbitrage candidate. Python; CEX/DEX connectors, paper trading, market making, cross-exchange and AMM arbitrage; Apache-2.0. Strongest fit for multi-venue experiments.
3. **Jesse** — research candidate for multi-timeframe strategies, paper trading, chart review, statistical significance and Monte Carlo robustness checks; MIT core, separately inspect plugin/dependency licenses.
4. **NautilusTrader** — later-stage execution/simulation engine for multi-venue event-driven strategies; Rust core/Python control plane, backtest and sandbox; LGPL-3.0. More engineering and operational complexity.
5. **OctoBot** — optional later evaluation for grid/DCA/TradingView workflows. GPL-3.0; its new node/UI generation is described by the project as beta, so do not make it a first production dependency.

**CCXT** is a useful unified exchange API library, not a strategy engine. Prefer native engine connectors where order semantics, WebSocket sequencing, rate limits and venue-specific behavior matter; use CCXT for read-only discovery or carefully tested common interfaces, not as proof that all exchanges behave identically.

## Comparison

| Project | Best fit | Simulation/research | License | Initial decision |
|---|---|---|---|---|
| Freqtrade | Spot, indicator strategies, swing/intraday | Backtesting, hyperopt, dry-run | GPL-3.0 | Pilot first |
| Hummingbot | Market making, cross-venue and AMM arbitrage | Paper-trade connectors; strategy/backtest support varies by strategy | Apache-2.0 | Pilot first |
| Jesse | Strategy research, multi-timeframe and short-horizon testing | Backtests, paper, significance tests, Monte Carlo | MIT core; inspect add-ons | Pilot after first two |
| NautilusTrader | Event-driven multi-venue systems | Deterministic backtest and live-data sandbox | LGPL-3.0 | Phase 2 |
| OctoBot | Grid, DCA, TradingView automation | Backtesting and paper trading | GPL-3.0 | Hold for beta review |
| CCXT | Exchange API abstraction | No strategy engine/backtester by itself | MIT | Shared adapter candidate |

Project documentation and repository links:
- Freqtrade: https://github.com/freqtrade/freqtrade ; https://www.freqtrade.io/en/stable/
- Hummingbot: https://github.com/hummingbot/hummingbot ; https://hummingbot.org/
- Jesse: https://github.com/jesse-ai/jesse ; https://jesse.trade/
- NautilusTrader: https://github.com/nautechsystems/nautilus_trader ; https://nautilustrader.io/docs/
- OctoBot: https://github.com/Drakkar-Software/OctoBot
- CCXT: https://github.com/ccxt/ccxt

## How this fits the existing platform

The current application already has market-data providers, CoinGecko top-100 and search, DEX Screener pair search, indicative cross-DEX spread, BTC order-book analysis, THORChain pool history, historical research and risk/protection endpoints. Keep those as platform-owned services. External engines must not become the source of truth for market identity, source freshness, portfolio risk or audit records.

Proposed logical architecture:

```text
Portal / Android / Telegram
          |
Strategy Control API  ---- Strategy registry + configs
          |                         |
Risk & Policy Gateway          Backtest scheduler
          |                         |
Engine adapters / message contracts (normalized events)
    |            |             |
Freqtrade    Hummingbot       Jesse
 isolated      isolated       isolated
 container     container      container
    |            |             |
 simulated exchange / replay / sandbox only
          |
Normalized order, fill, position, equity and health events
          |
Risk engine + immutable audit journal + metrics store
```

NautilusTrader can later be evaluated as an alternative execution/simulation core rather than automatically adding every engine at once.

## Portal modules to build

1. **Strategy Catalog** — engine, strategy name/version, market, timeframe, required data, supported venue, parameters, license and risk class.
2. **Lab / Backtests** — dataset version, fees, spread, slippage assumptions, funding/gas where relevant, date range, out-of-sample split, walk-forward and Monte Carlo results.
3. **Paper Trading Desk** — start/stop simulation, virtual balance, open orders, positions, fills, equity curve, latency, engine health and source freshness.
4. **Arbitrage Scanner** — candidate spreads only after executable-size quotes, fees, gas, bridge/transfer costs, latency and slippage are included. DEX Screener liquidity and displayed cross-DEX spread alone must never trigger an arbitrage claim.
5. **Strategy Tournament** — compare engines on identical data, instruments, fees, latency assumptions and risk limits. Track net PnL, max drawdown, Sharpe/Sortino with sample-size warnings, win/loss, turnover, exposure, rejected orders and tail loss.
6. **Risk Console** — central limits independent of engine: max order/notional, per-asset exposure, daily loss, drawdown stop, stale-feed stop, volatility/market-dislocation stop, max concurrent orders and manual kill switch.
7. **Audit & Notifications** — append-only decision/order/fill/rejection log; Telegram alerts for engine failure, risk stop, stale source and abnormal behavior.

## Mandatory isolation and safety controls

- Start in **backtest**, then **paper/sandbox** only. Live trading remains disabled and is not part of this integration milestone.
- Run each engine in its own non-root container, pinned image digest and immutable release/commit; read-only filesystem where practical, dropped Linux capabilities, CPU/memory/PID limits, health checks and explicit egress allowlist.
- Do not mount the main app's secrets, Docker socket, host filesystem or GitHub credentials into an engine container.
- No exchange API keys are needed for paper modes documented by Freqtrade/Hummingbot. Prefer public market data and simulated balances.
- If credentials are ever evaluated later, create separate least-privilege keys with withdrawals disabled, IP restrictions where available, and isolated secret storage. Never place secrets in configs, logs, repo, strategy code or browser.
- Engine API/dashboard ports must remain private behind the platform gateway; never expose unauthenticated engine control endpoints to the public internet. Freqtrade explicitly warns that an exposed API can allow others to control the bot.
- Treat strategy files, plugins, downloaded configs, container images and third-party connectors as untrusted code. Review source, dependency tree, release provenance, image digest, license and known vulnerabilities before execution.
- Add a central kill switch which blocks new simulated orders and stops all engine workers; it must not rely on an engine's own strategy code.
- Record every config change and strategy version. No auto-deploy from unreviewed external strategy repositories.

## Common adapter contract

Each engine adapter should expose:
- `health()`: engine version, process state, last heartbeat, market-data age.
- `list_strategies()`: supported strategies and parameter schemas.
- `validate_config(config)`: strict schema validation and risk-policy validation.
- `backtest(config, dataset_ref)`: asynchronous job ID and reproducible result reference.
- `start_paper(config, virtual_account)`, `stop(instance_id)`, `status(instance_id)`.
- Event stream: `signal`, `order_intent`, `order_update`, `fill`, `position`, `equity`, `error`, `heartbeat`.
- Every event carries `engine`, `engine_version`, `instance_id`, `strategy_id`, `market`, `venue`, `event_time`, `received_at`, `source_status`, and unique event ID.

The gateway validates all order intents against the platform risk policy before they reach a paper execution adapter. An engine cannot bypass this gateway.

## Test programme

1. **Supply-chain gate:** verify upstream repository, tagged release/commit, license, dependency lock, image digest, SBOM and vulnerability scan; review install/build scripts.
2. **Functional contract tests:** config validation, lifecycle, event normalization, duplicate/replayed events, reconnects, rate-limit errors and partial fills.
3. **Simulation realism:** maker/taker fees, spread, partial fills, queue assumptions, slippage, latency, minimum notional/lot sizes, precision, rejected orders and market gaps.
4. **Historical validation:** chronological train/validation/test splits; no look-ahead; no future candles; out-of-sample and walk-forward tests; survivorship and delisting caveats.
5. **Stress tests:** sudden volatility, spread widening, liquidity withdrawal, stale feeds, exchange outage, websocket disconnect, clock skew, API throttling and process restart.
6. **Risk tests:** daily loss/drawdown limits, max exposure, max open orders, duplicate intent suppression, kill switch and fail-closed behavior.
7. **Paper bake-off:** same symbols, data window, virtual capital, fees and limits across all candidates. Require a minimum sample size and robust out-of-sample performance; no promise of profit.
8. **Operational acceptance:** restart recovery, durable event journal, metrics, alerting, resource limits and reproducible deployment.

Paper trading is not equivalent to real execution: queue position, market impact, MEV, chain inclusion, gas changes, latency and venue outages may differ materially.

## Legal and licensing review

The project may run third-party engines as separate services, but any copying, modification, redistribution, bundling in an APK/container distribution or offering a hosted service requires a license-specific review. GPL-3.0 (Freqtrade/OctoBot), Apache-2.0 (Hummingbot), MIT (Jesse core), and LGPL-3.0 (NautilusTrader) have different obligations. Keep each engine as an independently versioned service, preserve notices, track modifications and obtain legal review before distribution or multi-user managed trading. Exchange API terms and market-data redistribution restrictions must also be checked per venue.

## Implementation sequence

- **Stage A — inventory and safety:** pin candidate versions, review licenses/security/dependencies, define isolated container profiles and adapter contract.
- **Stage B — Freqtrade paper pilot:** one spot market, no credentials, start/stop/status/trade/equity normalization, test failure and kill-switch behavior.
- **Stage C — Hummingbot paper pilot:** market-making and arbitrage strategies with simulated connectors; explicitly test whether strategy is supported by paper mode.
- **Stage D — portal Strategy Lab:** registry, job queue, paper instances, event journal, comparison dashboard and Telegram alerts.
- **Stage E — Jesse research pilot:** statistical validation and Monte Carlo workflow; import only reproducible results.
- **Stage F — evaluate NautilusTrader:** benchmark sandbox fidelity and operational cost before deciding whether it replaces or complements an existing engine.
- **OctoBot remains optional** until beta maturity and supply-chain review are satisfactory.

## Decision and non-goals

This document authorizes research and isolated paper-mode prototypes only. It does not authorize real trading, exchange credential collection, public exposure of engine APIs, automatic strategy deployment, paid infrastructure, or claims that a strategy is profitable or safe. No third-party bot has yet been installed or run in this repository.
