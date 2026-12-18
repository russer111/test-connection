# Multi-source crypto news intelligence — ingestion milestone

## Purpose

Build a provenance-first news stream for the portal and Telegram. The first implementation polls public RSS/Atom feeds, normalizes articles, preserves source identity and publication timestamps, applies transparent keyword triage, persists items and exposes a read-only API. It does not claim to cover every source on the internet.

## Initial source registry

The initial registry lives in `config/news_sources.yaml`:

| Source | Feed | Source class |
| --- | --- | --- |
| CoinDesk | `https://www.coindesk.com/arc/outboundfeeds/rss/?outputType=xml` | Editorial crypto media |
| Cointelegraph | `https://cointelegraph.com/rss` | Editorial crypto media |
| The Block | `https://www.theblock.co/rss.xml` | Editorial crypto media |
| Decrypt | `https://decrypt.co/feed` | Editorial crypto media |
| THORChain Blog | `https://blog.thorchain.org/rss.xml` | Primary protocol source |
| Bitcoin Core | `https://bitcoincore.org/en/rss.xml` | Primary software source |
| Ethereum Foundation | `https://blog.ethereum.org/en/feed.xml` | Primary foundation source |
| DeFiLlama Research | `https://defillama.com/research/feed.xml` | Analytics/research publisher |
| Coin Metrics State of the Network | `https://coinmetrics.substack.com/feed` | Analytics/research publisher |
| U.S. SEC Press Releases | `https://www.sec.gov/rss/news/press.xml` | Primary regulator — disabled pending a compliant operator-identifying User-Agent |
| CFTC Press Releases | `https://www.cftc.gov/RSS/RSSGP/rssgp.xml` | Primary regulator — disabled while CFTC RSS is temporarily unavailable |

Feeds are polled every 300 seconds by default. The poll interval and registry path are configurable. Source registry entries distinguish editorial publishers from primary project/software sources; this is provenance metadata, not a guarantee that an individual article is correct. Feed usage and commercial redistribution rights must be reviewed before launch.

## Pipeline

1. Load enabled source definitions and validate HTTP(S) feed URLs.
2. Fetch sources concurrently with bounded concurrency and per-source failure isolation.
3. Parse RSS and Atom XML; reject oversized payloads, DTD/entity declarations and cross-domain redirects.
4. Normalize links by removing tracking parameters/fragments; normalize text and timestamps.
5. Deduplicate repeated entries within each source by normalized headline fingerprint.
6. Assign source provenance, timestamp quality, topical tags and a deterministic keyword-based severity/impact hint.
7. Upsert article records into `news_articles`; retain the publisher URL and publication timestamp.
8. Expose persisted records through `GET /v1/news/latest`, with optional severity and tag filters.
9. Record a separate `news_collector` heartbeat. Watchdog alerts if the news collector is unknown, degraded or stale.
10. If Telegram is configured, group high/critical stories by headline fingerprint and send one alert with source links. Persist `alerted_at` only after Telegram confirms delivery; failed sends remain pending for retry.

## Triage semantics

- `critical_review` / score 95: high-risk terms such as exploit, hack, stolen funds, critical vulnerability, chain halt, insolvency or depeg.
- `high_review` / score 70: terms such as outage, suspension, lawsuit, regulatory action, delisting, ETF approval, protocol upgrade or hard fork.
- `monitor` / score 35: relevant topic tags without a high-risk term.
- `routine` / score 10: no configured topic/risk keyword.

These are transparent keyword heuristics, not AI fact-checking, source truth scores, probability estimates or trading signals. Context and negation can cause false positives/negatives. Critical items must be corroborated against primary sources and independent evidence before any risk decision.

## API

`GET /v1/news/latest?limit=100&severity=critical_review&tag=THORCHAIN`

Each result includes source id/name/type, trust tier, title, original URL, summary, published/fetched timestamps, timestamp-quality label, tags, severity and impact hint. Missing publisher timestamps remain null and are labelled `unknown`; they are not silently represented as newly published.

## Operational and legal boundaries

