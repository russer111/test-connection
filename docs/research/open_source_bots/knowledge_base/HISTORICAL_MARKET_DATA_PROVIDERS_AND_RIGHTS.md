# Historical market-data providers, coverage and usage rights — 25 Dec 2026

**Status:** provider and official-documentation research; no paid account, API key, package or data subscription used.
**Scope:** multi-asset platform; CEXs are read-only market-data sources, DEX data is for discovery/analytics and future explicitly authorized paper evaluation. No CEX execution.

## 1. Executive conclusion

Do not buy a large historical L2 archive or commit to an expensive enterprise data contract yet.

A budget-conscious first research stack is:
1. Use official exchange public archives for historical candles and public trades where available.
2. Use exchange REST/WebSocket feeds for current quotes and order-book capture; record raw sequence evidence and gaps ourselves from the first day.
3. Use THORChain Midgard for pool, swap, depth, fee and liquidity history; use THORNode for protocol-critical state and transaction verification.
4. Use CoinMarketCap only for the specific asset metadata/market overview use allowed by the selected commercial API plan; do not redistribute raw data or resell it as a feed.
5. Keep Coin Metrics Community out of commercial product paths unless a paid license is obtained.
6. Revisit CoinAPI/Kaiko only after a measured need for historical L2/L3 is proven and a written commercial-use quote is affordable.

Historical bars and trades can support signal research, but they cannot substitute for historical order-book evidence in execution-quality simulation. If no valid L2 archive exists for a venue/symbol/time, mark that replay tier unavailable rather than fabricating depth.

## 2. Provider comparison

| Provider / source | Data and coverage evidenced | Limits / rights evidenced | Project fit |
|---|---|---|---|
| Binance Public Data | Public daily/monthly archives; spot trades, aggregate trades and klines are documented. Files are organized by symbol and date; daily files appear the next day and monthly files on the first Monday of the month. | Public-data docs reviewed do not establish a general right to repackage or redistribute the archive. Check current Binance terms and any applicable jurisdictional restrictions before commercial display or onward distribution. Archive is venue-specific. The reviewed public-data README's listed spot datasets do not provide a complete historical L2 diff-depth archive. | **Best zero-subscription starting point** for candles and trades on Binance. Not enough for historical queue/L2 execution replay. |
| Binance Spot public API / streams | Market-data-only REST and WebSocket endpoints exist without API authentication; documented REST includes klines, aggregate trades, depth, ticker and exchange info. | REST has endpoint-specific request weights and bounded page sizes; klines currently document maximum limit 1000. Live streams are not themselves a historical archive. | **Good read-only live feed** and controlled backfill source; maintain per-endpoint rate budgets and sequence validation. |
| THORChain Midgard | Time-series API for pool depths/prices, swaps, fees/slippage, liquidity changes, pool stats and other network analytics. History supports 5-minute through yearly intervals; interval queries return at most 400 buckets, with pagination using returned meta.endTime. | Midgard is an indexed/derived public API; docs say it does not hold critical protocol information and directs protocol-critical queries to THORNode. Public provider capacity is not a guaranteed SLA. | **Core DEX analytics source** for THORChain; store raw response provenance and use THORNode to verify critical current protocol state. |
| CoinMarketCap API | Market overview, asset listings/rankings, metadata and price data; separate Standard and DEX API products. | Current pricing FAQ says Basic through Professional include limited commercial-use rights for one product up to 100k users; data may be integrated into a larger product but may not be redistributed/resold as a standalone data service. The page also describes end-user personal, non-commercial use. Enterprise has a custom license. Personal API terms explicitly prohibit commercial use. | **Potential metadata/overview provider**, but only under a commercial plan and exact plan terms. Do not treat personal API key as commercial. Do not build a public raw-data proxy. |
| Coin Metrics Community | Community API includes a subset of metrics; some Atlas history is limited to 30 days and Reference Rates may be limited to last seven points at granular resolutions. | Community data is stated as free for non-commercial use under Creative Commons; API docs state 10 requests per 6-second sliding window per IP. Pro API is institutionally licensed. | **Research-only/non-commercial** unless a paid Pro contract grants the required use. Not an acceptable unlicensed commercial feed. |
| CoinAPI Market Data / Flat Files | Broad multi-exchange trades, quotes, OHLCV, order-book data and bulk historical files. Flat Files supports S3-compatible access and bulk retrieval. L2 full book and L3 are available only for selected venues/symbols; CoinAPI FAQ identifies L3 for Bitso and Coinbase. | Pricing page currently advertises full order-book L2 access at about **$500/month**. Pricing, symbol coverage, retention and usage rights must be confirmed in a written quote and current contract. | **Future candidate only** if historical depth becomes a demonstrated bottleneck and the budget can support it. |
| Kaiko | Institutional market data products; exact coverage, granularity and retention depend on quote. | Pricing is custom based on instruments, data types, granularity, historical/live access and usage. Standard data licensing agreement applies; indices/benchmark use has separate licensing. | **Enterprise alternative**, not suitable for current low-cost test stage without a quote and explicit downstream display/redistribution rights. |

