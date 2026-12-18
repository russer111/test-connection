# Third-party software security and performance intake policy

**Status:** mandatory project-wide engineering rule.
**Scope:** every third-party component, without exception, before first use and after material updates.

## 1. Mandatory admission gate

No external bot, trading engine, strategy, plugin, connector, SDK, library, package, container image, binary, GitHub Action, deployment template, data feed, or copied code may be integrated, executed in a development or production runtime, or granted access to project data until it passes a documented review. Popularity, official publisher status, high star count, signed releases, or clean automated scans are not sufficient by themselves.

This applies to direct and transitive dependencies, optional modules, install/build scripts, CI actions, container base images, strategy downloads, and updates.

## 2. Source and provenance

- Identify canonical upstream owner and repository; reject lookalike or unofficial forks unless explicitly reviewed.
- Pin immutable release tag plus commit SHA; pin container images by digest.
- Compare release artifacts with source where feasible; verify signatures/provenance and reproducible builds when provided.
- Record source URL, version, commit/digest, retrieval date, maintainer activity, release history and known advisories.
- Review all changes on upgrade; never auto-follow mutable branches or floating image tags.

## 3. Security review

Inspect source and build/install scripts for:
- secret, wallet, credential, environment, filesystem, browser or personal-data access and exfiltration;
- unexpected outbound destinations, telemetry, DNS/HTTP callbacks, tunnelling or proxy behavior;
- dynamic code execution, obfuscation, shell/subprocess use, unsafe deserialization, eval/exec, native extensions and privilege escalation;
- authentication, authorization, API exposure, injection, path traversal, SSRF, unsafe defaults and insecure transport;
- persistence, scheduled tasks, hidden services, miners, destructive operations or attempts to disable logging/security controls;
- compromised dependencies, typosquatting, dependency confusion and vulnerable versions.

Run static analysis, secret scanning, dependency vulnerability scanning, license checks and SBOM generation. Automated tools support but do not replace manual review. Unresolved critical/high findings block admission.

## 4. Performance and reliability review

Measure CPU, memory, disk, network, startup time, latency, request rate and background task count under representative load. Inspect unbounded queues, busy loops, excessive polling, duplicate feeds, memory leaks, synchronous blocking in async paths, retry storms and oversized dependency footprints. Remove optional modules and features that do not serve an approved use case. Set explicit CPU, memory, PID, disk and network limits.

## 5. Isolation and least privilege

- Run untrusted components in separate non-root containers or equivalent sandboxes.
- No Docker socket, host filesystem, main application secrets, GitHub credentials, wallet keys or production database mounts.
- Read-only filesystem where practical; drop capabilities; use seccomp/AppArmor where available.
- Restrict outbound access to documented allowlisted endpoints; deny by default where practical.
- Keep engine APIs private behind authenticated platform gateways.
- Use synthetic data and virtual balances during review. No exchange keys or wallet signing material are permitted in initial evaluation.
- The platform Risk Gateway remains authoritative; external code cannot submit orders directly to venues or sign transactions.

## 6. Trading-specific acceptance

- Backtest first, then isolated paper/sandbox only.
- Validate fees, spread, slippage, liquidity, partial fills, precision, rate limits, latency, funding/gas and venue failure behavior.
- Test stale feeds, clock skew, disconnect/reconnect, duplicate events, restart recovery, kill switch and fail-closed behavior.
- Record normalized events, engine/version, config hash, dataset version and test evidence.
- Live execution is out of scope and requires a separate explicit user decision, independent security review and limited-risk approval.

## 7. Licensing and commercial use

Record the license for the component and relevant dependencies. Review obligations for modification, linking, redistribution, hosted access, notices, source availability and commercial distribution. Unknown, conflicting or incompatible licensing blocks bundling or commercial use until resolved.

## 8. Required review record and decision

For each component, retain component name/purpose/upstream URL/owner/version/immutable commit or image digest, license and SBOM, scanner results and manual findings, outbound domains and permissions, performance measurements/resource limits, isolation profile, test evidence, unresolved risks, reviewer/date, and one decision:

- **REJECTED**
- **CONDITIONAL / ISOLATED TEST ONLY**
- **APPROVED FOR PAPER**

Approval is scoped to the exact reviewed version and configuration. A version, dependency, connector, permission or behavior change invalidates the relevant approval until re-reviewed. A clean scanner result alone never establishes that software is safe.

## 9. Exceptions and enforcement

There are no silent exceptions. If review cannot be completed, the component remains untrusted and must not be run or connected. Critical/high findings, unexplained network activity, secret exposure, license uncertainty, or inability to isolate are automatic blockers. Prefer omission over accepting an unverified dependency.
