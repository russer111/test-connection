# Coinbase Exchange / Kraken Spot public-feed soak runbook

## Purpose and boundary

`bot.public_feed_soak` is a manually invoked, read-only qualification runner for the
Coinbase Exchange and Kraken Spot v2 public WebSocket collectors. It does not start
the portal, API, strategy engine, venue selector, or any order-routing component.

Each run creates a uniquely named directory beneath the required output directory,
with a new SQLite database (`evidence.sqlite3`) and append-only JSONL telemetry
(`telemetry.jsonl`). The runner passes that explicit SQLite URL directly to
`MarketStore`; it does not read or use `DATABASE_URL`. It never uses the Railway
database, production volumes, exchange credentials, or account endpoints.

Evidence remains venue-local and is counted separately by provider ID. Coinbase
`BTC-USD` and Kraken `BTC/USD` represent the same requested BTC/USD market; no
quote-currency substitution or cross-venue book/trade merging is performed.

For this disposable soak only, both adapters persist the top 10 book levels to
bound SQLite growth while retaining the full received event/hash/checksum validation
path. Coinbase and Kraken production collector defaults are unchanged. Kraken's
native CRC32 checksum is defined over the top 10 levels on each side, so depth 10
retains the complete checksum input. Coinbase's local evidence digest continues to
cover each received L2 message; its persisted normalized book is a top-10 view.

At the end of a gated run, Coinbase is stopped gracefully: the runner asks the
transport to finish only after a native heartbeat confirms the latest persisted
match cursor. It does not treat an unconfirmed final trade as healthy. Repeated
trade callbacks do not cause health-state flapping; Coinbase health transitions
are driven by heartbeat cursor confirmation and transport errors.

## Prerequisites

Install the project and API dependencies in an isolated Python environment:

```bash
python -m pip install -e ".[api,dev]"
```

## Staged execution

The repository's dedicated GitHub Actions workflow first runs a 4-minute BTC/USD
preflight. It starts the 15-minute soak only when both venues end the preflight healthy
and each has persisted book and trade evidence; Coinbase must also persist heartbeat
checkpoints. If the gate fails, the workflow stops after four minutes and uploads the
diagnostic artifacts. Longer stages remain manual decisions.


Start with a 4-minute preflight (the automated workflow enforces the same evidence gate):

```bash
python -m bot.public_feed_soak --output-dir ./soak-results --market BTC:USD --duration-seconds 240 --sample-interval-seconds 10 --require-both-healthy
```

Only after the 4-minute preflight passes, run the 15-minute soak:

```bash
python -m bot.public_feed_soak --output-dir ./soak-results --market BTC:USD --duration-seconds 900 --require-both-healthy
```

The extended 12–24 hour stage is a separate decision after the shorter stages pass.
The runner accepts durations from 60 seconds to 24 hours and samples telemetry
every 5–300 seconds (default 15 seconds). It aborts fail-closed if either collector
task exits unexpectedly.

## Artifacts and review

Each run directory contains:

- `evidence.sqlite3`: disposable, run-specific persisted evidence.
- `telemetry.jsonl`: periodic provider-separated L2/trade row counts, Coinbase
  heartbeat checkpoint count, latest service heartbeat states, SQLite page allocation,
  database file size, and timestamps.
- `health-events.jsonl`: every collector starting/healthy/degraded transition, with
  provider, exact market, timestamp, and non-secret diagnostic detail. This makes
  reconnects and degraded periods reviewable even between periodic samples.

Review connection uptime, healthy/degraded transitions, reconnect behavior,
freshness, Coinbase heartbeat cursor confirmations/gaps, Kraken checksum and
snapshot-chain failures, persistence errors, and storage growth. A collector
remaining alive is not itself proof of a healthy feed; inspect the health and
evidence records throughout the window.

The output directory is intentionally retained for manual inspection. Remove
individual run directories only after preserving any evidence needed for review.

## Rollout gate

A clean 15-minute, 2-hour, or 12–24 hour run is evidence for the next review stage
only. It does not enable Coinbase/Kraken failover, activate shared collector flags,
authorize Railway deployment, or permit trading. Both provider quality policies
must remain disabled until a separate reviewed decision.


Workflow registration trigger: this isolated branch update registers and runs the dedicated 15-minute BTC/USD public-feed soak workflow. It uses only ephemeral GitHub-hosted runner storage and public Coinbase/Kraken WebSocket endpoints.
