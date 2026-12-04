# Architecture

## Principles

1. **Compute, don't generate.** Every number QUANTUM reports comes from deterministic code. The optional language model routes requests, maps text onto column names, and explains concepts from curated notes. Its output is labelled `[Unverified]` and never enters a calculation.
2. **Authority comes from the host.** Grants, budgets, storage, prices and memory live in `ExecutionContext`, which only trusted code constructs. Nothing in a request can widen them.
3. **Smallest adequate workflow.** A question that a summary statistic answers is not answered by training a model.
4. **Original data are never modified.** QUANTUM analyses an in-memory view, and every derived dataset gets a new version hash.
5. **No fabricated evidence.** Synthetic data are labelled. Proposed experiments are labelled as not executed. Benchmarks record actual responses. Missing reference data means "not applicable", never "passed".

## Layout

```
quantum/
  __init__.py        lazy exports (import quantum does not load pandas/scikit-learn)
  __main__.py        CLI (read-only by default; admin commands for registry, runs, memory)
  agent.py           execute_task: screen -> memory -> load -> plan -> grants -> tools -> model assist -> synthesis -> sanitise -> status
  workflow.py        mode selection (explicit / context shape / intent phrases / optional model) and per-mode plans
  schemas.py         protocol 1.0 envelope (mirrors ATLAS), ResourceBudget, ExecutionContext
  contracts.py       ATLAS-identical bundle schemas, Tool descriptor, finding/check/calc helpers, JSON sanitising
  registry.py        33 typed tools with schemas, permissions, limits, methodology, verification method, test reference
  gateway.py         provider-neutral gateway (Mock, Ollama, OpenAI-compatible, cache, streaming), budgeted calls
  model_assist.py    bounded model uses (classify mode, parse objective, research) with grounding checks
  safety.py          credential, injection, prohibited-use, p-hacking, consequential-domain and causal-question screens
  memory.py          scoped, approved, versioned SQLite memory (closed kinds, 16 KB records)
  collaboration.py   delegation suggestions (capped, never to QUANTUM itself)
  state.py           per-task Dataset/TaskState (deadline, cancellation, grants)
  data/              ingestion, quality, profiling (EDA), preprocessing, features
  stats/             inference (tests, effect sizes, CIs, bootstrap, corrections, power), regression (OLS)
  ml/                pipeline (models, leakage-safe preprocessing, candidate choice), worker (training jobs),
                     evaluation (metrics, generalisation), forecasting, anomalies
  viz/               specs (Visual Hub JSON), svg (dependency-free export)
  experiments/       design (proposed plans), tracking (SQLite runs)
  benchmarks/        scoring, models (AI benchmarks), agents (specialist rubrics), multi_agent, routing, failures
  mlops/             artifacts (inert formats only), registry (candidate -> human approval), drift
  runtime/           hardware, budgets (pre-flight estimates), sandbox + child (killable training process)
  tools/             tool implementations: data, stats, ml, eval, ops
  knowledge/         27 original method notes with bibliographic sources
  prompts/system.md  system prompt for the optional model
tests/               unit, integration (agent, contract, CLI, 13 scenarios), security
evaluations/         run.py (professional evaluation), fixtures.py (controlled synthetic fixtures), results.json
examples/            synthetic datasets and fixtures (generate.py regenerates them)
```

The specification's `statistics/` and `machine_learning/` packages are named `stats/` and `ml/`, so the standard-library `statistics` module cannot be shadowed. Modules the specification listed but that would have been empty were not created (for example `probability.py`; distributions are handled inside `stats/inference.py`).

## Request flow

```
execute_task(request, context, gateway)
  TaskRequest.parse            identical validation to ATLAS (size, ids, budgets, unknown fields)
  ExecutionContext.adopt       QUANTUM or any peer's ExecutionContext dataclass; plain dicts refused
  run_bounded                  deadline + cancellation race; cancelling kills a running training child
    analyze
      screens                  credentials -> BLOCKED; prohibited use -> BLOCKED; nested evaluation -> BLOCKED; p-hacking -> warning
      apply_memory             only approved IDs with memory_read
      load datasets            dataset_loader from host-supplied bytes (file_read) or inline context.data
      plan                     mode + smallest workflow; objective resolution (column names, then optional model)
      run tools                grant checked twice (request.allowed_tools AND host.allowed_tools) + tool permission
      model assist             research explanations (grounded), only with model_use
      interpretation notes     causal question, consequential domain
      methods + summary
  finalize                     outbound sanitisation, source integrity, trimming to schema limits, delegation cap
  decide status                blocked / partial / needs_clarification / completed
```

## Modes

explore, quality, statistics, train, forecast, anomaly, cluster, preprocess, visualize, drift, benchmark, evaluate_agent, multi_agent, routing, failure_analysis, experiment_design, evaluate_model, research, resources. Explicit `context.steps` runs a caller-defined tool list. All grants and schemas are checked before any step runs.

Mode selection is semantic in a deterministic sense. It uses the explicit mode, then the *shape* of the supplied context (a suite means benchmark; agent results mean evaluate_agent; train/validation scores mean evaluate_model), then weighted intent phrases. If those are ambiguous and the host allows it, it asks the model. Without data, statistics questions become research questions.

## Isolation of compute

Training, search, clustering and isolation forests run through `runtime.sandbox.run_job`. By default this is a fresh `python -m quantum.runtime.child` process. The parent polls it every 50 ms and kills the process tree at the time limit, the RAM limit (psutil RSS), the task deadline or on cancellation. Only allow-listed QUANTUM job functions can run there. A fresh interpreter is used instead of `multiprocessing` because spawn re-imports the host's `__main__`, which breaks hosts without a `__main__` guard (observed during development). Hosts can choose in-process execution (`ResourceBudget(isolate_training=False)`) at the cost of RAM isolation.

## Extension points (provisional, documented in PROTOCOL_COMPATIBILITY)

- `calculations[].inputs` carries structured payloads: statistical results, dataset summaries, metrics, visualization specs (`name` prefixed `visualization:`), experiment plans and benchmark records.
- `sources[]` kinds added: `dataset`, `synthetic_dataset`, `measured_run`, `experiment_run`, `artifact`, `curated_reference`, `model_hypothesis`, `approved_memory`.
- `usage.elapsed_ms`, `usage.compute` (jobs, seconds, peak RSS), `usage.rate_limited`, `usage.cache_hits`.
- `verification[].check` prefixed `subject:` for checks about the analysed material rather than QUANTUM itself.
