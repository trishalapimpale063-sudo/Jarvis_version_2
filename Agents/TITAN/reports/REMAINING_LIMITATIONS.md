# Remaining limitations

## Blocked or not verified

| Item | State | What is needed |
|---|---|---|
| Live model behaviour (Ollama or OmniRoute) | **Not verified.** No endpoint was running (`127.0.0.1:11434` and `127.0.0.1:20128` unreachable). Transports are tested against a local stub HTTP server only | Start a local model, set `TITAN_OLLAMA_MODEL` or `TITAN_OPENAI_*`, run `python -m titan --diagnostics --mode ollama`, then `python -m evaluations.run --live ollama --model NAME` |
| TITAN vs generic baseline with a real model | **Not run.** The offline comparison uses hand-written fixtures and shows only that verification removes planted defects | The `--live` evaluation mode above |
| JARVIS integration | **Not run.** Compatibility is proven against ATLAS's code, not JARVIS's registry or orchestrator. The JARVIS router adapter in the integration guide is an untested sketch | JARVIS-side integration test |
| Live web research | **Not in TITAN by design.** Without a host `research_lookup` adapter (ORACLE), TITAN states that research was not performed | ORACLE or a host adapter |
| Next-step types `clarification_question`, `validation_experiment`, `action_proposal` | **Provisional** additions to an open list | JARVIS to confirm or map them |

## Deliberately limited

- **No market data of its own.** Market sizes, competitor features, prices and trends come only from the caller, supplied documents or the research adapter. Without them TITAN produces method, gaps and experiments, not figures.
- **Model contribution is hypotheses only.** With a model, candidate customers, competitor categories and risks appear as `[Unverified]` findings. TITAN cannot check whether a hypothesis is true.
- **Rule-based assessment.** The idea validator, business-model screen and classification use fixed rules and a concept lexicon. They can misjudge unusual businesses; for example, the regulatory screen flags "clinic" even when the product is only a website. Ambiguous phrasing may route to a less suitable category; the model fallback runs only when the lexicon finds nothing.
- **Heuristic thresholds are conventions, not facts**: five interviews as minimal direct evidence, SOM above 5% of SAM for review, 10% source disagreement, 20% monthly growth or conversion as optimistic, DSDM's ~60% must-have share, risk bands, and the roadmap's indicative effort hours. They are stated in outputs and some are overridable.
- **Figure tracing is lexical.** It compares numbers, not meaning, and ignores integers up to ten and years without separators.
- **Knowledge base is small** (35 notes) and uses phrase matching. Seventeen notes have no URL and were attributed to books or marked as TITAN editorial notes; the eighteen links were recorded from author knowledge and **not fetched** during development, so a link may have moved.
- **No currency conversion.** Calculations require one currency; mismatched competitor prices are excluded with a note.
- **Financial depth.** Unit economics stop at simple LTV and revenue scenarios; cash flow, funding, tax and accounting go to ATLAS.
- **Streaming** is supported by gateways but TITAN returns one verified result rather than streaming unverified text.
- **CSV only** for file analysis (no XLSX or PDF in TITAN; ATLAS has document readers).
- **The `--evaluate` CLI flag** imports `evaluations`, which ships with the source tree but not in the installed package.

## Operational notes

- Cold import of `titan.agent` takes about 0.3 s, mostly `jsonschema`; individual offline tasks take 1–20 ms.
- Memory limits default to 64 records, 128 KiB and five versions per record per project scope.
- TITAN is not a Git repository; versioning and backups are up to the user.
