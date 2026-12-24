# Data storage, database lifecycle and retention

**Research date:** 2026-12-24  
**Status:** source-backed findings; no implementation change authorized by this document.

## 1. Freqtrade — separate operational ledger from historical market datasets

### Observed upstream practices
- Freqtrade stores historical OHLCV and trade datasets in selectable formats: Feather (Arrow-based), JSON, gzip-compressed JSON and Parquet for OHLCV. Its docs expose conversion and inventory commands, and incremental download logic updates missing ranges rather than blindly downloading all existing history again.
- Its configuration exposes `reduce_df_footprint`, which recasts numeric dataframe columns to float32/int32 to reduce RAM/disk use and improve processing speed. This is a dataframe/feature footprint optimization, not a reason to lower precision in financial accounting.
- Operational trade state uses a SQLAlchemy database. Documentation recommends separate DB files for separate bot instances and separates dry-run from live defaults. The DB preserves positions/trade state across process restarts.

### Potential lessons for our platform
- Keep the authoritative operational ledger (orders/intents/fills/positions/fees/P&L/audit) in a transactional relational store.
- Store large immutable historical market datasets separately in columnar files (Parquet/Arrow) or a purpose-built time-series layer, with dataset manifests and checksums.
- Incrementally fetch only gaps; record exact coverage ranges and source provenance.
- Keep DEMO/Paper state isolated from any future production state by separate database/schema/namespace and credentials.
- Consider lower precision only in derived feature matrices after measuring strategy impact; never in source evidence or monetary values.

### Cautions
- Feather/Parquet is not automatically smaller for every tiny or append-heavy dataset. Benchmark representative rows, compression, query patterns, write amplification and compaction.
- Freqtrade's `reduce_df_footprint` is not safe to copy into balances, execution prices, fees, or exact order-book price/quantity values.
- Separate files/DBs prevent accidental state mixing but require explicit cross-run dataset and result lineage.

### Source-code inspection: Freqtrade Feather handler

The upstream `FeatherDataHandler` delegates to an Arrow data handler and writes Feather with `compression="lz4"` and `compression_level=9`. This is a concrete implementation detail, not merely a documentation option. It is a useful benchmark candidate for our historical analytical datasets, but we must measure compression ratio, CPU cost and read/write latency against the current data and against Zstandard/Parquet. Do not assume the numeric compression level has the same meaning across codecs or libraries.

Source: https://github.com/freqtrade/freqtrade/blob/develop/freqtrade/data/history/datahandlers/featherdatahandler.py

## 2. NautilusTrader — Parquet catalog plus streaming promotion

### Observed upstream practices
- `ParquetDataCatalog` stores historical data in compressed columnar Parquet files with Arrow schemas, timestamp-aware data types and directory organization by data type/instrument.
- The catalog can use a local path or object-store URI, avoiding a mandatory separate database server for historical datasets.
- The streaming writer stages records in Feather files and periodically promotes them into queryable Parquet catalog files. It can promote on close; configuration controls whether staged Feather files are deleted after promotion.
- Documentation warns against overlapping operations on the same catalog instance where exclusive access is required.

### Additional implementation details from current catalog documentation

NautilusTrader documents Parquet defaults of Zstandard level 1, batch size 10,000 rows and maximum row-group size 131,072 rows. It supports explicit codecs (including Zstd, Snappy, gzip and LZ4), rejects overlapping writes by default, and provides catalog consolidation that validates gaps/overlaps before replacing files. These controls are directly relevant to a measured storage benchmark: codec, row-group size, batch size and file consolidation all affect disk footprint and query overhead.

The catalog documentation also describes size limits for some merge/read operations (256 MiB stored and 512 MiB decoded Arrow buffers per file). This is an important reminder that compression reduces disk use but does not automatically bound peak RAM during compaction.

Source: https://nautilustrader.io/docs/latest/concepts/data/catalog/

### Potential lessons
- Separate high-volume analytical history from OLTP tables.
- Batch/segment immutable event history into bounded time windows; promote closed segments into compressed analytical storage.
- Maintain a small manifest: schema version, source, venue, instrument, time range, event count, checksum, ingestion version and validation status.
- Keep staging and finalized datasets distinct. A partially written segment must not appear as a completed dataset.
- Evaluate object storage for older finalized segments only after restore, query latency, retention and total-cost tests.

### Cautions
- Do not move active operational state or transactional paper-trading state into Parquet.
- Do not delete staging data until promotion, checksum, row-count and read-back validation succeed.
- Preserve UTC and timestamp precision. Avoid silent truncation when converting nanosecond/microsecond timestamps.

## 3. OctoBot — safe historical dataset creation and replay caches

### Observed upstream practices
- Historical backtest data is stored in SQLite `.data` files. A description table records format version, data type, exchange, symbols, timeframes and covered time range.
- Collection writes to a temporary `.part` path and atomically renames it to the final `.data` file after completion. This prevents importers from treating an incomplete collection as finished.
- Importers inspect table contents and only query non-empty tables.
- Chronological replay uses caches keyed by symbol, timeframe and data type. Multi-run backtests can share pre-initialized importers and warmed candle arrays; cache indexes are reset between sequential runs.
- The backtesting engine routes replayed historical events through the same channel infrastructure as live data, with deterministic time advancement and ordered processing.

