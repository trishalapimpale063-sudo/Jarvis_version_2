import unittest

from nexus.schemas import TaskError

from ..helpers import texts, tool


class AssumptionTests(unittest.TestCase):
    def test_classification_fragility_and_downgrade(self):
        out = tool(
            "assumption_tracker",
            {
                "assumptions": [
                    {"id": "a1", "statement": "Students will pay INR 299 per month.", "impact_if_wrong": "critical", "uncertainty": "high"},
                    {"id": "a2", "statement": "Our servers cost INR 4,000 per month.", "classification": "verified_fact", "evidence": ["Invoice from hosting provider, October"], "impact_if_wrong": "medium"},
                    {"id": "a3", "statement": "The app works offline.", "classification": "verified_fact", "impact_if_wrong": "high"},
                    {"id": "a4", "statement": "Revenue covers costs by month 6.", "depends_on": ["a1"], "impact_if_wrong": "high"},
                    {"id": "a5", "statement": "Budget is capped at INR 3 lakh.", "classification": "user_constraint"},
                ],
                "evidence": [{"id": "e1", "text": "Survey: 2 of 40 students said they would pay anything.", "kind": "measurement", "contradicts": ["a1"]}],
            },
        )
        classes = out["meta"]["classes"]
        self.assertEqual(classes, {"a1": "contradicted", "a2": "verified_fact", "a3": "unverified", "a4": "unverified", "a5": "user_constraint"})
        self.assertIn("a1", out["meta"]["fragile"])
        self.assertIn("a4", out["meta"]["fragile"])  # inherits weakness from a1
        self.assertIn("downgraded", texts(out))
        self.assertEqual(out["verification"][-1]["status"], "failed")  # high-impact assumption contradicted
        self.assertTrue(any(s["type"] == "validation_experiment" for s in out["next_steps"]))

    def test_hidden_assumptions_in_text(self):
        out = tool("assumption_tracker", {"text": "Customers will pay for it, it's simple to build and there is no competition."})
        cats = [h[0] for h in out["meta"]["hidden"]]
        self.assertEqual(cats[:3], ["demand", "competition", "technical"])
        self.assertIn("[Hypothesis] Hidden assumption", texts(out))

    def test_dependency_cycle(self):
        with self.assertRaises(TaskError) as cm:
            tool("assumption_tracker", {"assumptions": [{"id": "x", "statement": "X", "depends_on": ["y"]}, {"id": "y", "statement": "Y", "depends_on": ["x"]}]})
        self.assertEqual(cm.exception.code, "cycle")


