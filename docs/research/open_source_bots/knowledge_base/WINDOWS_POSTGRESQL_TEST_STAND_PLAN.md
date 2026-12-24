# Local Windows 10 + PostgreSQL test stand plan — 25 Dec 2026

**Status:** preparation only. No installation or configuration was performed.
**Host facts supplied earlier:** Windows 10 Pro x64; Intel Xeon 1650 (6 cores), 16 GB ECC RAM; a separate WD Blue SSD has its own already-installed and genuinely activated Windows 10 Pro x64 with about 200 GB free. The primary SSD containing personal data must not be used for this test stand.
**Project target:** PostgreSQL 16 major version, matching the current Compose image declaration (postgres:16-alpine).

## 1. Recommendation

For the first local PostgreSQL concurrency tests, prefer a **native PostgreSQL 16 Windows installation** over Docker Desktop/WSL. It is the lower-complexity route for a user who does not routinely administer Linux/container tooling, and it avoids enabling Hyper-V/WSL or consuming extra resources for a small database-only test.

EDB's development/testing guide lists Windows 10 build 16299 or later as a prerequisite. The PostgreSQL Windows installer page says the installers are tested on listed Windows Server versions and can generally be expected to run on comparable desktop Windows releases. The exact Windows build and current support/security-update status must be checked before installation.

Do not install PostgreSQL 19 or change the project's container image just because a newer major version exists. PostgreSQL 16 matches the current project's declared database major version and avoids introducing a version difference into concurrency tests.

## 2. Windows 10 security gate

Windows 10 Home/Pro reached normal end of support on **14 October 2025**. Microsoft states that eligible consumer devices enrolled in Extended Security Updates can receive updates through **12 October 2027**.

Before installing any development tools:
1. Check the exact Windows edition/version/build using Win+R → winver.
2. Check Windows Update to establish whether this PC is enrolled in the Windows 10 Consumer ESU program and is receiving current security updates.
3. If not enrolled, do not expose this PC or the test API to a LAN/public network, do not store exchange credentials or wallet material on it, and prioritize a supported OS/ESU path before any long-running internet-connected development environment.
4. This test stand is localhost-only and paper-data-only; it is not a production host.

## 3. Installation approach (not yet authorized/executed)

### Candidate
- PostgreSQL 16 Windows x64 interactive installer from the official PostgreSQL Windows download page (hosted by EDB).
- Install the PostgreSQL Server. pgAdmin is optional if a graphical DB view is helpful.
- Skip StackBuilder and all optional add-ons for the initial test.
- Verify the installer hash/signature against the official published information before running it.
- Use a unique strong local database-superuser password; do not reuse Windows, email or exchange passwords.

### Why not Docker Desktop first
- Docker Desktop currently requires Windows 10 Pro/Enterprise/Education 22H2 build 19045, WSL 2.1.5+ (for the WSL backend), hardware virtualization and at least 8 GB RAM.
- WSL2 requires a supported Windows build and a restart to enable/install. This is additional system configuration that is not needed for a PostgreSQL-only concurrency test.
- Windows 10 has passed normal support end-of-life, so Docker Desktop's current servicing support conditions must be checked rather than assumed.
- If native PostgreSQL 16 proves incompatible with the exact Windows build, stop and reassess. Do not silently switch to Docker/WSL without a separate approval.

## 4. Safe disk and service layout

- Use the WD Blue SSD as the dedicated test environment, booting into its existing Windows installation. Do not format it, repartition it, reinstall Windows, or overwrite its existing system. Keep the primary SSD containing personal data out of the workflow entirely.
- After booting into the WD Blue Windows installation, identify its actual system drive letter and confirm the disk model/serial in Disk Management before writing anything. Put the project, Python virtual environment, PostgreSQL binaries/data directory, test fixtures and local backups on the WD Blue only. Do not assume a drive letter.
- Place PostgreSQL data directory and test fixtures on the WD Blue SSD, keeping a reasonable free-space reserve. Do not place test data, caches or backups on the primary personal-data SSD.
- Use a separate test database and role, e.g. database portal_test and role portal_test_user. The application role must not be a PostgreSQL superuser.
- Keep PostgreSQL listening on localhost only. No inbound firewall rule and no LAN binding.
- Use a dedicated test port (5433) if another local PostgreSQL instance already uses 5432; otherwise use the project default only after checking for conflicts.
- Set the PostgreSQL Windows service to Manual startup so it runs only during test sessions. Stop it after the tests.
- Do not copy a live PostgreSQL data directory as a backup. Use pg_dump/pg_restore and verify the dump by listing and restoring it into a fresh test database.

## 5. Resource budget for the 16 GB desktop

Initial conservative profile:
- Keep PostgreSQL defaults for the first pass; do not tune shared_buffers to 25% of RAM because this is not a dedicated database server.
- Limit test runs to 1–2 worker processes. The concurrency tests themselves can open several database connections; that is intentional and bounded.
- Do not run full-market backfills, Parquet compaction, large replay jobs, model training or GPU workloads during the DB correctness pass.
- Start with a small synthetic dataset and short test windows. No full historical dataset is needed to validate row locking, idempotency and rollback.
- If the PC becomes sluggish, stop the test service and reduce concurrency; do not increase memory settings to chase speed.
- The GTX 1070 is not required for PostgreSQL or these tests.

