# API and dependency requirements

## Runtime

| Item | Requirement |
|---|---|
| Python | 3.13 or later (developed and tested on 3.13.14, Windows 11) |
| Runtime dependency | `jsonschema >=4.23,<5` (tested 4.26.0, the same version ATLAS uses) |
| Optional dependencies | None. Ollama and OpenAI-compatible transports use the standard library (`urllib` in a worker thread) |
| Storage | Package about 300 KiB. Memory uses a host-chosen SQLite file. No models, embeddings or caches on disk |
| Paid services | None required. Mock and deterministic modes make no network calls |

## Entry point

```python
result = await titan.execute_task(request, context, gateway=None)  # -> titan.schemas.AgentResult
result.to_dict()  # JSON-serialisable protocol 1.0 result
```

`request` is a dict (or protocol dataclass). `context` must be a `titan.schemas.ExecutionContext` built by trusted host code (an ATLAS `ExecutionContext` is also accepted). `gateway` is optional.

### Request envelope (identical to ATLAS)

`protocol_version` "1.0", `task_id` (1–96 chars, `[A-Za-z0-9][\w.:-]*`), `agent_id` "titan", `query`, `objective` (≤ 8,000 chars each), `context` (object), `constraints`, `allowed_tools` (≤ 64 entries), `deadline_seconds` (0–3,600, default 60), `max_model_calls` (0–100, default 5), `max_output_tokens` (0–65,536, default 4,000). Unknown envelope fields are rejected. Serialized size ≤ 100,000 characters.

### `context` fields TITAN accepts

| Field | Meaning |
|---|---|
| `steps` | 1–12 typed steps `{"tool": name, "inputs": {...}}` (same shape as ATLAS) |
| `brief` | Business brief (schema below) driving the idea validator, model screen, discovery plan and roadmap |
| `evidence` | Up to 20 caller-supplied documents (schema below), graded and treated as untrusted |
| `use_model` | Boolean: request model synthesis (needs host `model_use` and a gateway) |
| `depth` | `quick` (no model), `standard` (one call), `deep` (one call plus one schema repair) |
| `report` | Boolean: append a Markdown report finding |
| `task_type` | Optional category hint from JARVIS (one of the 14 manifest categories) |
| `memory_ids`, `template_id`, `preference_id` | Host-approved memory records to load |

Unknown context fields return `needs_clarification`.

### Constraints

`offline` (no research adapter, no model), `no_model`, `no_files`, `no_research`, `no_delegation`. Anything else must be translated by JARVIS into these.

### Business brief (`context.brief`, every field optional)

`idea`, `problem`, `target_customer`, `solution`, `differentiation`, `technical_requirements`, `regulatory_notes`, `operations_notes` (text ≤ 2,000); `existing_alternatives`, `channels`, `competitors`, `assumptions` (lists); `industry`, `geography`; `business_type` (`b2b`, `b2c`, `b2b2c`, `marketplace`, `unknown`); `stage` (`idea` … `scaling`); `resources` {`budget`, `currency`, `hours_per_week`, `months`, `team_size`, `skills`}; `demand_evidence` [{`type`: paying_customers | preorders | letters_of_intent | interviews | survey | usability_tests | waitlist | search_data | social_media | anecdotal, `count`, `description`}]; `willingness_to_pay` [{`amount`, `currency`, `period`, `source`: paid | preorder | stated_in_interview | survey | competitor_price | guess, `count`}]; `startup_costs` [{`name`, `amount`}]. See `examples/brief.json`.

### Result

Same 16 fields and order as ATLAS: `task_id, protocol_version, agent_id, status, summary, findings, calculations, assumptions, sources, risks, limitations, verification, suggested_next_steps, requires_confirmation, usage, errors`. `usage` has `model_calls`, `input_tokens`, `output_tokens`, `usage_reported_calls`, `tools`, `elapsed_ms`. Zero tokens with zero reporting calls means the provider did not report usage. Status values: `completed`, `partial`, `failed`, `cancelled`, `blocked`, `needs_clarification`.

`suggested_next_steps` items: `{"type": "delegation_suggestion", "agent_id", "objective"}` (ATLAS shape) and `{"type": "clarification_question" | "validation_experiment" | "action_proposal", "objective"}` (TITAN additions; see [protocol compatibility](PROTOCOL_COMPATIBILITY.md)).

## Tools

All tools return the ATLAS result-bundle shape plus `next_steps`. `python -m titan --list-tools` prints every input and output schema.