- One feed outage marks the news collector degraded; source-specific errors are kept in the service heartbeat.
- No article body scraping is performed. The portal should display short summaries and link to original publishers.
- Do not republish publisher images or full article text without rights. Review each publisher's terms and licensing before commercial use.
- DeFiLlama Research and Coin Metrics State of the Network are enabled as editorial/analytics research feeds, not primary protocol sources.
- SEC and CFTC feeds are staged in the registry but disabled. Enable the SEC feed only after configuring a compliant User-Agent that identifies the operator; CFTC stated its RSS feeds were temporarily disabled as of October 2026. Revalidate availability before enabling either source.
- No social media, exchange status APIs, on-chain alerts or protocol governance adapters are included yet.
- Cross-publisher semantic story clustering, multi-language NLP, entity extraction, source reputation calibration and event impact models remain future work. A basic portal news feed and grouped high-priority Telegram alerts are implemented.
- News triage does not directly trigger trades or automatically change the kill switch.

## Verification

The news parser tests cover RSS and Atom, URL normalization, duplicate headlines, timestamp parsing, security triage, oversized/DTD payload rejection, cross-domain redirect rejection and source failure isolation. Storage upsert/filtering, API response, Alembic migration and Compose news-collector heartbeat are covered by GitHub Actions run `50075316770`: **53 passed, 1 warning**, Ruff passed, encrypted backup/restore passed, Compose config and full Compose startup smoke-test passed. The later token-boundary refinement passed the full run `50075359170`: **54 passed, 1 warning**. Grouped Telegram news alerts, delivery persistence, notifier mock tests, migration `0004_news_alert_delivery`, JavaScript syntax check, backup/restore and Compose smoke-test passed in run `50076320246`: **61 passed, 1 warning**, full workflow success. Latest run `50076636600` completed successfully with **63 passed, 1 warning**, including watchdog retry-on-delivery-failure behavior, JavaScript syntax, encrypted backup/restore and full Compose smoke-test.

## Per-source feed health and freshness

Each enabled feed now produces a source-level result for every polling attempt: source identity/provenance, attempt time, HTTP status when available, parsed item count, latest publisher timestamp observed, and a bounded error code. Raw exception text and response bodies are not stored in the health record.

The `news_source_health` table preserves both the latest attempt and the last successful poll. A failed poll updates the current status/error fields but does not erase the last successful timestamp, last successful item count or last observed publisher timestamp. This makes an outage visible without making a transient failure look like a successful empty feed.

`GET /v1/news/sources?limit=100` exposes the operational status of feeds already polled:
- `healthy`: last attempt succeeded and last success is within the freshness threshold.
- `degraded`: latest attempt failed, or the last-success timestamp is implausibly in the future.
- `stale`: no recent failure is recorded, but last success exceeds `NEWS_SOURCE_STALE_AFTER_SECONDS` (default 900 seconds, bounded to 60–86400).
- `unknown`: no successful poll has yet been recorded.

The endpoint reports last attempt/success/error times, age, HTTP status, last successful item count, latest publisher timestamp and generic error code. It does not expose feed response bodies or raw exception messages. The collector persists source health independently from article storage and continues alert delivery if the health write itself fails; that failure degrades the collector heartbeat.

A successful HTTP fetch with zero parsed entries is still a successful poll, not proof that the publisher has no relevant news. Feed health measures retrieval/parsing availability, not completeness, publisher truthfulness or news coverage.

The portal's news section renders these per-feed states alongside the article list. If the health endpoint fails, the UI explicitly marks monitoring as unavailable and does not leave old healthy indicators displayed as current.

## Cross-source headline matching

The latest-news API compares each returned article's exact normalized-title fingerprint against the latest 500 stored articles and reports the number and names of distinct feeds carrying that same headline fingerprint. The portal labels this as a matching headline, not as independent factual confirmation.

This is deliberately conservative: title variations and semantic duplicates are not matched yet; a shared headline can be copied from one original report; sources may depend on the same underlying witness or press release. The count is therefore a discovery signal only. It must not raise source trust, lower risk scores, change protection thresholds, or authorize a trade. The API explicitly scopes the match to the latest 500 stored articles, so absence of a match is not proof that no other source covered the event.
