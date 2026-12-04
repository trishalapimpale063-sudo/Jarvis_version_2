# Integrating a host

Install the wheel into the Python 3.13 environment the host uses for specialists. Load the packaged agent.json and resolve the declared `athena:execute_task` entry point. Use the narrow grants appropriate to each task.

```python
import asyncio
from athena import ExecutionContext, execute_task

request = {
    "protocol_version": "1.0",
    "task_id": "rotation-01",
    "agent_id": "athena",
    "query": "Find angular momentum for I=2 kg*m^2 and angular velocity -3 rad/s",
    "objective": "Check the sign and units",
    "allowed_tools": ["physics"],
    "constraints": ["offline"],
    "max_model_calls": 0,
}
host = ExecutionContext(allowed_tools=frozenset({"physics"}))
result = asyncio.run(execute_task(request, host, gateway=None))
print(result.summary)
```

This task gives −6 kg·m²/s about the selected axis. In an existing async host, await the entry point directly. Use `result.to_dict()` for the wire payload. Handle completed, partial, needs_clarification, cancelled, failed and blocked.

A deterministic tool can be invoked explicitly using `request.context = {"tool": "physics", "inputs": {...}}`. For retrieval, pass named bytes through `host.files` and grant file_read. For memory, pass a ScopedMemory instance and authorized scope identifiers through the trusted context. Use retain_in or learn_from in task context for consented persistence or personalization.

An existing async specialist gateway exposing complete(request) can be injected unchanged. A gateway replying with function calls must use the requested function name and schema. For a standalone OmniRoute-compatible service, configure the compatible endpoint using the settings in the API report. The inspected Windows JARVIS core.llm_router.chat is synchronous and has a different signature. Host wiring to that raw function needs a translating adapter and enforcement of provider budgets. It was not invoked during this build.

Render plots from the data-only specification in calculations[0].inputs. Send changed parameters through the same authorized visualization operation. Delivery of delegation suggestions, model access, production registration and rendering belong to the host.