| Tool | Operations | Permission |
|---|---|---|
| `business_idea_validator` | 13-dimension assessment of a brief | — |
| `opportunity_comparator` | compare 2–6 briefs against founder resources | — |
| `market_sizing_calculator` | `top_down`, `bottom_up`, `scenario` (+ claimed TAM/SAM/SOM check) | — |
| `competitor_comparison_builder` | capability/price matrix, claims vs documentation, staleness | — |
| `customer_segmentation_assistant` | `segment`, `discovery_plan` | — |
| `business_model_analyzer` | `canvas` (BMC or Lean), `compare` | — |
| `product_prioritization_calculator` | `rice`, `ice`, `moscow`, `impact_effort`, `positioning` | — |
| `pricing_scenario_calculator` | `cost_plus`, `value_based`, `competitor_based`, `tiered`, `discount`, `sensitivity`, `freemium`, `wtp_evidence` | — |
| `marketing_metric_calculator` | `conversion_rate`, `cac`, `ltv`, `ltv_cac`, `churn_rate`, `retention_rate`, `roas`, `funnel`, `ab_test_sample_size`, `channel_comparison` | — |
| `business_calculator` | `gross_margin`, `contribution_margin`, `break_even`, `growth_rate`, `cagr`, `market_share`, `revenue_scenarios`, `scenario_comparison` | — |
| `strategic_framework_generator` | `swot`, `pestle`, `five_forces`, `value_chain`, `ansoff`, `vrio`, `scenario_planning`, `opportunity_cost`, `decision_matrix` | — |
| `business_risk_evaluator` | likelihood × impact register | — |
| `authorized_research_adapter` | query the host research adapter | `research_read` |
| `csv_analyzer` | `summary`, `group_sum` on a host file snapshot | `file_read` |
| `roadmap_generator` | 7-phase plan bounded by time and budget | — |
| `business_report_generator` | Markdown report of the current task | — |

Numbers are decimal strings or JSON numbers (≤ 18 integer digits, ≤ 12 decimals). Currencies use the ATLAS list (USD, INR, GBP, EUR, CAD, AUD, CHF, JPY, CNY, NZD, BRL, ZAR, SGD, AED). Market-sizing and value-pricing quantities use `{"value", "basis": "cited" | "user_assumption" | "illustrative", "citation": {"name", "url", "date"}}`.

## Model gateway

Implement `async complete(request) -> reply`. TITAN builds `titan.gateway.ModelRequest(messages, schema, max_tokens, model, tools)` and reads `content`, `input_tokens`, `output_tokens` and `tool_calls` from the reply by attribute, so ATLAS's `ModelReply` works unchanged. Structured output can arrive as JSON content or as one function call named in the request (`submit_analysis`, `classify_task`), with `{"function": {"name", "arguments"}}`.

- Raise an exception named `RateLimited` with a `retry_after` attribute for explicit rate refusals (TITAN's or ATLAS's class). TITAN retries up to `ctx.retry_limit` times, never more than `max_model_calls`, waiting at most 5 s.
- Every submission counts, including failed ones. Replies whose `output_tokens` exceed the request's `max_tokens`, or whose content exceeds 64 KiB, are rejected.
- Per-call timeout: `ctx.model_timeout`. Task deadline and `ctx.cancel` cancel any in-flight call.
- Streaming: gateways may implement `stream()`; TITAN returns one verified result and does not stream unverified partial output to JARVIS.

Standalone transports:

| Transport | Endpoint | Environment |
|---|---|---|
| `OllamaGateway` | `http://127.0.0.1:{port}` `/api/chat`, `/api/tags` | `TITAN_OLLAMA_MODEL`, `TITAN_OLLAMA_PORT` (11434) |
| `OpenAICompatibleGateway` | `{base}/chat/completions`, `{base}/models` with `response_format: json_schema` | `TITAN_OPENAI_BASE_URL` (default `http://127.0.0.1:20128/v1`), `TITAN_OPENAI_MODEL` (`auto`), `TITAN_OPENAI_API_KEY` |

Both ignore system proxies, refuse redirects, reject URLs with embedded credentials, allow plain HTTP only on loopback, cap responses at 2 MB and require `allow_remote=True` (`--allow-remote`) for any non-loopback endpoint so paid usage is never accidental. The CLI never reads `.env` files or JARVIS configuration.

## Research adapter (ORACLE-compatible)

Host field `ExecutionContext.research_lookup`: `async (query: dict) -> list[dict]`, called with `{"query", "max_results", "source_types"}`. Return up to 40 documents:

```json
{"id": "optional-id", "title": "...", "publisher": "...", "url": "https://...", "published_on": "YYYY-MM-DD",
 "retrieved_on": "YYYY-MM-DD", "source_type": "government", "excerpt": "≤ 4,000 chars",
 "figures": [{"metric": "...", "value": "38", "unit": "%", "as_of": "YYYY-MM-DD"}]}
```

`source_type`: official_company, government, industry_association, corporate_disclosure, research_publication, market_report, dataset, news, user_document, other. The same schema applies to `context.evidence`. The adapter owns fetching, licensing and access control; TITAN never fetches URLs.

## Files

`ExecutionContext.files` maps an opaque ID to a byte snapshot (≤ 2 MB, UTF-8 CSV with a unique header, ≤ 50,000 rows). Steps reference the ID; paths never travel on the wire.

## Memory

`titan.memory.ScopedMemory(database, scope, max_entries=64, max_bytes=131072, max_versions=5)`: `put(id, kind, payload, provenance, approved=True) -> version`, `get(id, version=None)`, `history(id)`, `entries(kind=None)`, `export()`, `delete(id)`, `usage()`. Kinds: `business_idea`, `product_concept`, `project_requirements`, `research_reference`, `strategy_document`, `analytical_preference`, `business_assumption`, `evaluated_opportunity`, `template`.
