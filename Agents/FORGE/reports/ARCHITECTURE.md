# Architecture

FORGE is an in-process Python specialist with a one-shot CLI. The host supplies the project directory, grants, model, cancellation event and approval handle. The request supplies the objective and may narrow that authority. The initial development directory was empty and had no Git metadata or existing files to checkpoint. The ATLAS and TITAN packages provided read-only protocol references.

| Component | Responsibility |
| --- | --- |
| `schemas.py`, `agent.py` | Parse the v1 envelope, adopt host capabilities, preflight steps, supervise the deadline and serialize results |
| `contracts.py`, `workflow.py` | Declare 22 tool contracts, route objectives and run a task-local session |
| `workspace.py`, `index.py` | Authorize paths, bound reads, parse source and cache structural summaries by content hash |
| `analysis.py`, `checks.py`, `gitinfo.py` | Build module edges, locate cycles, classify references, review API and SQL assumptions, inspect storage and loose Git objects |
| `verification.py`, `isolation.py` | Reproduce supported assertions, test candidate substitutions, localize tracebacks and run reviewed snapshots through an isolated adapter |
| `patching.py` | Generate an anchored diff, bind approval to its digests, checkpoint bytes, publish and restore |
| `gateway.py`, `advice.py` | Adapt ATLAS-shaped requests, enforce call budgets and validate advisory replies |
| `knowledge.py`, `memory.py` | Retrieve bundled source notes, recommend specialists and manage user-approved project notes |
| `reporting.py`, `evaluation.py` | Summarize observed outcomes and exercise public entry points against labeled fixtures |

## From objective to evidence

A host may pass explicit steps. Otherwise FORGE matches the objective against example engineering intents. An authorized gateway can classify an ambiguous request against the subset of analysis tools the host permits. Repository scans prioritize filenames matching the objective and recognized build manifests. Python analysis uses the AST. JavaScript, TypeScript and Kotlin use lighter declaration and import extraction.

A session shares one index across compatible steps. The process keeps at most 128 parsed summaries. Each new task reads fresh eligible bytes and hashes them before reusing a summary. Mutations invalidate the session index. The host can discard the process to clear its cache.

## From evidence to change

A reproduced arithmetic mismatch can produce a unique operator substitution. A traceback can localize a missing import and identify a similar local module that exports the requested symbols. An explicit edit or model-supported proposal can target other supported languages. All proposals use one existing file and one unique anchor. The result contains a reviewable diff and approval ID.

Implementation recalculates the diff against current bytes and records a checkpoint. When the caller also grants verification, FORGE compares baseline and post-edit assertions, including previously passing cases that disappeared. A newly broken case triggers a scoped rollback. The parent orchestrator receives the result and retains control of any subsequent task.

## Integration boundary

Each call completes without a background process. JARVIS owns the UI, model credentials, orchestration, specialist dispatch and higher-level recovery. FORGE returns observations and recommendations. It uses an optional host-owned SQLite store for approved notes. No hosted database or additional model installation is required.
