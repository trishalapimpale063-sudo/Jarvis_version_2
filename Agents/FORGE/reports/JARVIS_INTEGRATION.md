# JARVIS integration

Install the wheel in the interpreter used by the orchestrator. Register the root `agent.json` in the existing trusted specialist registry. Resolve `forge:execute_task` using the same host policy as ATLAS and TITAN. The FORGE build has not registered itself or changed the desktop or Android application.

## First read-only task

Run this trusted caller from the extracted FORGE directory:

```python
import asyncio
from pathlib import Path
from forge import ExecutionContext, execute_task

async def main():
    tools = frozenset({"architecture"})
    host = ExecutionContext(
        workspace=str(Path("examples/review").resolve()),
        mode="analyze",
        allowed_tools=tools,
        permissions=frozenset({"file_read"}),
    )
    request = {
        "protocol_version": "1.0", "task_id": "review-001", "agent_id": "forge",
        "query": "Find architectural weaknesses",
        "objective": "Find the circular import and suggest a small change",
        "allowed_tools": sorted(tools), "constraints": ["offline"],
        "context": {"steps": [{"tool": "architecture", "inputs": {}}]},
        "deadline_seconds": 30, "max_model_calls": 0, "max_output_tokens": 0,
    }
    result = await execute_task(request, host, gateway=None)
    assert result.status == "completed", result.to_dict()
    print(result.findings[0]["data"]["findings"])

asyncio.run(main())
```

The expected finding is the cycle between `controllers.py` and `services.py`. For log-based debugging, choose `debug` and supply `inputs.log`. For an expected numeric regression, supply `inputs.cases` with objects containing `file`, `symbol`, numeric `args` and `expected`.

## Model and specialist coordination

Pass the same async gateway object already authorized by JARVIS. The host chooses the model, timeout, retry limit, and optional cancellation event. Grant `model_use` and set `request.context.use_model` to true. For code generation, select propose mode, grant `source_reader` and `propose`, and pass `context.model_path` for the reviewed file. Advice is labeled as an unverified recommendation until a host approves and verifies its effect.

The request never carries a provider key. JARVIS can route the injected gateway through OmniRoute. For cancellation, set the trusted `asyncio.Event` in `host.cancel`. A host that offers self-healing can consume structured errors and checkpoint IDs. FORGE bounds its own rate-limit retry and immediate rollback. It has no specialist dispatch loop. Delegations follow the peer shape with `type="delegation_suggestion"`, `agent_id` and `objective`.

## Approvals and verification

A proposal contains the file path, original digest, proposed digest, edit, approval ID, Git evidence and unified diff. The host displays it. Only after approval does it make a separate task in implement mode with the exact approval ID in the trusted context. Supply `file_read`, `file_write`, `test_run` and the `apply_patch` and `verify` tool grants to apply and rerun the bounded regressions. The README shows a complete CLI round trip. Display remaining failures and skipped tests in the command center.

For full Python unittest discovery, first request `test_snapshot`. Review the listed files and digests, then pass its SHA-256 in `host.reviewed_snapshot` and grant `isolated_tests` in verify mode. The optional `DockerUnittest(image)` adapter supplies a concrete runner. This build tested the host callback and stale-snapshot rejection with a fixture.

## Scoped memory

The host can construct `ScopedMemory(database_path)` in a private location. Derive the scope with `digest(str(workspace.root).encode())`. Derive the repository revision with `revision(inventory(workspace)[0])`. Save a short approved note with `save(scope, key, kind, summary, revision, approved=True)`. Review or export with the current revision. Delete with an explicit approval. Pass only host-approved note IDs to an indexed task and grant `memory_read`. Changed source marks a stored note stale. Architecture, convention, diagnosis, pattern, decision and reference are the supported note kinds.
