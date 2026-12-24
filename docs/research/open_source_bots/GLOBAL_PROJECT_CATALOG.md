# Global open-source trading systems — project catalogue

**Research date:** 2026-12-24  
**Popularity snapshot:** GitHub repository metadata fetched 2026-12-24. Stars are a discovery signal, not a quality, profitability or security score.  
**Scope:** crypto, multi-asset, equities, futures, FX/forex, market making, research agents, backtesting, portfolio risk and market-data infrastructure.  
**Code review policy:** source files were inspected directly for the projects marked “source reviewed”; README/docs-only projects are not represented as full code audits.

## Executive summary

The strongest engineering references are not one monolithic bot. Different systems are good at different layers:

- **Risk gates and stop-trading protections:** Freqtrade, NautilusTrader, LEAN, StockSharp (source-available/proprietary), WonderTrader, vn.py.
- **Order-book and venue data engineering:** Hummingbot, NautilusTrader, vn.py, WonderTrader, HFTBacktest.
- **Execution simulation and fill realism:** HFTBacktest, NautilusTrader, LEAN, Backtrader, WonderTrader.
- **Research, feature analytics and data infrastructure:** Qlib, vectorbt, Jesse, QUANTAXIS, Hikyuu, FinRL, QuantStats.
- **Research assistants / multi-agent analysis:** TradingAgents and Vibe-Trading. These are research/advisory systems, not evidence of profitable autonomous trading. AI modules in our project remain paused; this review does not authorize integration.
- **User-facing bot products:** Freqtrade, Hummingbot, OctoBot, Superalgos, Jesse.
- **Forex expert advisors:** EA31337 / EA31337 Framework (MetaTrader MQL4/MQL5).

## GitHub popularity snapshot

Counts below are fetched from the GitHub REST repository metadata on 2026-12-24; they can change at any time.

