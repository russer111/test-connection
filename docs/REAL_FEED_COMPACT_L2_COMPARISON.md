# Real-feed compact L2 storage comparison

Status: isolated offline experiment only. No collector, production database, Railway service, failover policy, or trading execution was changed.

## Source data

- GitHub Actions soak run: `51637677458`
- Artifact: `public-feed-soak-51637677458` (artifact ID `17790149081`)
- Artifact SHA-256 digest reported by GitHub: `9522a389b3a4d459c8b3788b00418d9201e3c7eb8934c906c0ae5aa5ef572ed7`
- 15-minute disposable SQLite capture: 277,147,648 bytes.
- Persisted L2 rows: Coinbase `14,853`; Kraken `137,565`; total `152,418`.

## Method

The archived database contained persisted bounded book observations and raw-payload hashes, but not the original raw WebSocket message bodies. Therefore this experiment did **not** reconstruct the original exchange messages.

For each provider, a compact delta was derived by comparing each persisted top-10-per-side book with the preceding persisted book. Exact decimal strings were preserved. Each derived delta was applied to the preceding state and compared with the next persisted state.

Two disposable SQLite tables were populated with the same row identity/metadata columns and the same composite primary key:

- legacy table payload: full persisted bids and asks on every observation;
- compact table payload: event type, initial snapshot or derived delta, and Kraken checksum where present.

The comparison uses equal row counts and a shared schema for the metadata columns. It is a controlled representation-size experiment, not a production ORM migration benchmark.

## Results

### 15-minute capture

| Provider | Rows | Full payload bytes | Compact payload bytes | Payload reduction |
|---|---:|---:|---:|---:|
| Coinbase | 14,853 | 8,005,840 | 6,537,779 | 18.34% |
| Kraken | 137,565 | 71,396,404 | 22,871,877 | 67.96% |

Across both providers, isolated SQLite table sizes were:

- Full repeated-book table: 156,471,296 bytes (about 149.15 MiB).
- Compact derived-delta table: 83,628,032 bytes (about 79.75 MiB).
- Reduction: **46.55%**, approximately 69.47 MiB saved in this comparison.

### 4-minute capture

- Full repeated-book table: 25,382,912 bytes.
- Compact derived-delta table: 13,520,896 bytes.
- Reduction: **46.73%**.

## Integrity checks performed

- Every derived delta replayed to exactly the next persisted bounded book snapshot.
- Kraken CRC32 was independently recomputed from each stored top-10 book and matched the stored checksum for all 137,565 rows in the 15-minute capture and all 20,712 rows in the 4-minute capture.
- Decimal values were compared as exact strings; no float arithmetic was used for book quantities.

## Important limitations

1. These are **derived deltas between stored snapshots**, not the original incoming WebSocket deltas. The archive retained raw payload hashes, not the original raw message bodies.
2. Since the stored books are bounded to top 10 levels, this test proves parity only for the persisted top-10 view. It cannot prove that changes outside that view were captured.
3. Kraken's checksum validates the stored top-10 book view. It does not by itself prove that the historical raw event stream is complete.
4. Coinbase's public `level2_batch` channel has no native sequence in this evidence and may not guarantee delivery. This experiment does not remove that limitation.
5. The comparison schema is deliberately simplified and does not include every production index, ORM field, checkpoint, retention, or write-amplification cost. The measured percentage must not be treated as a production guarantee.
6. The earlier 86.62% synthetic result is not representative of these real-feed-derived snapshots. The real-feed-derived result is about 46.55% on the isolated comparison schema.

## Decision

The compact representation is promising enough to continue investigating, but it is **not approved for production storage or failover**. Next work should:

- build a production-like SQLite/PostgreSQL benchmark with actual ORM columns and indexes;
- capture original raw deltas (or another independently verifiable source representation) in a disposable shadow path;
- run codec replay and provider-specific integrity checks against those original deltas;
- compare write volume, database growth, replay latency, and recovery behavior;
- preserve the existing full evidence path until parity and recovery tests pass.

No existing evidence was deleted or rewritten.
