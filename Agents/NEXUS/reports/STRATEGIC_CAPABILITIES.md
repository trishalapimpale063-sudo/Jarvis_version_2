# Strategic capabilities

Status labels: **VERIFIED** (deterministic behaviour covered by passing tests), **PARTIAL** (works within stated limits), **MOCK_TESTED** (only exercised with the mock gateway), **BLOCKED**, **NOT_IMPLEMENTED**.

| Module (spec) | Tool / location | What it does | Status |
|---|---|---|---|
| Strategic workflow (§7) | `agent.py`, `workflow.py` | objective → facts/constraints → assumptions → alternatives → evidence → consequences → risks → comparison → critical review → recommendation → validation plan, run only as far as the inputs allow | VERIFIED for structured inputs; PARTIAL for free text (lexical) |
| Modes (§8) | `workflow.py` | quick, standard, deep, review, devil's advocate, scenarios, first principles, resources | VERIFIED routing on tests and probes; misroutes possible (see limitations) |
| A First principles | `first_principles_analyzer` | separates objective from proposed solution; keeps evidenced constraints, questions unevidenced ones, labels conventions; factor checklists (performance, storage, cost, growth, reliability) with measurements and remedies; smallest experiment; "measure before buying" | VERIFIED (checklists are heuristic) |
| B Systems thinking | `dependency_graph_builder` | single points of failure, utilisation bottlenecks, circular dependencies, reinforcing/balancing loops with delays, leverage candidates, failure and change propagation (2 orders), confirmed vs hypothesized edges, Visual Hub export | VERIFIED |
| C Decomposition | `problem_decomposer` | venture / software / learning / generic templates or user subproblems; dependency layers; measurable outcomes; specialist suggestions | VERIFIED (templates are generic) |
| D Logic | `argument_analyzer` | contradictions (structured values, negation pairs), circularity, unsupported conclusion vs unsupported premise, hasty generalisation (n<30, anecdotes), correlation→causation, false dilemma, weak analogy, inconsistent definitions, unconnected evidence, unjustified certainty, selection/survivorship bias, confirmation bias, moving goalposts, relayed-claim inferences | VERIFIED structured; PARTIAL free text |
| E Assumptions | `assumption_tracker` | six evidence classes, "verified" without evidence downgraded, contradicted by evidence, high-impact/fragile/inherited weakness, dependency cycles, hidden-assumption patterns, validation method per assumption | VERIFIED |
| F Multi-criteria | `weighted_decision_matrix`, `pairwise_comparison`, `pareto_analysis`, `cost_benefit_calculator`, `regret_matrix`, `decision_tree_builder` | exact scores, hard constraints before ranking, illustrative weights labelled, rubric/score-basis limitations, priority sets | VERIFIED |
| G Constraints | `constraint_filter` | hard vs soft, unit mismatch, contradictory constraints, unverifiable options | VERIFIED |
| H Scenarios | `scenario_comparator` | per-scenario best, maximin, minimax regret, EV only with supplied probabilities, acceptability threshold, rule agreement = robustness; outcomes from a table or safe expressions | VERIFIED |
| I Second-order | `consequence_analyzer` | chain validation of stated effects; pattern consequences for 11 decision types with controls | VERIFIED; pattern coverage PARTIAL |
| J Risk | `risk_register_builder` | qualitative likelihood × impact table, expected loss only with supplied probabilities, missing mitigations/early warnings, SENTINEL/ATLAS routing | VERIFIED |
| K Pre-/post-mortem | `premortem_analyzer` | failure modes from plan gaps (labelled hypothetical); variances, documented vs candidate causes, blame-language check | VERIFIED |
| L Devil's advocate | `devils_advocate` | strongest argument, weakest material assumption, grounded counterarguments only, verdict; well-supported proposals acknowledged | VERIFIED |
| M Cross-agent review | `specialist_report_reviewer` | 7 outcomes per finding mapped to protocol statuses | VERIFIED (lexical conflict detection) |
| N Consensus | `cross_agent_report_comparator` | quantity/recommendation/factual conflicts, evidence grades per side, objective differences, incompatible assumptions, resolvability, no vote counting, agreement ≠ verification | VERIFIED; misses paraphrased conflicts |
| O Roadmap | `roadmap_generator` | phases, checkpoints, stop criteria, CPM duration only with estimates, capacity bound, horizon check, CHRONOS/FORGE/TITAN suggestions | VERIFIED |
| P Resources | `resource_allocation_analyzer` | exhaustive optimum ≤16 options, requires/excludes, direct + recurring cost, obligations, opportunity cost, cost-benefit dominance | VERIFIED |
| Q Reversibility | `reversibility_assessor` | rule-based class; unknown factors marked "unconfirmed"; pilot-first advice | VERIFIED |
| R Sensitivity | `sensitivity_analyzer` | exact weight breakpoints; one-variable sweep with exact linear roots; tornado + all low/high corners (≤8 variables) | VERIFIED |
| S Experiments | `experiment_designer` | hypothesis, metric/threshold, method, controls, stopping rule, decision mapping, ethics; asks for missing pieces | VERIFIED |
| Knowledge base (§29) | `nexus/knowledge` | 27 original summaries with sources; cited as "Methods applied" | VERIFIED (lexical retrieval) |
| Specialist memory (§31) | `memory.py` | approved writes only, closed kinds, versions, provenance, export, delete, retention, conflict detection | VERIFIED (host-side; JARVIS wiring untested) |
| Collaboration (§32) | `collaboration.py` | domain routing, ≤4 distinct delegation suggestions, `no_delegation` respected, never NEXUS→NEXUS | VERIFIED |
| Bounded review (§33) | `agent.py` | `review_round` > `max_review_rounds` without `new_evidence` → stop | VERIFIED |
| Model-assisted structuring | `model_assist.py` | extraction, critique, classification with vetting | MOCK_TESTED |
| Baseline comparison | `evaluations/run.py --baseline` | same-model comparison harness | BLOCKED (no provider) |

## Example: what NEXUS adds over a plain answer

For "My JARVIS application occupies 5 GB. I think I need a more powerful computer.", NEXUS (no model, ~2 ms) separates the proposed solution from the objective, notes that 5 GB is size on disk and not evidence of a compute limit, lists eight candidate limiting factors with how to measure each and the matching remedy, proposes a one-hour profiling experiment, and recommends not committing money before the measurement. It does not claim to know which factor applies.
