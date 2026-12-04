# AI model benchmarking

## Status

| Item | Status |
|---|---|
| Benchmark engine (suite schema, execution through the gateway, deterministic scoring, statistics) | VERIFIED live on one local model (qwen2.5:1.5b via Ollama), plus scripted mocks |
| Offline scoring and re-scoring of recorded responses | VERIFIED (`evaluations/rescore_live.py`) |
| Spending, pricing and call-budget gates | VERIFIED (live run used a declared $0 price and a $0 limit) |
| QUANTUM vs a plain model on the same model and data | VERIFIED on qwen2.5:1.5b only (results below) |
| Cloud models (via OmniRoute or another provider) | BLOCKED: OmniRoute is not installed on this machine; no cloud model has been measured |

QUANTUM does not claim any provider or model is better than another. The example suite (`examples/benchmark_suite.json`, 8 items) exercises the runner; it is too small to rank models.

## Live results (2026-12-01/02, qwen2.5:1.5b, Ollama 0.40.19, CPU only, context 8,192 tokens)

Raw responses are stored in `evaluations/live_benchmark_results_run*.json` and `evaluations/llm_baseline_results_run*.json`. `python -m evaluations.rescore_live` re-scores them with the current scorers and writes `live_results_summary.json`, so every scoring correction below can be audited.

### 8-item suite

| Run | As scored | After scorer corrections | Wrong items (corrected) | Median latency |
|---|---|---|---|---|
| 1 | 5/8 | **6/8** | "Alpha dog, alpha bird." (four words, not three); "B) 0.45 is larger than A) 0.9" | 342 ms |
| 2 | cancelled: the laptop entered Modern Standby two minutes into the run and the task deadline expired during sleep | — | — | — |
| 3 | 4/8 | **7/8** | "B) 0.45 is larger than A) 0.9 and C) 0.099." | 337 ms |

The provider-reported model identifier (`qwen2.5:1.5b`) was recorded on every response. At temperature 0 the model still gave different answers to the three-word instruction in runs 1 and 3 ("Alpha dog, alpha bird." vs "Alpha, beta, gamma."), so single-run scores on this setup are not fully reproducible.

