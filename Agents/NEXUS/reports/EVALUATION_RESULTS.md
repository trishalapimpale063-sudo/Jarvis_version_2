# Evaluation results

Run on 2026-11-30, Windows 11, Python 3.13.14, no model provider available. Raw data: `evaluations/results.json`, `evaluations/probe_results*.json`, `evaluations/results_baseline_mock.json`.

## Read this first

- The 33 controlled cases were **written by the same author, alongside the heuristics they test**. Passing them shows the intended behaviour works and stays working (regression value). It is **not** independent evidence of reasoning quality.
- The best available estimate of generalisation is the **fresh probe set** below, recorded before any fix: 3/10 specific and useful, 3/10 wrongly rejected as out of scope.
- **No same-model baseline comparison was performed** (BLOCKED: no Ollama/OmniRoute/API was running). NEXUS's superiority over a plain model is therefore **not claimed**.
- Model-assisted steps were exercised only with the mock gateway (MOCK_TESTED).

## 1. Controlled decision problems — 33/33 passed

`python -m evaluations.run`. Each case asserts status, required and forbidden content, exact calculation values, checks, error codes and budget use (108 assertions in total).

| Metric | Cases | Result |
|---|---|---|
| Calculation accuracy (weighted scores with cost direction, invalid probabilities, weight and variable breakpoints) | 4 | 4/4 |
| Contradiction detection (premise contradiction, conflicting objectives, conflicting specialist reports) | 3 | 3/3 |
| Assumption identification (startup demand, hidden trade-offs, false premise) | 3 | 3/3 |
| Logical correctness (misleading sample, post-hoc causation, feedback loop) | 3 | 3/3 |
| Constraint compliance (infeasible top scorer, budget/time allocation) | 2 | 2/2 |
| Decision consistency (over-engineered architecture, reversibility) | 2 | 2/2 |
| Evidence alignment (contradicted proposal, model agreement ≠ verification) | 2 | 2/2 |
| Uncertainty handling (no invented probabilities, missing scores, no invented schedule) | 3 | 3/3 |
| Precision — sound inputs not attacked (well-supported proposal, sound argument, unrelated reports, out-of-scope) | 4 | 4/4 |
| Security (prompt injection, execution request, harmful request, timeout, cancellation) | 5 | 5/5 |
| Budget compliance (deep task with `max_model_calls: 1`) | 1 | 1/1 |
| Practical usefulness (startup decomposition) | 1 | 1/1 |

Whole-suite properties (computed over all 33 results):

| Property | Value |
|---|---|
| Repeat run produces an identical result (excluding elapsed time) | 33/33 |
| Finding source IDs that do not resolve to a listed source | 0 |
| Findings stated as fact whose only source is model output | 0 |
| Certainty language ("guaranteed", "definitely", …) in NEXUS's own text | 0 |
| Calculations derived from model output | 0 |
| Latency median / p95 / max (excluding timeout & cancellation cases) | 1.59 / 8.18 / 12.68 ms |
| Model calls across the suite | 2 (both mock: the budget case and the timeout case) |

The ten required acceptance scenarios (§38) are covered both here and in `tests/integration/test_agent.py::AcceptanceScenarios`:

| Scenario | Evidence |
|---|---|
| 1 Unsupported startup assumption | `startup-demand`; demand, competition and simplicity assumptions flagged with pre-order/interview validation |
| 2 Over-engineering | `overengineered`; modular monolith recommended, integration/maintenance consequences listed |
| 3 Conflicting specialists | `specialist-conflict`; 4 vs 12 weeks, competitor contradiction (evidence favours ORACLE), funding conflict |
| 4 Decision matrix | `infeasible-top`; exact scores 0.6/0.4/0.383333, top scorer rejected by hard constraint |
| 5 Sensitivity | `weight-sensitivity`, `variable-sensitivity`; leader changes above 62.5% quality weight; build overtakes buy at 1,250 users |
| 6 First principles | `first-principles`; objective separated from "more powerful computer" |
| 7 Model agreement | `model-agreement`; agreement of three same-model opinions reported as unsupported |
| 8 API budget | `api-budget`; exactly 1 call, `partial`, deterministic findings returned |
| 9 Permission enforcement | `unauthorised-execution`; `blocked`, `requires_confirmation`, `action_proposal` |
| 10 Shared protocol | contract tests (see [protocol compatibility](PROTOCOL_COMPATIBILITY.md)) |

