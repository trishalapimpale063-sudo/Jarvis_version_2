# Experimental methodology

## Experiment design (`experiment_designer`): PROPOSED plans only

Kinds: controlled comparison, A/B test, ablation, parameter sweep, repeated trials, baseline comparison, model benchmark, multi-agent comparison.

Each plan states:
- objective, hypothesis and null hypothesis;
- independent and dependent variables, control condition, primary and secondary metrics;
- sampling unit and sample size from a power analysis (continuous: noncentral t; binary: arcsine; for example 3,841 per group to detect 10% → 12% conversion at α 0.05 and power 0.8);
- randomisation, confounders each with a specific control, analysis plan, stopping criteria (no peeking without a sequential design), expected resources, reproducibility requirements (dataset hashes, versions, seeds, raw per-unit results, pre-registration) and an ethics note.

The plan is marked "PROPOSED — not executed" and its calculation basis is `hypothetical`. QUANTUM never presents a plan as a result.

## Training and evaluation protocol

Described in [MACHINE_LEARNING_CAPABILITIES](MACHINE_LEARNING_CAPABILITIES.md). In short:
- split once;
- select and tune on training-split cross-validation only;
- choose with the one-SE rule;
- evaluate once on the held-out test set;
- report the baseline next to the model;
- report the train/CV/test gap;
- never report training accuracy as generalisation.

Group-aware splits keep related rows together. Time-ordered data use time splits and rolling-origin backtests.

## Reproducibility

- Every random procedure takes a seed: sampling, splits, models, permutation importance, bootstrap, mutual information, isolation forest, k-means.
- Results record the seed and library versions (Python 3.13.14, numpy 2.5.4, pandas 3.1.1, scipy 1.18.1, scikit-learn 1.9.1).
- Dataset versions are SHA-256 based; derived datasets get new versions; preprocessing replays to the same hash.
- Experiment tracking (SQLite in the workspace) records configuration, dataset version, seed, versions and metrics. `experiment_tracker reproducibility` compares two runs.

Measured: two runs with the same seed produced identical test metrics, both in-process and in isolated child processes (`evaluations/results.json`, `tests/unit/test_ops.py::TrackingTests`).

Known limit: results can differ slightly across library versions, BLAS implementations or hardware (floating-point and thread scheduling). Each training result says so.

## Statistical analysis of experiments

Treatment comparison uses the test selected by assumption checks, with effect sizes and CIs. Several comparisons use Holm or BH. Paired model comparisons on shared items use exact McNemar (correct/incorrect) or Wilcoxon (scores). Benchmark accuracies carry Wilson intervals. Simulated operating characteristics of these procedures are in [STATISTICAL_VALIDATION](STATISTICAL_VALIDATION.md).

## Drift and continuous improvement

`drift_detector` compares a documented baseline dataset with a current one:
- PSI on baseline quantile bins;
- KS for numeric features and chi-square for categorical ones;
- missing-rate changes;
- new and vanished categories;
- schema changes;
- optional performance change when labels and predictions exist.

Drift prompts investigation, never automatic retraining. Monitoring runs only when the host supplies the data (no background collection).

Continuous improvement is evidence-driven and human-gated:
1. failure_analyzer and the specialist evaluation find repeated failure categories;
2. QUANTUM suggests targeted fixes to FORGE, NEXUS or ORACLE and the regression tests to add;
3. JARVIS applies approved changes through its own workflow;
4. QUANTUM re-evaluates with the same fixtures and compares against the stored baseline.

QUANTUM never modifies prompts, permissions, tools, routing or other agents itself.
