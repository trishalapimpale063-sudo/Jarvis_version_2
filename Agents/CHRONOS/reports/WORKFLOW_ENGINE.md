# Workflow engine

The workflow document is ordinary JSON. Supply an ID, objective and 1–128 tasks. Each task requires an ID, title, specialist, expected output, nonempty acceptance criteria and a positive effort estimate in minutes. Optional fields include inputs, objective, description, operation, permissions, priorities, resources, budgets, deadline, earliest start, retry limit, verification criteria and progress weight. The runnable [software fixture](../examples/software.json) illustrates the format.

| Field | Meaning |
|---|---|
| `needs` | Each predecessor must reach verified success. A failed, skipped or cancelled requirement blocks the dependent. |
| `optional` | Wait until each listed predecessor is terminal. Continue after a terminal failure or skip. An uncertain outcome continues to block. |
| `when` | A verified predecessor’s outcome label must equal the requested value. A mismatch skips the branch. |
| `entry_tasks` | When supplied, these must match the graph roots. |
| `milestones` | Named groups of task IDs. Every member needs verified success to achieve the milestone. |
| `inputs`, `outputs` on the workflow | Named logical artifact types, using text, reference, number or object. The host validates actual artifacts. |
| `operation` | One of specialist review, artifact preparation, verification, approval, local update or external action, using the wire names in the schema. |
| `action` | Exact tool, target reference and SHA-256 of canonical JSON arguments for an effectful action. An unbound proposal cannot receive effect approval. |

Validation rejects duplicate IDs, missing references, cycles, contradictory dependency policies, impossible individual assignments, invalid dates and unknown fields. Topological sorting gives deterministic dependency order. The scheduler and queue both consult the validated graph. A project is proposed until an operator authorizes the revision.

A revision proposal compares old and new finish estimates, affected descendants, budgets, capacities and acceptance checks. `projects.revise` requires the exact document digest and an idle proposed or paused project. It rejects edits affecting attempted or terminal work. It retains earlier revisions and checkpoints, clears prior approvals and returns the project to proposal review. Add a follow-up task to revise an already verified deliverable.

