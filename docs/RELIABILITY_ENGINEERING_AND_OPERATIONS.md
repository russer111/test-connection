# Reliability Engineering & Operations Plan

**Status:** mandatory engineering workstream; targets are proposals until measured in a deployed environment.
**Date:** 2026-12-17

## 1. Reliability objective

The platform must prefer an explicit degraded/paused state over silently presenting stale, incomplete or contradictory information as healthy. Availability is not the same as correctness: a fast response containing bad market data is a failure.

The initial release is read-only and paper-only. No uptime, capital-protection or loss-prevention guarantee is made.

## 2. Failure domains and required behaviour

| Failure | Required behaviour |
|---|---|
| One market-data provider unavailable | Mark that source degraded; retain last-known data only with its original timestamp and stale flag; do not silently substitute another market or quote |
| Data too old, missing or contradictory | Fail closed for dependent signals; suppress green/normal state; raise data-quality alert |
| Database unavailable/full/corrupt | Mark persistence unhealthy; stop claiming observations were stored; bound retries; alert; do not discard errors |
| Collector crashes or stalls | Independent watchdog/heartbeat detects missed cycles; restart with bounded backoff; expose last successful collection time |
| API process restarts | Reconnect cleanly; readiness remains false until required dependencies are checked |
| Telegram outage | Queue/retry notifications; monitoring and risk evaluation continue; portal retains alert history |
| News/AI subsystem fails | Deterministic risk controls continue independently; AI cannot clear or override a risk state |
| Host/region loss | Restore from independent encrypted backups and redeploy from versioned source/configuration |
| Bad release or migration | Roll back application release where safe; forward-fix or restore only under documented database recovery procedure |

## 3. Safety architecture

- Separate liveness from readiness. Liveness answers whether a process is running; readiness verifies required dependencies and schema compatibility.
- Expose provider status, last success, observed timestamp, ingestion lag, error class and stale age.
- Use bounded timeouts, retries with exponential backoff and jitter, circuit breakers and per-provider rate limits.
- Validate schema, ranges, timestamps, sequence continuity and cross-source disagreement before data is trusted.
- Preserve raw/source provenance and normalized observations so incidents can be reconstructed.
- Make collector jobs idempotent; use unique constraints, checkpoints and safe replay.
- Keep critical risk evaluation deterministic and independent of LLM, news ranking, frontend and Telegram.
- Risk controls must fail closed on missing critical inputs. Pause/kill switch must work locally without external notification services.
- Never promise a pause can exit an illiquid, halted or inaccessible market.

## 4. Database and change safety

- Introduce Alembic migrations before evolving production schema; do not rely on create_all as a production migration mechanism.
- Apply migrations as a single controlled deployment step, not concurrently from every API/worker replica.
- Use expand/contract migrations for changes that must coexist with old and new application versions.
- Add database connection checks, pool limits, statement timeouts and disk/connection monitoring.
- Test migrations against both a clean database and a copy of the previous schema with representative data.
- Keep schema version and application version visible in system status.

## 5. Backup and disaster recovery

- PostgreSQL backups must be encrypted before leaving the host and stored outside the production host/account.
- Maintain at least one independent private mirror/archive separate from GitHub. GitLab mirror is pending repository details from the user.
- Define retention generations (daily/weekly/monthly) and protect backup credentials separately.
- Back up database plus essential configuration metadata; never back up plaintext secrets, wallet seed phrases or private keys.
- Verify backup integrity automatically; a successful backup command alone is not proof of recoverability.
- Perform scheduled restore drills into an isolated environment and compare row counts, time ranges, checksums and application-level queries.
- Establish measured RPO/RTO before public launch. Until then, publish neither as a commitment.

## 6. Observability and incident response

Minimum telemetry:
- API liveness/readiness and latency/error rate.
- Database connectivity, query failures, storage capacity and backup age.
- Collector heartbeat, per-source success/failure, last successful timestamp and ingestion lag.
- Candle/pool gaps, stale-data counts and provider disagreement.
- Notification queue age and delivery failures.
- Risk-state transitions, pause/kill-switch events and audit-log integrity.

Critical alerts should use at least two independent channels when feasible. An alert delivery failure must itself be visible. Logs must be structured, timestamped, privacy-minimised and must never contain credentials.

Every incident gets a timeline, impact assessment, root cause, corrective actions, regression test and documented recovery. Releases should be versioned, staged, health-checked and reversible.

## 7. Proposed service objectives (not yet achieved)

Set targets only after baseline measurement. Initial beta candidates:
- Monthly API availability objective: 99.5%, excluding announced maintenance.
- Critical collector freshness: define per source/endpoint; initial BTC one-minute collector target under 3 minutes under normal provider conditions.
- Critical-risk alert delivery: target under 60 seconds after validated event detection, with provider latency explicitly excluded and measured.
- Backup: daily encrypted backup plus periodic restore drill; final RPO/RTO set after measured restore tests.
- No silent data gaps: every gap/stale interval must be detectable and visible.

