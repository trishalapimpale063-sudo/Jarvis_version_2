# TITAN architecture

## Baseline and audit

- `D:\TITAN` was empty and not a Git repository. Every TITAN file is new; no existing file was modified, so no recovery checkpoints were needed.
- No `SHARED_CONTRACT` exists on the machine. The only finalized copy of protocol 1.0 is the ATLAS package in `D:\ALTAS` (version 1.0.0). It was inspected read-only and is the reference for every shared structure. A timestamp check after testing found no ATLAS file created or changed during this work.
- JARVIS (`D:\Jarvis_Upgraded`) was read only to learn its model router signature (`core.llm_router.chat`) and that OmniRoute is an OpenAI-compatible gateway on `localhost:20128/v1`.
- Python 3.13.14 (same as ATLAS). The development virtual environment holds only pip, setuptools and `jsonschema` 4.26.0 with its four dependencies (18.9 MiB in total).

## One task, end to end

`await titan.execute_task(request, context, gateway)` → `AgentResult`

1. **Parse** the v1 envelope (`schemas.TaskRequest.parse`): strict JSON copy, `agent_id == "titan"`, bounded strings, budgets and allowlists. Adopt the host `ExecutionContext` (TITAN's, or ATLAS's dataclass; never a dict).
2. **Screen** (`safety.py`): credentials or card numbers → `blocked`; deceptive practices (fake reviews, impersonation, hidden fees, private competitor data) → `blocked` with an ethical alternative; requests for TITAN to act (buy ads, send to all customers, sign, register) are flagged for a proposal.
3. **Resolve approved memory**: only IDs the host lists in `approved_memory_ids` with `memory_read`.
4. **Plan** (`workflow.plan`): classify the objective with a concept lexicon (14 categories), parse named-number metric questions, honour typed `context.steps`, add brief-driven modules (idea validator, model screen, discovery plan, roadmap), choose at most three strategic frameworks, and decide whether research and a model are needed.
5. **Preflight**: every explicit step needs both a task grant (`allowed_tools`) and a host grant (`ctx.allowed_tools`), its permission (`research_read`, `file_read`) and a valid input schema, before anything runs. Auto-planned steps that fail preflight are skipped with a limitation.
6. **Run deterministic tools** (60-digit decimal arithmetic). Each returns a bundle that `verification.merge` validates (schema, source references, finite numbers) before it enters the result.
7. **Evidence intake**: caller-supplied documents and, if granted, the host research adapter. Documents are graded for relevance, date, authority, bias and methodology; instruction-like text quarantines a document; figures that disagree by more than 10% are marked `Contradicted`.
8. **Reference knowledge**: up to three curated notes (35 notes, 12 categories) matched by phrase.
9. **Optional model synthesis**: one schema-bound call (plus one repair at `deep` depth). The prompt carries the brief, TITAN's findings, calculations and graded evidence, never quarantined text.
10. **Verify** model output (`vet_model_output`) and the whole result (`final_checks`).
11. **Delegate**: up to four suggestions from text triggers and analysis signals.
12. **Decide status and summary**.

### Mapping to the requested 17-stage workflow

| Stage | Where |
|---|---|
| 1 Understand objective | `workflow.classify`, `plan` |
| 2 Market and industry | brief `industry`/`geography`; market sizing; research intake |
| 3 Target customer, 4 problem, 5 alternatives, 6 solution | `idea_validation.assess` dimensions |
| 7 Available evidence | brief `demand_evidence`, `willingness_to_pay`; supplied documents; memory |
| 8 Retrieve authorized information | `authorized_research_adapter`, knowledge notes |
| 9 Demand, 10 commercial feasibility | validator demand/WTP/uncertainty; calculators |
| 11 Compare business models | `business_model_analyzer` |
| 12 Critical assumptions | `QUANT` provenance, brief assumptions, evidence labels |
| 13 Operational constraints | validator operations/resources; roadmap timing |
| 14 Risks | validator risks, `business_risk_evaluator`, verification |
| 15 Recommendations | experiments, roadmap, model recommendations (vetted) |
| 16 Validate evidence | `verification.py`, research grading |
| 17 Return to JARVIS | `AgentResult` protocol 1.0 |

