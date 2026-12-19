# Aggregate-trade history audit operator guide

## Purpose and safety

`scripts/audit_aggregate_trade_history.py` runs the bounded ID audit against an existing local SQLite database. It opens SQLite in URI `mode=ro`: it cannot create a missing database or modify rows. It does not initialize schema, run migrations, download missing trades, repair data, start collectors, or expose an API endpoint.

The CLI deliberately does not accept PostgreSQL/Railway URLs. The scanner also rejects any page that exceeds the requested page size before counting its contents, preserving the configured work bound even if a storage adapter violates its contract. A future PostgreSQL operator path must use a dedicated SELECT-only database role and explicit staging approval. Do not copy production data or credentials into a local test database without following the project's data-handling rules.

## Example

```bash
python scripts/audit_aggregate_trade_history.py \
  --sqlite-file ./var/market-test.db --symbol BTCUSDT \
  --page-size 5000 --max-pages 20
```

The SQLite file must already exist and contain `aggregate_trade_records`. Defaults scan at most 100,000 IDs and retain at most 100 gap ranges. Exit codes: `0` complete/no_data, `2` gaps detected, `3` truncated or inconsistent scan, `4` invalid input/database error. Output is JSON and identifies read-only mode.

## Interpretation

Scope is only the persisted minimum-to-maximum aggregate-trade ID range. It cannot detect missing IDs before the first local ID or after the last local ID, and does not prove complete exchange history. A completed scan with gaps reports exact missing ranges; a truncated or inconsistent scan is not a pass. **Consistency guarantee:** the storage audit now reads min/max bounds and every keyset page through one connection and one transaction snapshot. SQLite explicitly begins a read transaction before the first SELECT, preserving a stable WAL snapshot; PostgreSQL uses `REPEATABLE READ` and marks the transaction `READ ONLY`. The operator CLI remains local-SQLite-only and read-only. This protects the scan from concurrent inserts/deletes changing later pages. It does not extend the audit's historical scope beyond the persisted min-to-max ID range, nor does it make the separate recovery/apply workflow concurrency-safe. For recovery, continue to stop all writers as required by the [gap recovery guide](AGGREGATE_TRADE_GAP_RECOVERY_RUNBOOK.md).

This CLI is exercised against isolated temporary SQLite databases in CI. It has not been run against Railway or production data. No repair or backfill is authorized by this tool.


## Repairing a reported gap

Do not edit database rows manually. For a specific reported interval, use the separate [bounded local recovery guide](AGGREGATE_TRADE_GAP_RECOVERY_RUNBOOK.md). Recovery defaults to dry-run and requires explicit `--apply` to write to local SQLite. Re-run this audit after a repair. Railway/PostgreSQL and production are deliberately unsupported.


## Error-output handling

The CLI returns sanitized JSON for filesystem, invalid-path/input and unsupported-runtime failures. Unexpected database/driver exceptions use a generic error message; raw database paths and low-level exception details are not included in the report. CI regression tests cover a directory supplied as the database path and a corrupt SQLite file. CI #1298 (run `50533972462`, commit `a200e7d406c03270d99ed85d2c5bf36fa581d4f8`) completed SUCCESS. This does not change the read-only/local-only operating boundary.


## Order-book quiet-period handling

A quiet depth stream is not automatically stale market data. The stream collector keeps sampling the last synchronized book during short periods without depth deltas, while retaining a separate maximum idle timeout for reconnecting a silent transport. Event freshness validation remains independent and strict. Regression tests cover periodic sampling after a valid snapshot bridge and reject an idle timeout shorter than the event-age threshold. CI #1305 (run `50535608265`, commit `07cd9a634cd80c3b56d4593e508104bfa7239da5`) completed SUCCESS. This code-level change was validated in CI only; it was not deployed or exercised on Railway/production.


## One-minute candle gap recovery — implementation boundary

The market-data collector now attempts targeted recovery for gaps in 1-minute candles, both between the latest persisted candle and the new batch and within that batch. It requests only the exact missing time range from Binance and caps the total missing candles at five per collection pass. The response is accepted only when its row count, ordered open timestamps, symbol and interval exactly match the expected range. Any provider error, incomplete response, extra/out-of-range row or invalid sequence leaves the source degraded; a valid original batch may still be stored, but a failed repair is never reported as complete.

CI #1312 (run `50537580342`, commit `121295ee36576ccaecf9832a8a8fecd159d01d6b`) passed. Tests use mocked Binance responses and isolated test stores. This is not a live-feed soak and does not authorize or perform Railway/production repair. The aggregate-trade audit/recovery procedures above remain separate tools with their existing SQLite-only boundaries.


## Empty candle response handling

A successful HTTP request that returns an empty candle list is not evidence of healthy market data. The collector now marks this source `error` and records a stable validation failure instead of passing an empty list through the continuity analyzer. Regression test `test_collect_once_does_not_mark_empty_candle_batch_healthy` passed in CI #1315 (run `50538803071`, commit `ba7cd993142c2ced19a5ac2c48d4ecf2f35205b5`). Validation is mocked-provider CI only; it is not a live Binance test.



## Order-book duplicate depth messages and periodic sampling

The synchronized order-book collector must not let duplicate sequence messages starve its periodic sample callback. Already-applied update IDs are ignored without skipping the sampling schedule. Valid received depth messages refresh transport-liveness tracking, including duplicates; event-age validation remains strict for new sequence updates before they are applied. Regression coverage includes a stream that continues replaying duplicates while the sampling callback must still run. CI #1336 (run `50551413233`, commit `7f5c0b415caaa8710b2f7741ab0a47a1b03ee88b`) completed SUCCESS. This verifies code and tests in CI only; it is not evidence of a live Binance session or Railway/production deployment.


## Cross-feed trade/candle timestamp quality gate

The market-data quality gate compares the latest aggregate-trade timestamp with the latest observed/closed timestamp for the `bitcoin_1m` candle source. If the latest trade is more than one second newer than the candle timestamp, the result is unhealthy with reason `bitcoin_candle_lags_latest_trade`. If the candle timestamp is absent or cannot be parsed as a timezone-aware timestamp, the result fails closed with `bitcoin_candle_close_timestamp_missing_or_invalid`. The one-second tolerance is explicit; it is not a general allowance for missing candles or stale feeds. Regression tests cover both lag and missing/invalid timestamp cases. CI run `50553838251` (commit `f76ea6206b122c4a4a7e25d28decb24fca515d92`) completed SUCCESS, including SQLite/PostgreSQL tests, lint, encrypted backup/isolated restore and Compose/DEMO smoke stages. Validation is CI-only and does not establish live-feed health or authorize Railway/production operations.