These are engineering targets, not current service guarantees. A hosted production environment and monitoring are not yet deployed.

## 8. Required release gates

1. **Foundation:** Alembic migrations, dependency-aware readiness, deterministic startup/shutdown, no concurrent schema creation races.
2. **Data reliability:** provider timeouts/retries/circuit breakers, freshness and gap detection, replay/idempotency tests.
3. **Recovery:** encrypted off-host backups, documented restore, successful isolated restore drill.
4. **Operations:** external uptime monitoring, collector watchdog, alert routing, incident runbook and release rollback.
5. **Capital protection:** fault-injection tests for stale/conflicting data, DB/provider outages, volatility, depeg, protocol incident and chain halt; kill switch independent from AI/news/Telegram.
6. **Beta:** security review, measured SLOs, load tests, recovery evidence and support process.
7. **Production:** independent security assessment, legal review, costed capacity plan and operational ownership.

## 9. Current verified state (2026-12-17)

- GitHub Actions run 50064091967 completed successfully.
- The workflow passed SQLite and PostgreSQL test suites, Ruff lint, Docker Compose configuration validation, and a full Compose build/start smoke test including HTTP /health and /v1/system/status checks.
- Earlier run 50063829953 recorded 15 passed tests (1 warning), PostgreSQL 16 persistence integration, Ruff success and Docker image build.
- The repository contains PostgreSQL-backed Compose configuration and a separate read-only collector.

Not yet verified: production hosting, real external provider connectivity from a deployed host, Alembic migrations, dependency-aware readiness, encrypted off-host backup/restore, external monitoring, multi-host failover, load/security testing, or any production SLO. A passing CI smoke test is not a disaster-recovery or production-availability test.

## 10. Operating rule

When critical dependencies or data quality are uncertain, the system must visibly degrade and block dependent automated decisions. It must not hide uncertainty to preserve an appearance of uptime.

## 11. Implemented reliability foundation (2026-12-17)

The following controls are now present in the repository:
- Alembic async migration environment and an explicit initial migration for BTC candles and THORChain pool snapshots.
- Docker Compose runs one migration job to completion before API and collector start. Production PostgreSQL startup no longer runs concurrent metadata.create_all calls.
- SQLite create_all remains limited to local/test convenience; PostgreSQL schema initialization is migration-controlled.
- /health is process liveness. /ready checks a real database connection and required tables and returns 503 when unavailable.
- /v1/system/status reports storage ready/degraded based on an actual dependency check.
- PostgreSQL integration tests apply the Alembic migration and then exercise persisted data.
- Encrypted off-site PostgreSQL backup and explicit-confirmation restore scripts are versioned, with a recovery runbook. CI checks their shell syntax.

GitHub Actions run 50067422019 passed: 15 tests (1 warning), Ruff, Compose configuration, PostgreSQL migration service, and complete Compose startup smoke tests for API and collector. /health and /ready succeeded and system status reported storage ready.

Important: backup scripts are not yet proven against a real cloud remote, and no isolated restore drill has been completed. No production host, uptime monitor, off-site remote or measured RPO/RTO exists yet.
## 12. Collector heartbeat, source retries and data quality (2026-12-17)

Additional controls now implemented:
- The collector records startup and recurring heartbeat rows in service_heartbeats, including status, last successful cycle and a bounded last-error field.
- System status exposes collector state, last heartbeat, heartbeat age, last successful collection and last error. Heartbeats older than 180 seconds are labelled stale; an absent heartbeat is unknown, not healthy.
- The collector records per-source outcomes. A provider/network/persistence error produces degraded status rather than silently reporting a successful cycle.
- Binance and THORChain public clients retry bounded transient transport errors, HTTP 429 and server errors with exponential delay/jitter and Retry-After support.
- BTC candle API responses expose data-quality status, observation age, maximum permitted age and detected missing candle buckets. Cached fallback is explicitly stale.
- Automated tests cover provider retry, stale candles and candle-gap detection.

GitHub Actions run 50070634559 passed: **20 tests passed, 1 warning**, Ruff passed, shell-script syntax passed, encrypted backup/restore passed, Compose configuration passed, and the complete PostgreSQL/migration/API/collector startup smoke test passed.

## 13. Backup and restore evidence

GitHub Actions run 50070504852 passed the encrypted backup and isolated restore workflow using an ephemeral PostgreSQL 16 database, age-generated encryption keys and a local rclone filesystem destination. It created a custom-format dump, encrypted it, copied and checksum-verified the encrypted file, restored it into a separate database, and verified restored candle rows and Alembic revision. This validates the scripts end-to-end in CI; it is not a production cloud backup or hosted disaster-recovery drill.

Still outstanding: configure a real independent off-site provider, run a scheduled backup on a production-like host, restore from the off-site copy in an isolated environment, measure restore duration/data loss, and establish RPO/RTO. External monitoring and alert routing for stale heartbeats are also not deployed.