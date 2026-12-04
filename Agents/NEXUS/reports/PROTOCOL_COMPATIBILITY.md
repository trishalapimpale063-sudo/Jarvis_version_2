# Protocol compatibility

## Source of the contract

No separate `SHARED_CONTRACT` specification or package exists on this machine (searched `D:\Jarvis_Upgraded`, `D:\ALTAS`, `D:\TITAN`, `D:\FORGE`, `D:\ORACLE`). The finalized protocol 1.0 lives in the ATLAS reference implementation, which TITAN, FORGE and ORACLE mirror. NEXUS mirrors it field for field (`nexus/schemas.py`, `nexus/contracts.py`, `nexus/gateway.py`) without importing any sibling package, so it installs and runs on its own.

## Verified against (read-only, bytecode writing disabled)

| Reference file | SHA-256 at verification (2026-11-30) |
|---|---|
| `D:\ALTAS\atlas\schemas.py` | `8a22ec24abed3c79ea2e9bb15825aac1f382bdb565c80794a979d10d8936d34b` |
| `D:\ALTAS\atlas\gateway.py` | `f7d228c8bdb35cb496f9be1fd83b74b499288be9a5c9fa9472600a3d211866fc` |
| `D:\ALTAS\atlas\tools\contracts.py` | `2058676fe4632805573abcc23c60e5da3dbfba1607873f0648a023a4a20e28c5` |
| `D:\TITAN\titan\schemas.py` | `c234305c40d68d8b3be1a32c4b93f40570fc6a541c8a37764befc9d181b53a3a` |
| `D:\FORGE\forge\schemas.py` | `1b40d6e01a1b9edaddde5e9cc3d1a3ec62f4ff6a526a7df60d11178ebe54512a` |
| `D:\ORACLE\oracle\schemas.py` | `f51541ad360778880b318e4ce8c69dff382f009972cb39e4a1e523087d88bdf5` |

The ATLAS and TITAN schema hashes equal the ones FORGE recorded, so these are the same versions FORGE verified. ORACLE was being modified by another process during this session (files timestamped 17:59–18:29); the hash above is the version tested. Re-run the tests after ORACLE changes.

## Checks (tests/integration/test_contract.py — 9 tests, all pass, none skipped)

| Item | Result |
|---|---|
| `Status` names and lowercase values (6) identical to all four references | VERIFIED |
| `TaskRequest` fields, order and defaults identical to all four | VERIFIED |
| `AgentResult` fields, order and defaults identical (only `agent_id` = `nexus`); `to_dict()` key order identical | VERIFIED |
| 18 accepted/rejected request cases (boundaries, types, unknown fields, ids, budgets) give the same outcome, error code and status as each reference | VERIFIED |
| Every ATLAS `ExecutionContext` field exists in NEXUS with the same default; NEXUS adds exactly `reasoning_model` and `max_review_rounds` (host-side only) | VERIFIED |
| A reference `TaskRequest` instance and a reference `ExecutionContext` run through `nexus.execute_task`; the JSON result reconstructs through each reference's `AgentResult(**data)` unchanged | VERIFIED (ATLAS, TITAN, FORGE, ORACLE) |
| `FINDING`, `SOURCE`, `CHECK`, `CALC`, `OUTPUT`, `NUM`, `CCY`, `BASIS`, `STR`, `TEXT` schemas identical to ATLAS | VERIFIED |
| NEXUS results (decision, review, scenario tasks) pass ATLAS's own `check_schema(OUTPUT)`; next steps pass TITAN's `NEXT_STEP`; delegations are exactly `{type, agent_id, objective}` | VERIFIED |
| `ModelRequest` / `ModelReply` identical to ATLAS and TITAN; ATLAS's `MockGateway`+`ModelReply` (13/8 tokens counted) and ATLAS's `RateLimited` (retried, 2 calls) work in NEXUS | VERIFIED |
| `agent.json` keys and order identical to the ATLAS, TITAN, FORGE and ORACLE manifests; package copy identical; tool list equals the registry | VERIFIED |

Reproduce:

```powershell
cd D:\NEXUS
.\.venv\Scripts\python.exe -B -m unittest tests.integration.test_contract -v
```

Override reference locations with `NEXUS_ATLAS_REFERENCE`, `NEXUS_TITAN_REFERENCE`, `NEXUS_FORGE_REFERENCE`, `NEXUS_ORACLE_REFERENCE` (trusted directories only). A missing reference is reported as skipped, never as passed.

## NEXUS-specific use of existing fields (no envelope change)

| Addition | Where | Note |
|---|---|---|
| Context keys (`decision`, `scenarios`, `reports`, `opinions`, `positions`, `mode`, `depth`, `use_model`, `review_round`, `new_evidence`, `memory_ids`, …) | `request.context` (open object) | Agent-specific payload, as ATLAS's `steps`/`use_model` and TITAN's `brief` |
| Constraints `offline`, `no_model`, `no_delegation` | `request.constraints` | Same meanings as ATLAS/TITAN |
| Evidence labels prefixed to finding text (`[Supported]`, `[Partially supported]`, `[Assumption]`, `[Unverified]`, `[Contradicted]`, `[Recommendation]`, `[Missing information]`, `[Calculated]`, plus `[Hypothesis]`, `[Reasoning issue]`, `[Unresolved conflict]`, `[Analysis]`, `[Review]`) | `findings[].text` | The finding schema is closed, so the label lives in the text, as in TITAN |
| `subject:` prefix on verification checks about the analysed material; un-prefixed checks are NEXUS self-checks | `verification[].check` | **Provisional.** A failed `subject:` check is a finding, not a NEXUS failure |
| Review outcome names at the start of `verification[].detail` | `verification` | Outcome → status mapping in [cross-agent review](CROSS_AGENT_REVIEW.md) |
| `suggested_next_steps` types `clarification_question`, `validation_experiment`, `action_proposal` | open list | TITAN's provisional shape; consumers should ignore unknown types |
| Structured exports (decision matrix rows, `system_graph` nodes/edges/loops, `issue_tree`) | `calculations[].inputs` (open object) | **Provisional** Visual Hub channel; JARVIS should confirm before relying on it |
| `usage.elapsed_ms`, and when they occur `usage.rate_limited`, `usage.cache_hits` | `usage` | Added at runtime; the default usage dict is identical to ATLAS's |
| Source kinds `task_input`, `analytical_method`, `heuristic`, `curated_reference`, `model_hypothesis`, `specialist_report`, `approved_memory` | `sources[].kind` (free string) | Same field, more values |

## Not verified

- JARVIS's own registry, dispatcher and result merger were not run with NEXUS (JARVIS was not modified or executed). Compatibility is proven against the four specialist implementations only.
- The JARVIS router adapter in [JARVIS integration](JARVIS_INTEGRATION.md) was written from `core/llm_router.chat`'s signature and has not been executed.
- No live delegation between specialists was executed; delegation suggestions were validated for shape only.