## 6. Dependency/install gate before running project code

The security audit found that project dependency declarations are broad lower bounds and no lockfile was found at the checked root paths. Therefore:
1. Before installing project Python dependencies, generate and review a complete lockfile on an isolated research branch.
2. Pin all direct and transitive dependencies; record artifact hashes; check licenses and known vulnerabilities.
3. Use a fresh project virtual environment. Do not install into global/system Python.
4. Install only the dependencies needed for tests (API/database + dev/test extras), not every optional provider or bot framework.
5. No third-party trading engine, wallet gateway, strategy package or market-data vendor SDK is required for the initial PostgreSQL test.
6. Do not place API keys, Telegram tokens, exchange credentials or wallet secrets in the test environment.

## 7. Test sequence

### Phase A — database smoke checks
- Confirm server version, localhost connection, role/database separation and schema creation.
- Run migrations against portal_test only.
- Verify transaction commit/rollback, numeric precision, timezone-aware timestamps and unique constraints.
- Confirm the application cannot connect as a superuser.

### Phase B — paper-ledger PostgreSQL concurrency acceptance
Run deterministic integration tests using separate PostgreSQL connections and synchronized barriers:
1. Concurrent BUY 60 + BUY 60 with cash 100, different assets/keys — only one may commit.
2. Concurrent SELL 0.75 + SELL 0.75 from quantity 1 — only one may commit.
3. Concurrent BUYs for the same existing asset — correct quantity and average cost.
4. Concurrent BUYs for the same absent asset — no duplicate-position race.
5. Concurrent BUY/SELL for the same asset — final state equals a valid serial order.
6. Same event key + same payload — one effect, same event ID returned.
7. Same event key + different payload — one wins, other is rejected.
8. Injected failure after cash/position mutation but before event flush — all changes roll back.
9. Concurrent open of the same strategy portfolio — one portfolio and one initial-deposit event.
10. Reconciliation after each case — RECONCILED.
11. Risk authorization fingerprint mismatch at the persistence boundary — rejected before ledger mutation.
12. Concurrent idempotency collision — loser re-reads in a fresh transaction and returns the original ID only if canonical payloads match.

### Phase C — isolation and recovery
- Run migration upgrade on an empty test database.
- Restore a pg_dump into a fresh database and rerun a small read-only verification.
- Stop/restart the PostgreSQL Windows service and confirm the test DB remains intact.
- Verify test fixtures and temporary credentials are removed or rotated after the run.

## 8. Operational safety rules

- All endpoints and database connections are localhost-only.
- No live market collector, copy-trading collector, Hyperliquid collector, Telegram notifier or watchdog is started.
- No external market API is needed; use deterministic synthetic fixtures.
- No wallet, signer, transaction broadcast or CEX trading endpoint is configured.
- Never point tests at Railway, production or any database that contains real user/portfolio data.
- Never run destructive migration/reset/drop commands without first confirming the database name and environment.
- Keep test logs free of credentials and private portfolio details.
- Stop PostgreSQL after the session; keep verified backups outside the repository and outside GitHub.

## 9. Pre-install checklist

Installation should not begin until these are confirmed:
- [ ] Windows version/build is known.
- [ ] Windows ESU/security-update status is known.
- [ ] Active system disk and available free space are confirmed.
- [ ] WD Blue test SSD is positively identified as the active Windows system disk; primary personal-data SSD is positively excluded.
- [ ] No existing PostgreSQL service/port conflict.
- [ ] Dependency lockfile and install hashes are ready.
- [ ] A dedicated test-only database and local-only network configuration are prepared.
- [ ] User explicitly approves installation.

## 10. Official references

- PostgreSQL Windows installers: https://www.postgresql.org/download/windows/
- EDB development/test guide for Windows 10: https://www.enterprisedb.com/docs/dev-guides/deploy/windows/
- EDB Windows installation guide: https://www.enterprisedb.com/docs/supported-open-source/postgresql/installing/windows
- PostgreSQL resource consumption: https://www.postgresql.org/docs/18/runtime-config-resource.html
- PostgreSQL pg_ctl: https://www.postgresql.org/docs/current/app-pg-ctl.html
- Microsoft WSL Windows 10 prerequisites: https://learn.microsoft.com/windows/wsl/install-win10
- Docker Desktop Windows requirements: https://docs.docker.com/desktop/setup/install/windows-install/
- Microsoft Windows 10 Home/Pro lifecycle: https://learn.microsoft.com/en-us/lifecycle/products/windows-10-home-and-pro
- Microsoft Windows 10 end-of-support and ESU information: https://support.microsoft.com/en-us/windows/deployment/updates-lifecycle/windows-10-support-has-ended-on-october-14-2025

## 11. Limits

This is a plan only. No PostgreSQL, Python package, Docker Desktop, WSL feature or Windows service was installed or modified. No database was created, no tests were run, and no disk was accessed or modified. The plan must be adjusted after the exact Windows build, ESU status and active disk/free space are confirmed.
