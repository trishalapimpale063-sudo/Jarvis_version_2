# JARVIS integration

**Status: integrated as a JARVIS plugin, tested through JARVIS's own loader and dispatch path under JARVIS's Python. Not yet exercised by voice in a live JARVIS session.**

## What was added to JARVIS

One file: `D:\Jarvis_Upgraded\plugins\quantum_analysis.py`. The reference copy lives in `D:\QUANTUM\integrations\jarvis\quantum_analysis.py`, and a test fails if the two drift apart.

JARVIS's plugin loader discovers it at startup, as with any drop-in plugin. **No JARVIS core file was changed.** That covers `main.py`, `core/`, permissions, configuration and requirements. `git status` in JARVIS shows only this new file. To remove the integration, delete it and restart JARVIS.

## How it works

```
You (voice/chat) -> Gemini Live -> tool call quantum_analysis(question, file_path?, target?, task?)
  -> JARVIS tool_runtime.invoke (argument checks, permission level, audit)
  -> plugin: D:\QUANTUM\.venv\Scripts\python.exe -m quantum --request -   (separate process)
       protocol-1.0 request on stdin, result JSON on stdout; the data file is passed with --dataset
  -> plugin: full result to the on-screen content panel; Markdown + JSON report saved; short answer returned to Gemini to speak
```

Design choices:
- **Separate process with QUANTUM's own Python.** JARVIS runs on the global Python 3.13, which has no pandas, SciPy or scikit-learn on this laptop. Running QUANTUM in its own environment adds nothing to JARVIS's environment, and a QUANTUM crash cannot take JARVIS down. Cost: about 1.5 s of process start per question.
- **Deterministic only.** The plugin sends `max_model_calls: 0`. JARVIS's Gemini handles the conversation; QUANTUM computes. QUANTUM's model-assisted extras (research explanations, column inference) are not used through JARVIS.
- **Read-only by default.** The data file is only read; QUANTUM's safeguards apply: size limit, symlink refusal, no pickle/joblib, instruction-like text in data treated as data and masked in the output. Training runs only when the question asks for prediction and the "Allow model training" setting is on. Training happens in QUANTUM's watched child process, within its time and RAM budget.
- **Bounded.** Each analysis is limited by the "Time limit" setting (default 110 s, under JARVIS's 120 s default tool timeout); the process is killed if it overruns.
- **Permission level.** JARVIS classifies unknown plugins as level 2 ("changes something that can be changed back"; here, report files are written). That level is audited, with no confirmation banner, which matches JARVIS's policy of reserving confirmation for irreversible actions.

## Settings (JARVIS settings tab -> "QUANTUM data analysis")

| Setting | Default | Meaning |
|---|---|---|
| QUANTUM folder | `D:\QUANTUM` | where QUANTUM and its `.venv` are installed |
| Allow model training | on | permits training when a question asks for prediction; off means such questions are answered with "training is switched off" |
| Report folder | `D:\QUANTUM\.quantum\jarvis-reports` | full Markdown and JSON reports, one pair per question |
| Time limit per analysis (seconds) | 110 | upper bound including any training |

## What you can ask

- "What's the average order value in D:\data\sales.csv?" / "Which region sells most?"
- "Check this spreadsheet for data quality problems."
- "Is there a significant difference in revenue between regions?" / "Does X cause Y in this data?"
- "Predict which customers churn" (training) / "Forecast demand for the next 14 days."
- "Find anomalies in this file." / "What does a p-value mean?" (no file needed)

If you name a file without its full path, Gemini should first use `search_files` to find it; the plugin says so when a path does not exist.

## Verification (2026-12-02)

| Check | Result |
|---|---|
| Discovered by JARVIS's `discover_plugins` under JARVIS's Python 3.13.14 | VERIFIED: "Plugin loaded: quantum_analysis" |
| Declared to Gemini via `get_tool_declarations`; settings section rendered via `settings_schemas` | VERIFIED |
| Full dispatch through `PluginRegistry.execute` -> `tool_runtime.invoke` | VERIFIED: SUCCESS; JARVIS's own "needs question" validation; audit entries (written to a temporary log via `JARVIS_AUDIT_LOG`, so the real log is untouched) |
| Scenarios through the plugin: explore, causal question, data quality, training, training switched off, no-file concept question, missing file, injected data | VERIFIED: correct direct answers; e.g. "'units': mean 20.205 … 'region': most frequent 'north' (79 of 200)"; the causal question gets the observational-data caveat and temperature as a candidate common cause; no injected text in the output |
| Latency per question | 1.4–2 s (analysis), about 8 s (training, isolated) |
| Automated tests (`tests/integration/test_jarvis_plugin.py`) | VERIFIED: 5 tests, including a live round trip and copy-drift detection |
| Live voice session with Gemini choosing the tool | NOT VERIFIED: needs JARVIS running with your Gemini key; tool-choice quality depends on Gemini reading the plugin description |

## Improvements to QUANTUM made during integration

Testing through the plugin showed that answers were correct but did not lead with what was asked. QUANTUM's summaries now:
- answer named columns directly;
- lead causal questions with the observational-data caveat, the association (or its absence) and any third variable related to both, described neutrally as a common cause *or* a consequence;
- answer concept questions with the explanation itself;
- drop clean-audit and supporting-tool noise.

The training write-up no longer warns "overfitting" when a flexible model's held-out score agrees with cross-validation. A blocked result now always states its error.

## Using QUANTUM in-process instead (optional)

If JARVIS's environment ever gets QUANTUM's dependencies (`pip install -e D:\QUANTUM`, which adds about 250 MB: pandas, SciPy, scikit-learn), JARVIS can call `quantum.execute_task(request, ExecutionContext(...), gateway)` directly. It could then inject a gateway over `core.llm_router.chat` (signature verified read-only: `chat(messages, *, tools=None, tier="fast", ..., cancel=threading.Event, timeout=90.0) -> LLMResult(text, tool_calls, provider, model, ...)`). That is not needed for the plugin and has not been executed.
