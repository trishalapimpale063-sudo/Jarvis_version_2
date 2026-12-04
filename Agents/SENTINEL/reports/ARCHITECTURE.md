# Architecture

The baseline on 2 December 2026 was an empty project directory without Git metadata. Python 3.13.14 was available locally. The ATLAS wire envelope, MUSE gateway conventions, specialist manifests and Windows dispatcher were inspected as read-only references. Development, test artifacts and the release wheel live under SENTINEL.

## Task lifecycle

1. `TaskRequest.parse` copies and validates the version 1.0 envelope. The task ID, deadlines, model budgets and tool lists have explicit bounds.
2. `execute_task` selects the requested mode or infers a mode from the task and evidence type. Both the request and the trusted context must list that capability. The context must also carry its permission.
3. `Workspace` or the caller's byte snapshots supply the authorized evidence. The reader checks path boundaries, file types, file size, aggregate size and entry counts.
4. Source, manifest, configuration or event analyzers produce rule-authored evidence statements. The report records each reviewed asset and whether the selected method applied.
5. The workflow attaches local evidence references, classifications, remediation notes and regression outcomes. Provider use is optional. The model can rank only rule IDs already present.
6. The wire result carries closed-format human findings and a structured security report under `calculations[0].inputs.security_assessment`. Policy decisions have their own `policy_decision` payload. Inspect `status`, `errors` and `limitations` before interpreting the result.

## Implementation map

| Responsibility | Implementation |
|---|---|
| Wire data, trusted context, dispatch and discovery | `schemas.py`, `agent.py`, `registry.py`, `agent.json` |
| Filesystem and budgets | `scope.py` |
| Source, secret and configuration checks | `source.py`, `configurations.py`, `redaction.py` |
| Dependencies and public advisory lookup | `dependencies.py`, `advisories.json` |
| Proposed actions and desktop runtime adapter | `policy.py` |
| Device, platform, privacy and threat descriptions | `configurations.py` |
| Event evidence, incident plan and policy regression | `events.py`, `verification.py` |
| Model transport, call limits and structured response | `gateway.py`, `consult.py` |
| Optional retention and corrections | `memory.py` |
| Findings, reports, CLI and offline evaluation | `findings.py`, `reporting.py`, `__main__.py`, `evaluation.py` |

The trusted application owns identity, enrollment, confirmations, evidence snapshots and enforcement. Repository content and provider results enter as data. The offline evaluator can be used directly in the dispatcher even when the specialist process is unavailable.

## Command Center

The JSON report exposes scope, assessment time, evidence references, severity and evidence-status counts, per-check outcomes, provider use and unverified components. A dashboard must keep zero, unknown, unavailable and partial distinct. A future remediation ledger can supply historical status and ownership. The MUSE-generated [dashboard specification](DASHBOARD_SPEC.json) uses measured fixture decisions and labels the demonstration as synthetic. The runtime returns delegation suggestions for FORGE, ORACLE, NEXUS or QUANTUM when the corresponding evidence calls for them. JARVIS owns approval, scheduling and execution.
