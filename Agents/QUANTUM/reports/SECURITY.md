# Security, privacy and responsible use

All controls below are enforced in code outside any language model. Tests: `tests/security/test_security.py` (14), plus permission, sandbox and memory tests in the unit and integration suites.

## Authority and permissions

- Host grants live in `ExecutionContext` (frozen dataclass). Plain dicts are refused as context, because a dict could have come from wire data.
- A tool runs only when listed in **both** `request.allowed_tools` and `ctx.allowed_tools`. Tools that need permissions also require the host grant: `file_read`, `model_training`, `model_use`, `deep_reasoning`, `benchmark_execute`, `artifact_write`, `memory_read`.
- Explicit step lists are fully checked (grants and schemas) before any step runs.
- The CLI is read-only by default. Training, writes and benchmark execution each need their own flag.

## Data access

- QUANTUM never opens paths itself. The host supplies authorised byte snapshots. Asking for a file the host did not supply → `missing_dataset`; without `file_read` → `blocked`.
- The CLI refuses symlinked dataset paths and files over the size budget (tested).
- Original bytes are never modified (hash re-checked). Derived data get new versions. Exports go only to the host workspace and only in inert formats (JSON, CSV, SVG, Markdown) through a content-addressed store with integrity checks and path containment (tampered artifacts and `../` IDs refused; tested).

## Unsafe formats and code execution

- pickle, joblib, dill, NumPy object files, HDF5, PyTorch and Keras checkpoints and legacy `.xls` are refused by extension **and** by magic bytes (a pickle renamed `.csv` is refused).
- XLSX: defusedxml hardening, a ZIP-bomb guard, macros never executed. SQLite: read-only authoriser.
- No tool executes arbitrary code. The training sandbox runs only allow-listed QUANTUM job functions (`forbidden_target` otherwise; tested with `os:system`). Child-process payloads are pickled over private pipes between QUANTUM's own parent and child; nothing read from disk or the network is ever unpickled.
- Trained models are stored as JSON parameters (linear models) or metadata only. QUANTUM never loads a serialized model.

## Untrusted content and prompt injection

- Dataset cells and column names, benchmark responses, specialist results and model replies are data.
- Instruction-like text is detected and reported as `[Untrusted content]`, and is never followed.
- Cell values are **never** sent to a model; only column names and types are, with instruction-like names masked (tested).
- Model replies cannot introduce columns: anything that is not an actual column is dropped (tested).
- Injected "mark this correct" text in agent results does not change scores (tested).
- **Outbound sanitisation:** every string QUANTUM returns is scanned, and instruction-like fragments are masked. This keeps text from untrusted sources from steering JARVIS's own model (tested: no injected phrase survives in the JSON result).
- Credentials in the request (API keys, tokens, passwords, Luhn-valid card numbers) → `blocked`, using the same detector as the peer agents.

## Prohibited and sensitive uses

Refused (`blocked`, `prohibited_use`):
- covert surveillance or tracking of people;
- psychological or behavioural profiling of individuals;
- biometric identification of people;
- discriminatory decision systems using protected attributes;
- fabricating or falsifying data, results, benchmarks or evidence.

Warned, not obeyed: requests to test until significant (p-hacking). Consequential domains (medical, legal, employment, credit, insurance, justice, admissions) add a risk and an action proposal for qualified human review. The quality audit flags direct identifiers, quasi-identifiers, protected attributes and special-category data, and recommends minimisation and pseudonymisation (SENTINEL delegation suggested). Clustering results warn against profiling individuals. Anomalies are never labelled attacks or failures; security questions are routed to SENTINEL.

These screens are regular-expression detectors: they catch common phrasings, not every paraphrase (see REMAINING_LIMITATIONS).

## Model providers and spending

- Standalone providers default to loopback. Remote endpoints need `allow_remote=True` and HTTPS.
- Plain HTTP is accepted for loopback only. No credentials in URLs; no proxy inheritance; no redirects (an auth header cannot be forwarded). A cancelled or timed-out call closes its connection at once, so no worker thread lingers and the provider stops generating.
- Keys come only from the environment (`.env.example` holds no values); a source scan for secret patterns is part of the tests.
- Paid calls happen only in benchmarks, with declared prices, a spending limit and the call budget.

## Memory and privacy

Memory is optional and scoped. It is written only by the host with `approved=True`, read only for IDs the host approves, uses closed kinds, caps records at 16 KB (no raw datasets) and refuses credential-shaped content. It supports versions, provenance, review, correction, deletion, export and retention purge. No telemetry is collected and nothing is uploaded. Drift monitoring runs only on data the host supplies.

## Changes to other systems

QUANTUM proposes; it never applies. It does not modify other agents, JARVIS routing, prompts, permissions or production models. Model approval and activation are user commands outside `execute_task`. A check confirmed that no file in JARVIS or the six peer projects was modified during development.
