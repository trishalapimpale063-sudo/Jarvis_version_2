import unittest

from nexus.schemas import TaskError

from ..helpers import calc_value, texts, tool


class RiskTests(unittest.TestCase):
    def test_register_priorities_and_expected_loss(self):
        out = tool(
            "risk_register_builder",
            {
                "currency": "INR",
                "probability_basis": "estimated",
                "risks": [
                    {"id": "r1", "description": "Provider outage stops all agents", "category": "dependency", "impact_level": "critical", "likelihood": "possible", "probability": 0.1, "impact_cost": 50000, "mitigation": "Fallback model", "early_warning": ["Error rate above 5%"]},
                    {"id": "r2", "description": "API keys leak through logs", "category": "privacy_security", "impact_level": "high", "likelihood": "unlikely"},
                    {"id": "r3", "description": "Scope creep", "category": "schedule", "impact_level": "medium", "likelihood": "likely", "probability": 0.5, "impact_cost": 20000},
                    {"id": "r4", "description": "Unknown regulation change", "impact_level": "critical", "likelihood": "unknown"},
                    {"id": "r5", "description": "Unrated risk"},
                ],
            },
        )
        pr = out["meta"]["priorities"]
        self.assertEqual(pr, {"r1": "critical", "r2": "medium", "r3": "high", "r4": "high", "r5": "unrated"})
        self.assertEqual(calc_value(out, "expected_loss:r1"), "5000")
        self.assertEqual(calc_value(out, "expected_loss_total"), "15000")
        self.assertIn("r3 is high priority but has no mitigation or early-warning", texts(out))
        self.assertTrue(any(s.get("agent_id") == "sentinel" for s in out["next_steps"]))

    def test_invalid_probability_and_partial_inputs(self):
        with self.assertRaises(TaskError) as cm:
            tool("risk_register_builder", {"probability_basis": "estimated", "risks": [{"id": "r", "description": "x", "probability": 1.5, "impact_cost": 1}]})
        self.assertEqual(cm.exception.code, "invalid_probability")
        with self.assertRaises(TaskError):
            tool("risk_register_builder", {"risks": [{"id": "r", "description": "x", "probability": 0.5}]})


class MortemTests(unittest.TestCase):
    def test_premortem_from_gaps(self):
        out = tool(
            "premortem_analyzer",
            {
                "operation": "premortem",
                "project": "Ship the JARVIS mobile app within 2 weeks; it is simple to build.",
                "assumptions": ["Users will grant microphone access"],
                "dependencies": [{"name": "Speech API"}],
                "resources": {"hours_available": 40, "hours_estimated": 120, "people": 1},
                "timeline_weeks": 2,
                "components": 6,
            },
        )
        t = texts(out)
        for phrase in ("no acceptance criteria", "Users will grant microphone access", "Speech API", "needed 120h of time but only 40h", "only person", "Integration of 6 components", "no buffer", "no intermediate checkpoints"):
            self.assertIn(phrase, t)
        self.assertEqual(calc_value(out, "time_coverage"), "3")
        self.assertTrue(any("hypothetical" in x or "not predictions" in x for x in out["limitations"]))

    def test_postmortem_evidence_and_blame(self):
        out = tool(
            "premortem_analyzer",
            {
                "operation": "postmortem",
                "project": "v1 launch",
                "expected": {"signups": 500, "cost": 1000},
                "actual": {"signups": 120, "cost": 1500, "churn": 30},
                "causes": [{"cause": "No marketing channel was tested before launch", "type": "root", "evidence": "Analytics show 90% of visits from one post"}, {"cause": "It was Ravi's fault", "type": "contributing"}],
                "corrective_actions": [{"action": "Test two channels before v2", "owner": "growth"}, {"action": "Add monitoring"}],
            },
        )
        self.assertEqual(calc_value(out, "variance:signups"), "-380")
        t = texts(out)
        self.assertIn("Root cause (documented)", t)
        self.assertIn("Candidate contributing cause (not established)", t)
        self.assertIn("Blame language", t)
        self.assertIn("churn", t)
        self.assertIn("1 corrective action(s) have no owner", t)


