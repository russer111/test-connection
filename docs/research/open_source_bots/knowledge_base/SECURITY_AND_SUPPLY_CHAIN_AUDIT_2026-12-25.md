# Security and software-supply-chain audit — 25 Dec 2026

**Status:** source-level review; research only. No packages installed, no code executed, no production changes.
**Reviewed ref:** `research/knowledge-base-expansion`, HEAD known at start of review: `c9d11e0ca9505da5e92b3078eebcb86c2479d581`.
**Purpose:** identify security and reproducibility controls required before any external package, bot framework, container image or local test stand is introduced.

This is an engineering review, not legal advice or a penetration test. Findings are limited to the exact files and paths below.

## 1. Current project dependency and container findings

| Severity / priority | Evidence | Finding | Required disposition |
|---|---|---|---|
| P1 — reproducibility / supply chain | `pyproject.toml`, blob `0a9f0349f6a954afb0aa213e46ba6181ac5df3f2` | Runtime dependencies use broad lower bounds (for example `pydantic>=2.7`, `httpx>=0.27`, `sqlalchemy[asyncio]>=2.0`); the inspected root did not contain `uv.lock`, `poetry.lock`, `Pipfile.lock`, `requirements.lock`, or requirements files. | Before production or repeatable test builds, choose one resolver and commit its complete lockfile. Pin exact transitive versions and hashes; define a controlled update cadence. |
| P1 — reproducibility / supply chain | `Dockerfile`, blob `b9c1cf28285a365f0fb874331e26f90856bc0ee9` | Base image is mutable tag `python:3.11-slim`; build resolves current dependency versions using `pip install --no-cache-dir ".[api]"` without lock or hashes. | Pin base image by digest (while documenting update process); install from a committed lock with hash verification. Prefer reviewed wheels where practical; build native dependencies in a controlled pipeline. |
| P1 — host exposure | `docker-compose.yml`, blob `8ac755a3c6c2ebd282b54380403169fa1a132a65` | API port is published as `8000:8000`, which normally binds on all host interfaces unless restricted by host firewall/runtime configuration. | For local testing bind to `127.0.0.1:8000:8000`; for remote deployment expose only through an authenticated TLS reverse proxy/firewall. Do not assume Docker's default publish is localhost-only. |
| P1 — public information surface | `src/bot/api.py`, blob `1d385c73add72707f67b3d5395b858b1d28238a4` | Public read-only routes include system status, market data and protection reports. Admin routes use `require_admin_token`; it rejects missing/short configured secrets (less than 32 chars) and compares token hashes with `hmac.compare_digest`. The admin guard is not applied globally to all routes. | Keep intended public market endpoints deliberately allowlisted. Review every public field, especially collector `last_error`, heartbeats, service configuration and internal status. Add rate limits and request budgets before public exposure. Keep admin routes separately protected. |
| P2 — container build context | `.gitignore`, blob `691d39017a45854ee1d140261f941c4d81397e9a`; `.dockerignore` was not found at the reviewed ref | `.gitignore` excludes `.env` and local DBs, but Git ignore rules do not exclude files from Docker build context. The Dockerfile currently uses explicit COPY paths, so the reviewed file does not show secrets copied into the final image; however the full build context may still be sent to the builder. | Add and verify a restrictive `.dockerignore` before using remote builders or CI. Exclude secrets, local databases, caches, Git history, backups and generated artifacts. |
| P2 — image provenance | `docker-compose.yml` blob above | Database image uses mutable `postgres:16-alpine` tag rather than immutable digest. | Pin the reviewed image digest for reproducible environments; update deliberately and rerun migration/restore tests. |

### API authentication boundary observed

The inspected API defines `require_admin_token` around lines 1933–1956. It requires a configured token of at least 32 characters and a matching Bearer value. The following administrative route families attach this dependency. The public status/market/protection routes inspected earlier do not attach it. This is consistent with a public read-only data portal plus private administration, but it means public response minimization and abuse controls are part of the security boundary, not optional polish.

The code review did not prove an exploitable information leak. It identified fields that deserve explicit disclosure review before deployment.

### Configuration / secret handling