## 3. Important distinctions

### Historical archive versus live API

- A live REST endpoint that returns the current order book is not a historical order-book archive.
- A WebSocket feed only becomes a usable archive if the collector persists the raw events, exchange sequence identifiers, event timestamps, receive timestamps, snapshot bridges, and every detected gap/recovery.
- A candle archive can establish OHLCV and some trade-volume facts, but cannot establish intrabar spread, queue position, visible depth, partial-fill probability or historical impact.
- Never label a reconstructed/sampled book as complete raw L2 evidence.

### Midgard versus THORNode

- Midgard is appropriate for dashboard and analytical time-series data (swaps, pools, volumes and liquidity).
- THORNode is the protocol-facing source for critical state and transaction-level verification.
- Keep provider-specific source identity and block/height/time in records. An indexed API response should not silently overwrite an authoritative protocol observation.
- For any future THORChain transaction lifecycle, quote data, inbound confirmation, observed swap, outbound completion/refund and finality must remain separate states.

### Commercial use is not the same as API availability

- A public endpoint, free key or downloadable archive does not automatically grant the right to redistribute data, display it to paying users, resell it, or use it in a derived data product.
- CoinMarketCap's current FAQ describes commercial-use rights on several API plans but still restricts standalone redistribution/resale and defines the intended end-user use. Confirm the full Commercial Terms and exact plan before launch.
- Coin Metrics Community is explicitly non-commercial. A commercial portal needs a paid license or another source whose terms permit the intended use.
- CoinAPI and Kaiko require contract-level review of data display, storage duration, derived metrics, user counts, derived works, redistribution, sublicensing and termination/data deletion.
- For Binance, obtain and archive the applicable current terms for the actual product/API/archive before monetizing displays or redistributing data. This research pass did not establish broad redistribution permission.

## 4. Recommended staged acquisition plan

### Stage 0 — no subscription
- Binance public daily/monthly archives: candles and aggregate trades for initial history.
- Binance public REST/WebSocket: live read-only prices, trades, book snapshots and diffs.
- THORChain Midgard: pool and swap history.
- THORNode: critical state/transaction checks, respecting public-node capacity and rate limits.
- CoinMarketCap: defer until commercial plan and use terms are verified; do not scrape the website.
- Coin Metrics Community: do not use in the commercial product unless licensing changes or paid access is secured.

### Stage 1 — own forward order-book archive
- Begin capturing L2 only for a small, justified universe of liquid symbols.
- Store full snapshots and raw diffs separately from derived depth samples.
- Persist venue, market type, instrument, quote currency, exchange event time, local receive time, processing time, sequence IDs, checksum when provided, snapshot ID and resynchronization events.
- Mark all intervals around missing sequence data as invalid for high-fidelity replay until a verified snapshot bridge restores continuity.
- Retain raw data under a documented policy; derive bounded interval features separately.