class LogicTests(unittest.TestCase):
    def kinds(self, data):
        return {i["type"] for i in tool("argument_analyzer", data)["meta"]["issues"]}

    def test_specific_weaknesses(self):
        data = {
            "conclusion": "Our app will definitely succeed with every student.",
            "premises": [
                {"id": "p1", "text": "Five friends loved the prototype.", "evidence_ids": ["e1"]},
                {"id": "p2", "text": "The budget is 5000", "subject": "budget", "attribute": "amount", "value": 5000},
                {"id": "p3", "text": "The budget is 8000", "subject": "budget", "attribute": "amount", "value": 8000},
            ],
            "evidence": [
                {"id": "e1", "text": "Five friends tested it", "kind": "anecdote", "sample_size": 5, "sampling": "convenience", "stance": "supports"},
                {"id": "e2", "text": "Weather was good", "kind": "observational", "stance": "neutral"},
            ],
            "inferences": [{"from": ["p1"], "to": "All students will like it", "type": "generalization"}, {"from": ["e2"], "to": "Usage rose because of the redesign", "type": "causal"}],
            "definitions": {"active user": ["opened the app this week", "paid this month"]},
            "success_criteria_history": [{"criterion": "1000 paying users"}, {"criterion": "1000 downloads", "after_results": True}],
        }
        kinds = self.kinds(data)
        for k in ("contradiction", "hasty_generalization", "correlation_causation", "inconsistent_definitions", "irrelevant_evidence", "selection_bias", "moving_goalposts", "unjustified_certainty", "unsupported_premise"):
            self.assertIn(k, kinds)

    def test_circular_and_unsupported(self):
        kinds = self.kinds({"conclusion": "The new pricing model is the best pricing model", "premises": [{"id": "p1", "text": "The best pricing model is the new pricing model"}]})
        self.assertIn("circular_reasoning", kinds)
        self.assertIn("unsupported_conclusion", kinds)

    def test_sound_argument_is_not_flagged(self):
        out = tool(
            "argument_analyzer",
            {
                "conclusion": "Caching reduced average latency in our benchmark.",
                "premises": [{"id": "p1", "text": "Average latency fell from 900 ms to 300 ms after enabling the cache.", "evidence_ids": ["e1"]}],
                "evidence": [{"id": "e1", "text": "A/B benchmark of 500 requests with and without cache", "kind": "experiment", "sample_size": 500, "sampling": "random", "stance": "supports"}],
                "inferences": [{"from": ["p1"], "to": "Caching reduced latency", "type": "causal"}],
                "sought_disconfirming_evidence": True,
            },
        )
        self.assertEqual(out["meta"]["issues"], [])
        self.assertEqual(out["verification"][0]["status"], "passed")

    def test_free_text_potential_issues(self):
        kinds = self.kinds({"text": "Either we rewrite everything in Rust or the project dies. Successful startups always rewrite early."})
        self.assertIn("false_dilemma", kinds)
        self.assertIn("selection_bias", kinds)


class FirstPrinciplesTests(unittest.TestCase):
    def test_solution_framed_premise(self):
        out = tool("first_principles_analyzer", {"problem": "My JARVIS application occupies 5 GB. I think I need a more powerful computer."})
        meta = out["meta"]
        self.assertEqual(meta["domain"], "performance")
        self.assertIn("more powerful computer", meta["proposed"])
        for factor in ("Disk storage", "RAM", "CPU", "GPU", "Network latency", "Model response time", "Duplicate dependencies", "Architecture"):
            self.assertIn(factor, meta["candidates"])
        t = texts(out)
        self.assertIn("Disk size is not evidence that compute power limits the application", t)
        self.assertIn("Do not commit money", t)

    def test_constraints_and_measurements(self):
        out = tool(
            "first_principles_analyzer",
            {
                "problem": "Responses are slow.",
                "desired_outcome": "Replies under 3 seconds",
                "constraints": [{"text": "Must run on this laptop", "type": "preference"}, {"text": "Data may not leave the device", "type": "legal", "evidence": "Client contract clause 4"}, {"text": "Needs a GPU", "type": "technical"}],
                "measurements": {"cpu_percent": 35, "ram_used_gb": 7.5},
            },
        )
        t = texts(out)
        self.assertIn("Constraints with evidence (keep them): Data may not leave the device", t)
        self.assertIn("without evidence (check before designing around them): Needs a GPU", t)
        self.assertIn("Conventions or preferences", t)
        self.assertIn("measured (cpu_percent=35)", t)