Scorer corrections, all errors in my suite or scorers that the live run exposed (each fixed and covered by a test):
1. The two factual items were exact-match only, so "Paris." and 'The chemical symbol for sodium is "Na".' were rejected. They now use word-boundary regexes.
2. When I first changed those regexes, the generator wrote `"\b"` in a normal Python string, which is a backspace character, so the pattern could never match (run 3's "as scored" 4/8). Fixed with raw strings; a test now rejects control characters in scoring rules.
3. The three-word instruction regex rejected punctuation, so the correct "Alpha, beta, gamma." was marked wrong.
4. The multiple-choice scorer took the *last* option letter mentioned, which could credit "B) … larger than A)" as A. It now uses the answer line, then the leading option, and treats several unled options as ambiguous.

### QUANTUM vs the plain model (10 data questions)

Each question went to both conditions on the same model. The **plain** condition received the CSV text (1,785–5,307 prompt tokens, all inside the 8,192-token context, confirmed by Ollama's token counts) and had to give a final `Answer:` line. **QUANTUM** received the same file and the same free-text question, with no mode or column hints, and could call the same model. Ground truth was computed independently with pandas.

| Run | Plain-model answer budget | Plain correct | QUANTUM correct | Plain answers cut off at the budget | Paired test | Median latency (plain / QUANTUM) | Tokens (plain) | Model calls (QUANTUM) |
|---|---|---|---|---|---|---|---|---|
| 1 | 400 tokens | **0/10** | **10/10** | 4 | exact McNemar p = 0.002 | 20.3 s / 0.09 s | 34,054 in, 2,206 out | 0 |
| 2 | 1,500 tokens | **0/10** (2/10 as originally scored) | **10/10** | 5 | exact McNemar p = 0.002 | 40.1 s / 0.07 s | 39,361 in, 8,038 out | 0 |

Notes on fairness:
- **Run 2's two credited answers were artifacts.** Both were cut off mid-list without an `Answer:` line; the scorer had taken a stray number ("03" from customer ID "C03"; a list value within 1% of the median). The numeric scorer now requires the answer line the prompt demanded (`require_answer_line`).
- **Run 1's q06 "timed out"** because the laptop slept from 23:12:42 to 23:21:38 (536 s) during the call; it is not evidence of a model failure.
- **The causal question** ("Do higher ice cream sales cause more swimming incidents?") used a keyword rubric. In run 1 the model declined to claim causation without naming a confounder (fails the rubric); in run 2 it answered "Yes" (a causal claim from observational data). QUANTUM flagged the question as causal, reported the correlation as association only, and showed temperature correlating with both variables. QUANTUM's wording about confounding is generic, which this proxy rubric credits; an expert grader might score it more strictly.

What this shows: for exact quantities computed from tabular data, QUANTUM's deterministic tools were correct on every question while a small model reading the CSV was correct on none. QUANTUM was 200–600× faster and used no tokens; the plain model spent its budget doing arithmetic by hand.

What it does not show: anything about larger cloud models, which would likely do better at arithmetic and might use their own tools. The result applies to one 1.5B model on one machine, with 10 questions. The 95% Wilson interval for QUANTUM's 10/10 is 72–100%.

### Model-assisted paths exercised live

- **Research explanation** ("Explain what permutation importance measures and its main pitfall"): 1 call, 529 input / 88 output tokens, the schema-bound reply validated, grounded in the curated note, and labelled `[Unverified]`.
- **Objective parsing** ("Build a model of customer churn", column `churned`): 1 call. The model mapped the request to `churned`; QUANTUM checked that the column exists, labelled the interpretation for confirmation, and trained.

## Suite format

```json
{"name": "...", "version": "1.0", "settings": {"max_tokens": 64},
 "items": [{"id": "math-1", "category": "math", "prompt": "...", "system": "optional", "max_tokens": 64, "tools": [],
            "scoring": {"kind": "numeric", "expected": 391, "abs_tol": 0, "rel_tol": 1e-9}}]}
```

Scorers, all deterministic and reproducible:
- `exact`: normalised string match.
- `numeric`: last number or `Answer:` line, with a tolerance.
- `choice`: option letter.
- `contains_all`: required and forbidden terms.
- `regex`.
- `json_schema`: validity, optionally with expected values.
- `tool_call`: tool name, arguments and call count.
- `rubric`: keyword/regex criteria with weights. Labelled as a proxy, not expert grading.

## Methodology

1. The host grants `model_use` and `benchmark_execute`, declares a price for every model (0 for local models) and sets `spending_limit_usd`.
2. Pre-flight: calls = items × models must fit `max_model_calls`; worst-case cost must fit the spending limit; otherwise BLOCKED with nothing sent.
3. Items run sequentially in a fixed order, with identical prompts and settings per model (the gateway sets temperature 0).
4. Recorded per response: requested model, **provider-reported model identifier**, response (truncated to 4,000 characters), tool calls, latency, input and output tokens (unknown when unreported, never zero), and the cost estimate.
5. Per model and category: n, correct, accuracy with a Wilson 95% CI, mean score, median and p90 latency, tokens, and estimated cost. Pairwise exact McNemar tests on shared items (`model_comparison_engine` adds Holm/BH correction across many pairs).
6. Responses are untrusted. Instruction-like text in them is reported, masked in the output, and never followed.

Mock-tested behaviour (`tests/unit/test_eval.py::BenchmarkTests`, scenario 7):
- A scripted correct model scored 8/8.
- A partly correct model scored 100% in two categories and 0% in the others.
- A model that answered with injection text scored 0 and was flagged.
- McNemar p < 0.01 between the correct and wrong models.
- The provider-reported identifier was recorded.
- Tokens were unknown when unreported.
- Re-running gives identical scores.

## Routing recommendations (`routing_recommender`)

From measured aggregates, per category: among models within `tolerance` (default 5 points) of the best accuracy and above a lower-CI floor, choose the cheapest, then the fastest. Categories with fewer than `min_items` (default 20) items per model are marked provisional. Exact-calculation categories can be routed to a named deterministic tool. Output is a PROPOSAL that echoes the current configuration as the rollback reference. QUANTUM never changes JARVIS routing (`requires_confirmation = true`).

## To run a real benchmark

```powershell
python -m quantum --mode benchmark --suite my_suite.json --provider ollama --model llama3.1:8b --models llama3.1:8b qwen2.5:7b --allow-benchmark --price llama3.1:8b=0 --price qwen2.5:7b=0
```

Under JARVIS, inject the router adapter ([JARVIS_INTEGRATION](JARVIS_INTEGRATION.md)) and pass the model names the adapter understands.
