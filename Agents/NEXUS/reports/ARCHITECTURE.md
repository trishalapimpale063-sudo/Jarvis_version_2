# Architecture

## Principles

1. **Deterministic core, optional model.** Every number NEXUS reports comes from a deterministic tool computing with exact fractions. A model, when authorised, only structures free text and suggests hypotheses; its output is labelled and vetted, and never enters a calculation.
2. **Authority from the host, never from data.** Tool grants, model permission, memory access and the stronger-model grant live in the trusted `ExecutionContext`. Nothing in the request, a report or a model reply can widen them.
3. **No execution capability.** The 25 tools are read-only analyses. There is nothing to misuse.
4. **Only the analyses a task needs.** Mode selection picks a small plan; NEXUS does not run every framework on every query.

## Package layout (as built)

```
nexus/
  __init__.py, __main__.py      public entry point (execute_task) and CLI
  agent.py                      workflow, synthesis, status decision, bounded run
  workflow.py                   mode selection (semantic cues + structure) and planning
  schemas.py                    protocol 1.0 wire envelope (mirrors ATLAS) + host context
  contracts.py                  ATLAS result-bundle schemas, tool descriptor, finding helpers
  gateway.py                    model gateway: mock, Ollama, OpenAI-compatible, cache, streaming, budgets
  model_assist.py               bounded model uses (classification, extraction, critique) + vetting
  registry.py                   typed tool registry (25 tools) and test references
  safety.py                     credentials, injection, execution and harmful-request screening
  memory.py                     scoped, approved, versioned SQLite memory
  collaboration.py              specialist domains, delegation suggestions and cap
  numeric.py                    Fraction arithmetic, formatting, restricted expression evaluator
  text.py                       lexical signals (negation, stance, quantities, certainty)
  patterns.py                   heuristic tables (hidden assumptions, consequences, factors, templates)
  decision/   matrix.py, uncertainty.py, resources.py
  reasoning/  assumptions.py, logic.py, first_principles.py, systems.py, decomposition.py, consequences.py
  strategy/   risk.py, roadmap.py, experiments.py
  review/     reports.py, specialist_review.py, consensus.py, devils_advocate.py
  knowledge/  27 original concept notes with bibliographic sources
  prompts/    system.md (model rules)
```

The suggested `verification.py`, `permissions.py`, `optimization.py`, `opportunity_cost.py`, `evidence_validation.py` and `calculators.py` were not created as separate files: their responsibilities live in `agent.py` (self-checks, grant preflight), `decision/resources.py` (allocation and opportunity cost), `review/reports.py` (evidence grading) and the tool modules. No empty modules exist.

## Request flow (`agent.execute_task`)

```
parse TaskRequest (protocol 1.0) ─ adopt ExecutionContext (any specialist's dataclass; dicts refused)
└─ run_bounded: deadline + cancel event race the analysis task
   └─ analyze
      1. screen: credentials → blocked; harmful strategy → blocked; "do X for me" → flagged (blocked at the end)
      2. bounded review: review_round > max_review_rounds without new evidence → stop, no tools, no model
      3. memory: only host-approved IDs; past decisions labelled as past; stored-vs-current constraint conflicts flagged
      4. plan: mode + depth + steps (explicit, strict) + auto steps (best effort)
      5. grant preflight: explicit steps must be granted (else blocked); auto steps skipped with a limitation (→ partial)
      6. deterministic tools (worker thread each, cancellable between tools); tool checks prefixed "subject:"
      7. optional model: extraction (standard/deep free text), critique (deep); each bounded by max_model_calls
      8. method references from the knowledge base (not in quick mode)
      9. synthesis: recommendation only when justified, conditions that would change it, remaining uncertainty
     10. self-checks: deterministic_calculations, model_budget, mode_selection, source_integrity
   finalize: add missing standard sources, enforce output caps, cap delegations at 4 distinct agents, order next steps
   decide: blocked (execution) > partial (own failed check, skipped tool, model failure) > needs_clarification (nothing produced) > completed
```

## Status semantics

`verification` entries prefixed `subject:` describe the material analysed (a contradictory argument, an inconsistent specialist report). A failed `subject:` check is a finding, so the task can still be `completed`. Entries without the prefix are NEXUS's own self-checks; if one fails, or a tool was skipped, or a requested model step failed, the result is `partial`.

## Modes

| Mode | Chosen when | Model calls (max) |
|---|---|---|
| quick | short either/or question, no flagged assumptions | 0 |
| standard | comparison/decision wording, structured data, general strategy | 1 extraction (free text only) |
| deep | "thorough", "irreversible", "quit my job", long multi-part requests, or `depth: deep` | 1 extraction + 1 critique (+1 repair each) |
| review | `reports`, `opinions` or `positions` supplied | 0 |
| devils_advocate | `proposal` supplied or "challenge/critique/poke holes" | 0 (deep adds critique) |
| scenarios | scenario/uncertainty data or "what if/worst case" | 0–1 |
| first_principles | "I need X" framing, "why is … slow", factor-checklist match | 0–1 |
| resources | allocation data or "where should I spend" | 0–1 |

All calls are further capped by the request's `max_model_calls`.

## Data exported for the Visual Hub

`calculations` entries named `system_graph` (nodes, edges, loops) and `issue_tree` (tree, layers) carry plain JSON structures in their `inputs` object. This uses an existing open field; see [protocol compatibility](PROTOCOL_COMPATIBILITY.md).
