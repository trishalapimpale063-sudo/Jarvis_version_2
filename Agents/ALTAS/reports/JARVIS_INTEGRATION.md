# JARVIS integration

## Discover and authorize

Scan configured specialist directories for the declarative `agent.json` file. Parse it as JSON. Match agent ID, protocol version, categories and routing keywords against the host registry's policy. Resolve the approved package through a trusted package registry or a host-managed entry-point map. A manifest string alone confers no execution authority.

The importable package is `atlas`. The callable is `atlas.execute_task`. An orchestrator can alternatively launch the installed interpreter once per task with `-m atlas --request -` and send one JSON request on stdin. A fresh process uses the standalone adapters. For a shared JARVIS gateway, data adapter, cancellation event or memory handle, use the async Python interface.

## First integrated call

```python
import asyncio
from atlas import execute_task
from atlas.schemas import ExecutionContext

async def main():
    tools = frozenset({"statement_analyzer"})
    host = ExecutionContext(allowed_tools=tools)
    request = {
        "protocol_version": "1.0", "task_id": "demo-balance", "agent_id": "atlas",
        "query": "Does the example balance sheet reconcile?",
        "objective": "Check assets against liabilities and equity.",
        "allowed_tools": list(tools), "constraints": ["offline"],
        "context": {"steps": [{"tool": "statement_analyzer", "inputs": {
            "operation": "balance_sheet", "currency": "INR", "basis": "hypothetical",
            "assets": "900", "liabilities": "350", "equity": "550"
        }}]}, "max_model_calls": 0
    }
    result = await execute_task(request, host, gateway=None)
    assert result.status == "completed"
    assert result.calculations[0]["value"] == "0"
    print(result.to_dict())

asyncio.run(main())
```

For an educational task, set `context.use_model` to true, grant `model_use` in ExecutionContext and pass an adapter to the existing JARVIS gateway. The host adapter maps `ModelRequest` and `ModelReply` to its router. Keep provider credentials and subscription handling in JARVIS. Set the model and per-call timeout on the trusted context. Use `asyncio.Event()` for `cancel` and set it when the orchestrator cancels.

## Data and files

After approving a document, pass only that document's bytes under a short opaque ID in `ExecutionContext.files`. Grant `file_read` and the individual parser. The wire request references the ID. It cannot choose a filesystem path. Pass the corresponding workbook sheet name if needed. XLSX totals require literal values, a numeric amount column and a per-row currency column.

Grant `research_read` and `data_source_lookup` to use the host's source adapter. For example, a host may map the publisher name of a statistical office to its official hostname. Construct that mapping outside the request and resolve the requested series to its approved endpoint within the adapter. For a source already supplied by a user, `citation_validator` checks metadata separately. The observation schema is in [API requirements](API_REQUIREMENTS.md).

## Scoped memory

JARVIS owns the location, approval interaction and retention policy. Instantiate a separate scoped handle per project. `put` accepts a documented kind, provenance and explicit host approval. Reusing the item ID replaces its record atomically within the same scope. Use `get(id)`, `delete(id)` and `export()` for scoped access. The default per-scope limits are 64 entries and 65,536 bytes of record content and identifying fields.

```python
from dataclasses import replace
from pathlib import Path
from atlas.memory import ScopedMemory
from atlas.schemas import ExecutionContext

def build_approved_context(database: Path):
    store = ScopedMemory(database, "demo-project")
    store.put("brief", "preference", {"summary_style": "brief"},
              "User selected a brief summary for this project", approved=True)
    host = ExecutionContext()
    return replace(host, memory=store, approved_memory_ids=frozenset({"brief"}),
                   permissions=frozenset({"memory_read"}))
```

The database's parent directory must already exist. Supply `context.preference_id="brief"` on an authorized task to use that preference. Saved templates contain validated steps and can be selected by `template_id`. Template tools still require both task and host grants. Other supported memory kinds are a document label and SHA-256 digest, a dated public research reference, and project context with label, currency and period. The host can explicitly retrieve these records. Raw documents and full chat histories have no memory fields.

## Combine results

Check status, verification entries, limitations and source IDs before using a result. An inconsistent balance sheet may return a verified numerical difference and a partial status. A timed-out task may already contain completed steps. Match task IDs and retain the analytical basis when combining forecasts with actual statements. Namespace source IDs by task when merging multiple agents' results.

The startup workflow can return a structured delegation suggestion for ORACLE to validate demand. JARVIS decides whether to create a task and which information to share. ATLAS has no agent launcher or financial execution capability.
