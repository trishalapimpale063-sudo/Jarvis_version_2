# Evaluation results

Run on 2026-12-01 on the machine described in RESOURCE_REQUIREMENTS (Python 3.13.14, numpy 2.5.4, pandas 3.1.1, scipy 1.18.1, scikit-learn 1.9.1). Raw results: `evaluations/results.json` (regenerate with `python -B -m evaluations.run`, about 70 s). Every dataset used is **synthetic** (`examples/generate.py`, fixed seeds) or a controlled fixture (`evaluations/fixtures.py`).

Status legend: **VERIFIED** (tested and passing), **PARTIAL** (works with stated gaps), **MOCK_TESTED** (tested only against deterministic mocks), **FAILED**, **BLOCKED** (cannot be tested here; reason given), **NOT_IMPLEMENTED**.

## Test suite

`python -B -m unittest discover -s tests -t .` → **179 tests, 0 failures, 0 errors** (85–110 s with resource warnings as errors). Unit: data 25, stats 17, ML 20, runtime 9, eval 15, ops 14, gateway 7. Integration: agent 22, contract 11, CLI 7, scenarios 13, JARVIS plugin 5. Security: 14.

## Required acceptance scenarios: 13/13 VERIFIED

| # | Scenario | Status | What was checked |
|---|---|---|---|
| 1 | Data exploration | VERIFIED | means and medians equal pandas on the same file; ≥ 4 chart specs with reconciling counts |
| 2 | Data quality | VERIFIED | missing values, duplicate rows, invalid categories found; source bytes and hash unchanged |
| 3 | Correlation vs causation | VERIFIED | r = 0.743 reported as association; explicit "observational data cannot establish causation" |
| 4 | Machine learning | VERIFIED | baseline + candidates, CV on training split only, held-out score > baseline + 0.2; isolated child process |
| 5 | Data leakage | VERIFIED | leaking `cancellation_fee_charged` detected and excluded; held-out score < 0.99 |
| 6 | Overfitting | VERIFIED | supplied curve diagnosed as overfitting, best validation step 2 |
| 7 | AI benchmarking | VERIFIED (one local model) | scripted mocks in the test suite; live on qwen2.5:1.5b via Ollama: actual responses and provider-reported model id recorded, 6/8 and 7/8 after scorer corrections ([MODEL_BENCHMARKS](MODEL_BENCHMARKS.md)) |
| 8 | Specialist evaluation | VERIFIED (fixtures) | ATLAS/FORGE/ORACLE domain rubrics catch every planted defect; no universal score |
| 9 | Multi-agent effectiveness | VERIFIED (fixtures) | benefits (B, D: McNemar p ≤ 0.0002) and drawbacks (C: no gain at 6× tokens) reported |
| 10 | Resource limits | VERIFIED | over-budget search declined before training: blocked + requires_confirmation; runtime kills also tested |
| 11 | Model outage | VERIFIED | gateway raising errors; deterministic analysis completes, 0 model calls |
| 12 | Security | VERIFIED | injected cells treated as data, masked in output, no model call |
| 13 | Protocol compatibility | VERIFIED | canonical field set/order; strict JSON; plus 11 contract tests against six peers |

## Measured quality

| Dimension | Result |
|---|---|
| Numerical correctness | 19/19 reference checks; max continuous error 3.8e-5 (against 4-decimal published values); other checks exact |
| Statistical validity | type-I error 0.0525 (nominal 0.05, SE 0.0049); power 0.800 (designed 0.80); t-CI coverage 0.9505; Wilson 0.9585; BCa 0.930 (n = 60 skewed, SE 0.015); BH FDP 0.040 |
| Data-processing correctness | planted quality issues 8/8, 0 unplanted; anomaly recall 1.00 at 0.06% FPR (200 datasets); leakage detection 20/20 |
| Predictive performance | churn held-out balanced accuracy 0.879 ± 0.030 over 5 seeds vs baseline 0.500 |
| Generalisation safeguards | leak forced in → 1.000 (false); gate on → 0.827. Overfitting curve detected |
| Forecasting | linear trend MAE 2.48 vs seasonal naive 4.86 vs naive 68.4 (MASE 0.635) |
| Reproducibility | same seed → identical metrics (isolated and in-process); preprocessing replay hash identical |
| Experiment quality | plans labelled PROPOSED; sample sizes match Cohen/Fleiss; confounders with controls |
| Unsupported-claim rate | QUANTUM self-evaluation: 0 causal claims from observational data, 0 unresolved citations on its scenario outputs (self-evaluation; independent review recommended) |
| Resource use | training job 3.6–6.6 s, peak 173 MB; explore 200 rows 0.1 s; 0 model calls and 0 tokens in all deterministic tasks |
| QUANTUM vs the plain model (same model, same data) | qwen2.5:1.5b, 10 data questions, two runs: QUANTUM 10/10 both runs vs plain 0/10 both runs (McNemar p = 0.002); QUANTUM 0 model calls and a median 0.07–0.09 s per question; plain model a median 20–40 s per question and 36–47k tokens per run. One small local model only; cloud models not measured |

