# JARVIS integration

## Discovery and first task

Use the packaged `agent.json`, resolve `sentinel:execute_task` and call it with a version 1.0 request, a trusted execution context and an optional gateway. The following example runs against a synthetic dependency declaration and requires no other package.

```python
import asyncio
from sentinel import ExecutionContext, TaskRequest, execute_task

request = TaskRequest(
    protocol_version="1.0",
    task_id="review-001",
    agent_id="sentinel",
    query="Check the declared package version",
    objective="Identify applicable dependency advisories",
    context={"mode": "dependencies", "files": ["requirements.txt"]},
    constraints=["read only", "no network"],
    allowed_tools=["dependencies"],
    max_model_calls=0,
)
host = ExecutionContext(
    allowed_tools=frozenset({"dependencies"}),
    permissions=frozenset({"file_read"}),
    files={"requirements.txt": b"urllib3==1.26.4\n"},
)
result = asyncio.run(execute_task(request, host))
assert result.status == "completed"
assert result.calculations[0]["inputs"]["security_assessment"]["issues"][0]["rule"] == "DEP-ADVISORY"
```

The parent application's trusted task setup supplies byte snapshots, exact tool grants, cancellation, budgets and optional model identity. Prefer snapshots when another process can modify a project during review. Use `Workspace` for an explicitly selected local project. Pass an `AnalysisCache` for repeated supported source checks in one host project. A host-verified release digest can be supplied as `evidence_version`. SENTINEL does not derive an application version from a filename.

## Bind permissions at the runtime boundary

1. Authenticate the user, device and task before constructing an `Authority`. Register the allowed tools and operations independently of the manifest under review.
2. Derive the action from the actual validated tool arguments. Bind its argument digest, resource, task and agent to the grant. Call `desktop_decision(action, authority, native_classify, arguments)`, passing the trusted Windows classifier.
3. Treat only `ALLOW` as eligible for the host's remaining checks. Obtain a local confirmation when requested. Recheck identity, revocation, grant lifetime and exact arguments at execution. Consume single-use approvals and replay IDs atomically in the host.
4. Wire `ExecutionContext.cancel` to task cancellation. Limit concurrent assessments at admission. The returned recommendations and proposed delegations are data for the orchestrator.

A model consulting task also needs `model_consult` in both tool lists, `model_use` in the host permission set, and `use_model: true` in request context. Pass the existing gateway as the third argument. The zero-call local path remains available during an outage. Optional public OSV requests require a provider with separately approved package coordinates. [API requirements](API_REQUIREMENTS.md)

## UI and operator workflow

Read the status and coverage first, then the evidence-linked findings and check outcomes. A component owner may approve a FORGE correction and supply the corrected snapshot for verification. The reviewed configuration, affected scope and release digest belong with the final decision. A successful synthetic regression is valid only for the supplied fixture or declarative policy.

The existing specialist schemas and native Windows classifier passed the local integration suite. Deployment registration, desktop authentication, live relay binding, policy persistence, paid-provider credentials and actual Command Center rendering are host-side integration steps. The shipped interface and smoke tests allow the operator to verify those connections independently. [Protocol results](PROTOCOL_COMPATIBILITY.md) · [MUSE dashboard specification](DASHBOARD_SPEC.json)
