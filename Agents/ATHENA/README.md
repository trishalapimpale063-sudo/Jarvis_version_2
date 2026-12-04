# ATHENA

ATHENA is an offline-first academic specialist for Python 3.13 and JARVIS protocol 1.0. It solves supported problems, shows working, checks answers and asks learners to apply what they learned. Its 37 tools include symbolic math, unit-aware physics, chemistry, practice scoring, document retrieval and classroom simulations.

## Run in this workspace

From PowerShell in `D:\ATHENA`, use the prepared Python environment through the launcher.

```powershell
.\Run-ATHENA.ps1 --health
.\Run-ATHENA.ps1 --query "Derive the equation of an ellipse"
.\Run-ATHENA.ps1 --query "Solve (x^2-1)/(x-1)=0"
.\Run-ATHENA.ps1 --mode beginner --subject physics --query "Explain torque"
.\Run-ATHENA.ps1 --query "Balance Fe + O2 -> Fe2O3"
.\Run-ATHENA.ps1 --query "Plot ellipse" --json
.\Run-ATHENA.ps1 --interactive
```

In interactive tutoring, ask for an explanation, then type “I still don't understand” for a different approach. Use “quiz me on torque” to get a practice item and `/answer 12 N*m` to submit an answer. Type `/quit` to leave. A classroom assessment flag selects guided help. Use `--json` to see every check, source and visualization coordinate.

## Search a question bank

The two files in `examples/documents` are original demonstration material. This command returns Q1, Q2 and Q3 with their marks and source lines. Q4 belongs to the chapter after the requested boundary.

```powershell
.\Run-ATHENA.ps1 --mode documents --workspace examples/documents --query "Find 2-mark, 3-mark and 5-mark questions up to hyperconjugation"
```

Approve a directory containing just the educational files you want used. For other naming conventions, supply the two filenames in the tool inputs. If there are more than 20 hits, pass the returned `next_offset` as `offset` to continue.

## Install elsewhere

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install ".[pdf]"
.\.venv\Scripts\python -m athena --health
```

The wheel in `dist` is also independently installable. The base installation uses SymPy, jsonschema and defusedxml. The PDF extra adds pypdf. The default CLI starts without a server, account or model key.

## Test and integrate

```powershell
.\.venv\Scripts\python -B -m unittest discover -s tests -v
.\Run-ATHENA.ps1 --evaluate
.\Run-ATHENA.ps1 --list-tools
.\Run-ATHENA.ps1 --diagnostics knowledge
.\Run-ATHENA.ps1 --diagnostics provider
```

Tool discovery returns the accepted JSON inputs, resource limits and output schema for each operation. JARVIS calls `await athena.execute_task(request, context, gateway)`. The host grants access to individual tools, approved files, model usage and learner profiles. See the [integration example](reports/JARVIS_INTEGRATION.md), [test results](reports/EVALUATION_RESULTS.md) and [coverage limits](reports/REMAINING_LIMITATIONS.md).
