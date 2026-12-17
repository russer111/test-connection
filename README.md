# Modular Crypto Research & Trading Bot

An extensible Python platform for market monitoring, signal research and (initially) paper trading. The first strategy family is THORChain BTC accumulation; later modules can add volatility scanning, scalping and arbitrage without coupling them to execution.

## Safety-first defaults
- Paper trading only. No live order execution is implemented.
- Public market data only; no exchange credentials are required.
- Every strategy emits a proposal. A central risk gate decides whether it may be simulated.
- Secrets belong in environment variables, never in Git.

## Planned modules
1. Market data adapters: THORNode/Midgard, exchange WebSockets/REST, DEX data.
2. Normalization: common instruments, timestamps, prices, order books, pool depth and fees.
3. Opportunity scanners: BTC accumulation, volatility/range expansion, cross-venue price divergence, DEX LP pool discovery and position analytics.
4. Strategy interface: isolated plugins with independent parameters and metrics.
5. Risk engine: exposure, liquidity, spread, slippage, loss limits, stale data and kill switch.
6. Paper broker and ledger: simulated fills, fees, balances and P&L.
7. Notifications/API: Telegram alerts and a web dashboard.
8. Research: historical replay, walk-forward tests and live dry-run comparison.

## Quick start
Python 3.11+.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env
python -m bot
```

The starter validates configuration and starts a safe paper-mode process. Market adapters and strategy implementations are added incrementally.

## Status
Architecture scaffold only. It is not a profitable strategy, exchange-connected trading system, or production deployment. Never add wallet seed phrases or withdrawal-enabled API keys.
