# JARVIS V3 master plan

**Source of truth for scope:** the owner's "Project JARVIS V3 master engineering directive" (5 Dec 2026), sections
01–37. This plan turns it into gated phases. Per-task detail is in `TASK_BACKLOG.json`; gate criteria are in
`ACCEPTANCE_GATES.json`.

## Principles carried into every work package

- **Evidence first:** a claim cites a test, a command output or a source line. Unverified items stay labelled.
- **Smallest change, test first:** write the acceptance test, watch it fail for the right reason, change the code, and
  run the targeted tests and then the full suite.
- **Nothing user-visible changes by default** without a flag or the owner's decision. Nothing is pushed, published or
  installed without the owner's approval.
- **Adapt OpenJarvis concepts, not its code**, unless Apache-2.0 NOTICE duties are met and recorded.

## Phases

| Phase | Goal | Gate | Status |
|---|---|---|---|
| 0 | Audit, baseline, parity matrix, persistent state | Evidence-backed gap analysis; failures documented | **PASSED**, except the OpenJarvis runtime baseline (blocked: ADR-001) |
| 1 | Correctness and security: dashboard, remote contract, credentials, operating-mode contract, NEXUS defect, validation | Critical correctness and security tests pass | **OPEN**: WP-001 and WP-002a verified; WP-002b and WP-003 wait on owner decisions; WP-004, -005, -006, -007 and -008 planned |
| 2 | Universal intelligence core: local engine adapter, hardware presets, capability registry, enforced LOCAL/HYBRID/CLOUD | Provider contracts, privacy rules and offline workflows verified | Not started |
| 3 | Agent execution: outcome-state model, FTS5 retrieval, skill manifest lifecycle, injection handling | Specialist integration, recovery and regression tests pass | Not started |
| 4 | Observability and performance: per-call telemetry, ≥200-scenario JARVIS suite, public-benchmark adapters (with download approval) | Reproducible measurements | Not started |
| 5 | Controlled learning: opt-in redacted traces, regression-gated candidates | Benefits without regressions | Not started |
| 6 | Innovation (directive §20 A–L): each with a hypothesis, cost and acceptance test | Measured benefit and rollback | Not started |
| 7 | Platform and SDK: CLI and SDK consolidation, authenticated local API, packaging and skill interop | Contracts verified | Not started |
| 8 | Release verification, including the 50 MB archive gate and three-way comparison | Section 34 criteria, or marked FAILED/BLOCKED | Not started |

## Order inside Phase 1 (from the council review, ADR-005)

1. WP-002a: token revocation and download containment. **Done.**
2. WP-008: remote input can never confirm an action (text and live-voice paths).
3. WP-002b: on-demand listener and Public-network refusal (**owner chooses the default**).
4. WP-007: operating-mode contract and egress guard (default `cloud`, so no behaviour change).
5. WP-004: provider keys into the DPAPI vault.
6. WP-003: NEXUS encoding (**owner approves the digest**).
7. WP-005, WP-006 and WP-011: validation, drift check and archive size gate.

## What needs the owner

| Decision | Why it matters | Blocks |
|---|---|---|
| Dashboard default: on-demand (recommended) or always-on | Today it listens on a Public Wi-Fi | WP-002b |
| Approve re-approving the NEXUS digest after reviewing the diff | Integrity control | WP-003 |
| Which repo is canonical for the desktop: `Jarvis_version_2` (outer) or `Jarvis_version_01` | Drift | WP-006 |
| Allow creating an isolated venv and downloading packages | Clean-environment validation; OpenJarvis runtime comparison; public benchmark datasets | WP-005, Phase 4, §24 |
| Push and CI | Nothing is pushed without approval | WP-005 CI workflow |
