# Copy-trading and trader-discovery data sources

Last reviewed: 2026-12-18

## Decision summary

| Venue/source | What is publicly available | Integration decision | Current trust/eligibility |
|---|---|---|---|
| OKX Copy Trading | Public lead-trader discovery and public profile metrics through documented API; EU users must use the EEA API domain | **Integrated** in the read-only collector/API | Exchange-reported, trust tier B; never independently verified and not ranking-eligible |
| Hyperliquid public account data | Public Info API for an explicitly known account address: fills, funding, ledger, portfolio history, vault information and account-family scope | **Integrated** for configured public addresses; no automatic trader discovery/leaderboard | Source provenance tier A, but portfolio graph is indicative and verified return/ranking remain disabled |
| Binance Futures Smart Money | Official product exposes opt-in public profiles, top-100 leaderboard, PnL/ROI, positions and trade history in its UI | **Research-only** until Binance documents or grants an approved public API/partner feed | Exchange-reported; public sharing is opt-in; excludes trading bots and copy trading from the described Smart Money history |
| Binance Futures Copy Trading Leaderboard | Official Binance product page describes rankings by profit, AUM, maximum drawdown and follower count | **Not integrated**: no supported public API endpoint was identified in the reviewed developer documentation | Do not scrape authenticated UI or reverse-engineer private endpoints |
| Bybit Copy Trading | Official V5 docs describe copy-trading order placement and require authenticated API-key permissions for order execution | **Not integrated** for trader discovery; no public leaderboard API documented in the reviewed copy-trading API guide | Never request trading keys for public discovery |

## Venue-specific notes

### OKX

- The project uses the public lead-trader discovery/profile adapter in `src/bot/providers/okx_copytrading.py`.
- EU accounts must use `https://eea.okx.com`; the provider currently defaults to this host. Do not silently fall back to the global host for an EEA account.
- OKX documents its own PnL and PnL% definitions, including transfers into and out of the trading account. Its help material says leaderboard metrics are updated hourly.
- The API's exchange-reported leaderboard is a discovery feed, not independent proof of a trader's returns or a guarantee of what a follower would earn after slippage, fees, funding, sizing, latency and copy allocation.
- Keep source tier B and `ranking_eligible=false` unless a separate, independently reconciled equity history meets the project's stricter eligibility policy.

Official references:
- [OKX API documentation and regional API domains](https://www.okx.com/docs-v5)
- [OKX lead-trader metric definitions](https://www.okx.com/en-eu/help/copy-traders-how-to-choose-a-lead-trader)
- [OKX leaderboard overview](https://www.okx.com/help/whats-leaderboard)

### Hyperliquid

- Hyperliquid's public Info API is useful when an account address is already known; it is not treated as a general public copy-trader leaderboard.
- Collection is explicitly bounded and address-scoped. The system does not guess addresses or label vault aggregate performance as a follower's personal return.
- Portfolio graph history is sampled and is not recommended by Hyperliquid for precise accounting. Account value includes unrealized PnL and vault balances; funding and fill fees must not be added again to account-value changes.
- The project therefore retains coverage-only audits and hard-disables verified returns/ranking.

Official references:
- [Hyperliquid Info endpoint](https://hyperliquid.gitbook.io/hyperliquid-docs/for-developers/api/info-endpoint)
- [Hyperliquid portfolio graphs](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/portfolio-graphs)
- [Hyperliquid entry price and PnL](https://hyperliquid.gitbook.io/hyperliquid-docs/trading/entry-price-and-pnl)

### Binance

- Binance Futures Smart Money is a real, official trader-discovery product. Users must opt in to make performance and positions public. The official FAQ describes a top-100 leaderboard, hourly ranking refresh, daily MDD/win-rate refresh and approximately 20-minute latency for other data.
- Binance describes Smart Money history as excluding trading bots and copy trading. It defines PnL from start/end equity adjusted for net transfers and includes unrealized PnL in equity. ROI uses a base-balance method updated on deposits/withdrawals and new balance peaks.
- Binance also describes a separate Futures Copy Trading Leaderboard. These official product descriptions are useful for methodology research, but they do not themselves provide a supported public API contract for our backend.
- Until Binance publishes a documented public API or grants an approved feed, the project will link to the official product for manual review rather than scrape its UI or use undocumented/private endpoints.

Official references:
- [Binance Futures Smart Money](https://www.binance.com/en/support/faq/detail/8daa1c8c0a114193bbf0d4743db635a7)
- [Binance Leaderboard FAQ](https://www.binance.com/en-PH/support/faq/detail/6951d8ca9bb840299d8c54399ad6e03f)
- [Binance developer API catalog](https://developers.binance.com/en/docs/catalog)

### Bybit

- The reviewed official V5 copy-trading guide focuses on becoming a master trader, API-key setup and copy-trading order placement.
- Copy-trading order permissions are trading permissions; they are not needed for public discovery and must never be requested for this module.
- No public leader-board/discovery API was identified in the reviewed official copy-trading guide. Revisit only when a documented public read-only endpoint becomes available.

Official reference:
- [Bybit V5 copy-trading API guide](https://bybit-exchange.github.io/docs/v5/copytrade)

## Ranking and provenance policy

1. Preserve the venue's original metric name, period, formula, currency, update time and source URL. Never combine similarly named metrics with different definitions without normalization and explicit disclosure.
2. Keep exchange-reported discovery rankings separate from the project's independently verified ranking.
3. Display source tier, last-updated time, data gaps, lookback period and whether transfers/fees/funding are reconciled.
4. A high PnL or ROI over a short period is not sufficient. The current verified-ranking gate still requires source tier A, reconciled transfers/fees/funding, at least 180 days of history, at least 120 return observations and no observation gap above 36 hours.
5. If no trader qualifies, show that no verified ranking is available. Do not silently substitute an exchange leaderboard or sort unverified candidates by raw PnL.
6. Do not scrape authenticated web pages, reverse-engineer private endpoints, bypass regional restrictions, or request trading credentials for public-data ingestion.
7. Copying a trader's positions is not equivalent to copying their returns. Follower-specific execution price, allocation, latency, partial fills, fees, funding and risk limits must be modelled separately.

## Implementation status

- OKX public discovery/profile adapter: implemented, read-only, cached and rate-limited.
- Hyperliquid address-scoped collection and immutable reconciliation audits: implemented; coverage-only.
- Binance Smart Money / Binance Copy Trading leaderboard: researched, not integrated.
- Bybit public trader discovery: not integrated.
- Verified ranking and live copy execution: disabled.