class SystemsTests(unittest.TestCase):
    DATA = {
        "components": [{"id": "router", "name": "Router"}, {"id": "gateway", "name": "Model gateway", "capacity": 10, "load": 9}, {"id": "atlas", "name": "ATLAS"}, {"id": "titan", "name": "TITAN"},
                       {"id": "agents", "name": "Number of agents"}, {"id": "calls", "name": "API calls"}, {"id": "cost", "name": "API cost"}, {"id": "budget", "name": "Agent budget"}],
        "relationships": [
            {"from": "atlas", "to": "gateway", "kind": "depends_on", "status": "confirmed"},
            {"from": "titan", "to": "gateway", "kind": "depends_on", "status": "confirmed"},
            {"from": "router", "to": "gateway", "kind": "depends_on", "status": "confirmed"},
            {"from": "agents", "to": "calls", "kind": "increases", "status": "confirmed"},
            {"from": "calls", "to": "cost", "kind": "increases", "status": "confirmed"},
            {"from": "cost", "to": "budget", "kind": "decreases", "status": "hypothesized", "delay": True},
            {"from": "budget", "to": "agents", "kind": "increases", "status": "hypothesized"},
        ],
        "failures": ["gateway"],
        "change": {"component": "agents", "direction": "increase"},
    }

    def test_graph_analysis(self):
        out = tool("dependency_graph_builder", self.DATA)
        meta = out["meta"]
        self.assertEqual(meta["spof"][0], "gateway")
        (path, sign, hyp, delay), = meta["loops"]
        self.assertEqual((sign, hyp, delay), (-1, True, True))  # balancing loop through a hypothesized, delayed link
        t = texts(out)
        self.assertIn("Model gateway runs at 90% of capacity", t)
        self.assertIn("If Model gateway fails: ATLAS, Router, TITAN affected", t)
        self.assertIn("First-order effect of increase in Number of agents: API calls rises", t)
        graph = next(c for c in out["calculations"] if c["name"] == "system_graph")
        self.assertEqual(len(graph["inputs"]["edges"]), 7)

    def test_unknown_component_and_dependency_cycle(self):
        with self.assertRaises(TaskError):
            tool("dependency_graph_builder", {"components": [{"id": "a"}], "relationships": [{"from": "a", "to": "zzz", "kind": "depends_on"}]})
        out = tool("dependency_graph_builder", {"components": [{"id": "a"}, {"id": "b"}], "relationships": [{"from": "a", "to": "b", "kind": "depends_on"}, {"from": "b", "to": "a", "kind": "depends_on"}]})
        self.assertIsNotNone(out["meta"]["dep_cycle"])


class DecompositionTests(unittest.TestCase):
    def test_startup_template(self):
        out = tool("problem_decomposer", {"objective": "How can I build a successful AI startup?"})
        self.assertEqual(out["meta"]["template"], "venture")
        self.assertEqual(out["meta"]["layers"][0], ["customer", "technical", "financial"])
        agents = {s["agent_id"] for s in out["next_steps"] if s["type"] == "delegation_suggestion"}
        self.assertTrue({"titan", "oracle", "forge", "atlas", "sentinel", "chronos"} <= agents)

    def test_user_subproblems_and_cycle(self):
        out = tool("problem_decomposer", {"objective": "Ship v2", "subproblems": [{"id": "a", "name": "A"}, {"id": "b", "name": "B", "depends_on": ["a"], "outcome": "done"}]})
        self.assertEqual(out["meta"]["layers"], [["a"], ["b"]])
        self.assertEqual(out["verification"][0]["status"], "qualified")
        with self.assertRaises(TaskError):
            tool("problem_decomposer", {"objective": "x", "subproblems": [{"id": "a", "name": "A", "depends_on": ["b"]}, {"id": "b", "name": "B", "depends_on": ["a"]}]})


class ConsequenceTests(unittest.TestCase):
    def test_pattern_and_chain_validation(self):
        out = tool(
            "consequence_analyzer",
            {
                "decision": "Add ten independent AI agents to JARVIS",
                "effects": [
                    {"id": "f1", "effect": "Each domain gets a specialist", "order": "first"},
                    {"id": "s1", "effect": "More API calls", "order": "second", "caused_by": "f1", "evidence": "Pilot logs"},
                    {"id": "s2", "effect": "Users get confused", "order": "second"},
                ],
            },
        )
        self.assertEqual(out["meta"]["patterns"], ["adding independent components"])
        self.assertEqual(out["meta"]["orphans"], ["s2"])
        t = texts(out)
        self.assertIn("More model calls per request", t)
        self.assertIn("Route to a component only when it is needed", t)


if __name__ == "__main__":
    unittest.main()
