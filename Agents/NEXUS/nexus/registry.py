"""Typed tool registry. Every tool is deterministic, read-only and analysis-only.

There is no execution, network or file-writing tool: NEXUS cannot act in the world even
if a model or an injected document asks it to. Tools run only when granted in both
``request.allowed_tools`` and the host ``ExecutionContext.allowed_tools``.
"""

from .contracts import Tool
from .decision import matrix, resources, uncertainty
from .reasoning import assumptions, consequences, decomposition, first_principles, logic, systems
from .review import consensus, devils_advocate, specialist_review
from .strategy import experiments, risk, roadmap

FRACTION = "Exact rational arithmetic (fractions.Fraction); results rounded half-up only for display."
SMALL = {"cpu": "O(n*m) over at most 30 options x 20 criteria", "network": "none", "files": "none"}

TOOLS = [
    Tool("weighted_decision_matrix", "Score alternatives on weighted criteria, enforce hard constraints and report margins.", matrix.MATRIX, matrix.weighted_matrix,
         "Per-criterion normalisation to [0,1] (declared scale or min-max), weights normalised to sum 1, S_a = sum w_i n_ai; hard constraints eliminate options before ranking. " + FRACTION, limits=SMALL),
    Tool("constraint_filter", "Separate feasible options from those violating hard constraints; detect contradictory constraints and unit mismatches.", matrix.CONSTRAINT_INPUT, matrix.constraint_filter,
         "Comparison of each attribute against each constraint (<=, <, >=, >, ==, !=, in); interval intersection per target to find contradictions.", limits={"options": 60, "constraints": 40}),
    Tool("pairwise_comparison", "Derive priority weights from pairwise judgements (Saaty 1/9..9) with a consistency ratio.", matrix.PAIRWISE, matrix.pairwise,
         "Row geometric means of the reciprocal matrix, normalised; CR = CI/RI with Saaty's random indices; CR > 0.10 flags inconsistent judgements.", limits={"items": 10}),
    Tool("pareto_analysis", "Find options that no other option beats on every criterion.", matrix.MATRIX, matrix.pareto,
         "Pairwise dominance test on direction-adjusted raw scores (weights not used).", limits=SMALL),
    Tool("scenario_comparator", "Compare options across scenarios with maximin, minimax regret and (only with supplied probabilities) expected value.", uncertainty.SCENARIO_INPUT, uncertainty.scenario_comparator,
         "Outcome table (given or computed from safe arithmetic expressions); worst case, regret = |best_s - x_as|, EV = sum p_s x_as with validated probabilities. " + FRACTION, limits={"options": 20, "scenarios": 12}),
    Tool("sensitivity_analyzer", "Find the input values or weights at which the preferred option changes.", uncertainty.SENSITIVITY_INPUT, uncertainty.sensitivity,
         "one_variable: grid sweep plus exact linear root or 60-step bisection; tornado: one-at-a-time swings plus all low/high corner combinations (<=8 variables); weights: exact breakpoints with proportional rescaling. " + FRACTION,
         limits={"variables": 12, "steps": 200, "corners": 256}),
    Tool("cost_benefit_calculator", "Total costs, benefits, net benefit, benefit-cost ratio, payback month and optional NPV per option.", uncertainty.CBA_INPUT, uncertainty.cost_benefit,
         "Monthly cash-flow schedule from one-time, monthly and yearly lines; NPV with nominal annual rate compounded monthly; single currency enforced. " + FRACTION, limits={"horizon_months": 240, "options": 10}),
    Tool("expected_value_calculator", "Expected value, spread, range and probability of loss from caller-supplied probabilities.", uncertainty.EV_INPUT, uncertainty.expected_value,
         "EV = sum p_i v_i; variance exact, SD shown as float; probabilities validated to [0,1] and summing to 1 (tolerance 1e-9). " + FRACTION, limits={"options": 20, "outcomes_each": 20}),
    Tool("regret_matrix", "Regret table and minimax-regret choice.", uncertainty.REGRET_INPUT, uncertainty.regret_matrix,
         "Savage regret: best outcome in each scenario minus the option's outcome; choose the smallest maximum regret. " + FRACTION, limits={"options": 20, "scenarios": 12}),
    Tool("decision_tree_builder", "Roll back a decision tree to its optimal policy and expected value.", uncertainty.TREE_INPUT, uncertainty.decision_tree,
         "Backward induction: chance = sum p*(child - cost), decision = best(child - cost); cycle, reference and probability validation. " + FRACTION, limits={"nodes": 200, "depth": 12}),
    Tool("dependency_graph_builder", "Analyse a system graph: single points of failure, bottlenecks, feedback loops, leverage candidates, failure and change propagation.", systems.INPUT, systems.analyze,
         "Breadth-first failure closure over dependency edges; elementary-cycle search (<=8 nodes, <=30 loops) on causal edges with sign product for loop polarity; utilisation = load/capacity.", category="reasoning",
         limits={"components": 80, "relationships": 200}),
    Tool("risk_register_builder", "Prioritise risks with a qualitative matrix, flag missing mitigations and compute expected loss when probabilities are supplied.", risk.REGISTER_INPUT, risk.register,
         "Likelihood x impact lookup table (ordinal category); expected loss = p x impact only with supplied probabilities and basis. " + FRACTION, category="strategy", limits={"risks": 50}),
    Tool("premortem_analyzer", "Pre-mortem (plausible failure modes from plan gaps) or post-mortem (variances, documented vs candidate causes).", {"oneOf": [
        {**risk.PREMORTEM_INPUT, "properties": {"operation": {"const": "premortem"}, **risk.PREMORTEM_INPUT["properties"]}, "required": ["operation", *risk.PREMORTEM_INPUT["required"]]},
        {**risk.POSTMORTEM_INPUT, "properties": {"operation": {"const": "postmortem"}, **risk.POSTMORTEM_INPUT["properties"]}, "required": ["operation", *risk.POSTMORTEM_INPUT["required"]]}]},
         risk.premortem_or_postmortem, "Rule-based gap checklist (acceptance criteria, assumptions, owners/fallbacks, resource coverage ratios, buffers, checkpoints); post-mortem variance = actual - expected.", category="strategy", limits={"plan_items": 30}),
    Tool("assumption_tracker", "Classify assumptions by evidence, find fragile and hidden assumptions and propose validation.", assumptions.INPUT, assumptions.audit,
         "Evidence-based classification rules; dependency closure for inherited weakness; pattern library for hidden assumptions.", category="reasoning", limits={"assumptions": 40, "evidence": 60}),
    Tool("argument_analyzer", "Check an argument for contradictions, circularity, unsupported steps and specific reasoning weaknesses.", logic.INPUT, logic.argument_analyzer,
         "Structural checks on premises/evidence/inferences (sample size n<30, causal evidence types, analogy similarities, definition variants, criterion history) plus lexical scan of free text.", category="reasoning",
         limits={"premises": 30, "evidence": 40}),
    Tool("first_principles_analyzer", "Separate objective from proposed solution, classify constraints and list fundamental factors with the smallest discriminating experiment.", first_principles.INPUT, first_principles.analyze,
         "Solution-framing detection, constraint classification (necessity vs convention), domain factor checklists with measurements.", category="reasoning", limits={"facts": 20, "constraints": 20}),
    Tool("problem_decomposer", "Break an objective into dependent workstreams with parallel layers, outcomes and specialist suggestions.", decomposition.INPUT, decomposition.decompose,
         "Template or user-defined issue tree; Kahn topological layering with cycle detection.", category="reasoning", limits={"subproblems": 20}),
    Tool("consequence_analyzer", "Trace first-order, second-order and long-term effects and propose controls.", consequences.INPUT, consequences.analyze,
         "Chain validation of stated effects (second-order must cite a first-order cause) plus pattern library for common decision types; depth capped at two orders plus long-term.", category="reasoning",
         limits={"effects": 30}),
    Tool("resource_allocation_analyzer", "Choose the best portfolio within budget and time, with opportunity cost and indirect costs.", resources.ALLOC_INPUT, resources.allocate,
         "Exhaustive 0/1 search over <=16 options (requires/excludes rules) maximising stated benefit; opportunity cost = benefit of best excluded option. " + FRACTION, category="decision",
         limits={"options": 16, "subsets": 65536}),
    Tool("reversibility_assessor", "Classify decisions as reversible, partially reversible, costly to reverse or irreversible, and when to pilot first.", resources.REVERSIBILITY_INPUT, resources.reversibility,
         "Rule table over declared factors (cost/time to reverse, lock-in, data migration, rollback, irreversible consequences); unknown factors mark the class unconfirmed.", category="decision", limits={"decisions": 12}),
    Tool("roadmap_generator", "Order milestones into phases with checkpoints, stop criteria and (with estimates) a critical-path duration.", roadmap.INPUT, roadmap.generate,
         "Topological phases; CPM forward/backward pass; duration = max(critical path, total effort / weekly capacity). " + FRACTION, category="strategy", limits={"milestones": 40}),
    Tool("experiment_designer", "Design the smallest ethical experiment that would change the decision.", experiments.INPUT, experiments.design,
         "Category-specific method library with controls, stopping condition and decision mapping.", category="strategy", limits={}),
    Tool("specialist_report_reviewer", "Review specialist protocol-1.0 reports finding by finding and assign review outcomes.", specialist_review.INPUT, specialist_review.review,
         "Schema validation, source resolution and grading, internal and cross-report conflict detection, domain-scope check, outcome-to-status mapping.", category="review", limits={"reports": 12, "itemised_findings": 60}),
    Tool("cross_agent_report_comparator", "Find and analyse disagreements between specialists without majority voting.", consensus.INPUT, consensus.compare,
         "Stance, negation and quantity conflict detection; evidence grading per side; objective and assumption comparison; agreement-independence check.", category="review", limits={"reports": 12, "opinions": 20}),
    Tool("devils_advocate", "Challenge a proposal constructively and judge whether it remains defensible.", devils_advocate.INPUT, devils_advocate.challenge,
         "Evidence-weighted strongest argument, weakest material assumption, grounded counterarguments, rule-based defensibility verdict.", category="review", limits={"arguments": 20, "evidence": 40}),
]
REGISTRY = {t.name: t for t in TOOLS}