### Stage 2 — paid historical depth only when justified
- Benchmark the value of historical L2 for the specific venue/symbols against the cost.
- Ask CoinAPI and Kaiko for sample files and written quotes specifying exact coverage, start dates, granularity, completeness, corrections, update latency, storage rights, commercial display rights and redistribution restrictions.
- Compare provider data to our own live capture before relying on it.
- Buy a narrow date/symbol pilot first, not an annual all-market contract.

## 5. Data acceptance and contract checklist

Before a provider enters production, record:
- exact product, plan, API version and contract/license version;
- allowed internal use, commercial display, derived analytics, caching and retention;
- whether raw data may be exposed to end users, downloaded, exported or redistributed;
- user-count, venue, instrument, request, bandwidth and concurrent-connection limits;
- historical start dates by venue, market type, symbol and data type;
- L1/L2/L3 definition, snapshot/diff semantics, sequence/checksum support and known gaps;
- timestamp units, timezone, precision, corrections and symbol mapping;
- SLA, support, maintenance windows, outage policy and rate-limit response;
- deletion/export rights on termination and data backup obligations;
- price, overage charges, minimum term, renewal and cancellation terms.

## 6. Implementation rules

1. Keep source records immutable and provider-specific. Never blend venues into a synthetic book without explicit normalization and lineage.
2. Normalize instrument identity as base, quote, venue, market type (spot/perpetual), contract multiplier, settlement currency and precision.
3. Preserve exact decimal strings/base units for money and quantities; timestamps retain original unit and normalized UTC value.
4. Store exchange event time separately from local receive/process time to measure feed latency and replay deterministically.
5. Backfill incrementally and idempotently; keep checksums/manifests, coverage ranges and explicit gaps.
6. Apply per-provider rate budgets, bounded retries with jitter, timeouts, cache policy and circuit breakers. Never retry indefinitely.
7. For DEX analytics, store chain/network, block height, tx hash/log index, protocol version and indexed-provider observation time.
8. Keep CEX connectors read-only; do not add CEX credentials or order endpoints to the platform.
9. A data license is a release gate. If downstream rights are unclear, use the data internally for non-commercial research only or do not use it.
10. No provider is approved as a sole risk source; critical data should be cross-checked or marked unavailable.

## 7. Evidence

- Binance market-data-only endpoints: https://github.com/binance/binance-spot-api-docs/blob/master/faqs/market_data_only.md
- Binance Spot REST API (klines and request weights): https://github.com/binance/binance-spot-api-docs/blob/master/rest-api.md
- Binance public archive: https://github.com/binance/binance-public-data
- THORChain Midgard API: https://midgard.thorchain.network/v2/doc
- THORChain data-source guide (Midgard vs THORNode): https://dev.thorchain.org/concepts/connecting-to-thorchain.html
- THORChain action/history examples: https://dev.thorchain.org/examples/tutorials.html
- CoinMarketCap API pricing and commercial-use FAQ: https://coinmarketcap.com/api/pricing/
- CoinMarketCap personal API terms: https://coinmarketcap.com/legal/pro-api-terms-personal/
- Coin Metrics Community data and rate limits: https://github.com/coinmetrics/product-docs/blob/master/docs/packages/coin-metrics-community-data.md
- Coin Metrics API access terms: https://github.com/coinmetrics/docs-website/blob/master/api.md
- CoinAPI market-data FAQ: https://www.coinapi.io/products/market-data-api/faq
- CoinAPI Flat Files and pricing: https://www.coinapi.io/products/flat-files and https://www.coinapi.io/products/flat-files/pricing
- CoinAPI Flat Files FAQ: https://www.coinapi.io/products/flat-files/faq
- Kaiko pricing and licensing: https://www.kaiko.com/about-kaiko/pricing-and-contracts

## 8. Limits of this research

- Pricing and terms are time-sensitive; re-check the live provider contract before purchase or release.
- This is not a legal opinion. The exact license/contract must be reviewed for the product's actual user model and jurisdictions.
- No account signup, API key, paid data, provider integration, download, or data-quality benchmark was performed.
- No L2 archive completeness was assumed from a provider marketing page alone.
