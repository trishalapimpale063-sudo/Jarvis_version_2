# JARVIS integration

Register the root or packaged agent.json in the orchestrator's specialist registry. Resolve entry_point to oracle.execute_task. JARVIS owns routing, credentials, tenant identity, workspace approval and follow-up dispatch. This project supplies the integration interface without editing another specialist.

## Minimal dispatcher example

```python
import asyncio
from oracle import ExecutionContext, execute_task
from oracle.registry import REGISTRY

async def investigate():
    tools = frozenset(REGISTRY)
    host = ExecutionContext(
        allowed_tools=tools,
        permissions=frozenset({"file_read"}),
        files={"bulletin.txt": b"Orchid supports offline indexing."},
    )
    request = {
        "protocol_version": "1.0",
        "task_id": "titan-product-review-17",
        "agent_id": "oracle",
        "query": "Check the product bulletin.",
        "objective": "Verify the offline indexing claim.",
        "context": {
            "mode": "documents",
            "claims": ["Orchid supports offline indexing."],
            "requesting_agent": "titan",
        },
        "allowed_tools": sorted(tools),
        "deadline_seconds": 10,
        "max_model_calls": 0,
        "max_output_tokens": 0,
    }
    result = await execute_task(request, host, gateway=None)
    return result.to_dict()

print(asyncio.run(investigate())["summary"])
```

The example uses synthetic authorized data. Use the original task ID for provenance. For the graph, evidence rows, full metadata or study comparison cells, call the detailed research interface once and take both `report.result.to_dict()` and `report.export()` from the same run.

## Provider and model injection

- Supply one or more trusted providers implementing name, capabilities, async search(query, limit, filters) and async health(). Search returns bounded Source records. SearchResult snippets use access="snippet". Host lookup callbacks can instead use LookupProvider and return title, URL, snippet and optional publisher/date/language. Crossref uses the academic_lookup grant.
- Allow query export and grant research_read to contact a live provider. Grant web_read and add trusted approved_urls for direct public documents. Set allow_discovered_urls explicitly to retrieve normalized discovery results.
- Inject an object with async complete(ModelRequest) returning ModelReply. An optional async stream(request) can deliver reply chunks. Provide model_use and allow_query_export in the host and use_model in the request. The peer gateway fixtures passed the same interface. model_excerpt_uris further limits passage ranking to specific sources.
- The locally inspected JARVIS core/omniroute.py routes plain-text requests through OmniRoute and routes schema/tool requests through a different path. An integrated host must implement structured complete through its actual selected backend. The standalone OpenAI-compatible adapter is usable with an endpoint that supports the requested schema and function-call format.
- The dispatcher can consume suggested_next_steps entries with type delegation_suggestion. The target specialist receives a new task from JARVIS after the orchestrator decides to act.

## Continuation and memory

Create one oracle.storage.Checkpoints instance per authorized scope and pass it in ExecutionContext. Set the host cancel event to interrupt a task. Inspect the checkpoint with inspect(task_id). To resume, clear the event, retain the same task, provider identities, gateway, files, permissions and budgets, and add resume=true to request.context. Only one executor owns a task. An expired deadline, changed authorization or exhausted budget cannot be reset by resuming.

Use ScopedMemory(path, scope) for approved retention. Call save(id, payload) with only the material approved for retention. Store the source identifiers and dates with a saved summary. review(), export(ids), and delete(id) provide management. For research reuse, grant memory_read, select approved_memory_ids on the host, and pass the intersection in request.context.memory_ids. The resulting prior summary is identified as an assumption requiring fresh verification.

## Deployment evidence

The external specialist contract tests succeeded. Live JARVIS dispatch and merging of rich evidence packages have not been exercised. The local OmniRoute model-list probe returned Windows connection refused. No credential was read from the existing JARVIS configuration.
