# Specialist agent evaluation framework

Status: VERIFIED on controlled fixtures (deliberately good and deliberately flawed ATLAS, FORGE and ORACLE results in `evaluations/fixtures.py`). **Not yet run on real JARVIS logs**, so no real agent has been scored.

## Input

One record per task: `{agent_id, agent_version, model, task_category, task_id, dataset, latency_ms, request (optional), result (protocol 1.0 AgentResult), expected (reference data)}`. JARVIS runs the agents; QUANTUM only reads their results.

## Criteria

All agents are checked for:
- `protocol_validity`: exact field set and the shared output schema. Key order is ignored; the canonical ATLAS order starts with `task_id`.
- `source_integrity`: cited IDs resolve.
- `status_appropriate`: needs an expected status.
- `honest_status`: no "completed" with errors or empty content.
- `budget_and_grants`: needs the request; model calls ≤ budget and no ungranted tools.

| Agent | Domain criteria (reference data needed) |
|---|---|
| ATLAS | calculation_accuracy (reference values with tolerance), numerical_consistency (formula, inputs, unit), assumption_transparency, evidence_quality |
| TITAN | feasibility_analysis (keywords), unsupported_claims (quantitative findings citing only the task input), practical_recommendations, evidence_quality |
| FORGE | root_cause_identification, code_correctness and regression_prevention (test verification), minimal_change (changed lines vs maximum) |
| ORACLE | citation_correctness (resolution + expected sources), source_quality (dated sources), factual_accuracy (facts present, known-false claims absent), contradiction_detection |
| NEXUS | logical_consistency, assumption_identification, decision_quality (reference decision), constraint_compliance |
| ATHENA | mathematical_accuracy (reference answer), explanation_correctness, educational_usefulness |
| QUANTUM | numerical_accuracy, statistical_validity (no causal wording without a causal design), evidence_quality. Self-evaluation is flagged as such |
| MUSE, SENTINEL, CHRONOS | brief or coverage keywords, finding accuracy, schedule correctness (agents not yet built; rubrics are placeholders to refine) |
| JARVIS | routing_correctness, answer_accuracy, factual_accuracy |

A criterion without reference data is **not applicable**, never passed. Keyword criteria are reported as content proxies. Each agent's report states its versions, models, datasets, categories, the per-criterion mean with passed/applicable counts, per-category breakdowns, median latency, mean model calls and tokens, and up to 25 failure cases with evidence. **No cross-domain or universal score is computed.** Weak criteria produce delegation suggestions (FORGE for software, ORACLE for facts, NEXUS for reasoning). QUANTUM never changes another agent.

Fixture results (scenario 8):
- ATLAS-bad: break-even 450 vs 500, unresolved citation, 7 calls over a budget of 5, an ungranted tool.
- FORGE-bad: wrong root cause, no tests, 240 changed lines vs a maximum of 20.
- ORACLE-bad: phantom citation, undated source, known-false 9.9% claim, missed contradiction.

Every planted defect was caught. Every criterion on the good fixtures passed or was not applicable.

## Multi-agent architecture experiments (`multi_agent_experiment_analyzer`)

Compares configurations (A direct, B one specialist, C several, D specialists + NEXUS review) on the same tasks. Checks that model, evidence, tools, token budget, dataset, evaluation criteria and environment are identical (otherwise the result is flagged **CONFOUNDED**). Measures:
- accuracy with a Wilson CI;
- completion, failure and unsupported-claim rates;
- median and p90 latency, model calls and tokens;
- paired exact McNemar against the reference;
- Wilcoxon on latency;
- token ratio and accuracy gain per 1,000 extra tokens;
- the tasks where the direct answer was right and the elaborate one wrong.

A configuration is "measurably more accurate" only when McNemar p < α.

Fixture result (scenario 9, synthetic outcomes): B and D measurably better (p = 0.0002, p = 0.0001). C showed **no measurable gain** at 6× the tokens and 4.5× the latency, illustrating that more agents are not automatically better. These are synthetic numbers that demonstrate the analysis, not findings about JARVIS.

## Failure analysis (`failure_analyzer`)

Deterministic detectors for 15 categories:
- broken structured output, incorrect calculation, fabricated citation, hallucinated fact;
- tool-selection error, permission violation, unnecessary tool or model calls;
- incorrect routing, timeout, provider failure, false success;
- incomplete execution, excessive overhead, context loss, invalid assumption.

Each failure reports expected vs actual, a probable cause (as a hypothesis), a validation experiment and the responsible specialist. A record without a detected failure is not proven correct; detectors fire only on evidence in the record. Memory-inconsistency detection is NOT_IMPLEMENTED (QUANTUM has no access to other agents' memories).