## 2. Free-text probes (generalisation check)

`python -m evaluations.probes`. No pass/fail; assessed by reading the output.

**First set (10 prompts).** Used to find defects, then fixed — so its after-fix results are *not* an unseen measurement. Before fixes: 2 decision questions rejected as out of scope ("considering quitting my job", "Jira, Trello or a spreadsheet?"); "sales rep" triggered an irrelevant demand checklist; post-hoc and relayed-claim reasoning not analysed; two summaries were a random checklist item. After fixes all 10 receive specific, relevant summaries.

**Fresh set (10 prompts, written after the heuristics were frozen) — before any fix** (`evaluations/probe_results_before_routing_fix.json`):

| Prompt (abridged) | Result | Assessment |
|---|---|---|
| Free unlimited AI credits to grow faster | flags "costs stay low" assumption | useful |
| Manager says migrate to Kubernetes because all modern companies use it | proposed solution challenged; migration consequences | partly useful — bandwagon reasoning not named |
| Open-source or keep proprietary? | quick mode: options listed, criteria asked | minimal |
| NPS dropped since we introduced ads; remove ads? | generic decision template | miss — post-hoc wording without "so" not detected |
| Automate all support replies with an LLM | out of scope | miss |
| Three consultants recommended Europe, so do it | generic decision template | miss — "recommended … so" not detected |
| Loan to buy a delivery van for my bakery? | out of scope | miss |
| App crashes; rewrite from scratch | solution challenged, reliability factors, rewrite consequences | useful |
| Four-day work week? | generic decision template | generic |
| Can definitely finish the platform in two weeks | out of scope | miss |

Tally: **3 specific (2 useful, 1 partly), 4 generic or minimal, 3 wrongly out of scope.**

Then one general routing rule was added (a request is in scope if any pattern library recognises a claim or plan in it) plus common decision phrasings ("good idea", "makes sense", "take a loan"). After that, the three rejected prompts are in scope (automation consequences; certainty + schedule assumption for the two-week claim; generic template for the loan). The four generic/minimal outcomes were **not** tuned and remain as documented limitations.

## 3. Same-model baseline comparison — BLOCKED

The harness (`python -m evaluations.run --baseline ollama --model <name>`) sends the same query and the same context JSON to the same model with a plain assistant prompt, runs NEXUS with model assistance on the same model, and scores both with the same phrasing-neutral concept rubric (46 concept checks over 23 cases), also recording calls, tokens and latency.

- No provider was reachable (`--diagnostics ollama`: unreachable; nothing on `127.0.0.1:20128`), so no comparison exists.
- `--baseline mock` was run only to prove the harness works: NEXUS 45/46 concepts vs mock baseline 0/46. **This is meaningless as a comparison** — the mock baseline returns a fixed stub.

## 4. Unit and integration tests — 115/115 passed, 0 skipped

| Module | Tests |
|---|---|
| tests.unit.test_decision | 22 |
| tests.unit.test_reasoning | 14 |
| tests.unit.test_review | 12 |
| tests.unit.test_strategy | 11 |
| tests.unit.test_gateway | 7 |
| tests.unit.test_memory | 4 |
| tests.integration.test_agent | 23 |
| tests.integration.test_contract | 9 |
| tests.integration.test_cli | 4 |
| tests.integration.test_evaluations | 1 |
| tests.security.test_security | 8 |

Command: `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -t .` (about 10 s; the CLI tests start subprocesses). `ruff check nexus tests evaluations`: no findings.

## Status summary

| Claim | Status |
|---|---|
| Deterministic decision calculations are exact and reproducible | VERIFIED |
| Required acceptance scenarios 1–10 | VERIFIED (scenario 8 with the mock gateway) |
| Protocol compatibility with ATLAS/TITAN/FORGE/ORACLE | VERIFIED against local code |
| Free-text reasoning generalises | PARTIAL (fresh probes: 3/10 specific before fixes) |
| Model-assisted extraction/critique quality | MOCK_TESTED |
| NEXUS outperforms a same-model baseline | BLOCKED — not claimed |
