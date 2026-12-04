# NEXUS — strategic reasoning and critical-review specialist for JARVIS

NEXUS analyses decisions and reviews other specialists' conclusions. It compares alternatives with exact arithmetic, enforces hard constraints, finds the input values at which a recommendation changes, audits assumptions, checks arguments for specific weaknesses, maps system dependencies and feedback loops, and reviews ATLAS/TITAN/FORGE/ORACLE reports finding by finding — without majority voting. It recommends only when the inputs justify it and says what would change the recommendation.

It is **analysis only**: no tool can execute, purchase, deploy, send, delete or change anything. JARVIS stays the orchestrator and the user makes the decision.

## Install and check

```powershell
cd D:\NEXUS
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e .
.\.venv\Scripts\python.exe -m nexus --health
```

Python 3.13+, one dependency (`jsonschema`, the same one ATLAS and TITAN use). No model or API key is needed for the deterministic analyses.

## Use it

Every command below was run during development (see `tests/integration/test_cli.py`).

```powershell
python -m nexus --query "Evaluate the best strategy for improving my AI assistant"
python -m nexus --mode decision --query "Compare three software architectures"
python -m nexus --mode first-principles --query "Why is my application slow?"
python -m nexus --mode review --input examples/specialist_reports.json
python -m nexus --mode scenarios --input examples/decision_scenarios.json
python -m nexus --input examples/decision_matrix.json --json
python -m nexus --mock --query "Test strategic reasoning workflow"
python -m nexus --interactive
python -m nexus --list-tools [--json]
python -m nexus --diagnostics ollama
python -m nexus --eval
Get-Content request.json | python -m nexus --request -
```

`--input` merges a JSON file into `request.context` (a bare list is treated as specialist reports). `--json` prints the protocol 1.0 result. Model assistance is off unless you pass `--mock` or `--use-model --provider ollama|openai`.

From Python (this is how JARVIS calls it):

```python
from nexus import execute_task, ExecutionContext
result = await execute_task(request_dict, ExecutionContext(allowed_tools=frozenset({...})), gateway=None)
```

## What goes in `context`

Structured data gives exact results; free text gives pattern-based checks and clarifying questions.

| Key | Analysis |
|---|---|
| `decision` | weighted matrix + hard constraints + weight sensitivity (+ Pareto in deep mode) |
| `scenarios`, `regret`, `expected_value`, `decision_tree`, `cost_benefit`, `sensitivity` | decisions under uncertainty |
| `allocation`, `reversibility` | resource allocation, opportunity cost, one-way vs two-way doors |
| `assumptions`, `argument`, `problem`, `consequences`, `system`, `decompose` | reasoning tools |
| `risks`, `premortem`, `postmortem`, `roadmap`, `experiment` | strategy tools |
| `reports`, `opinions`, `positions`, `evidence` | cross-agent review and disagreement analysis |
| `proposal` | devil's advocate |
| `mode`, `depth`, `use_model`, `steps`, `memory_ids`, `review_round`, `new_evidence` | control |

Input schemas: `python -m nexus --list-tools --json`. Worked examples: `examples/`.

## Verified status (2026-11-30)

| Area | Status |
|---|---|
| 115 automated tests (unit, integration, security, CLI, contract) | VERIFIED — all pass, none skipped |
| Protocol 1.0 compatibility with ATLAS, TITAN, FORGE and ORACLE code | VERIFIED against the local reference implementations |
| 33-case reasoning evaluation | VERIFIED — 33/33, repeat runs identical |
| Model-assisted extraction and critique | MOCK_TESTED only (no model provider was running) |
| Same-model baseline comparison | BLOCKED (needs Ollama or another provider) |
| Live JARVIS integration (router adapter, registry, UI) | NOT_IMPLEMENTED here — documented adapter is untested |
| Free-text generalisation | PARTIAL — see the probe results in `reports/EVALUATION_RESULTS.md` |

## Reports

[Architecture](reports/ARCHITECTURE.md) · [API requirements](reports/API_REQUIREMENTS.md) · [Strategic capabilities](reports/STRATEGIC_CAPABILITIES.md) · [Decision methods](reports/DECISION_METHODS.md) · [Cross-agent review](reports/CROSS_AGENT_REVIEW.md) · [Protocol compatibility](reports/PROTOCOL_COMPATIBILITY.md) · [Evaluation results](reports/EVALUATION_RESULTS.md) · [Security](reports/SECURITY.md) · [Performance](reports/PERFORMANCE.md) · [JARVIS integration](reports/JARVIS_INTEGRATION.md) · [Remaining limitations](reports/REMAINING_LIMITATIONS.md)

## Tests

```powershell
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -t .
.\.venv\Scripts\python.exe -B -m evaluations.run
.\.venv\Scripts\python.exe -B -m evaluations.probes
.\.venv\Scripts\python.exe -B -m evaluations.measure
```
