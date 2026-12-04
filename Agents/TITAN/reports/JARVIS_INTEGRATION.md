# JARVIS integration

TITAN plugs into JARVIS the same way ATLAS does. Nothing in JARVIS or ATLAS needs to change for TITAN to run standalone; the steps below are what JARVIS would add to delegate to it.

## 1. Discover and install

1. Install TITAN into the JARVIS Python environment (shares `jsonschema` with ATLAS, so no new third-party packages):

   ```powershell
   python -m pip install -e D:\TITAN
   ```

2. Read `D:\TITAN\agent.json` (same keys as ATLAS's manifest): `agent_id` `titan`, `protocol_version` `1.0`, 14 `supported_task_categories`, `routing_keywords`, 16 `available_tools`, `conditional_permissions`, `entry_point` `titan:execute_task`. Keywords are hints only; TITAN classifies objectives semantically itself and returns `needs_clarification` with a routing suggestion for requests outside business intelligence.
3. Health check: `python -m titan --health` (exit 0 when the manifest, registry, version, dependency and knowledge base agree).

## 2. Call TITAN

```python
import asyncio
from titan import execute_task
from titan.schemas import ExecutionContext

async def delegate_to_titan(objective: str, user_query: str, brief: dict | None, gateway=None, cancel=None):
    host = ExecutionContext(
        allowed_tools=frozenset({"business_idea_validator", "roadmap_generator", "business_model_analyzer",
                                 "customer_segmentation_assistant", "business_report_generator"}),
        permissions=frozenset({"model_use"}) if gateway else frozenset(),
        cancel=cancel,            # asyncio.Event set by JARVIS to cancel
        model_timeout=45,
        retry_limit=1,
    )
    request = {
        "protocol_version": "1.0", "task_id": "jarvis-123", "agent_id": "titan",
        "query": user_query, "objective": objective,
        "allowed_tools": sorted(host.allowed_tools),
        "context": {"brief": brief or {}, "use_model": gateway is not None},
        "deadline_seconds": 60, "max_model_calls": 3, "max_output_tokens": 3000,
    }
    result = await execute_task(request, host, gateway)
    return result.to_dict()
```

Grant only the tools the task needs; a tool must appear in both `request.allowed_tools` and `host.allowed_tools`. An ATLAS `ExecutionContext` instance is also accepted, so one host builder can serve both specialists.

For a separate process, run `python -m titan --request -` and write one JSON request to stdin; the reply is the protocol JSON on stdout. That path uses the standalone (mock or loopback) gateways only.

## 3. Model gateway (Mode B)

TITAN needs an object with `async complete(request)`. JARVIS's router (`core.llm_router.chat(messages, tier=..., cancel=threading.Event, timeout=..., task=...) -> LLMResult(text, tool_calls, provider, model)`, raising `LLMError(kind=...)`) already handles provider order, keys and OmniRoute, so TITAN needs no keys of its own. A minimal adapter:

```python
import asyncio, json, threading
from core import llm_router                      # JARVIS
from titan.gateway import ModelReply, RateLimited

class JarvisRouterGateway:
    def __init__(self, tier="fast", task=None):
        self.tier, self.task = tier, task

    async def complete(self, request):
        cancel = threading.Event()
        # The router does not enforce JSON schemas, so state the schema in the prompt.
        messages = [*request.messages, {"role": "system", "content":
                    "Reply with one JSON object matching this schema, no prose: " + json.dumps(request.schema)}]
        try:
            result = await asyncio.to_thread(llm_router.chat, messages, tier=self.tier,
                                             cancel=cancel, timeout=60, task=self.task)
        except asyncio.CancelledError:
            cancel.set()          # stop the worker thread's provider call
            raise
        except llm_router.LLMError as exc:
            if exc.kind == "quota":
                raise RateLimited(5) from exc
            raise
        return ModelReply(result.text)   # token usage is not reported by the router
```

**Status: untested sketch.** It follows the router's signature as read from `core/llm_router.py`, but it was not executed because JARVIS was not run during TITAN's development. Points to check: the router's message format for a second system message, whether `tier`/`task` should map to a JARVIS task profile, and that `max_tokens` is honoured (TITAN rejects replies whose reported output exceeds it; this adapter reports none). Usage will show `usage_reported_calls: 0`, meaning tokens are unknown.

## 4. Research (ORACLE) and files

Pass `research_lookup=async_fn` on the context and grant `research_read` plus `authorized_research_adapter` to let TITAN request documents. The function receives `{"query", "max_results", "source_types"}` and returns documents in the schema in [API requirements](API_REQUIREMENTS.md). JARVIS or ORACLE owns fetching, licences, robots rules and access control. Documents can also be passed directly in `context.evidence`. Either way TITAN quarantines instruction-like text and grades every source.

For CSV analysis, put approved bytes in `ExecutionContext.files` under an opaque ID, grant `file_read` and `csv_analyzer`, and reference the ID in a step.

## 5. Memory

JARVIS owns storage location, consent and retention. Create one `ScopedMemory` per project and write only what the user approved:

```python
from pathlib import Path
from titan.memory import ScopedMemory

store = ScopedMemory(Path(r"D:\Jarvis_Upgraded\memory\titan.sqlite"), "user-project-1")
store.put("idea-clinics", "business_idea", {"title": "Clinic websites", "brief": brief},
          "User approved saving this idea on 2026-11-29", approved=True)
host = ExecutionContext(memory=store, approved_memory_ids=frozenset({"idea-clinics"}),
                        permissions=frozenset({"memory_read"}), allowed_tools=frozenset({"business_idea_validator"}))
# request["context"]["memory_ids"] = ["idea-clinics"]
```

TITAN reads only listed IDs, never writes memory during a task and never sees conversation history. `export()`, `history()` and `delete()` support user requests to see or remove stored data.

## 6. Using the result

- `status` tells JARVIS what to do next: `needs_clarification` → ask the user the `clarification_question` steps; `blocked` with `requires_confirmation: true` → show the `action_proposal` and ask the user before any real-world action; `partial` → present findings with the failed verification entries and limitations; `cancelled` → findings may still contain completed steps.
- Treat finding labels as evidence status. Do not restate `[Unverified]` or `[Assumption]` findings as facts in the final answer.
- `delegation_suggestion` steps are recommendations; JARVIS decides whether to start ATLAS, ORACLE, FORGE or others and what to share with them. Namespace source IDs by task when merging several agents' results (both agents use `task-input`).
- `suggested_next_steps` types other than `delegation_suggestion` are TITAN additions (see [protocol compatibility](PROTOCOL_COMPATIBILITY.md)); ignore unknown types if the orchestrator does not support them yet.
