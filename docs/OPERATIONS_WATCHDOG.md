# Watchdog and operational alerts

## What is monitored

The watchdog is a separate Python process (`python -m bot.watchdog`) that polls the API independently of the market collector:
- `/ready`: API/database/schema readiness. A non-200 response is a fault.
- `/v1/system/status`: storage state, collector heartbeat, and freshness of the latest stored BTC 1-minute candle and THORChain pool snapshot. Both feeds are marked `unknown` until a first observation exists and `stale` when older than 180 seconds.
- Collector status must be exactly `healthy`. `unknown`, `starting`, `degraded`, `stale`, and missing status are treated as faults.
- A heartbeat older than 180 seconds is considered stale by the API; the watchdog also checks the returned age.

The watchdog sends one Telegram alert for a new fault signature and a recovery notice when all monitored checks return to healthy. Repeated identical faults do not create a message every polling cycle. Alert delivery errors are logged without printing the Telegram bot token.

## Configuration

Set these values in the deployment environment or `.env`:

| Variable | Default | Purpose |
| --- | --- | --- |
| `WATCHDOG_API_BASE_URL` | `http://127.0.0.1:8000` | API URL reachable from watchdog |
| `WATCHDOG_INTERVAL_SECONDS` | `30` | Poll interval; minimum 10 seconds |
| `TELEGRAM_BOT_TOKEN` | empty | Telegram bot token |
| `TELEGRAM_CHAT_ID` | empty | Destination chat ID |

In Docker Compose the watchdog uses `http://api:8000` and waits for API health. Configure both Telegram values to enable delivery. If they are absent, health checks still run and issues are written to the watchdog logs.

## Run and inspect

```bash
docker compose up --build -d
docker compose ps
docker compose logs -f watchdog
curl http://localhost:8000/ready
curl http://localhost:8000/v1/system/status
```

## Important limits

This watchdog is a separate process/container, not an external monitoring provider. It can detect API failure while its own host and network remain operational, but it cannot report total host failure, power loss, loss of internet connectivity, or Telegram outage. A production deployment must add a second monitor from a different host/provider (for example an uptime probe with an independent notification channel), alert on watchdog silence, and test that failure path.

The watchdog does not restart a hung collector or make capital-protection decisions. It reports operational faults only. A stale/degraded collector must be investigated; the user must not interpret a green API liveness check as proof that market data are safe for trading. Live execution remains disabled.


## Telegram delivery retry behavior

The shared Telegram notifier returns a boolean delivery result. In Docker Compose the watchdog writes fault/recovery transitions to the shared PostgreSQL `notification_outbox` before attempting Telegram delivery. Events remain pending while credentials are absent; when credentials later become available, the watchdog delivers them in order. Transient failures use bounded exponential retry backoff. A leased `sending` event becomes claimable again after a process crash, so delivery is at-least-once: a crash after Telegram accepts a message but before the database records success can cause a duplicate. The watchdog prunes only `sent` events older than 90 days once daily; pending and sending events are never removed by retention. The database stores message text and operational fault descriptions, never the Telegram token or chat ID.

The watchdog starts independently of the API and database so it can still detect startup failures. If PostgreSQL is unavailable, durable state cannot be written; the watchdog falls back to process-local delivery and logs the storage failure. That fallback is best-effort and may duplicate an alert after database recovery. The news collector similarly marks `alerted_at` only after a confirmed Telegram response.

Verified with GitHub Actions run `50076636600`: 63 tests passed (1 warning), Ruff, Node syntax, encrypted backup/restore and full Compose smoke-test passed.


### Administrative outbox inspection

When a strong `ADMIN_API_TOKEN` is provisioned, operators can inspect `GET /v1/admin/notifications/outbox` with an optional `status=all|pending|sending|sent` filter and `limit=1..100`. The endpoint returns queue counts, oldest pending/sending timestamps, attempts, leases, retry times and generic error codes. It deliberately omits message bodies, fault signatures, bot tokens and chat IDs, and marks responses private/no-store. It remains disabled with the other admin endpoints until a secret of at least 32 characters is configured.
