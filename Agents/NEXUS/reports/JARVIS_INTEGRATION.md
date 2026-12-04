# JARVIS integration

Nothing in JARVIS or the other specialists was modified. These are the steps JARVIS would add to use NEXUS. Items marked **untested** were written from the code but not executed against a running JARVIS.

## 1. Install and discover

```powershell
python -m pip install -e D:\NEXUS        # into the JARVIS environment; adds no new third-party package beyond jsonschema
python -m nexus --health                 # exit 0 when manifest, registry, version and knowledge base agree
```

`D:\NEXUS\agent.json` has the same keys, in the same order, as the ATLAS/TITAN/FORGE/ORACLE manifests: `agent_id` `nexus`, `protocol_version` `1.0`, 14 task categories, 20 routing keywords, 25 tools, `entry_point` `nexus:execute_task`, `health_check`, `tools_interface`. Keywords are hints; NEXUS routes semantically itself and returns `needs_clarification` with error `out_of_scope` (and routing hints where it can) for requests outside strategy, decisions, risk or reasoning.

## 2. Call NEXUS

```python
from nexus import execute_task, ExecutionContext
from nexus.registry import REGISTRY

async def delegate_to_nexus(user_query, objective, context, gateway=None, cancel=None, task_id="jarvis-1"):
    host = ExecutionContext(
        allowed_tools=frozenset(REGISTRY),                        # or a narrower set
        permissions=frozenset({"model_use"}) if gateway else frozenset(),
        model="fast", reasoning_model="smart",                    # names your adapter understands
        cancel=cancel, model_timeout=45, retry_limit=1, max_review_rounds=2,
    )
    request = {
        "protocol_version": "1.0", "task_id": task_id, "agent_id": "nexus",
        "query": user_query, "objective": objective,
        "context": {**context, "use_model": gateway is not None},
        "allowed_tools": sorted(host.allowed_tools),
        "deadline_seconds": 60, "max_model_calls": 2, "max_output_tokens": 3000,
    }
    return (await execute_task(request, host, gateway)).to_dict()
```

A tool must be granted in both `request.allowed_tools` and `host.allowed_tools`. An ATLAS/TITAN/FORGE/ORACLE `ExecutionContext` instance is also accepted (verified), so one host builder can serve all specialists. Add `deep_reasoning` to `permissions` only when the user has authorised the stronger model.

Out of process: `python -m nexus --request -` reads one request JSON on stdin and prints the result JSON (standalone gateways only).

## 3. Model gateway (Mode B) — untested sketch

JARVIS's router is `core.llm_router.chat(messages, *, tools=None, tier="fast", hard=False, ..., cancel=threading.Event, timeout=90.0, task=None) -> LLMResult(text, tool_calls=[{"id","name","args"}], provider, model)`, raising `LLMError(kind=...)` with kinds `auth | quota | network | server | model | bad_request | cancelled | unknown`. It already owns provider order, keys and OmniRoute, so NEXUS needs no keys.

```python
import asyncio, json, threading
from core import llm_router                          # JARVIS
from nexus.gateway import ModelReply, RateLimited

class JarvisRouterGateway:
    """Maps NEXUS's model names to router tiers: 'smart' only when NEXUS asked for the reasoning model."""

    async def complete(self, request):
        tier = "smart" if request.model == "smart" else "fast"
        messages = [*request.messages, {"role": "system", "content":
                    "Reply with one JSON object matching this schema, no prose: " + json.dumps(request.schema)}]
        cancel = threading.Event()
        try:
            result = await asyncio.to_thread(llm_router.chat, messages, tier=tier, cancel=cancel, timeout=60)
        except asyncio.CancelledError:
            cancel.set()                              # stop the worker thread's provider call
            raise
        except llm_router.LLMError as exc:
            if exc.kind == "quota":
                raise RateLimited(5) from exc
            raise
        calls = [{"function": {"name": c["name"], "arguments": c["args"]}} for c in result.tool_calls or []]
        return ModelReply(result.text, None, None, calls)   # the router reports no token usage
```

