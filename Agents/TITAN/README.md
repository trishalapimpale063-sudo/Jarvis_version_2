# TITAN

TITAN is the business-intelligence specialist for the JARVIS multi-agent system. It evaluates business ideas, sizes markets, compares competitors, analyses customers, business models, product priorities, pricing and marketing metrics, applies strategic frameworks and builds execution roadmaps. It speaks the same protocol 1.0 as ATLAS and returns structured, evidence-labelled findings to JARVIS.

TITAN is not a chatbot told to act like a consultant. Arithmetic runs in deterministic Python tools. Every claim carries an evidence label. A verification layer removes invented market figures, outcome guarantees, deceptive advice and recommendations that contradict the evidence. TITAN never acts in the world: spending, publishing, messaging, contracts and registration come back to JARVIS as proposals that need the user's approval.

## Quick start (Windows, from `D:\TITAN`)

The project virtual environment already contains Python 3.13 and the single runtime dependency (`jsonschema`).

```powershell
.\.venv\Scripts\python -m titan --health
```

```powershell
.\.venv\Scripts\python -m titan --query "Evaluate whether an AI-powered website development service could become a viable business."
```

```powershell
.\.venv\Scripts\python -m titan --query "Is my clinic website idea viable?" --brief examples\brief.json
```

```powershell
.\.venv\Scripts\python -m titan --request examples\request.json
```

```powershell
.\.venv\Scripts\python -m titan --query "Calculate CAC with marketing spend of INR 50000 and 25 new customers" --json
```

The first query returns `needs_clarification`: the idea names a solution but no customer or problem, so TITAN explains the gaps, asks clarifying questions, proposes validation experiments and suggests FORGE, ATLAS and ORACLE. The brief example returns a "promising but unproven" assessment with its evidence. The request example compares a price with competitor observations and tests a launch discount.

Other commands: `--interactive`, `--list-tools`, `--kb-diagnostics`, `--diagnostics --mode ollama|openai`, `--use-model` (mock model path), `--report`, `--file ID=PATH` (CSV snapshot), `--evidence docs.json`, `--grant TOOL`. Structured requests always print protocol JSON. Exit code 0 means `completed`; 2 means any other task status; 1 means a failed health or provider diagnostic.

## Model modes

| Mode | How | Credentials |
|---|---|---|
| C. Mock (default) | `MockGateway` fixtures; deterministic, offline | none |
| A. Standalone | `--mode ollama` (loopback Ollama) or `--mode openai` (OpenAI-compatible endpoint, default `http://127.0.0.1:20128/v1`, e.g. a local OmniRoute) | process environment only (`.env.example`); remote endpoints need `--allow-remote` |
| B. JARVIS | JARVIS passes its own gateway adapter to `execute_task`; see [JARVIS integration](reports/JARVIS_INTEGRATION.md) | none in TITAN |

Most capabilities need no model at all. A model adds labelled hypotheses (candidate customers, competitor categories, risks) to the deterministic analysis; it is never used for arithmetic.

## Install elsewhere

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\python -m pip install -e .
```

Python 3.13 or later is required. There are no optional extras: the standalone transports use the standard library.

## Test and evaluate

```powershell
.\.venv\Scripts\python -m unittest discover -s tests -t .
```

```powershell
.\.venv\Scripts\python -m evaluations.run --write
```

At delivery: 104 tests pass, and all 20 evaluation cases meet their reference expectations. The contract tests import ATLAS read-only from `D:\ALTAS` (override with `TITAN_ATLAS_PATH`). See [evaluation results](reports/EVALUATION_RESULTS.md) for what the offline evaluation does and does not show.

## Acceptance criteria

| Criterion | State |
|---|---|
| Independent Python package execution | Done (`python -m titan`, `import titan`) |
| Compatibility with ATLAS's protocol | Done and tested against the ATLAS code; JARVIS's own registry and orchestrator were not run |
| Valid agent manifest | Done (`agent.json`, same keys as ATLAS, tested against the registry) |
| Injectable model gateway | Done (ATLAS-compatible; tested with ATLAS reply/rate-limit classes) |
| Mock execution without credentials | Done |
| Idea evaluation, market sizing, competitor comparison, business models, prioritization, customer intelligence, marketing metrics, pricing | Done (deterministic tools, tested) |
| Source provenance and assumption validation | Done |
| Roadmap generation, structured results, delegation recommendations | Done |
| Scoped memory | Done (host-managed SQLite, versioned) |
| Timeout and cancellation | Done (tested) |
| Security and permission enforcement | Done (tested) |
| Automated tests | Done (104) |
| Performance measurements | Done (offline; see evaluation results) |
| Integration instructions | Written; the JARVIS gateway adapter in them is an untested sketch |
| Live model behaviour | **Not verified**: no Ollama or OmniRoute endpoint was running during development |
| Live web research | **Not available in TITAN by design**: needs a host research adapter (ORACLE) |

## Project guide

- [Architecture](reports/ARCHITECTURE.md) — workflow, modules, evidence model, status rules
- [Business capabilities](reports/BUSINESS_CAPABILITIES.md) — what each module does and refuses to do
- [API and dependency requirements](reports/API_REQUIREMENTS.md) — request fields, tools, gateway and adapter contracts
- [Protocol compatibility](reports/PROTOCOL_COMPATIBILITY.md) — what matches ATLAS exactly and what TITAN adds
- [JARVIS integration](reports/JARVIS_INTEGRATION.md) — discovery, gateway adapter, research, memory, combining results
- [Security](reports/SECURITY.md) — permissions, screening, injection handling, data protection
- [Evaluation results](reports/EVALUATION_RESULTS.md) — generated by the evaluation runner
- [Remaining limitations](reports/REMAINING_LIMITATIONS.md) — what is mocked, partial or blocked

## Layout

```
titan/            package: agent, workflow, schemas, gateway, verification, collaboration, memory, safety
titan/tools/      16 typed tools (calculators, analysers, research, CSV, roadmap, report) + registry
titan/knowledge/  35 attributed reference notes and phrase-match retrieval
titan/prompts/    model system prompt
tests/            unit, integration, contract (ATLAS), security and CLI tests
evaluations/      20 professional cases, rubric scorer, live-comparison mode
examples/         sample brief and protocol request
reports/          documentation listed above
```

TITAN does not modify JARVIS or ATLAS. Both were read, not written.
