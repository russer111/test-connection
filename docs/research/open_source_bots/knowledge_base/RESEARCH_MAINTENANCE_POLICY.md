# Research library maintenance and revalidation policy

## Goal

Keep durable knowledge that is useful to future project decisions, while avoiding endless repeated web research and avoiding stale technical assumptions.

## Record structure for every project/component

Each future entry should record:
- project name and canonical upstream URL;
- repository owner/name and language;
- immutable commit SHA or release tag;
- GitHub stars/forks snapshot date (discovery signal only);
- last release / last commit / maintenance status;
- exact source files and blob SHAs inspected;
- tests inspected and whether tests were run;
- license at the pinned revision and dependency license notes;
- observed behavior, including edge cases;
- project-specific relevance;
- risks, incompatibilities and known omissions;
- confidence label;
- adoption status: research / prototype / accepted / rejected / superseded;
- local test and benchmark plan;
- last revalidation date and next review trigger.

## Avoid duplicate research

Before using the web:
1. Search this folder by project, component and concept.
2. Search project docs, architecture notes and prior source audit.
3. If an entry already answers the question, use it and state its age/revision.
4. Re-check only the mutable facts: latest release, API changes, license changes, CVEs, exchange semantics, active maintenance.
5. Expand research only where the existing evidence is incomplete or a new decision requires it.

## Revalidation triggers

Re-open upstream sources when:
- a dependency is upgraded;
- a connector or exchange API changes;
- a new venue is introduced;
- a relevant upstream security advisory/CVE appears;
- a license or distribution model changes;
- a benchmark contradicts the stored conclusion;
- a failure occurs that the library does not explain;
- a source reference is older than 6 months for fast-moving components or 12 months for stable research libraries.

The intervals are review prompts, not guarantees of correctness.

## Quality gates before a code prototype

- Isolate from production and all credentials.
- Pin source revisions and record hashes.
- Prefer small, single-purpose examples over copying a whole bot.
- Preserve exact decimal and timestamp semantics.
- Write deterministic tests for boundary conditions and failure cases.
- Add property-based/fuzz tests when parsing untrusted feeds or numerical boundaries.
- Measure CPU, memory, disk, I/O and latency where relevant.
- Record negative results; failed approaches are valuable knowledge.
- No live trading, wallet signing, transaction broadcasting or production database access.

## Knowledge base change control

- Research expansion belongs on a dedicated branch.
- Do not merge into `foundation/modular-bot` without explicit approval.
- Keep source excerpts short and only when legally appropriate; prefer links, hashes, explanations and original reimplementations.
- Never store credentials, private keys, personal information or secrets in this folder.
- Append confirmed milestones to `docs/CHAT_TRANSCRIPT.md` at least every 20 minutes during active work; do not claim autonomous background updates.
- Verify every file by reading it back from GitHub after commit.
- Verify independent backup coverage separately; GitHub alone is not the backup.