- Compose passes database credentials and optional Telegram/admin secrets through environment variables. This is preferable to committing them, but environment variables can be visible to privileged host users, process inspection, crash dumps or deployment diagnostics. Use the host's secret facility where available and restrict operator access.
- The database service has no host-published port in the inspected Compose file; it is reachable on the Compose network. Preserve that property.
- No wallet signing key or seed phrase should ever enter the analytics API, collector, strategy process, logs, database or AI context.
- Keep CEX credentials out of the platform entirely while CEX use remains read-only. For any future DEX signer, isolate it behind a narrow, authenticated signing boundary with allowlisted transaction intents and independent policy checks.

## 2. Security patterns for external components

### Hummingbot / Gateway

- Hummingbot's official documentation describes its codebase as Apache-2.0 or MIT across its component repositories; the exact repository and dependency license must still be checked at the pinned revision.
- Gateway's own security guidance states that it holds wallet private keys and exposes fund-moving endpoints; treat it as a hot-wallet boundary. It recommends loopback/private-network exposure, strong passphrase, separate passphrase backup, and keeping keys out of bot/agent context.
- Decision: Hummingbot may remain a source of architecture and test-design ideas. Gateway is **not approved** for the current read-only/paper platform and must not be colocated with a public API. Reconsider only as a separate future DEX execution subsystem after a dedicated threat model and explicit authorization.

### NautilusTrader

- Current official repository documentation identifies LGPL-3.0 and notes an additional MPL-2.0 component in builds with the optional HyperSync feature.
- Its published security controls are a useful benchmark: dependency lockfiles/checksums, dependency provenance auditing, license allow-listing, secret scanning, workflow auditing, protected branches, signed commits, CodeQL, dependency audits, and artifact provenance/attestations.
- Decision: strong architecture and supply-chain reference; no code copied. If ever adopted as a library, check exact source/build features, LGPL obligations, optional MPL components and transitive licenses for the actual distribution model.

### Freqtrade

- The inspected project metadata identifies `GPL-3.0-only`; the repository LICENSE is GPL version 3.
- Decision: design and behavior reference only for now. Do not copy or link its implementation into a proprietary distributed product without a specific GPL compatibility and distribution review. GPL obligations depend on what is conveyed/distributed and how components form a combined work; hosted use alone should not be casually described as automatically triggering AGPL-style network source obligations. This requires legal review before reuse.

### General dependency selection

- Apache-2.0/MIT/BSD components are usually easier candidates for commercial integration, but still require notices, license texts, patent/attribution review where applicable, and inspection of all transitive dependencies.
- LGPL is not a blanket prohibition, but linking, modification, relinking and distribution requirements must be handled correctly.
- GPL/AGPL, Commons Clause and custom/proprietary terms remain blocked from code reuse until a documented compatibility decision.
- Repository badges and README statements are not enough. Inspect exact LICENSE files, file-level notices, vendored code, submodules, model/data licenses and transitive dependencies at the exact pinned revision.

## 3. Required baseline before package installation or external code execution

1. **Immutable provenance:** record repository URL, exact commit SHA, release/tag, file blob SHAs, package version, wheel/source hash and license identifier.
2. **Lock dependencies:** one committed lockfile for direct and transitive Python dependencies; hashes for downloaded artifacts; no unconstrained floating production installs.
3. **Build provenance:** pin container images by digest; use minimal images; separate build and runtime stages where useful; produce an SBOM and retain build metadata.
4. **CI hardening:** pin third-party GitHub Actions to full commit SHAs or use the GitHub workflow dependency lockfile; grant minimum token permissions; avoid exposing secrets to untrusted PRs; use protected environments for release.
5. **Vulnerability and license gates:** review dependency changes for vulnerabilities and license policy; scan Python/Rust/container dependencies; document exceptions with expiry.
6. **Secrets:** no secrets in source, test fixtures, logs, Docker layers or research artifacts. Use dedicated low-privilege credentials only when a controlled test truly needs them.
7. **Network isolation:** run untrusted code in a disposable environment without wallet, production DB, personal files or unrestricted egress. Mock external providers by default.
8. **SSRF defense:** any feature that fetches user-supplied URLs must use exact hostname allowlists, validate resolved IPv4/IPv6 destinations, prevent DNS rebinding/redirect bypass, and apply the same policy to retries/fallbacks. Prefer provider IDs over arbitrary URLs.
9. **Deserialization:** accept strict schemas and bounded payload sizes; do not deserialize untrusted pickle/native object formats; prohibit dynamic `eval`/shell construction for strategy formulas or user content.
10. **Resource limits:** bounded concurrency, request timeouts, retry budgets, queue/cache sizes, response sizes, retention and disk usage. Rate-limit public endpoints.
11. **Auditability:** redact secrets and sensitive portfolio fields; retain append-only audit events for configuration, admin actions and any future signing requests.
12. **Fail closed:** missing auth, stale data, invalid signatures/checksums, dependency integrity failure or unknown transaction state must block the protected operation.

