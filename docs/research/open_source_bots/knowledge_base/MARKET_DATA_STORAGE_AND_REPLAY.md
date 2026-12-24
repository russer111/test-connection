# Market-data storage, Parquet layout and deterministic replay

**Research date:** 2026-12-25  
**Status:** architecture reference only. No database, file format or production storage configuration changed.

## Separate authoritative state from analytical history

Keep the transactional source of truth separate from large analytical datasets:

- **OLTP ledger:** exact orders, fills, fees, balances, reservations, realized/unrealized P&L, audit events and reconciliation outcomes. Preserve decimal/atomic-unit precision and append-only correction history.
- **Raw market evidence:** original venue payloads or normalized events with source, symbol, venue, event time, local receive time, sequence/update ID, checksum where available, schema version and ingestion status.
- **Analytical history:** candles, trades, derived order-book features, depth snapshots and research outputs. Rebuildable from raw evidence where retention permits.
- **Derived artifacts:** indicators, labels, optimizer inputs, backtest outputs and model metadata. Every artifact must identify the exact input dataset versions and code/config revision.

Do not use Parquet as the live money ledger. Parquet is a columnar analytical format, not a substitute for transactional uniqueness, atomic reservations or order/fill reconciliation.

## Apache Arrow / Parquet source and documentation review

Pinned Apache Arrow revision: `apache/arrow` commit `eaeda98717406b0a312af4433412153993ea7192`.
Inspected source: `python/pyarrow/parquet/core.py`, blob `6721eab9a06b5cc6feef947949d69e227db12b18` (Apache-2.0 header).

Official documentation reviewed:
- Parquet writer API: https://arrow.apache.org/docs/python/generated/pyarrow.parquet.write_table.html
- Dataset and row-group behavior: https://arrow.apache.org/docs/python/dataset.html
- Partitioned datasets: https://arrow.apache.org/docs/python/parquet/parquet_datasets.html

Verified design points:
- Parquet row groups are meaningful read units; column statistics can enable skipping, but excessive tiny row groups increase metadata overhead.
- Arrow dataset writing can consume iterables of record batches, allowing large datasets to be written without materializing the entire dataset in RAM.
- Partitioned datasets can prune scans, but too many partitions and very small files create metadata/listing overhead.
- Compression and encoding choices are configurable; current PyArrow docs list Snappy, Gzip, Brotli, ZSTD and LZ4 options. No codec is universally best: benchmark CPU, throughput, size and downstream compatibility.
- The documented default row-group cap is not a recommendation for our workload. Row-group size must be measured against the actual query patterns, RAM and compaction strategy.

## Candidate layout to benchmark

Start with a small partition hierarchy that matches dominant query filters, for example:

`dataset=trades/venue=<venue>/date=<YYYY-MM-DD>/part-*.parquet`

`dataset=depth_features/venue=<venue>/symbol=<symbol>/date=<YYYY-MM-DD>/part-*.parquet`

For raw high-frequency book deltas, test whether append-only compressed event logs plus periodic Parquet compaction are more efficient than writing every tiny batch directly to Parquet. Do not partition by high-cardinality fields without a measured reason.

Maintain a manifest per immutable output batch:
- schema and schema version;
- venue, symbols, time range and event counts;
- min/max event and receive timestamps;
- sequence coverage and gap count;
- source and adapter revision;
- compression, row-group and batch settings;
- checksum/hash and creation timestamp;
- parent/raw dataset IDs and transformation code revision.

Publish with staging + validation + atomic manifest/pointer promotion. Readers must ignore incomplete staging outputs. Compaction must be idempotent and preserve source lineage.

## Required benchmark matrix

Compare at least Snappy and ZSTD (and optionally LZ4) across representative candles, trades and L2 event/depth datasets. Measure:
1. compressed bytes and compression ratio;
2. CPU time and peak RAM for write, read and compaction;
3. p50/p95/p99 query and replay latency;
4. row-group and file counts; metadata/listing overhead;
5. filter pruning effectiveness for venue/symbol/date/time ranges;
6. incremental append and late-arriving correction behavior;
7. exact timestamp, sequence, decimal and schema round-trip fidelity;
8. deterministic replay equality and recovery after interrupted writes.

Use a representative multi-day sample and realistic query mix. Do not choose settings from a toy benchmark or from compression ratio alone.

## Data-quality and retention controls

- Store event time and local monotonic receive time separately; never compare monotonic timestamps across process restarts.
- Preserve native sequence/update IDs; record gaps, duplicates, reconnects and checksum failures.
- Do not silently fill missing L2 deltas. A new snapshot starts a new valid segment.
- Preserve raw payload hashes for audit; if privacy/provider terms prevent raw payload retention, record the exact limitation.
- Keep high-frequency raw data retention bounded by storage budget and documented value; retain compacted analytics and provenance separately.
- Never downcast authoritative money fields or use float32 for balances, fees, fills or P&L.
- Keep historical raw data immutable; corrections should create versioned replacement/adjustment records, not rewrite evidence invisibly.

## Adoption decision

**DESIGN REQUIREMENT:** OLTP ledger separate from analytics; manifests, sequence coverage, checksums, staging/atomic promotion and replay validation.

**BENCHMARK CANDIDATE:** Parquet + Arrow for immutable historical analytics, with Snappy/ZSTD/LZ4 measured on representative data.

**NOT APPROVED:** choosing partitioning/compression parameters without benchmark; replacing transactional ledger with columnar files; lossy numeric conversion.
