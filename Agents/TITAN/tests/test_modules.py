import copy
import unittest

from titan.schemas import TaskError
from titan.tools.idea_validation import assess, verdict

from .helpers import BRIEF, calc, checks, context, texts, tool


class IdeaValidationTests(unittest.TestCase):
    def test_no_customer_no_problem_is_insufficient(self):
        out = tool("business_idea_validator", {"brief": {"idea": "An AI website development service"}})
        self.assertIn("Overall: Insufficient information", texts(out))
        self.assertIn("critical_inputs", checks(out, "failed"))
        kinds = [s["type"] for s in out["next_steps"]]
        self.assertIn("clarification_question", kinds)
        self.assertLessEqual(kinds.count("validation_experiment"), 6)

    def test_evidenced_brief_is_promising_not_viable(self):
        out = tool("business_idea_validator", {"brief": BRIEF})
        self.assertIn("Overall: Promising but unproven", texts(out))
        self.assertIn("[Supported] Market demand — evidenced", texts(out))
        self.assertIn("[Supported] Willingness to pay — evidenced", texts(out))
        self.assertEqual(calc(out, "startup_cost_total"), "20000")
        self.assertEqual(calc(out, "budget_headroom"), "30000")
        self.assertNotIn("viable business", texts(out).lower().replace("viable opportunity", ""))

    def test_attractive_idea_with_weak_demand(self):
        brief = {
            "idea": "A social app for sharing daily gratitude notes",
            "problem": "People forget to reflect on positive moments",
            "target_customer": "Young professionals in Bangalore",
            "demand_evidence": [{"type": "social_media", "count": 5000, "description": "A post about gratitude got 5,000 likes"}],
            "willingness_to_pay": [{"amount": "99", "currency": "INR", "source": "survey"}],
            "channels": ["viral", "word of mouth"],
            "differentiation": "AI-powered and easy to use",
        }
        r = assess(brief)
        self.assertEqual(r["market_demand"][0], "concern")
        self.assertIn("popularity", r["market_demand"][1])
        self.assertEqual(r["willingness_to_pay"][0], "weak")
        self.assertEqual(r["distribution"][0], "concern")
        self.assertEqual(r["differentiation"][0], "concern")
        self.assertIn(verdict(r)[0], {"unvalidated", "weak"})

    def test_costs_exceed_budget_and_broad_customer(self):
        brief = {**copy.deepcopy(BRIEF), "target_customer": "everyone", "startup_costs": [{"name": "Office", "amount": "90000"}], "demand_evidence": [], "willingness_to_pay": []}
        r = assess(brief)
        self.assertEqual(r["target_customer"][0], "concern")
        self.assertEqual(r["startup_resources"][0], "concern")
        self.assertEqual(verdict(r)[0], "weak")
        out = tool("business_idea_validator", {"brief": brief})
        self.assertEqual(calc(out, "budget_headroom"), "-40000")

    def test_regulated_and_crowded(self):
        r = assess({"idea": "Online lending app for students", "target_customer": "College students", "competitors": ["a", "b", "c", "d", "e"]})
        self.assertEqual(r["regulatory"][0], "concern")
        self.assertEqual(r["competitive_pressure"][0], "concern")

    def test_opportunity_comparison(self):
        out = tool(
            "opportunity_comparator",
            {
                "opportunities": [
                    {"name": "clinic sites", "brief": BRIEF, "required_skills": ["web development"], "technical_complexity": "low"},
                    {"name": "drone delivery", "brief": {"idea": "Drone grocery delivery", "demand_evidence": [{"type": "social_media", "description": "viral video"}]}, "required_skills": ["robotics"], "capital_required": {"value": "5000000", "basis": "user_assumption"}, "technical_complexity": "high"},
                ],
                "founder": {"budget": "50000", "currency": "INR", "skills": ["web development"]},
            },
        )
        self.assertIn("Strongest current evidence profile: clinic sites", texts(out))
        self.assertIn("skill gaps: robotics", texts(out))
        self.assertIn("popularity only", texts(out))
        self.assertTrue(any("drone delivery needs more capital" in r for r in out["risks"]))
        self.assertIn("not profitability", texts(out))


