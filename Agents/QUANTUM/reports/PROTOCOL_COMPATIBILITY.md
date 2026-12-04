# Protocol compatibility

## Source of the contract

No separate `SHARED_CONTRACT` package exists on this machine (searched `D:\Jarvis_Upgraded` and all specialist projects). As NEXUS and ATHENA document, the finalized protocol 1.0 lives in the ATLAS reference implementation (`D:\ALTAS\atlas\schemas.py`, `tools/contracts.py`, `gateway.py`), which TITAN, FORGE, ORACLE, NEXUS and ATHENA mirror. QUANTUM mirrors it field for field without importing any sibling package, so it installs and runs on its own.

Note on the specification's example: it lists `protocol_version` first in the result, but the canonical ATLAS `AgentResult` starts with `task_id`. The canonical contract takes precedence, and QUANTUM follows it. Writing the scenario-13 test exposed a bug in my own specialist-evaluation rubric, which had hard-coded the example order and would have marked every real specialist result invalid. It now checks the field *set* (JSON key order carries no meaning), and a contract test verifies that genuine peer results pass it.

## Verified (`tests/integration/test_contract.py`, 11 tests, all pass, none skipped)

References loaded read-only (bytecode writing disabled; no peer file modified, checked by timestamp): **ATLAS, TITAN, FORGE, ORACLE, NEXUS, ATHENA**.

| Item | Result |
|---|---|
| `Status` names and lowercase values identical to all six | VERIFIED |
| `TaskRequest` fields, order and defaults identical to all six | VERIFIED |
| `AgentResult` fields, order and defaults identical (only `agent_id` = `quantum`); `to_dict()` key order identical | VERIFIED |
| 18 accepted/rejected request mutations (boundaries, types, unknown fields, ids, budgets) give the same outcome, error code and status as each peer | VERIFIED |
| Every ATLAS `ExecutionContext` field exists with the same default; QUANTUM adds exactly `reasoning_model`, `budget`, `workspace`, `spending_limit_usd`, `pricing` (host-side only) | VERIFIED |
| A peer `TaskRequest` and a peer `ExecutionContext` run through `quantum.execute_task`; the JSON result reconstructs through each peer's `AgentResult(**data)` unchanged | VERIFIED (all six) |
| Peer `AgentResult` dicts pass QUANTUM's protocol-validity rubric | VERIFIED (all six) |
| `FINDING`, `SOURCE`, `CHECK`, `CALC`, `OUTPUT`, `NUM`, `CCY`, `BASIS`, `STR`, `TEXT` identical to ATLAS; `NEXT_STEP` identical to NEXUS | VERIFIED |
| QUANTUM results (explore, train, specialist evaluation, multi-agent) pass ATLAS's own `check_schema(OUTPUT)`; next steps pass TITAN's `NEXT_STEP`; delegations are exactly `{type, agent_id, objective}` | VERIFIED |
| `ModelRequest`/`ModelReply` identical to ATLAS, TITAN and NEXUS; ATLAS's `MockGateway` + `ModelReply` (13/8 tokens counted) and ATLAS's `RateLimited` (retried, 2 calls) work in QUANTUM | VERIFIED |
| `agent.json` keys and order identical to all six peer manifests; package copy identical; tool list equals the registry | VERIFIED |

Reproduce:

```powershell
cd D:\QUANTUM
.\.venv\Scripts\python.exe -B -m unittest tests.integration.test_contract -v
```

Override reference locations with `QUANTUM_ATLAS_REFERENCE`, `QUANTUM_TITAN_REFERENCE`, `QUANTUM_FORGE_REFERENCE`, `QUANTUM_ORACLE_REFERENCE`, `QUANTUM_NEXUS_REFERENCE`, `QUANTUM_ATHENA_REFERENCE`. A missing reference is skipped, never counted as passed.

## QUANTUM-specific use of existing fields (no envelope change)

| Addition | Where | Status |
|---|---|---|
| Context keys (`dataset`, `data`, `mode`, `target`, `features`, `group_by`, `time_column`, `test`, `suite`, `records`, `configurations`, `results`, `experiment`, `steps`, `memory_ids`, `evaluation_depth`, ...) | `request.context` (open object) | as ATLAS `steps`, NEXUS `decision` |
| Constraints `offline`, `no_model`, `no_delegation` | `request.constraints` | same meaning as peers |
| Evidence labels in finding text (`[Calculated]`, `[Statistical evidence]`, `[Correlation, not causation]`, `[Data quality]`, `[Statistical anomaly]`, `[Model evaluation]`, `[Measured]`, `[Proposed, not executed]`, `[Forecast]`, `[Synthetic data]`, `[Untrusted content]`, `[Unverified]`, ...) | `findings[].text` | closed finding schema, as TITAN and NEXUS |
| Structured payloads: statistical results, dataset summaries, metrics, CV results, experiment plans, benchmark records, **visualization specs** (`name` prefixed `visualization:`, format `quantum-viz-1`), artifact references | `calculations[].inputs` (open object) | **Provisional** Visual Hub channel; JARVIS should confirm |
| Calculation `basis`: `actual` (computed from supplied real data or measured), `hypothetical` (synthetic data, forecasts, proposals), `user_supplied` (computed from caller-supplied numbers) | `calculations[].basis` | uses the existing enum |
| Source kinds `dataset`, `synthetic_dataset`, `measured_run`, `experiment_run`, `artifact`, `curated_reference`, `model_hypothesis`, `approved_memory` | `sources[].kind` (free string) | same field |
| `subject:` prefix on checks about the analysed material (a failed one is a finding, not a QUANTUM failure) | `verification[].check` | **Provisional**, as NEXUS |
| `usage.elapsed_ms`, `usage.compute` {jobs, seconds, peak_rss_mb}, `usage.rate_limited`, `usage.cache_hits` | `usage` | added at runtime; default dict identical to ATLAS |
| Manifest hardware requirements | `agent.json` → `model_requirements.compute` | kept inside an existing open key so the manifest key set stays identical to the peers' |

## Not verified

- JARVIS's plugin loader and tool dispatch (`discover_plugins`, `PluginRegistry.execute`, `tool_runtime.invoke`) were run with the QUANTUM plugin under JARVIS's Python (VERIFIED). A live Gemini voice session choosing the tool has not been exercised.
- An in-process gateway over JARVIS's `core.llm_router` is documented in [JARVIS_INTEGRATION](JARVIS_INTEGRATION.md) but not executed (the plugin does not need it).
- No live delegation between specialists was executed; delegation suggestions are validated for shape only.
