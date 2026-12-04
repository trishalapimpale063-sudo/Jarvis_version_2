# Remaining limitations

Ordered by practical impact.

## Not verified

| Item | Status | What is needed |
|---|---|---|
| Any real model (extraction, critique, classification) | MOCK_TESTED | Run with Ollama or the JARVIS router; check schema compliance and vetting on real replies. |
| Same-model baseline comparison (does NEXUS beat a plain model?) | BLOCKED | `python -m evaluations.run --baseline ollama --model <name>` once a provider is available. No superiority is claimed until then. |
| JARVIS router adapter, registry, dispatcher, result merger, Command Center rendering | NOT_IMPLEMENTED in JARVIS (by design, JARVIS was not modified); adapter sketch untested | Wire and run JARVIS's own integration tests. |
| Live multi-agent loop (NEXUS suggestions executed by JARVIS) | NOT_IMPLEMENTED | Delegations are validated for shape only. |
| Standalone Ollama / OpenAI-compatible transports against a live server | NOT verified | Code paths and safety rules are unit-tested; no server was running. |

## Reasoning quality limits

- **Free text is analysed lexically, not understood.** Mode routing, hidden-assumption detection, consequence patterns, argument checks and conflict detection use regular expressions, stems, negation and stance words. On a fresh, untuned probe set only 3/10 prompts received specific analysis before fixes; 3/10 were wrongly rejected. After one general routing fix those three are in scope, but four prompts still get only a generic decision template (see [evaluation results](EVALUATION_RESULTS.md)). Known misses include post-hoc wording without "so" ("NPS dropped since we introduced ads"), "X recommended…, so" reasoning, and bandwagon arguments ("all modern companies use it").
- **Quick mode is thin without data.** For "Rust or Go?" it identifies the options and asks for criteria; it gives no verdict without criteria, evidence or a model (quick mode makes no model call by design).
- **Cross-agent conflict detection misses paraphrases** with no shared words and can pair unrelated findings that share a word. Structured `positions` avoid this.
- **Checklists are general.** First-principles factor lists cover performance, storage, cost, growth and reliability; decomposition templates cover ventures, software systems, learning goals and a generic decision. Other domains get generic structure.
- **The evaluation cases were written alongside the heuristics**, so passing them is regression evidence, not independent validation.
- Pairwise (AHP) weights use floating point for nth roots; all other decision arithmetic is exact.
- Min–max normalisation without declared scales can reverse ranks when options change (stated in the output).
- Risk priorities are a qualitative lookup table, not probabilities (stated in the output).

## Design limits (intentional)

- No probabilities, scores, weights, durations or market figures are ever invented; NEXUS asks instead. Some tasks therefore end with clarification questions rather than an answer.
- No execution of any kind; actions are returned as proposals for JARVIS and the user.
- Allocation search is exhaustive and capped at 16 options; tornado corner analysis at 8 variables; reviews at 12 reports.
- The knowledge base is 27 short original summaries with lexical retrieval; it cites sources but holds no source text. Current facts must come from ORACLE.

## Contract caveats

- The `subject:` check prefix, review-outcome names in `detail`, provisional next-step types and Visual Hub data in `calculations[].inputs` use existing open fields; JARVIS should confirm them before depending on them.
- ORACLE was changing during this session; compatibility was verified against the version with the recorded hash. Re-run `tests/integration/test_contract.py` after sibling changes.

## Environment

- `D:\NEXUS` is not a git repository, so there are no commits or recovery checkpoints. Initialising git (and committing) was left for the user to decide.
- Import overhead is ~0.38 s (mostly `jsonschema` and regex compilation).
