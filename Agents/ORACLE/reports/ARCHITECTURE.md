# Architecture

ORACLE accepts one delegated research objective at a time. The wire request carries the question, constraints and budgets. A separate host object supplies authorized bytes, read-only providers, a cancellation event, optional memory and an injected model gateway. JARVIS owns dispatch and any follow-up delegation.

## Execution path

| Stage | Behavior and implementation |
| --- | --- |
| Intake | `schemas.py` validates the protocol envelope. `policy.py` checks task scope and an optional asynchronous host policy. A plain wire dictionary cannot supply host grants. |
| Planning | `planner.py` chooses a mode from the question form and research intent, splits explicit subquestions and adds specialty-specific search facets. The host can override the mode. An authorized gateway can suggest bounded alternative queries. |
| Discovery | `providers.py` and `wiki.py` normalize Crossref, Wikimedia, host lookup and synthetic records. Capabilities and access levels travel with results. Publication date, domain and language filters apply locally across providers. |
| Retrieval | `network.py` validates and pins public destinations and checks publisher rules at each redirect. `documents.py` extracts bounded passages. `reader_worker.py` isolates PDF and Office parsing in a short-lived process. |
| Indexing | `records.py` builds a task-local inverted index. Canonical document identity, content hashes and passage identity support updates, duplicate rejection and exact citation lookup. |
| Verification | `verification.py` checks access, source quality, polarity, numbers, scope, currentness, associations and citations. It preserves both sides of a disagreement. |
| Synthesis | `workflow.py`, `comparison.py` and `interpretation.py` assemble claim verdicts, attributable observations, evidence by criterion, study methods and release timelines. A model can rank an explicitly authorized excerpt set. |
| Delivery | `reporting.py` exports wire JSON, detailed JSON, Markdown, text and CSV. The graph contains relationships with concrete source and passage identifiers. |
| Continuation | `storage.py` holds host-owned volatile checkpoints and separately manages opt-in, project-scoped SQLite retention. |

The registry describes 16 tools with input/output types, permissions, resource limits and named coverage tests. Each caller-selectable operation checks both tool allowlists and its host permission. Internal citation checks still protect the integrity of every report. The detailed package is available as `await oracle.workflow.research(request, host, gateway)`. JARVIS uses `await oracle.execute_task(request, host, gateway)`.

## Bounded execution

Quick, standard, deep, verify, academic and documents modes each cap branches, searches, documents and passages. When a deep, academic or verification search ends with missing or conflicting passages, the planner can issue a targeted follow-up within the remaining search budget. Independent agreement can end a verification search early. Search failures disable further attempts against that provider during the task. Public document retrieval runs in groups of at most three. Task cancellation joins in-flight workflow coroutines.

Retained research is explicit. `ScopedMemory.save` accepts an approved JSON payload, including a summary, prior claims, preferences or a reusable template. Replacing an item increments its version. The host chooses the database and scope. The agent can use selected historical summaries as assumptions requiring re-verification. Reading, exporting and deleting retained material are host operations.

The initial checkout contained no files or Git repository. The reference audit examined sibling specialists and JARVIS routing source read-only. The source and wheel live entirely in ORACLE.
