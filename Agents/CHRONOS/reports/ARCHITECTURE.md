# Architecture

CHRONOS has two entry points with different authority. The asynchronous specialist entry point accepts a version 1.0 request and returns analysis, a proposal or a scoped read. The local operator API owns project revisions, claims, approvals, verifier callbacks and reminder persistence. No worker or timer starts on import.

| Layer | Responsibility | Implementation |
|---|---|---|
| Discovery and envelope | Validate the peer request and serialize the result | `agent.json`, `schemas.py`, `agent.py`, `registry.py` |
| Planning | Build bounded tasks, allocate specialists, propose service operations | `planning.py`, `integrations.py`, `consult.py` |
| Algorithms | Validate prerequisites, calculate slack, allocate resource intervals, expand recurrence | `workflow.py`, `scheduling.py`, `operations.py` |
| Persistence | Version the schema and persist attempts, events, approvals and snapshots transactionally | `database.py`, `repository.py` |
| Outcomes | Accept a scoped peer receipt, verify a specific artifact and build a progress view | `collaboration.py`, `verification.py`, `projects.py` |
| Personal operations | Reminders, briefings, calendar snapshots and opt-in memory | `productivity.py` |

The 1.1 readiness review started from an existing Python package, nine peer contract references, a built wheel, a local environment and 37 regression tests. The workspace has no Git metadata. The standalone queue supports local workflows. Production execution belongs to the existing JARVIS task engine.

The [workflow engine](WORKFLOW_ENGINE.md), [scheduler](SCHEDULING_ENGINE.md), [state machine](TASK_STATE_MACHINE.md) and [recovery guide](PERSISTENCE_AND_RECOVERY.md) cover execution semantics. The [capability inventory](OPERATIONS_CAPABILITIES.md), [gateway API](API_REQUIREMENTS.md), [security boundary](SECURITY.md), [coordination guide](MULTI_AGENT_COORDINATION.md) and [verification guide](EXECUTION_VERIFICATION.md) describe the host interfaces.