## Modules

| Module | Responsibility |
|---|---|
| `schemas.py` | Protocol envelope, statuses, trusted host context (mirrors ATLAS) |
| `agent.py` | Entry point, grants, deadline and cancellation, orchestration, status |
| `workflow.py` | Classification lexicon, metric parsing, planning, framework selection |
| `gateway.py` | Model request/reply contract, mock, Ollama and OpenAI-compatible transports, bounded retries, structured output with repair |
| `verification.py` | Bundle merging, model-claim vetting, cross-result checks, evidence tally |
| `collaboration.py` | Specialist triggers and capped delegation suggestions |
| `memory.py` | Host-approved, scoped, versioned SQLite memory |
| `safety.py` | Credential, injection, execution, deception and guarantee detection |
| `knowledge/` | Attributed reference notes and retrieval |
| `tools/` | 16 tools (see [business capabilities](BUSINESS_CAPABILITIES.md)) and the registry |
| `__main__.py` | CLI only; no analytical logic |

## Evidence model

Every finding's text starts with a label:

| Label | Meaning |
|---|---|
| `[Supported]` | Behavioural evidence (payments, preorders) or a curated reference |
| `[Partially supported]` | Cited by a supplied or adapter source that TITAN did not independently verify |
| `[Assumption]` | Caller-supplied statement or explicit assumption |
| `[Unverified]` | Hypothesis without evidence, or a specific concern |
| `[Contradicted]` | Sources disagree |
| `[Recommendation]`, `[Missing information]`, `[Calculated]` | Advice, gaps, and results of deterministic arithmetic |

Each numeric input to market sizing, value pricing and opportunity cost declares its provenance (`cited` with a citation, `user_assumption`, or `illustrative`). Any non-cited input makes the result `hypothetical`. A `cited` input without a citation fails a check and is treated as an assumption. `final_checks` adds an `evidence_status` verification entry with the label counts. No confidence percentages are produced.

## Status rules

| Status | When |
|---|---|
| `blocked` | Missing grant or permission, credentials in the input, deceptive request, or a request for TITAN to act (then `requires_confirmation: true` and an `action_proposal` step) |
| `needs_clarification` | Invalid inputs, unsupported context, unclear scope, out of scope, or the idea lacks both customer and problem |
| `partial` | A verification check failed, an auto-planned tool was skipped, model synthesis was requested but failed or was not permitted, or evidence conflicts |
| `cancelled` | Cancellation event or task deadline |
| `failed` | Malformed envelope, wrong protocol version, or an unexpected internal error |
| `completed` | Every planned step ran and no check failed. It describes the analysis, not the business: a completed task can conclude that an idea is weak |

## Cost and footprint controls

- Lazy imports: `import titan` loads nothing heavy; `titan.agent` imports in about 0.3 s, mostly `jsonschema`.
- Knowledge notes load once (under 1 ms) and are cached; no embeddings or vector store.
- Model calls: zero for calculations, definitions and all deterministic analysis; at most one classification call (only if the lexicon finds nothing), one analysis call and one repair at `deep` depth, always within `max_model_calls` and `max_output_tokens`.
- Prompts are capped at 24,000 characters; per-call timeout and retry limit come from the host.
- No background work, no caches of user data, no network access unless the host supplies an adapter or the user selects a standalone provider.

## Extending TITAN

Add a `Tool` with a closed input schema returning the `BUNDLE` shape, register it in `tools/registry.py`, add a test reference to `TOOL_TESTS`, and list it in both copies of `agent.json` (tests check all four agree). Add reference notes to `knowledge/notes.json` with attribution and dates. Keep arithmetic in Python and claims labelled.