class ResourceTests(unittest.TestCase):
    def test_allocation_exact(self):
        out = tool(
            "resource_allocation_analyzer",
            {
                "currency": "USD", "budget": 1000, "hours_available": 38, "benefit_unit": "points", "benefit_basis": "estimated",
                "options": [
                    {"id": "api", "name": "Premium API", "cost": 600, "hours": 2, "benefit": 30},
                    {"id": "gpu", "name": "New GPU", "cost": 900, "hours": 6, "benefit": 25, "reversibility": "irreversible"},
                    {"id": "arch", "name": "Fix architecture", "cost": 0, "hours": 30, "benefit": 40},
                    {"id": "cache", "name": "Add cache", "cost": 100, "hours": 8, "benefit": 15, "requires": ["arch"]},
                ],
            },
        )
        self.assertEqual(sorted(out["meta"]["selected"]), ["api", "arch"])  # 70 points; adding cache would need 40 h > 38 h
        self.assertEqual(calc_value(out, "optimal_allocation"), "70")
        self.assertEqual(calc_value(out, "opportunity_cost"), "25")
        self.assertIn("New GPU is dominated by Premium API", texts(out))

    def test_allocation_without_benefits_asks(self):
        out = tool("resource_allocation_analyzer", {"options": [{"id": "a", "name": "A", "cost": 5}]})
        self.assertTrue(any(s["type"] == "clarification_question" for s in out["next_steps"]))

    def test_reversibility(self):
        out = tool(
            "reversibility_assessor",
            {
                "decisions": [
                    {"id": "gw", "name": "Replace the model gateway", "cost_to_reverse": "high", "time_to_recover": "medium", "lock_in": "medium", "data_migration": "complex", "rollback_available": False, "uncertainty": "high", "can_pilot": True},
                    {"id": "prompt", "name": "Change a prompt", "cost_to_reverse": "none", "time_to_recover": "none", "lock_in": "none", "data_migration": "none", "rollback_available": True, "uncertainty": "medium"},
                    {"id": "delete", "name": "Delete old logs", "irreversible_consequences": ["Audit trail lost"]},
                ]
            },
        )
        self.assertEqual(out["meta"]["classes"], {"gw": "costly_to_reverse", "prompt": "reversible", "delete": "irreversible"})
        self.assertIn("test it with a small, reversible experiment", texts(out))


class RoadmapTests(unittest.TestCase):
    def test_cpm_and_capacity_bound(self):
        out = tool(
            "roadmap_generator",
            {
                "objective": "Integrate NEXUS into JARVIS",
                "horizon": "short",
                "capacity_hours_per_week": 10,
                "milestones": [
                    {"id": "a", "name": "Contract tests", "effort_hours": 20, "effort_basis": "estimated_from_past_work", "validation": "All contract tests pass"},
                    {"id": "b", "name": "Gateway adapter", "effort_hours": 30, "depends_on": ["a"], "effort_basis": "expert_estimate", "validation": "Live call returns schema-valid JSON"},
                    {"id": "c", "name": "UI panel", "effort_hours": 40, "depends_on": ["a"], "effort_basis": "guess"},
                    {"id": "d", "name": "Pilot", "effort_hours": 10, "depends_on": ["b", "c"], "effort_basis": "guess", "validation": "Ten real tasks reviewed"},
                ],
            },
        )
        # critical path a(2w)->c(4w)->d(1w) = 7 weeks; total effort 100h / 10h per week = 10 weeks.
        self.assertEqual(calc_value(out, "roadmap_duration"), "10")
        dur = next(c for c in out["calculations"] if c["name"] == "roadmap_duration")
        self.assertEqual(dur["inputs"]["critical_path"], ["Contract tests", "UI panel", "Pilot"])
        self.assertIn("UI panel", texts(out))
        self.assertEqual(out["meta"]["phases"], [["a"], ["b", "c"], ["d"]])

    def test_no_schedule_without_estimates(self):
        out = tool("roadmap_generator", {"objective": "Launch", "milestones": [{"id": "a", "name": "Research"}, {"id": "b", "name": "Build", "depends_on": ["a"]}]})
        self.assertIsNone(out["meta"]["duration_weeks"])
        self.assertTrue(any(s.get("agent_id") == "chronos" for s in out["next_steps"]))
        with self.assertRaises(TaskError):
            tool("roadmap_generator", {"objective": "x", "milestones": [{"id": "a", "name": "A", "depends_on": ["a"]}]})


class ExperimentTests(unittest.TestCase):
    def test_model_comparison_design(self):
        out = tool(
            "experiment_designer",
            {"unknown": "Do specialized agents improve JARVIS's factual accuracy?", "hypothesis": "Specialist delegation raises correctness by at least 10 points", "metric": "correctness", "success_threshold": "+10 percentage points", "options": ["Keep specialists", "Revert to generic JARVIS"], "category": "model"},
        )
        t = texts(out)
        self.assertIn("Same underlying model, same information access", t)
        self.assertIn("unsupported-claim rate", t)
        self.assertIn("success → Keep specialists", t)
        self.assertIn("not a comprehensive validation", t)
        self.assertEqual(out["verification"][0]["status"], "passed")

    def test_missing_pieces_are_requested(self):
        out = tool("experiment_designer", {"unknown": "Will students pay for the study planner?"})
        self.assertEqual(out["meta"]["category"], "demand")
        self.assertEqual(out["meta"]["missing"], ["hypothesis", "metric", "success threshold"])
        self.assertIn("not built yet", texts(out))


if __name__ == "__main__":
    unittest.main()
