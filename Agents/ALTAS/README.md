# ATLAS

ATLAS is a standalone financial analysis package for the JARVIS agent protocol 1.0. It explains financial concepts, reconciles statements, computes ratios and cash flows, compares business projections and checks economic observations against approved source metadata. The default path works offline. All figures in the bundled example and evaluation fixtures are synthetic.

## Run the installed workspace

Open PowerShell in `D:\ALTAS`. The project virtual environment includes Python 3.13 and the optional file readers and Ollama transport.

```powershell
.\.venv\Scripts\python -m atlas --query "Explain the difference between revenue and profit"
.\.venv\Scripts\python -m atlas --query "Calculate net margin with revenue of INR 500 and net income of INR 45" --json
.\.venv\Scripts\python -m atlas --request examples\startup.json
```

The margin example returns 9%. The startup example needs 58 sales per month to cover operating costs. After equipment is paid for, the base case ends month three with INR 37,000 cash. The low-volume case ends with a projected INR 5,000 shortfall. Each output value carries its units, basis, formula and inputs.

## Install on another Windows machine

Run these commands from the project directory with Python 3.13 available as `python`. The first installation needs access to the dependency packages.

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[documents,ollama]"
.\.venv\Scripts\python -m atlas --health
```

For a smaller core installation, use `-e .`. CSV support is built in. XLSX and PDF use the `documents` extra. Only the optional Ollama transport needs the `ollama` extra. The Python interface, CLI, calculators and mock gateway need no server or credentials.

A portable [version 1.0.0 wheel](dist/atlas_financial_agent-1.0.0-py3-none-any.whl) is included. Install the core package into a host Python environment with `python -m pip install .\dist\atlas_financial_agent-1.0.0-py3-none-any.whl`. The installed wheel passed discovery, startup analysis, knowledge retrieval and CSV parsing checks outside the source directory.

## Terminal and process interface

```powershell
.\.venv\Scripts\python -m atlas --interactive
.\.venv\Scripts\python -m atlas --mock --use-model --json --query "Explain inflation"
.\.venv\Scripts\python -m atlas --query "Compound interest on INR 1000 at 10% for 2 years compounded annually"
.\.venv\Scripts\python -m atlas --list-tools
Get-Content -Raw examples\startup.json | .\.venv\Scripts\python -m atlas --request -
```

Type `quit` to leave the interactive prompt. Structured requests always produce JSON. A completed task returns process code 0. Other task outcomes return 2. A failed health or connectivity diagnostic returns 1. Use the JSON status and errors for detailed handling.

Natural-language inputs cover educational questions, simple and compound interest, percentage changes, and named-amount margin, current ratio and break-even questions. For statements, budgets, multi-step tasks and file analysis, use `context.steps`. Each step has a tool name and a typed inputs object. Tool discovery prints every input and output schema. The startup example is an editable multi-step request.

To inspect an authorized file, supply a snapshot explicitly with `--file ledger=.\ledger.csv` alongside a request. The step below computes a total only if every retained row has INR in its currency column.

```json
{"tool":"csv_analyzer","inputs":{"file_id":"ledger","sum_column":"amount","currency_column":"currency","currency":"INR"}}
```

## Model modes

- **Standalone development** uses an installed Ollama model through loopback. Set `$env:ATLAS_OLLAMA_MODEL` to its exact installed name. Run `python -m atlas --mode ollama --diagnostics` with the project interpreter, then `python -m atlas --mode ollama --query "Explain GDP"`. Diagnostics checks the model inventory without generating a response.
- **Integrated** accepts JARVIS's gateway and a per-task execution context. The host retains provider selection, credentials and financial-data access.
- **Mock** uses deterministic evidence selection. Add `--use-model` to exercise that boundary on a concept question. Calculations always use Python arithmetic.

## Test and evaluate

```powershell
.\.venv\Scripts\python -m unittest discover -v
.\.venv\Scripts\python -m evaluations.run
.\.venv\Scripts\python -m pip check
```

`python -m evaluations.run --write` regenerates the offline report. With an installed local model, `python -m evaluations.run --live-comparison $env:ATLAS_OLLAMA_MODEL` runs a paired arithmetic benchmark and prints measurements. The delivered results cover offline execution and mock gateways. The local Ollama endpoint was unavailable during verification.

## Project guide

- [Architecture and calculation conventions](reports/ARCHITECTURE.md)
- [Protocol, dependencies and gateway requirements](reports/API_REQUIREMENTS.md)
- [Registry discovery, Python integration and scoped memory](reports/JARVIS_INTEGRATION.md)
- [Evaluation cases and results](reports/EVALUATION_RESULTS.md)
- [Security and privacy boundaries](reports/SECURITY.md)
- [Known limits and live checks still needed](reports/REMAINING_LIMITATIONS.md)