class CompetitorTests(unittest.TestCase):
    INPUT = {
        "competitors": [
            {"name": "BuilderX", "type": "direct", "url": "https://builderx.example", "observed_on": "2026-11-10", "features": [{"name": "booking", "status": "documented"}, {"name": "seo", "status": "claimed"}], "price": {"amount": "999", "currency": "INR", "period": "month"}},
            {"name": "AgencyY", "type": "direct", "observed_on": "2025-12-01", "features": [{"name": "booking", "status": "documented"}], "customer_feedback": [{"summary": "slow delivery", "source": "public reviews", "count": 14}]},
            {"name": "Spreadsheet", "type": "alternative", "observed_on": "2026-11-10"},
        ],
        "our_offering": {"name": "Ours", "features": ["reminders", "seo"]},
    }

    def test_matrix_claims_staleness_and_gaps(self):
        out = tool("competitor_comparison_builder", self.INPUT, context(max_age_days=120))
        t = texts(out)
        self.assertIn("| Capability | BuilderX | AgencyY | Spreadsheet | Ours |", t)
        self.assertIn("| booking | yes | yes | ? | no |", t)
        self.assertIn("claims seo in promotional material", t)
        self.assertIn("stale_competitor_data", checks(out, "qualified"))
        self.assertIn("feature_evidence", checks(out, "qualified"))
        self.assertIn("All direct competitors document booking", t)
        self.assertIn("no listed competitor documents reminders", t)
        self.assertIn("[Partially supported] Customer feedback on AgencyY", t)
        self.assertTrue(any(s.get("agent_id") == "oracle" for s in out["next_steps"]))

    def test_duplicate_names_rejected(self):
        bad = {"competitors": [{"name": "A", "type": "direct", "observed_on": "2026-01-01"}, {"name": "A", "type": "direct", "observed_on": "2026-01-01"}]}
        with self.assertRaises(TaskError):
            tool("competitor_comparison_builder", bad)


class CustomerTests(unittest.TestCase):
    def test_segments_icp_and_hypotheses(self):
        out = tool(
            "customer_segmentation_assistant",
            {
                "operation": "segment",
                "segments": [
                    {"name": "clinics", "description": "Independent clinics", "pains": [{"text": "missed bookings", "evidence": "interviews", "count": 12}], "jobs": [{"situation": "a patient calls after hours", "motivation": "let them book online", "outcome": "keep the slot filled"}], "reachability": "high"},
                    {"name": "gyms", "description": "Small gyms", "pains": [{"text": "no website", "evidence": "assumed"}]},
                ],
            },
        )
        t = texts(out)
        self.assertIn("Draft ideal customer profile: 'clinics'", t)
        self.assertIn("Segment 'gyms' — hypothesis", t)
        self.assertIn("When a patient calls after hours", t)
        self.assertIn("journey stages without information", t)

    def test_discovery_plan_is_ethical_and_not_fabricated(self):
        out = tool("customer_segmentation_assistant", {"operation": "discovery_plan", "segments": ["clinics"], "hypotheses": ["clinics lose bookings"], "methods": ["interviews", "landing_page"]})
        t = texts(out)
        self.assertIn("voluntary", t.lower())
        self.assertIn("never present invented responses", t)
        self.assertEqual(sum(s["type"] == "validation_experiment" for s in out["next_steps"]), 2)


class BusinessModelTests(unittest.TestCase):
    def test_canvas_gaps_and_consistency(self):
        out = tool(
            "business_model_analyzer",
            {"operation": "canvas", "kind": "lean_canvas", "blocks": {"problem": ["slow websites"], "revenue_streams": ["free"], "unfair_advantage": ["first mover"], "unique_value_proposition": ["better, cheaper"]}},
        )
        self.assertIn("Empty blocks:", texts(out))
        self.assertIn("canvas_consistency", checks(out, "failed"))
        self.assertIn("unfair_advantage", checks(out, "qualified"))
        self.assertIn("generic_value", checks(out, "qualified"))
        with self.assertRaises(TaskError):
            tool("business_model_analyzer", {"operation": "canvas", "kind": "lean_canvas", "blocks": {"key_partnerships": ["x"]}})

    def test_model_comparison_against_constraints(self):
        out = tool(
            "business_model_analyzer",
            {"operation": "compare", "candidates": ["saas", "service", "licensing"], "resources": {"hours_per_week": 6, "skills": ["sales"]}, "facts": {"recurring_need": True}},
        )
        t = texts(out)
        self.assertIn("Software-as-a-Service — conflicts with stated constraints: no software-development skill", t)
        self.assertIn("Service (per project or retainer) — has tensions", t)
        self.assertIn("Licensing — conflicts with stated constraints: no protectable", t)
        self.assertTrue(any(s.get("agent_id") == "atlas" for s in out["next_steps"]))