Points to verify when wiring it: how the router handles a second system message; whether `task=` should name a JARVIS task profile; that replies stay within `max_tokens` (NEXUS rejects replies whose *reported* output exceeds it; this adapter reports none). `usage_reported_calls` will be 0, meaning tokens are unknown, not zero.

## 4. Where NEXUS fits: bounded review stages

1. **Stage 1** — JARVIS runs the needed specialists (ATLAS, TITAN, FORGE, ORACLE, …).
2. **Stage 2** — JARVIS sends their results to NEXUS: `context.reports = [{"agent_id", "objective", "model", "result": <AgentResult dict>}, …]`. Include `objective` and `model` when known: they let NEXUS detect objective differences and same-model agreement.
3. **Stage 3** — only if NEXUS returns targeted `delegation_suggestion` steps and JARVIS judges them worthwhile, JARVIS asks those specialists the specific question, then calls NEXUS again with `review_round: 2` and `new_evidence: true`.
4. **Stage 4** — JARVIS synthesises the final answer.

A `review_round` above `max_review_rounds` (default 2) without `new_evidence: true` stops immediately with no tools and no model calls. NEXUS never calls other agents itself.

## 5. Using the result

| Field | How JARVIS should use it |
|---|---|
| `status` | `completed`: present. `partial`: present with limitations (a tool was not granted, the model budget ran out, a model step failed). `needs_clarification`: ask the `clarification_question` steps. `blocked` + `requires_confirmation`: show the `action_proposal`; any action needs the user's approval and an authorised executor. `blocked` without confirmation: refused (credentials or harmful request). `cancelled`: deadline or cancel. |
| `summary` | One paragraph: the recommendation (only when justified) and the conditions that would change it. |
| `findings` | Labels are evidence status. Do not restate `[Hypothesis]`, `[Assumption]` or `[Unverified]` items as facts. `[Unresolved conflict]` items must reach the user. |
| `verification` | `subject:*` checks describe the analysed material (a failed one is a finding, e.g. a contradictory report). Un-prefixed checks are NEXUS self-checks. |
| `calculations` | Exact values as strings; `basis: hypothetical` means illustrative or estimated inputs. `system_graph` and `issue_tree` carry Visual Hub data in `inputs` (provisional). |
| `suggested_next_steps` | `delegation_suggestion` (≤4 distinct agents) are recommendations for JARVIS to approve; `validation_experiment` and `clarification_question` are for the user. Ignore unknown step types. |
| `usage` | Actual model calls and provider-reported tokens; `elapsed_ms`. |

Namespace source IDs per task when merging several agents' results (NEXUS already namespaces reviewed agents' sources as `agent/source-id`).

## 6. Memory (optional)

```python
from nexus.memory import ScopedMemory
store = ScopedMemory(r"D:\Jarvis_Upgraded\memory\nexus.sqlite", "user-project-1", retention_days=365)
store.put("budget", "constraint", {"name": "cost", "op": "<=", "value": 80, "unit": "USD/month", "hard": True},
          "User approved on 2026-11-30", approved=True)
host = ExecutionContext(memory=store, permissions=frozenset({"memory_read"}), approved_memory_ids=frozenset({"budget"}), ...)
# request["context"]["memory_ids"] = ["budget"]
```

JARVIS owns consent, location and retention. Kinds: decision_record, goal, priority, constraint, strategic_preference, decision_matrix, validation_result, assumption_record, milestone, lesson_learned. `export()`, `history()`, `delete()`, `prune_expired()` serve review and deletion requests. NEXUS reports conflicts between stored constraints and the current request and uses the current instruction.

## 7. Command Center UI

NEXUS has no GUI. The Command Center can render the result directly: summary, findings grouped by label, calculation tables, `system_graph`/`issue_tree` from `calculations[].inputs`, and next steps as buttons that JARVIS gates.
