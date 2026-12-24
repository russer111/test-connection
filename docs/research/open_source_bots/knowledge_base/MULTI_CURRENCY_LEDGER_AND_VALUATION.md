# Multi-currency ledger and valuation design

**Status:** architecture research only; no migration or production code.  
**Priority:** P1 / GAP-003.  
**Canonical files reviewed:** src/bot/portfolio.py blob cb3db40c73dbc2124b3fd4c6dd1d2d809aef9233; src/bot/paper_ledger.py blob 3b3c6de77197afcefbdcb89f209d51cc66a969fb; src/bot/paper_valuation.py blob 3bd8fec90af52a871df12815a8f60dc72bf3d566; src/bot/storage.py blob 4041df2d5db7f4ea1afd2e987ab64d9941886c3b.

## Current implementation boundary

The current paper system is deliberately single-quote-currency:
- portfolio configuration rejects any base_currency other than USD;
- PaperPortfolio has one base_currency and one cash_balance;
- paper_ledger accepts a BASE/QUOTE market only when QUOTE equals that portfolio base currency;
- PaperPosition has asset, quantity and average_cost but no quote/cost currency;
- PaperLedgerEvent stores quote_currency in its JSON payload, while cash_delta and realized_pnl have no first-class currency columns;
- PaperEquitySnapshot stores only USD-denominated equity/cash/market-value/unrealized-PnL fields;
- paper valuation requests USD prices and emits USD NAV only.

This is safe as an explicit limitation, but it does not yet support the intended general multi-asset/multi-currency platform. Changing the base_currency string alone would not solve it.

## Useful upstream design reference: QuantConnect LEAN CashBook

Official LEAN docs describe a dictionary of Cash objects, one per currency, with native currency amount and conversion rate into one account/reporting currency. It also distinguishes settled from unsettled cash and can add internal conversion data subscriptions when needed. This is a useful architecture reference, not a code-copy recommendation.

Sources:
- https://www.quantconnect.com/docs/v2/writing-algorithms/portfolio/cashbook
- https://www.quantconnect.com/docs/v2/writing-algorithms/key-concepts/multi-asset-modeling

## Recommended project model

### 1. Separate reporting currency from native balances

- Portfolio has an explicit reporting_currency (USD, USDT, BTC, EUR, etc.) selected per portfolio or report.
- Cash balances are a collection keyed by currency, not a single scalar.
- Each currency balance has settled, unsettled, reserved and available amounts. Available must exclude unsettled and reserved funds.
- Never assume USDT/USDC = USD or BTC = fixed USD. Every conversion is a timestamped market observation with source lineage and quality.

### 2. Immutable journal and explicit postings

Prefer an append-only double-entry journal:
- ledger_event: event identity, type, timestamp, source/venue, strategy, intent/risk reference, raw evidence hash and schema version;
- ledger_posting: account, currency, signed exact amount, debit/credit side and event reference;
- balance projection: derived from postings, rebuildable and reconciled, never the only source of truth.

A trade in BTC/USDT has cash/position postings in their own currencies. Fees can be charged in a third token and must be posted in that token, not silently converted into quote currency. An explicit FX conversion is a separate linked event with source currency, target currency, exact amounts, rate, spread, fee, timestamp and quote provenance.

### 3. Positions and cost basis

- Position identity includes portfolio, instrument/asset, venue/custody location and quantity unit.
- Cost lots retain native cost currency and acquisition evidence. If weighted-average cost is selected, it must be per instrument and cost currency; do not combine incomparable USD/USDT/EUR cost amounts.
- Realized P&L is first computed in the trade's economic currency. Reporting-currency realized P&L is a separate valuation using a defined historical FX rule.
- Keep fee amount and fee currency distinct from order quote currency.
- Transfers between wallets/venues are movements, not P&L; chain/network fees are separate expenses.

### 4. Valuation and FX provenance

Each valuation point must include:
- native position quantity and mark price;
- native quote currency;
- conversion path to reporting currency (direct or triangulated);
- FX rate, bid/ask/mid convention, provider, upstream lineage, observed time and max age;
- valuation status (fresh, stale, missing, conflicting, halted);
- rounding/precision policy and snapshot hash.

For multi-hop conversion (e.g. asset/USDT then USDT/USD), record each leg and timestamp. Reject inconsistent/stale paths. Never silently substitute a stablecoin peg or last-known FX quote. If any material holding lacks a fresh valid path, NAV coverage is incomplete and risk-increasing decisions remain blocked.

### 5. Risk and shared capital

- Exposure limits apply per native asset, quote currency, venue and total portfolio reporting currency.
- Currency concentration and stablecoin depeg exposure are explicit risk dimensions.
- Shared-capital reservations must reserve the actual currency and any required conversion budget; do not assume one global USD number can fund all venues.
- Settled/unsettled/reserved cash are separate. A pending cross-chain swap should not be treated as immediately available destination cash.
- Conversion costs and gas are included in strategy economics, but the original amounts/currencies remain auditable.

## Migration sequence (future, approval required)

1. Define canonical currency/asset registry and decimal/base-unit metadata.
2. Introduce multi-currency ledger journal/postings without changing current USD paper path.
3. Build rebuildable currency-balance projections and reconciliation checks.
4. Add explicit fee-currency and transfer/FX event types.
5. Add historical FX observation store and conversion path provenance.
6. Build a new valuation engine with full coverage/fail-closed behavior; compare against current USD valuations in shadow mode.
7. Add concurrency-safe currency reservations and idempotent event processing.
8. Only after parity and reconciliation tests pass, consider enabling non-USD paper markets.

## Required acceptance tests

- BTC/USDT, ETH/USDC, SOL/EUR and BTC/USD positions coexist in one portfolio.
- Fees charged in base, quote and third-party token currencies reconcile correctly.
- Explicit FX conversions and transfers preserve total native balances and do not create phantom P&L.
- Stablecoin depeg and missing/stale FX quote block complete NAV and new risk.
- Multi-hop conversion records all legs, timestamps and sources.
- Partial fills, refunds, chain gas and unsettled proceeds reconcile independently.
- Journal rebuild equals all balance projections exactly at declared precision.
- Decimal/base-unit round trips are exact; no float or implicit rounding in money path.
- Cross-currency reservation and concurrent fills cannot overspend any native cash bucket.
- Reporting-currency changes affect valuation presentation, not historical native ledger postings.

No canonical code, DB schema, Railway, secrets, wallets or live execution changed.
