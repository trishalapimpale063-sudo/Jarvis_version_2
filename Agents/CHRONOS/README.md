# CHRONOS

CHRONOS 1.1 is the operations specialist for JARVIS. It turns objectives into reviewable workflows, schedules tasks under resource limits, and tracks evidence for completed work. It runs on demand as a Python 3.13 package. The default command produces a proposal and exits.

## Run the installed copy

From the CHRONOS directory in PowerShell, use the included workspace-local interpreter.

```powershell
.\.venv\Scripts\python.exe -m chronos --health
.\.venv\Scripts\python.exe -m chronos --mock --query "Build an interactive website for a study club"
.\.venv\Scripts\python.exe -m chronos --mode schedule --input examples/software.json --start 2026-12-01T09:00:00Z
.\.venv\Scripts\python.exe -m chronos --evaluate
```

The software fixture has four tasks and two slots. Its two independent inputs take 20 and 15 minutes. The 45-minute build waits for both. A 15-minute privacy review follows the build. With the start above, the proposed finish is 10:20 UTC. The result envelope carries the schedule in `calculations[0].inputs`.

## Install elsewhere

Run `python -m pip install .` from the source directory in a Python 3.13 environment, or install `dist/chronos_operations_agent-1.1.0-py3-none-any.whl`. Windows installs the small IANA time-zone database. Discovery, planning and simulation work offline after installation. The distribution provides both the `chronos` command and `python -m chronos`.

## Use a local project

```powershell
python -m chronos --mode create --input examples/software.json --db example.sqlite
python -m chronos --mode status --project-id software-demo --db example.sqlite
python -m chronos --mode authorize --project-id software-demo --db example.sqlite
python -m chronos --mode report --project-id software-demo --db example.sqlite --format markdown
```

`create` persists a proposed revision. `authorize` is a trusted local operator command that enables eligibility checks. A host worker still needs permissions, an available slot and applicable action approval to claim work. The CLI does not launch specialist processes. A simulation writes no project state.

## Calendar availability and reminders

Read the free intervals in the example calendar with the following command.

```powershell
python -m chronos --mode availability --input examples/availability.json --calendar-snapshot examples/calendar.json
```

The snapshot maps calendar IDs to booked intervals. Pass the returned `available_windows` alongside `workflow` and `start` to `--mode schedule` or `simulate`. If the calendar has no free time, an empty `available_windows` leaves all tasks unscheduled.

A reminder JSON file takes an `id`, `title`, offset-aware `scheduled` instant and IANA `timezone`. The default destination is the local CHRONOS inbox. The following commands use an explicitly selected database and scope.

```powershell
python -m chronos --mode reminder-save --project-id study --db study.sqlite --input examples/reminder.json
python -m chronos --mode reminder-deliver --project-id study --db study.sqlite
python -m chronos --mode reminder-inbox --project-id study --db study.sqlite
```

Each delivery invocation processes one due local item. The latest 250 inbox entries per scope survive restart. Use `reminder-edit` with the revised JSON or `reminder-control --reminder-id ID --action pause|resume|cancel|snooze`. Snoozing also takes `--until` with a later instant. A host must invoke due checks while the computer is awake. Delivery confirms an inbox entry. User attention and operating-system notifications require separate evidence.

## Python entry point

```python
import asyncio
from chronos import execute_task
from chronos.schemas import ExecutionContext

request = {
    "protocol_version": "1.0", "agent_id": "chronos", "task_id": "study-plan",
    "query": "Prepare a revision plan", "objective": "Prepare a revision plan",
    "context": {"mode": "project", "template": "study"}, "allowed_tools": ["project"],
}
ctx = ExecutionContext(allowed_tools=frozenset({"project"}))
result = asyncio.run(execute_task(request, ctx))
proposal = result.calculations[0]["inputs"]["workflow"]
```

## Find the right interface

| Need | Interface |
|---|---|
| Validate a workflow or examine slack | `--mode workflow`, `--mode critical-path` |
| Simulate with a fixed clock | `--mode simulate --start <offset timestamp>` |
| Plan from requirements | `--mode project --input examples/requirements.json` |
| Review a restart | `--mode recover --workflow-id <id> --db <path>` |
| Inspect the last verified checkpoint | `--mode recovery --project-id <id> --db <path>` |
| Inspect supported tools and schemas | `--list-tools`, `--manifest` |
| Inspect model configuration | `--diagnostics`, or explicitly selected `--provider --diagnostics` |
| Run offline acceptance fixtures | `--evaluate` |
| Reproduce the full suite, including installed peer contracts | `python -B -m evaluations.run` with the contract-tests extra and reference installations |

## Engineering reports

Start with the [evaluation results](reports/EVALUATION_RESULTS.md), [protocol compatibility](reports/PROTOCOL_COMPATIBILITY.md), [JARVIS integration guide](reports/JARVIS_INTEGRATION.md) and [remaining limitations](reports/REMAINING_LIMITATIONS.md). The [architecture](reports/ARCHITECTURE.md) links the component reports. The [performance measurements](reports/PERFORMANCE.md) and [resource requirements](reports/RESOURCE_REQUIREMENTS.md) describe this build on the development machine.

