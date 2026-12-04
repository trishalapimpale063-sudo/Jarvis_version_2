# Remaining limitations

Stated plainly so nobody relies on QUANTUM for more than has been shown.

## Not verified on real systems

1. **Only one small local model has been used live** (qwen2.5:1.5b on a CPU). Benchmarks, research explanations and objective parsing work against it, and QUANTUM beat it 10/10 vs 0/10 on exact data questions. Nothing has been measured on cloud models (OmniRoute is not installed here), and the mode-classification fallback has not been exercised live. The comparison shows that deterministic computation beats a small model doing arithmetic from pasted text; it does not show QUANTUM is "more intelligent" than a strong model with its own tools.
2. **JARVIS integration is tested below the voice layer only.** The plugin is verified through JARVIS's loader and dispatch under its own Python, but not in a live session where Gemini decides when to call it. Through JARVIS, QUANTUM runs deterministic-only (no model calls), and the Visual Hub does not exist yet, so chart specs are saved in reports rather than drawn.
3. **No real data.** Every dataset is synthetic or a controlled fixture. Performance on messy real-world data (odd encodings, 1M+ rows, wide tables) is untested beyond 200k rows × 4 columns.
4. **Specialist and multi-agent evaluation have run only on fixtures**, not on real ATLAS, FORGE, ORACLE or JARVIS logs. Rubrics for MUSE, SENTINEL and CHRONOS are placeholders, because those agents do not exist yet.

## Method limitations

5. **Keyword proxies.** Several rubric criteria (root cause, feasibility, explanation quality) and the `rubric` benchmark scorer check for expected terms, not reasoning quality. Expert or blind grading is still needed for qualitative criteria.
6. **Regex screens.** Injection, prohibited-use, credential, PII and causal-question detectors catch common phrasings, not every paraphrase or language. They are defence in depth, not guarantees.
7. **Type inference heuristics.** Columns that are 90–95% parseable are treated as numeric or date with the rest set to missing (recorded). Ambiguous day/month dates are parsed month-first unless a format is given.
8. **Leakage detection** finds single-feature leaks (purity, AUC, correlation) and suspicious names. It cannot detect leakage spread across several features, or temporal leakage the schema does not reveal. Group and time splits must be requested.
9. **Bootstrap intervals** under-cover slightly for small skewed samples (measured 0.93 vs 0.95 at n = 60).
10. **Forecasting** uses simple, transparent models (no ARIMA, ETS or Prophet: statsmodels is not a dependency). Prediction intervals come from few backtest folds and are labelled optimistic.
11. **Budget estimates are coarse.** They decide whether to start; the child-process watchdog enforces actual limits. RAM enforcement is a polled soft limit (50 ms) and needs psutil. Without psutil only time limits apply, and in-process mode has no RAM isolation.
12. **Model persistence.** Only linear models get a safe JSON artifact. Tree ensembles, kNN and SVMs are registered as metadata (retrain from the recorded config), because safe formats (skops, ONNX) were not added as dependencies.
13. **Reproducibility across environments.** Identical results are verified only on this machine and library set; different BLAS or library versions can change the last digits.

## Not implemented

14. Deep learning (by design: no GPU, no demonstrated need; activation procedure in RESOURCE_REQUIREMENTS).
15. Parquet reading without the optional `pyarrow` extra.
16. Multimodal inputs, the memory-inconsistency failure detector, and continuous scheduled monitoring (would need CHRONOS).
17. Robust (HC) standard errors, mixed models, survival analysis and causal-inference estimators. QUANTUM says when a causal design is needed rather than estimating one.
18. Calibration *correction* (Platt or isotonic as a user option). Calibration is measured, not adjusted, except inside SVM.

## Operational notes

- Live runs that outlast the session's turn can be interrupted by laptop sleep (Modern Standby): timers count sleep time, so timeouts and deadlines expire on wake. Keep the machine awake for long runs.
- On this CPU setup, qwen2.5:1.5b gave different answers to the same prompt across runs even at temperature 0; single-run scores are not fully reproducible.
- The first import after installation took 87 s on this machine (antivirus scanning). Warm start is about 1–2 s.
- Visual Hub chart specs, `calculations[].inputs` payloads, `usage.compute` and `subject:` checks are provisional conventions pending JARVIS confirmation.