### Potential lessons
- Adopt temporary-file + atomic-publish lifecycle for offline datasets and exports.
- Store a versioned manifest/description alongside each historical dataset.
- Cache only immutable, versioned data; make cache keys include venue, instrument, timeframe, data type, time range and dataset version.
- For sequential replay, use forward-only cursors and explicit reset/rewind operations rather than repeated full-table scans.
- Avoid polling for job completion where an event/queue completion signal is available.

### Cautions
- A forward-only cache must reject or explicitly reset backward seeks; silently returning stale cached rows is unacceptable.
- SQLite is appropriate for isolated portable datasets and test fixtures, but not automatically the best shared high-concurrency production store.

## 4. Hummingbot — sampled market snapshots

### Observed upstream practices
- Hummingbot documents optional market-data collection in the background, configurable by enabled flag, interval (documented default 60 seconds) and order-book depth (documented default 20).
- Its documented SQLite `MarketData` table stores exchange, trading pair, timestamp, mid price, best bid, best ask and order book.

### Potential lessons
- A configurable sampled-depth dataset can support historical liquidity and spread analytics without persisting every full book update indefinitely.
- Keep sampled snapshots distinct from raw event evidence; they answer different questions.
- Record sampling interval, depth, source, sequence/cursor and capture status so analytics do not confuse sampled depth with complete event history.

### Cautions
- A 60-second snapshot is not sufficient for execution-quality reconstruction, queue position or short-lived liquidity sweeps.
- Sampling policy must be selected by research question and market volatility, not globally imposed.
- Preserve raw L2 evidence for qualification/incident windows where needed, but bound its retention and compact it only after integrity checks and recoverability tests.

## 5. Proposed storage tiers for our platform (proposal only)

| Tier | Data | Candidate storage | Lifecycle |
|---|---|---|---|
| A — authoritative transactional | balances, orders/intents, fills, fees, realized P&L, risk decisions, audit events | PostgreSQL | durable; strict precision; no lossy pruning |
| B — hot operational state | latest quotes, current order-book state, health, cursors, active jobs | bounded in-memory cache + PostgreSQL checkpoints | TTL for cache; durable recovery checkpoints |
| C — high-volume raw market evidence | trades, L2 diffs/snapshots, raw feed envelopes | append-only segmented files / partitioned event store | bounded hot window; integrity-verified compaction/archive |
| D — analytical history | OHLCV, funding, open interest, sampled depth, features | Parquet/Arrow catalog | incremental updates; partition by venue/instrument/time |
| E — derived research products | indicators, feature matrices, backtest outputs, experiment metrics | reproducible Parquet/JSON artifacts with manifests | versioned; regenerate when lineage exists |
| F — temporary test/CI | disposable SQLite/PostgreSQL DBs, fixtures, soak DBs, logs | ephemeral isolated storage + compressed artifacts | cleanup after verified artifact/retention window |

## 6. Retention and deletion rules to evaluate
- Separate retention by data class, not one global TTL.
- Never prune pending work, active positions, unconfirmed events, unclosed incident evidence or data required by an audit.
- Use explicit legal/operational retention policy for authoritative records.
- For raw market data, evaluate tiered retention: dense recent window, lower-resolution sampled history, immutable archive for selected incident/research windows.
- Before deleting or compacting: verify contiguous time coverage, event counts, duplicate counts, cursor/checkpoint continuity, hash-chain integrity, checksums and successful replay from the compacted representation.
- Retention jobs must be idempotent, bounded, observable and tested against old/new/pending/in-flight rows.
- Measure both logical row bytes and physical database/file size. Deleting SQL rows does not necessarily shrink a SQLite/PostgreSQL file; reclaiming disk space may require VACUUM/compaction or database-specific maintenance, planned with downtime/locking/backup constraints.

## 7. Benchmarks required before choosing a format
Use the same representative sample and record:
- source row count and exact coverage interval;
- compressed and uncompressed bytes;
- append throughput and CPU;
- query latency for time range, venue/instrument and replay scans;
- peak RAM;
- compaction duration and temporary disk overhead;
- recovery time and checksum/row-count equality;
- precision preservation for decimal prices, quantities and timestamps.

Do not infer a storage win from format names. Benchmark actual project data, especially the observed soak footprint (~264 MiB for 15 minutes of BTC:USD L2/trades), before designing a new retention/compaction policy.

## Primary sources
- Freqtrade data formats and incremental download: https://www.freqtrade.io/en/latest/data-download/
- Freqtrade DB separation and restart state: https://www.freqtrade.io/en/stable/advanced-setup/
- Freqtrade footprint setting: https://www.freqtrade.io/en/stable/configuration/
- NautilusTrader catalog: https://nautilustrader.io/docs/latest/concepts/data/catalog/
- NautilusTrader streaming writer: https://nautilustrader.io/docs/latest/how_to/stream_parquet_catalog/
- OctoBot backtesting package: https://oss.octobot.online/developers/packages/backtesting
- Hummingbot market-data collector: https://hummingbot.org/client/global-configs/data-collector/