TOOL_TESTS = {
    "weighted_decision_matrix": "tests.unit.test_decision.MatrixTests",
    "constraint_filter": "tests.unit.test_decision.ConstraintTests",
    "pairwise_comparison": "tests.unit.test_decision.PairwiseTests",
    "pareto_analysis": "tests.unit.test_decision.MatrixTests.test_pareto",
    "scenario_comparator": "tests.unit.test_decision.UncertaintyTests.test_scenarios",
    "sensitivity_analyzer": "tests.unit.test_decision.SensitivityTests",
    "cost_benefit_calculator": "tests.unit.test_decision.UncertaintyTests.test_cost_benefit",
    "expected_value_calculator": "tests.unit.test_decision.UncertaintyTests.test_expected_value",
    "regret_matrix": "tests.unit.test_decision.UncertaintyTests.test_regret",
    "decision_tree_builder": "tests.unit.test_decision.UncertaintyTests.test_decision_tree",
    "dependency_graph_builder": "tests.unit.test_reasoning.SystemsTests",
    "risk_register_builder": "tests.unit.test_strategy.RiskTests",
    "premortem_analyzer": "tests.unit.test_strategy.MortemTests",
    "assumption_tracker": "tests.unit.test_reasoning.AssumptionTests",
    "argument_analyzer": "tests.unit.test_reasoning.LogicTests",
    "first_principles_analyzer": "tests.unit.test_reasoning.FirstPrinciplesTests",
    "problem_decomposer": "tests.unit.test_reasoning.DecompositionTests",
    "consequence_analyzer": "tests.unit.test_reasoning.ConsequenceTests",
    "resource_allocation_analyzer": "tests.unit.test_strategy.ResourceTests",
    "reversibility_assessor": "tests.unit.test_strategy.ResourceTests.test_reversibility",
    "roadmap_generator": "tests.unit.test_strategy.RoadmapTests",
    "experiment_designer": "tests.unit.test_strategy.ExperimentTests",
    "specialist_report_reviewer": "tests.unit.test_review.ReviewTests",
    "cross_agent_report_comparator": "tests.unit.test_review.ConsensusTests",
    "devils_advocate": "tests.unit.test_review.DevilsAdvocateTests",
}
assert set(TOOL_TESTS) == set(REGISTRY), "every tool needs a test reference"