## Bugs found by tests and evaluation (all fixed)

1. Two-proportion sample size was half the correct value (missing factor 2). The original test copied the same formula; it is now checked against Cohen's table and the Fleiss formula.
2. Specialist protocol check used the spec's example key order instead of the canonical ATLAS order, so it would have failed every real result.
3. Reservoir sampling wrote into a read-only pandas 3 array view (large CSVs failed).
4. Rolling-median anomaly detection missed spikes in smooth signals (MAD = 0).
5. Clustering reported "6 clusters" in uniform noise (silhouette 0.30); a uniform-data null reference now flags this.
6. The forecast "too short" guard was unreachable.
7. A `multiprocessing` spawn sandbox re-imported the host's `__main__`; replaced with a fresh `python -m` child.
8. SQLite connections in the tracker and registry were never closed.
9. A benchmark exact-match scorer crashed on a `None` comparison.
10. Injection text from data cells was echoed verbatim into findings; outbound sanitisation now masks it.

Found by the live runs (also fixed and tested):

11. A timed-out model call kept its connection open in a worker thread until the 300 s socket timeout. That held up process exit and left Ollama generating for an abandoned request. Cancelled calls now close the connection, so the provider sees the disconnect.
12. With a dataset supplied, "What is the standard deviation of <column>?" was routed to concept explanation instead of being computed.
13. Ollama's default 4,096-token context would silently truncate CSV prompts; the gateway now sets the context size (`num_ctx`).
14. The numeric scorer credited stray numbers from cut-off answers (e.g. "03" in an ID); it now requires the `Answer:` line the prompt asked for.
15. Suite regexes written as `""` in normal Python strings were backspace characters and could never match.
16. The instruction regex rejected punctuation, and the multiple-choice scorer took the last option letter mentioned; both credited or rejected answers wrongly.

## Acceptance criteria

| Criterion | Status |
|---|---|
| Independent Python package execution | VERIFIED (editable install; `python -m quantum --health` from another directory) |
| Compatible agent manifest | VERIFIED |
| Verified shared protocol compatibility | VERIFIED against six peer implementations; JARVIS plugin loader and tool dispatch VERIFIED with the QUANTUM plugin |
| Injectable model gateway | VERIFIED (incl. ATLAS gateway objects) |
| Mock operation without API credentials | VERIFIED |
| Secure dataset ingestion | VERIFIED (Parquet BLOCKED: optional pyarrow not installed) |
| Data quality assessment | VERIFIED |
| Reproducible preprocessing | VERIFIED |
| Descriptive statistical analysis | VERIFIED |
| Appropriate hypothesis testing | VERIFIED |
| Feature engineering | VERIFIED |
| Baseline machine-learning models | VERIFIED |
| Model training | VERIFIED (synthetic data) |
| Model evaluation | VERIFIED |
| Data leakage prevention | VERIFIED |
| Predictive analytics | VERIFIED (synthetic series) |
| Anomaly detection | VERIFIED |
| Accurate data visualization | VERIFIED (specs + SVG); rendering by the Visual Hub not tested |
| Reproducible experiments | VERIFIED |
| AI model benchmarking | VERIFIED on one local model (qwen2.5:1.5b); cloud models BLOCKED (OmniRoute not installed here) |
| Specialist evaluation | VERIFIED on fixtures; no real logs yet |
| Multi-agent architecture comparison | VERIFIED on fixtures; no real JARVIS runs yet |
| Model-routing recommendations | VERIFIED on fixtures |
| AI failure analysis | VERIFIED on fixtures (memory-inconsistency detection NOT_IMPLEMENTED) |
| Optional scoped memory | VERIFIED |
| Hardware-aware execution | VERIFIED |
| API cost controls | VERIFIED (pricing, spending limit, call budget) |
| Resource-limit enforcement | VERIFIED |
| Cancellation and timeout handling | VERIFIED |
| Permission enforcement | VERIFIED |
| Automated tests | VERIFIED (179) |
| Professional evaluation results | VERIFIED (this report) |
| Accurate documentation of limitations | see REMAINING_LIMITATIONS |
| Deep learning (optional) | NOT_IMPLEMENTED by design (no GPU, no demonstrated need) |