## 4. Recommended controls for this repository (not yet implemented)

| Order | Control | Why | State |
|---|---|---|---|
| 1 | Add a committed dependency lock with hashes and a repeatable install command | Prevent dependency drift and unreviewed transitive upgrades | Proposed; no file changed |
| 2 | Pin Python/PostgreSQL container images by digest | Reproducible test and deployment images | Proposed |
| 3 | Add restrictive `.dockerignore` | Keep secrets, databases and local artifacts out of build context | Proposed |
| 4 | Bind local Compose API to loopback by default | Reduce accidental LAN exposure during local tests | Proposed |
| 5 | Audit public API response fields and add rate limiting | Prevent status leakage and resource abuse | Proposed |
| 6 | Add dependency/license/vulnerability checks to CI | Catch supply-chain changes before merge | Proposed; do not assume GitHub Advanced Security features are available |
| 7 | Pin GitHub Actions and set minimal workflow permissions | Protect build pipeline | Proposed; workflow files were not found at the inspected root paths |
| 8 | Produce SBOM and verify artifact provenance for release images | Track what was built and from which reviewed commit | Proposed |

## 5. Evidence and limits

### Project files inspected
- `pyproject.toml` — blob `0a9f0349f6a954afb0aa213e46ba6181ac5df3f2`.
- `Dockerfile` — blob `b9c1cf28285a365f0fb874331e26f90856bc0ee9`.
- `docker-compose.yml` — blob `8ac755a3c6c2ebd282b54380403169fa1a132a65`.
- `.gitignore` — blob `691d39017a45854ee1d140261f941c4d81397e9a`.
- `src/bot/api.py` — blob `1d385c73add72707f67b3d5395b858b1d28238a4`; inspected public status/data routes and admin token dependency.
- The following root paths were not found at the reviewed ref: `uv.lock`, `poetry.lock`, `Pipfile.lock`, `requirements.lock`, `requirements.txt`, `requirements-dev.txt`, `.dockerignore`, `.github/workflows/ci.yml`, `.github/workflows/tests.yml`, `.github/dependabot.yml`. This is a path-level observation, not a claim that no workflow exists anywhere in the repository.

### Upstream references
- NautilusTrader security and release controls: https://github.com/nautechsystems/nautilus_trader/blob/develop/README.md and https://nautilustrader.io/docs/latest/developer_guide/security/
- Hummingbot official documentation and Gateway security: https://hummingbot.org/docs/ and https://github.com/hummingbot/gateway
- Freqtrade license metadata and LICENSE: https://github.com/freqtrade/freqtrade/blob/develop/pyproject.toml and https://github.com/freqtrade/freqtrade/blob/develop/LICENSE
- OWASP Secrets Management: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet
- OWASP SSRF Prevention: https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html
- OWASP Deserialization: https://cheatsheetseries.owasp.org/cheatsheets/Deserialization_Cheat_Sheet
- pip secure installs / hashes: https://pip.pypa.io/en/stable/topics/secure-installs/
- GitHub workflow dependency lockfiles and secure use: https://docs.github.com/en/actions/concepts/security/workflow-dependency-lockfiles and https://docs.github.com/en/actions/reference/security/secure-use
- GitHub dependency review: https://docs.github.com/en/code-security/concepts/supply-chain-security/dependency-review
- GitHub artifact attestations: https://docs.github.com/en/actions/concepts/security/artifact-attestations

### Limits
- No dependency resolver was run and no transitive dependency inventory/SBOM was generated.
- No container image was built or scanned.
- No package was installed or executed.
- No penetration test, network scan, dynamic analysis or credential scan was run.
- No upstream source was copied into the project.
- No production source, schema, CI workflow, Railway project, wallet, exchange account or live execution path was changed.
- These are source-level findings and recommendations, not proof of exploitability or a complete security certification.