class FrameworkTests(unittest.TestCase):
    def test_swot_flags_vague_and_misplaced(self):
        out = tool("strategic_framework_generator", {"operation": "swot", "strengths": [{"text": "good team"}], "opportunities": [{"text": "our strong brand", "evidence": "none"}]})
        self.assertIn("vague_entry", checks(out, "qualified"))
        self.assertIn("swot_placement", checks(out, "qualified"))
        self.assertIn("No threats supplied", texts(out))

    def test_vrio_ansoff_five_forces_pestle(self):
        out = tool("strategic_framework_generator", {"operation": "vrio", "resources": [{"name": "clinic network", "valuable": True, "rare": True, "costly_to_imitate": False, "organized": True}]})
        self.assertIn("temporary competitive advantage", texts(out))
        out = tool("strategic_framework_generator", {"operation": "ansoff", "options": [{"name": "new city", "product": "existing", "market": "new"}]})
        self.assertIn("Market development", texts(out))
        forces = {k: {"rating": "high", "rationale": "many similar agencies"} for k in ("rivalry", "new_entrants", "substitutes", "buyer_power")}
        forces["supplier_power"] = {"rating": "low", "rationale": "commodity hosting"}
        out = tool("strategic_framework_generator", {"operation": "five_forces", "forces": forces})
        self.assertIn("4 of 5 forces rated high", texts(out))
        out = tool("strategic_framework_generator", {"operation": "pestle", "factors": {"legal": [{"text": "Data protection rules for patient bookings", "evidence": "DPDP Act"}]}})
        self.assertIn("Political factors were not assessed", texts(out))

    def test_decision_matrix_sensitivity_and_opportunity_cost(self):
        out = tool(
            "strategic_framework_generator",
            {
                "operation": "decision_matrix",
                "scale": [1, 5],
                "criteria": [{"name": "demand", "weight": 5}, {"name": "cost", "weight": 1}],
                "options": [{"name": "A", "scores": {"demand": 5, "cost": 1}}, {"name": "B", "scores": {"demand": 3, "cost": 5}}],
            },
        )
        self.assertEqual(calc(out, "A / weighted_score"), "4.333333333333")
        self.assertIn("weight_sensitivity", checks(out, "qualified"))
        self.assertIn("criterion_sensitivity", checks(out, "qualified"))
        with self.assertRaises(TaskError):
            tool("strategic_framework_generator", {"operation": "decision_matrix", "scale": [1, 5], "criteria": [{"name": "a", "weight": 1}], "options": [{"name": "x", "scores": {"a": 9}}, {"name": "y", "scores": {"a": 1}}]})
        out = tool(
            "strategic_framework_generator",
            {"operation": "opportunity_cost", "unit": "INR per month", "chosen": "startup", "options": [{"name": "startup", "value": {"value": "10000", "basis": "user_assumption"}}, {"name": "job", "value": {"value": "40000", "basis": "user_assumption"}}]},
        )
        self.assertEqual(calc(out, "opportunity_cost"), "40000")
        self.assertIn("lower supplied value", texts(out))

    def test_scenario_planning(self):
        out = tool(
            "strategic_framework_generator",
            {"operation": "scenario_planning", "horizon": "3 years", "uncertainties": [{"name": "AI cost", "low_state": "cheap", "high_state": "expensive"}, {"name": "demand", "low_state": "flat", "high_state": "growing"}], "strategies": ["stay niche"]},
        )
        self.assertEqual(texts(out).count("Scenario (3 years)"), 4)

    def test_risk_register(self):
        out = tool(
            "business_risk_evaluator",
            {"risks": [{"name": "no demand", "category": "market", "likelihood": 4, "impact": 5}, {"name": "hosting outage", "category": "technical", "likelihood": 2, "impact": 2, "mitigation": "backups"}]},
        )
        self.assertEqual(calc(out, "no demand / risk_score"), "20")
        self.assertIn("mitigation", checks(out, "qualified"))
        self.assertTrue(texts(out).startswith("[Assumption] no demand (market): severe"))


class RoadmapTests(unittest.TestCase):
    def test_phases_timing_and_gates(self):
        out = tool(
            "roadmap_generator",
            {"objective": "Launch clinic website service", "stage": "idea", "resources": {"hours_per_week": 10, "months": 2, "budget": "0"}, "include_scaling": True},
        )
        t = texts(out)
        for n in range(1, 7):
            self.assertIn(f"PHASE {n}:", t)
        self.assertIn("PHASE 7 Scaling is gated", t)
        self.assertEqual(calc(out, "indicative_weeks_upper"), "43")
        self.assertIn("timeline_fit", checks(out, "qualified"))
        self.assertIn("With no budget", t)
        self.assertIn("parent or guardian", t)
        self.assertEqual({s["agent_id"] for s in out["next_steps"]}, {"chronos", "atlas"})

    def test_stage_skips_and_scaling_with_evidence(self):
        out = tool(
            "roadmap_generator",
            {"objective": "Grow", "stage": "launched", "include_scaling": True, "evidence_to_date": [{"type": "paying_customers", "count": 20, "description": "20 paying clinics"}]},
        )
        t = texts(out)
        self.assertNotIn("PHASE 1:", t)
        self.assertIn("PHASE 7:", t)
        self.assertIn("calendar timing was not estimated", t)


if __name__ == "__main__":
    unittest.main()