| Project | Stars | Language | License reported by GitHub | Last push | Focus / review depth |
|---|---:|---|---|---|---|
| [TradingAgents](https://github.com/TauricResearch/TradingAgents) | 127,258 | TypeScript | Apache-2.0 | 2026-12-23 | Agentic financial research; source entry points and README reviewed; not a trade executor |
| [Qlib](https://github.com/microsoft/qlib) | 51,393 | Python | MIT | 2026-12-09 | Quant research, data providers, factors, backtest; source reviewed |
| [vn.py](https://github.com/vnpy/vnpy) | 46,863 | Python | MIT | 2026-12-22 | Chinese multi-asset/futures trading framework; source reviewed |
| [Vibe-Trading](https://github.com/HKUDS/Vibe-Trading) | 43,385 | Python | MIT | 2026-12-24 | Multi-market research/backtesting/agent workspace; selected source and API/security entry points reviewed; not adopted |
| [NautilusTrader](https://github.com/nautechsystems/nautilus_trader) | 32,761 | Rust | LGPL-3.0 | 2026-12-24 | Multi-venue event-driven engine; risk, data and execution source reviewed |
| [Backtrader](https://github.com/mementum/backtrader) | 23,973 | Python | GPL-3.0 | 2024-08-19 | Event-driven backtester; source reviewed; maintenance is stale |
| [LEAN](https://github.com/QuantConnect/Lean) | 23,160 | C# | Apache-2.0 | 2026-12-24 | Multi-asset research/backtest/live engine; risk source reviewed |
| [Hummingbot](https://github.com/hummingbot/hummingbot) | 21,875 | Python | Apache-2.0 | 2026-12-24 | Crypto market making/arbitrage/connectors; source reviewed |
| [FinRL](https://github.com/AI4Finance-Foundation/FinRL) | 17,389 | Python/Jupyter | MIT | 2026-12-15 | Financial reinforcement-learning research; source reviewed |
| [QUANTAXIS](https://github.com/yutiansut/QUANTAXIS) | 11,457 | Python | MIT | 2026-09-18 | China-market data, analysis, backtest and trading stack; source reviewed |
| [StockSharp](https://github.com/StockSharp/StockSharp) | 11,309 | C# | **Proprietary custom license** | 2026-12-23 | Broad trading platform and risk rules; source reviewed, **not open source** |
| [vectorbt](https://github.com/polakowo/vectorbt) | 10,294 | Python | Apache-2.0 + Commons Clause | 2026-12-24 | Fast vectorized portfolio simulation/analytics; source reviewed; commercial restriction warning |
| [Jesse](https://github.com/jesse-ai/jesse) | 8,941 | Python | MIT | 2026-12-18 | Crypto strategy research/backtest/bot; candle research source reviewed |
| [QuantStats](https://github.com/ranaroussi/quantstats) | 8,115 | Python | Apache-2.0 | 2026-11-02 | Performance/risk statistics and reports; source reviewed |
| [OctoBot](https://github.com/Drakkar-Software/OctoBot) | 7,071 | Python | GPL-3.0 | 2026-12-22 | GUI crypto bot; backtesting, run DB pruning and atomic state dump source reviewed |
| [RQAlpha](https://github.com/ricequant/rqalpha) | 6,954 | Python | NOASSERTION / custom terms | 2026-12-10 | China A-share/futures backtest engine; risk source reviewed; **commercial use requires authorization** |
| [WonderTrader](https://github.com/wondertrader/wondertrader) | 6,495 | C++ | MIT | 2026-09-01 | China futures/equities, low-latency, data/replay/risk monitor; source reviewed |
| [Superalgos](https://github.com/Superalgos/Superalgos) | 5,870 | JavaScript | Apache-2.0 | 2026-05-07 | Visual strategy, portfolio and social-signal workflows; source reviewed; eval/wallet risks noted |
| [HFTBacktest](https://github.com/nkaz001/hftbacktest) | 5,268 | Rust | MIT | 2025-12-23 | L2 queue/latency/fill realism; source reviewed; maintenance freshness requires recheck |
| [Hikyuu](https://github.com/fasiondog/hikyuu) | 3,884 | C++ | Apache-2.0 | 2026-12-24 | High-performance quantitative analysis/backtesting; source reviewed |
| [AKShare](https://github.com/akfamily/akshare) | 23,883 | Python | MIT | 2026-12-23 | Multi-source market-data collection; shared HTTP resilience code reviewed |
| [CCXT](https://github.com/ccxt/ccxt) | 45,363 | TypeScript/Python | MIT | 2026-12-24 | Unified exchange API; rate limiting, market cache and snapshot retry code reviewed |
| [Riskfolio-Lib](https://github.com/dcajasn/Riskfolio-Lib) | 4,693 | Python | BSD-3-Clause | 2026-12-24 | Portfolio tail-risk and allocation analytics; source reviewed |
| [Backtesting.py](https://github.com/kernc/backtesting.py) | 9,474 | Python | AGPL-3.0 | 2026-08-05 | Warmup and indicator visibility; core source reviewed |
| [EA31337](https://github.com/EA31337/EA31337) | 1,414 | MQL/C++ | GPL-3.0 | 2026-04-07 | Multi-strategy MetaTrader forex EA; README and framework entry points reviewed |

### Other high-value candidates found, not yet fully source-audited

- [OpenBB](https://github.com/OpenBB-finance/OpenBB) — financial data/research platform, not a trading bot.
- [PyPortfolioOpt](https://github.com/PyPortfolio/PyPortfolioOpt), [skfolio](https://github.com/skfolio/skfolio), [cvxportfolio](https://github.com/cvxgrp/cvxportfolio) — portfolio optimization/risk research candidates. cvxportfolio is GPL-3.0.
- [zipline-reloaded](https://github.com/stefan-jansen/zipline-reloaded), [bt](https://github.com/pmorissette/bt) — backtesting candidates.
- [Gekko](https://github.com/askmike/gekko) and [Zenbot](https://github.com/DeviaVir/zenbot) — historically popular crypto bots, but archived/stale; useful only as historical references unless maintenance is re-established.

## Geographic coverage

| Ecosystem / region | Projects included | Notes |
|---|---|---|
| Global / crypto-native | Freqtrade, Hummingbot, Jesse, OctoBot, Superalgos, CCXT | Most relevant to crypto market feeds, exchange adapters, paper trading and strategy workflows |
| US / international quant research | LEAN, Qlib, FinRL, vectorbt, QuantStats, Backtrader, NautilusTrader | Useful for portfolio research, event-driven simulation, metrics and high-throughput experimentation |
| China / East Asian quant ecosystem | vn.py, QUANTAXIS, WonderTrader, Hikyuu, RQAlpha, AKShare | Strong coverage of equities/futures, tick data, market calendars, native gateways and local market rules; some docs are Chinese-first |
| Europe / UK / open community | Freqtrade, Jesse, Hummingbot, NautilusTrader, EA31337 | Multiple established projects; license and venue fit vary |
| Forex / MetaTrader | EA31337 and EA31337 Framework | MQL4/MQL5 multi-strategy EA model; not a direct fit for our DEX/CEX architecture |

## Source files inspected directly

This is a focused engineering review, not a line-by-line audit of every repository.

### Freqtrade — protection, data provider and cooldown logic
- [ProtectionManager](https://github.com/freqtrade/freqtrade/blob/98b7264b67284b0d5b50d6886e88d46528e5be31/freqtrade/plugins/protectionmanager.py)
- [StoplossGuard](https://github.com/freqtrade/freqtrade/blob/98b7264b67284b0d5b50d6886e88d46528e5be31/freqtrade/plugins/protections/stoploss_guard.py)
- [MaxDrawdown](https://github.com/freqtrade/freqtrade/blob/98b7264b67284b0d5b50d6886e88d46528e5be31/freqtrade/plugins/protections/max_drawdown_protection.py)
- [CooldownPeriod](https://github.com/freqtrade/freqtrade/blob/98b7264b67284b0d5b50d6886e88d46528e5be31/freqtrade/plugins/protections/cooldown_period.py)
- [DataProvider](https://github.com/freqtrade/freqtrade/blob/98b7264b67284b0d5b50d6886e88d46528e5be31/freqtrade/data/dataprovider.py)
- [Strategy interface](https://github.com/freqtrade/freqtrade/blob/98b7264b67284b0d5b50d6886e88d46528e5be31/freqtrade/strategy/interface.py)
- [Backtesting engine](https://github.com/freqtrade/freqtrade/blob/98b7264b67284b0d5b50d6886e88d46528e5be31/freqtrade/optimize/backtesting.py)
- [FreqAI model interface](https://github.com/freqtrade/freqtrade/blob/98b7264b67284b0d5b50d6886e88d46528e5be31/freqtrade/freqai/freqai_interface.py)

### Hummingbot — order-book telemetry, order reconciliation and position execution
- [OrderBookTracker metrics](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/hummingbot/core/data_type/order_book_tracker.py)
- [ClientOrderTracker](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/hummingbot/connector/client_order_tracker.py)
- [ExecutorBase](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/hummingbot/strategy_v2/executors/executor_base.py)
- [PositionExecutor](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/hummingbot/strategy_v2/executors/position_executor/position_executor.py)

### NautilusTrader — pre-trade risk, order-book subscriptions and price protection
- [RiskEngine](https://github.com/nautechsystems/nautilus_trader/blob/d0439428ccd48fc9440e75405822e468923edfcd/crates/risk/src/engine/mod.rs)
- [DataEngine book subscriptions](https://github.com/nautechsystems/nautilus_trader/blob/d0439428ccd48fc9440e75405822e468923edfcd/crates/data/src/engine/book.rs)
- [Protection price calculation](https://github.com/nautechsystems/nautilus_trader/blob/d0439428ccd48fc9440e75405822e468923edfcd/crates/execution/src/protection.rs)
- [Execution report reconciliation](https://github.com/nautechsystems/nautilus_trader/blob/d0439428ccd48fc9440e75405822e468923edfcd/crates/execution/src/engine/reports.rs)

### LEAN — portfolio drawdown and exposure controls
- [MaximumDrawdownPercentPortfolio](https://github.com/QuantConnect/Lean/blob/b8e3449b351389bdec58cd12b4c8995c02cef98e/Algorithm.Framework/Risk/MaximumDrawdownPercentPortfolio.cs)
- [MaximumSectorExposureRiskManagementModel](https://github.com/QuantConnect/Lean/blob/b8e3449b351389bdec58cd12b4c8995c02cef98e/Algorithm.Framework/Risk/MaximumSectorExposureRiskManagementModel.cs)

### Chinese platforms and additional engines
- [vn.py MainEngine](https://github.com/vnpy/vnpy/blob/799f1db7b46e9d71e1362927a0af9eab00c62ae4/vnpy/trader/engine.py)
- [vn.py market/order/position/account data models](https://github.com/vnpy/vnpy/blob/799f1db7b46e9d71e1362927a0af9eab00c62ae4/vnpy/trader/object.py)
- [vn.py database abstraction](https://github.com/vnpy/vnpy/blob/799f1db7b46e9d71e1362927a0af9eab00c62ae4/vnpy/trader/database.py)
- [WonderTrader simple risk monitor](https://github.com/wondertrader/wondertrader/blob/08b230dd05facf6d650d949bfe51054115a2ecb1/src/WtRiskMonFact/WtSimpRiskMon.cpp)
- [WonderTrader historical data reader](https://github.com/wondertrader/wondertrader/blob/08b230dd05facf6d650d949bfe51054115a2ecb1/src/WtDataStorage/WtDataReader.cpp)
- [WonderTrader backtest matching engine](https://github.com/wondertrader/wondertrader/blob/08b230dd05facf6d650d949bfe51054115a2ecb1/src/WtBtCore/MatchEngine.cpp)
- [RQAlpha risk module](https://github.com/ricequant/rqalpha/blob/4384c20ad791a2b72491eff3b8abfeefefb13b1f/rqalpha/mod/rqalpha_mod_sys_risk/mod.py)
- [RQAlpha price validator](https://github.com/ricequant/rqalpha/blob/4384c20ad791a2b72491eff3b8abfeefefb13b1f/rqalpha/mod/rqalpha_mod_sys_risk/validators/price_validator.py)
- [RQAlpha cash validator](https://github.com/ricequant/rqalpha/blob/4384c20ad791a2b72491eff3b8abfeefefb13b1f/rqalpha/mod/rqalpha_mod_sys_risk/validators/cash_validator.py)
- [QUANTAXIS data structures](https://github.com/yutiansut/QUANTAXIS/blob/232aa7ac9869966108f02a8fff85f1f7b09a9ce2/QUANTAXIS/QAData/QADataStruct.py)
- [Hikyuu StockManager](https://github.com/fasiondog/hikyuu/blob/2404ada013eaeb23583f23be47a49164c8342b55/hikyuu_cpp/hikyuu/StockManager.cpp)
- [OctoBot run database pruning](https://github.com/Drakkar-Software/OctoBot/blob/55dbd2f48ae2613445cec85cf0efe4a01627bd3a/octobot/storage/db_databases_pruning.py)
- [OctoBot atomic process-state dump](https://github.com/Drakkar-Software/OctoBot/blob/55dbd2f48ae2613445cec85cf0efe4a01627bd3a/octobot/storage/process_bot_state_dumper.py)
- [OctoBot trading metadata aggregation](https://github.com/Drakkar-Software/OctoBot/blob/55dbd2f48ae2613445cec85cf0efe4a01627bd3a/octobot/storage/trading_metadata.py)

### Exchange data and portfolio risk
- [CCXT BaseExchange request pacing and order-book helpers](https://github.com/ccxt/ccxt/blob/64ba2e767df81ef487d95b3d6e8a69cb77c84edf/python/ccxt/base/exchange.py)
- [AKShare shared HTTP retry and provider-specific circuit breakers](https://github.com/akfamily/akshare/blob/9cea01033bb4d11e14780bd55ff7a28d3346e7b8/akshare/utils/http.py)
- [Riskfolio-Lib risk functions and tail-risk metrics](https://github.com/dcajasn/Riskfolio-Lib/blob/c710501582893bad08df3a9d02f804cb8bb8ef48/riskfolio/src/RiskFunctions.py)
- [Riskfolio-Lib portfolio constraints](https://github.com/dcajasn/Riskfolio-Lib/blob/c710501582893bad08df3a9d02f804cb8bb8ef48/riskfolio/src/Portfolio.py)
- [Backtesting.py indicator/warmup handling](https://github.com/kernc/backtesting.py/blob/ca2e2611621e472542ba90f7243a1fa06a7d7108/backtesting/backtesting.py)

### Research, simulation and statistics
- [Jesse candle research API](https://github.com/jesse-ai/jesse/blob/84008032798fbb0a02da6297827f52d530da869f/jesse/research/candles.py)
- [Qlib data provider](https://github.com/microsoft/qlib/blob/8a165037314818e6d6b93dc165841e5582063a74/qlib/data/data.py)
- [Qlib backtest executor](https://github.com/microsoft/qlib/blob/8a165037314818e6d6b93dc165841e5582063a74/qlib/backtest/executor.py)
- [FinRL data processor](https://github.com/AI4Finance-Foundation/FinRL/blob/f99a934d06d30f4816c2d06b4fcf79ce76081f60/finrl/meta/data_processor.py)
- [FinRL DRL model registry/training wrapper](https://github.com/AI4Finance-Foundation/FinRL/blob/f99a934d06d30f4816c2d06b4fcf79ce76081f60/finrl/agents/stablebaselines3/models.py)
- [Backtrader Strategy memory buffer](https://github.com/mementum/backtrader/blob/b853d7c90b6721476eb5a5ea3135224e33db1f14/backtrader/strategy.py)
- [Backtrader simulated broker](https://github.com/mementum/backtrader/blob/b853d7c90b6721476eb5a5ea3135224e33db1f14/backtrader/brokers/bbroker.py)
- [vectorbt Portfolio](https://github.com/polakowo/vectorbt/blob/44f994f5a5a897a9fff6a9ae3b625a0c9ef91aea/vectorbt/portfolio/base.py)
- [QuantStats statistics](https://github.com/ranaroussi/quantstats/blob/d1a214fb906e76f974f45cdccf923b601c67a756/quantstats/stats.py)
- [HFTBacktest queue model](https://github.com/nkaz001/hftbacktest/blob/5f3ec40b2afb764e0fea112f941ed85523ef4e88/hftbacktest/src/backtest/models/queue.rs)
- [HFTBacktest latency model](https://github.com/nkaz001/hftbacktest/blob/5f3ec40b2afb764e0fea112f941ed85523ef4e88/hftbacktest/src/backtest/models/latency.rs)
- [Vibe-Trading API server/security wiring](https://github.com/HKUDS/Vibe-Trading/blob/47e1b89f3c5428e65f332a5e3d38603f652bc783/agent/api_server.py)
- [Vibe-Trading research skill specification](https://github.com/HKUDS/Vibe-Trading/blob/47e1b89f3c5428e65f332a5e3d38603f652bc783/agent/SKILL.md)
- [TradingAgents engine exports](https://github.com/TauricResearch/TradingAgents/blob/d25ed9596a620534371509bad36966af32d732e0/src/engine/index.ts)
- [Superalgos incoming trading signals](https://github.com/Superalgos/Superalgos/blob/9f0fb59edd4bae7afa08d06c366e0bcb48103aec/Projects/Trading-Signals/TS/Modules/IncomingTradingSignals.js)
- [Superalgos outgoing trading signals](https://github.com/Superalgos/Superalgos/blob/9f0fb59edd4bae7afa08d06c366e0bcb48103aec/Projects/Trading-Signals/TS/Modules/OutgoingTradingSignals.js)
- [Superalgos single-market trading bot](https://github.com/Superalgos/Superalgos/blob/9f0fb59edd4bae7afa08d06c366e0bcb48103aec/Projects/Algorithmic-Trading/TS/Bot-Modules/Trading-Bot/SingleMarketTradingBot.js)
- [Superalgos DEX wallet module](https://github.com/Superalgos/Superalgos/blob/9f0fb59edd4bae7afa08d06c366e0bcb48103aec/Projects/Decentralized-Exchanges/SA/Modules/Wallets.js)

## Limits and cautions

1. Star count is not evidence of profitable strategies, safe code, or a strong risk engine.
2. README feature lists are not treated as source-code proof.
3. No external repository was installed or executed. No credentials were supplied to any external system.
4. Some repositories are stale or have non-permissive licenses; see LICENSE_SECURITY_AND_ADOPTION.md.
5. A risk lock that blocks new entries does not automatically close an existing losing position. Entry circuit breakers, exit protection, account-level emergency stop and reconciliation are separate controls.
6. No system can guarantee a loss-free trade. “Insurance” is not a feature label to trust: stops can gap, orders can be rejected, venues can go offline, pools can reprice and smart-contract/protocol risk remains.
