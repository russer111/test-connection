# Aggregate-trade history audit operator guide

## Purpose and safety

`scripts/audit_aggregate_trade_history.py` runs the bounded ID audit against an existing local SQLite database. It opens SQLite in URI `mode=ro`: it cannot create a missing database or modify rows. It does not initialize schema, run migrations, download missing trades, repair data, start collectors, or expose an API endpoint.

The CLI deliberately does not accept PostgreSQL/Railway URLs. A future PostgreSQL operator path must use a dedicated SELECT-only database role and explicit staging approval. Do not copy production data or credentials into a local test database without following the project's data-handling rules.

## Example

```bash
python scripts/audit_aggregate_trade_history.py \
  --sqlite-file ./var/market-test.db --symbol BTCUSDT \
  --page-size 5000 --max-pages 20
```

The SQLite file must already exist and contain `aggregate_trade_records`. Defaults scan at most 100,000 IDs and retain at most 100 gap ranges. Exit codes: `0` complete/no_data, `2` gaps detected, `3` truncated or inconsistent scan, `4` invalid input/database error. Output is JSON and identifies read-only mode.

## Interpretation

Scope is only the persisted minimum-to-maximum aggregate-trade ID range. It cannot detect missing IDs before the first local ID or after the last local ID, and does not prove complete exchange history. A completed scan with gaps reports exact missing ranges; a truncated or inconsistent scan is not a pass. **Consistency requirement:** the audit currently obtains min/max bounds and each ID page through separate storage sessions; it does not hold one database-wide repeatable-read snapshot. Before starting, stop *every process that can write `aggregate_trade_records` for the symbol* and keep it stopped until the audit exits: live WebSocket collectors, REST recovery jobs, historical backfills, maintenance scripts and other test writers. Stopping only the backfill is insufficient. SQLite `mode=ro` prevents this CLI from writing; it does not prevent another process from writing concurrently. If all writers cannot be paused, do not interpret the report as a consistent snapshot or a definitive pass. The next engineering step is a single-snapshot read API/transaction with explicit backend isolation semantics.

This CLI is exercised against isolated temporary SQLite databases in CI. It has not been run against Railway or production data. No repair or backfill is authorized by this tool.


## Repairing a reported gap

Do not edit database rows manually. For a specific reported interval, use the separate [bounded local recovery guide](AGGREGATE_TRADE_GAP_RECOVERY_RUNBOOK.md). Recovery defaults to dry-run and requires explicit `--apply` to write to local SQLite. Re-run this audit after a repair. Railway/PostgreSQL and production are deliberately unsupported.
