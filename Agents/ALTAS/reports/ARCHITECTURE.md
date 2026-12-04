# ATLAS architecture

## Baseline and ownership

The supplied D:\ALTAS directory was empty and had no Git repository or existing dependencies. Development used an isolated Python 3.13 virtual environment. The package, manifest, examples and tests live in that directory. Registry and gateway interfaces are contracts for a future integration.

## One task from request to result

1. Parse the v1 envelope, copy JSON data and validate the agent ID, task ID, budgets and required fields.
2. Check sensitive input and task scope. Resolve an explicitly approved template or analytical preference when the host supplied one.
3. Identify the required concept or operation from the delegated objective, supported query patterns or typed steps. Missing assumptions produce clarification.
4. Intersect task and host tool grants. Check every step's schema, required permission and constraints before starting an adapter or parser.
5. Retrieve up to three relevant public notes, read an authorized file snapshot, or ask the injected source adapter for a specific economic series. Decimal tools use the supplied inputs directly.
6. Run the numerical or source checks. Each step produces findings, calculations, risks, assumptions, verification records or limitations. Check each result bundle before merging it.
7. Assemble the protocol result. A failed reconciliation or research check yields a partial result. The optional report tool composes the accumulated evidence in memory. The host decides whether to export or delegate.

The knowledge index is loaded once from package data. It caches public material only. An optional model can select evidence IDs through a JSON reply or a typed function call. All displayed educational claims come from the selected records. Inputs to the model omit file bytes, private memory records and tool outputs.

## Modules

| Module | Responsibility |
|---|---|
| `schemas.py` | Wire envelope, result status and trusted host context |
| `agent.py`, `workflow.py` | Goal interpretation, grant checks, deadlines, cancellation and synthesis |
| `gateway.py` | Shared model interface, mock fixtures, optional async loopback transport and accounting |
| `tools/finance.py` | Interest, ratios, balance identities, budgets, cash plans and repeat-period scenarios |
| `tools/contracts.py`, `tools/registry.py` | Typed tool discovery, request and output validation, in-memory report generation |
| `tools/research.py`, `verification.py` | Dated observations, publisher checks, conflicts, units and evidence attachment |
| `tools/documents.py`, `tools/reader_worker.py` | Bounded document parsing using a fixed child process |
| `knowledge/` | Original educational notes with concept aliases, publisher URLs and review dates |
| `memory.py` | Explicitly approved, quota-limited SQLite records partitioned by project |

## Analytical conventions

All forecasts carry the hypothetical basis. Caller inputs can carry `actual` or `user_supplied` labels. A reported actual amount remains a caller assertion. Decimal strings across the wire preserve precision. Core tools use 60 significant digits internally. The presentation layer may apply currency-specific rounding. The break-even tool rounds up to the next whole unit and verifies that one fewer unit would fall short.

The income statement uses all income and all expenses for one period. The cash-flow statement separately accepts operating, financing, investing and currency translation effects. An accounting identity mismatch is evidence of a discrepancy and does not identify its cause. Current ratios require a positive denominator. The percentage-change tool requires a positive starting value.

Business scenarios calculate cash at startup and at the end of the projection. Inputs specify one volume and cost structure per scenario, a common period, repeat count, starting cash and a list of one-time costs. Fixed sales and cost assumptions are disclosed with each comparison. Projected profit and cash are distinct outputs.

Economic series comparisons use the same unit and two explicit observation dates. Subtracting percentage levels produces percentage points. The adapter owns series semantics such as population, geography, frequency and seasonal adjustment. The host can set freshness for its series.

## Extending ATLAS

A new tool supplies a `Tool` descriptor, closed input schema, output bundle and tests. Update both copies of the manifest for discovery. Their equality and registry agreement are tested. Add a small sourced note to `atlas/knowledge/notes.json` to extend retrieval. Record a publication date when known and always include the review date. Keep mathematical methods in Python. Tests and the synthetic evaluation runner are the regression boundary for changes.
