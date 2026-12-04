# Protocol compatibility

## Source of the contract

No `SHARED_CONTRACT` specification or shared package exists on this machine. The finalized protocol 1.0 lives in the ATLAS reference implementation (`D:\ALTAS\atlas\schemas.py`, `gateway.py`, `tools/contracts.py`, `agent.json`). TITAN mirrors it field for field instead of importing it, so TITAN installs and runs without ATLAS. `tests/test_contract_atlas.py` imports ATLAS read-only (bytecode writing disabled) and fails if the two drift apart.

## Identical to ATLAS (verified by tests)

| Item | Test |
|---|---|
| `Status` names and lowercase values (`completed`, `partial`, `failed`, `cancelled`, `blocked`, `needs_clarification`) | `test_status_and_envelopes_identical` |
| `TaskRequest` fields, order, defaults and limits | same |
| `AgentResult` fields, order, defaults (only `agent_id` differs: `titan`) and `to_dict()` keys | same |
| Result-bundle schemas `FINDING`, `SOURCE`, `CHECK` (passed/qualified/failed), `CALC` (basis user_supplied/actual/hypothetical), `OUTPUT`, number, currency and string primitives | `test_bundle_schemas_identical` |
| Gateway `ModelRequest` and `ModelReply` fields and defaults | `test_gateway_dataclasses_identical` |
| Every ATLAS `ExecutionContext` field exists in TITAN with the same default | `test_host_context_is_superset` |
| TITAN tool output passes ATLAS's own `check_schema(OUTPUT)`; a TITAN result round-trips through ATLAS's `AgentResult` unchanged | `test_titan_outputs_pass_atlas_validation_and_roundtrip` |
| An ATLAS-built `ExecutionContext`, an adapter returning ATLAS `ModelReply` objects and ATLAS's `RateLimited` exception all work in TITAN (retry counted, analysis completed) | `test_atlas_built_host_objects_work_in_titan` |
| Shared formulas (break-even units and contribution, gross margin, growth rate) give the same values as ATLAS | `test_shared_formulas_agree` |
| Manifest keys and order match ATLAS's `agent.json` | `test_manifest_keys_match` |
| Delegation suggestions use exactly `{type: "delegation_suggestion", agent_id, objective}` | roundtrip test |

All eight contract tests passed at delivery (part of the 104-test run).

## TITAN-specific additions

These use existing fields; no envelope or result field was added or renamed.

| Addition | Where | Compatibility note |
|---|---|---|
| Context keys `brief`, `evidence`, `depth`, `report`, `task_type`, `memory_ids` | `request.context` (an open object in protocol 1.0) | Agent-specific payload, as ATLAS's `steps`/`use_model`/`template_id` are |
| Constraints `no_research`, `no_delegation` | `request.constraints` | ATLAS defines `offline`, `no_model`, `no_files`; TITAN accepts those too |
| `suggested_next_steps` types `clarification_question`, `validation_experiment`, `action_proposal` (`{type, objective}`) | open list in protocol 1.0 | **Provisional.** ATLAS only emits `delegation_suggestion`. Consumers should ignore unknown types. JARVIS should confirm these values before relying on them |
| Evidence label prefixed to finding text (`[Supported]`, `[Partially supported]`, `[Assumption]`, `[Unverified]`, `[Contradicted]`, plus `[Recommendation]`, `[Missing information]`, `[Calculated]`) | `findings[].text` | The finding schema is closed (`text`, `source_ids`), so the label lives in the text. An `evidence_status` verification entry tallies the labels |
| Evidence-status mapping to verification | `verification[]` | Contradicted → `failed`; any Assumption/Unverified/Partially supported → `qualified`; otherwise `passed`. No confidence percentages |
| Source kinds `analytical_method`, `model_hypothesis`, `supplied_citation`, `supplied_document`, `host_adapter`, `approved_memory`, `file_snapshot`, `curated_reference`, `task_input` | `sources[].kind` (free string in ATLAS) | Same field, more values |
| `requires_confirmation: true` | existing field | Set only when the request asks TITAN to act; paired with `status: blocked` and an `action_proposal` |
| `ExecutionContext.research_lookup` | host-side dataclass, never on the wire | ATLAS's `lookup` returns economic observations; TITAN's documents need a separate adapter |
| Tool bundles may carry `next_steps` | internal tool contract | Stripped before comparison with ATLAS's `OUTPUT`; merged into `suggested_next_steps` |

## Not verified

- JARVIS's agent registry, delegation loop and result merger were not run against TITAN. Compatibility is proven against the ATLAS code only. Claims of compatibility with JARVIS itself stay provisional until JARVIS's own integration tests pass.
- The JARVIS model-router adapter in [JARVIS integration](JARVIS_INTEGRATION.md) was written from the router's signature and has not been executed.
- No other specialists (ORACLE, FORGE, …) exist yet, so delegation suggestions were not executed end to end.
