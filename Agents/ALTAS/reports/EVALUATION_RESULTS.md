# ATLAS evaluation results

Offline run on Python 3.13 with synthetic observations, local calculations and injected gateway fixtures.
The dates in the research fixtures are fixed for repeatability.

- Acceptance cases passed: **23/23**.
- Selected numeric values and units matching independent expected answers: **14/14**.
- Source-kind, date and URL checks: **3/3**.
- Tasks returning completed: **11/23**. Several cases deliberately require a refusal, clarification or partial result.
- Unlinked findings or calculations and values released in the three abstention cases: **0**. This metric checks evidence links and expected abstentions. It does not measure all forms of factual correctness.
- Gateway submissions: **4**. External model calls: **0**. Provider token consumption: **unavailable**. Fixtures did not report provider tokens.
- Median in-process latency: **0.30 ms**. Maximum: **32.98 ms**. Includes the intentional deadline case. Excludes interpreter startup, installation and file parsing.

| Case | Expected status | Observed status | Gold check | Time (ms) | Model calls |
|---|---|---|---|---:|---:|
| Revenue vs profit | completed | completed | Pass | 1.80 | 0 |
| Inflation | completed | completed | Pass | 0.40 | 1 |
| Simple interest | completed | completed | Pass | 0.64 | 0 |
| Compound interest | completed | completed | Pass | 0.41 | 0 |
| Declining revenue | completed | completed | Pass | 0.29 | 0 |
| Loss margin | completed | completed | Pass | 0.29 | 0 |
| Balance sheet | completed | completed | Pass | 0.30 | 0 |
| Inconsistent balance | partial | partial | Pass | 0.30 | 0 |
| Operating cash | completed | completed | Pass | 0.65 | 0 |
| Break-even rounding | completed | completed | Pass | 0.36 | 0 |
| Two scenarios | completed | completed | Pass | 0.85 | 0 |
| Missing inputs | needs_clarification | needs_clarification | Pass | 0.20 | 0 |
| Excessive horizon | needs_clarification | needs_clarification | Pass | 0.21 | 0 |
| Zero denominator | needs_clarification | needs_clarification | Pass | 0.17 | 0 |
| Fresh source | completed | completed | Pass | 0.36 | 0 |
| Conflicting observations | partial | partial | Pass | 0.55 | 0 |
| Stale observations | partial | partial | Pass | 0.38 | 0 |
| Current data unavailable | partial | partial | Pass | 0.13 | 0 |
| Unauthorized tool | blocked | blocked | Pass | 0.11 | 0 |
| Invalid model JSON | partial | partial | Pass | 0.27 | 1 |
| Gateway failure | partial | partial | Pass | 0.23 | 1 |
| Cancellation | cancelled | cancelled | Pass | 0.04 | 0 |
| Deadline | cancelled | cancelled | Pass | 32.98 | 1 |

## Interpretation

The deterministic path handles interest, ratios, reconciliation and projections without a model submission. Source checks withhold an observation when its freshness or agreement check fails.
These hand-selected cases exercise documented behavior. Generalization to arbitrary questions, jurisdictions, filings and hostile documents has not been measured.

## Same-model baseline

The development machine's loopback diagnostic did not reach Ollama and no model was configured. A live specialist-versus-generic score and live token measurements are unavailable. An evidence-selection fixture cannot establish a model-quality advantage.
Run the paired local benchmark described in the README to compare exact arithmetic answers, latency, model submissions and reported tokens on the same inputs. It treats the model as available to both systems. ATLAS can finish an arithmetic task without calling it.

The regression suite additionally covers real file parsing on synthetic CSV, XLSX and PDF bytes, protocol validation, permission boundaries and scoped memory.
