# Aggregate-trade gap recovery operator guide

## Safety model

`src/bot/aggregate_trade_recovery.py` validates one explicitly selected missing-ID interval against Binance's public Spot `aggTrades` endpoint. It fetches and validates the entire requested interval before any write. A short response, sequence mismatch, or existing ID in the requested interval fails closed; no partial page is written. Each interval is capped at 20,000 IDs and fetched in pages of at most 1,000.

The CLI `scripts/recover_aggregate_trade_gap.py` is local-SQLite-only. Default mode is a dry run: it fetches and validates, but writes nothing. The `--apply` switch explicitly persists the validated interval into the supplied local SQLite database. Storage uses the existing unique symbol/aggregate-ID key and conflicting replay protection. The tool does not alter Railway, run migrations, start collectors, or place trades.

## Commands

Dry run:

```bash
python scripts/recover_aggregate_trade_gap.py \
  --sqlite-file ./var/market-test.db --symbol BTCUSDT \
  --first-missing-id 123456 --last-missing-id 123460
```

Explicit local apply (only after reviewing a successful dry-run report):

```bash
python scripts/recover_aggregate_trade_gap.py \
  --sqlite-file ./var/market-test.db --symbol BTCUSDT \
  --first-missing-id 123456 --last-missing-id 123460 --apply
```

Before repair, stop *all processes writing `aggregate_trade_records` for the symbol*, including live collectors, other recovery jobs, backfills and maintenance scripts; keep them stopped through the final audit. A concurrent writer can invalidate the precheck or race the apply operation. The local unique key is a final guard, not a substitute for writer coordination. Re-run the read-only audit after apply. Do not treat successful local repair as proof that all exchange history is present; the audit covers only the persisted min-to-max range. Never point this CLI at a production copy unless a separate data-handling and operational approval explicitly permits it.
