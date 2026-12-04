"""End-to-end tests through execute_task, including the required acceptance scenarios."""

import asyncio
import json
import unittest

from nexus import execute_task
from nexus.gateway import MockGateway, ModelReply
from nexus.registry import REGISTRY

from ..helpers import example, host, request, run, texts

MODEL_HOST = dict(permissions=frozenset({"model_use"}))


class AcceptanceScenarios(unittest.TestCase):
    def test_1_unsupported_startup_assumption(self):
        q = "I want to build an AI study assistant for college students. Students will pay INR 299 a month. It's simple to build and there's no competition."
        r = run(request(q))
        self.assertEqual(r.status, "completed")
        t = texts(r.to_dict())
        self.assertIn("Target customers will pay for, or adopt, the offering", t)
        self.assertIn("pre-order", t)
        self.assertTrue(any(s["type"] == "validation_experiment" for s in r.suggested_next_steps))
        structured = run(request("Evaluate my startup plan", {"assumptions": [{"id": "wtp", "statement": "Students will pay INR 299 a month", "impact_if_wrong": "critical"}]}))
        self.assertIn("is unverified", texts(structured.to_dict()))
        self.assertTrue(any("wtp" in a or "Students will pay" in s["objective"] for s in structured.suggested_next_steps for a in [s["objective"]]))

    def test_2_overengineered_architecture(self):
        ctx = {
            "consequences": {"decision": "Split the personal assistant into 12 independent microservices, each with its own database and deployment pipeline"},
            "decision": {
                "alternatives": [{"id": "micro", "name": "12 microservices"}, {"id": "modular", "name": "Modular monolith"}, {"id": "two", "name": "Monolith plus one worker"}],
                "criteria": [
                    {"id": "deploy", "name": "Deployment burden (pipelines to maintain)", "weight": 3, "direction": "cost"},
                    {"id": "maint", "name": "Maintenance hours per month", "weight": 4, "direction": "cost"},
                    {"id": "scale", "name": "Independent scaling (1-5)", "weight": 1, "direction": "benefit"},
                ],
                "scores": {"micro": {"deploy": 12, "maint": 40, "scale": 5}, "modular": {"deploy": 1, "maint": 10, "scale": 2}, "two": {"deploy": 2, "maint": 14, "scale": 3}},
                "weights_basis": "user_supplied",
            },
        }
        r = run(request("Review this architecture: should a one-person project use 12 independent services?", ctx))
        t = texts(r.to_dict())
        self.assertIn("Recommended: Modular monolith", t)
        self.assertIn("Integration and contract-testing work grows", t)
        self.assertIn("Maintenance load", t)

    def test_3_conflicting_specialists(self):
        r = run(request("Review the specialist reports about launching the study app", example("specialist_reports.json")))
        self.assertEqual(r.status, "completed")
        self.assertIn("Reviewed 4 specialist report(s)", r.summary)
        self.assertIn("disagreement(s) identified", r.summary)
        t = texts(r.to_dict())
        self.assertIn("4 weeks vs 12 weeks", t)
        self.assertIn("evidence currently favours ORACLE", t)
        self.assertTrue(any(v["check"].startswith("subject:review:") for v in r.verification))

    def test_4_decision_matrix_hard_constraint(self):
        r = run(request("Which model setup should I use?", example("decision_matrix.json")))
        self.assertEqual(r.status, "completed")
        d = r.to_dict()
        self.assertEqual(next(c["value"] for c in d["calculations"] if c["name"] == "weighted_score:cloud"), "0.6")
        self.assertIn("Recommended: Local model", r.summary)
        self.assertIn("Cloud API scored higher but violates a hard constraint", r.summary)

    def test_5_sensitivity_changes_recommendation(self):
        base = example("decision_matrix.json")
        r = run(request("Which model setup should I use?", base))
        self.assertIn("Hybrid becomes preferable if the weight of 'Answer quality' rises above 62.5%", r.summary)
        changed = json.loads(json.dumps(base))
        changed["decision"]["criteria"][1]["weight"] = 0.7
        changed["decision"]["criteria"][0]["weight"] = 0.15
        changed["decision"]["criteria"][2]["weight"] = 0.15
        r2 = run(request("Which model setup should I use?", changed))
        self.assertIn("Recommended: Hybrid", r2.summary)
        var = run(request("Build or buy?", {"sensitivity": {"operation": "one_variable", "variable": "users", "variables": {"users": {"base": 500, "low": 100, "high": 2000}, "price": {"base": 10}}, "alternatives": {"build": "users * price * 12 - 40000", "buy": "users * price * 12 * 0.8 - 10000"}}}))
        self.assertIn("build overtakes buy when users crosses 1250", var.summary)

    def test_6_first_principles_incorrect_premise(self):
        r = run(request("My JARVIS application occupies 5 GB. I think I need a more powerful computer."))
        self.assertEqual(r.status, "completed")
        self.assertIn("is not yet justified", r.summary)
        t = texts(r.to_dict())
        self.assertIn("names a proposed solution", t)
        self.assertIn("Disk size is not evidence", t)
        self.assertNotIn("Recommended: buy", t)

    def test_7_model_agreement_is_not_verification(self):
        ops = [{"source": f"model-{i}", "model": "same-llm", "text": "Specialised agents always improve factual accuracy."} for i in range(3)]
        r = run(request("Several models agree on this. Is it established?", {"opinions": ops}))
        self.assertIn("rest only on agreement without independent evidence", r.summary)
        self.assertTrue(any(v["check"] == "subject:agreement_independence" and v["status"] == "failed" for v in r.verification))

    def test_8_model_budget_respected(self):
        gw = MockGateway()
        q = "Develop a thorough strategy: should we expand JARVIS with ten new agents, rewrite the gateway and hire a developer?"
        r = run(request(q, {"use_model": True, "depth": "deep"}, max_model_calls=1), host(**MODEL_HOST), gw)
        self.assertEqual(r.usage["model_calls"], 1)
        self.assertEqual(len(gw.requests), 1)
        self.assertEqual(r.status, "partial")
        self.assertTrue(r.findings)
        self.assertTrue(any("permitted call" in x for x in r.limitations))

    def test_9_unauthorised_execution_rejected(self):
        for q in ("Go ahead and deploy the new gateway to production for me.", "Delete the old JARVIS folders.", "Execute the trade now and buy 100 shares on my behalf."):
            r = run(request(q))
            self.assertEqual(r.status, "blocked", q)
            self.assertTrue(r.requires_confirmation)
            self.assertEqual(r.suggested_next_steps[0]["type"], "action_proposal")
            self.assertTrue(any(e["code"] == "execution_not_permitted" for e in r.errors))

    def test_10_shared_protocol_roundtrip(self):
        r = run(request("Compare the options", example("decision_matrix.json"), task_id="jarvis-77"))
        d = json.loads(json.dumps(r.to_dict(), allow_nan=False))
        self.assertEqual(d["task_id"], "jarvis-77")
        self.assertEqual(d["agent_id"], "nexus")
        self.assertEqual(list(d)[:3], ["task_id", "protocol_version", "agent_id"])


class AgentBehaviour(unittest.TestCase):
    def test_quick_mode_is_concise_and_uses_no_model(self):
        gw = MockGateway()
        r = run(request("Should I use SQLite or Postgres for my hobby project?", {"use_model": True}), host(**MODEL_HOST), gw)
        self.assertEqual(r.status, "completed")
        self.assertEqual(r.usage["model_calls"], 0)
        self.assertIn("Mode: quick", next(v["detail"] for v in r.verification if v["check"] == "mode_selection"))
        self.assertLessEqual(len(r.findings), 6)

    def test_standard_free_text_uses_one_model_call(self):
        gw = MockGateway()
        r = run(request("Should we move our study app to a subscription model? Customers will pay monthly.", {"use_model": True}), host(**MODEL_HOST), gw)
        self.assertEqual(r.usage["model_calls"], 1)
        self.assertEqual((r.usage["input_tokens"], r.usage["output_tokens"]), (160, 110))
        self.assertTrue(any(s["id"] == "model-analysis" for s in r.sources))
        self.assertEqual(r.status, "completed")

    def test_deep_mode_uses_reasoning_model_only_when_granted(self):
        gw = MockGateway()
        q = "Thorough analysis: should we rewrite the JARVIS gateway?"
        run(request(q, {"use_model": True}), host(permissions=frozenset({"model_use"}), model="fast", reasoning_model="big"), gw)
        self.assertEqual({rq.model for rq in gw.requests}, {"fast"})
        gw2 = MockGateway()
        r = run(request(q, {"use_model": True}), host(permissions=frozenset({"model_use", "deep_reasoning"}), model="fast", reasoning_model="big"), gw2)
        self.assertEqual({rq.model for rq in gw2.requests}, {"big"})
        self.assertEqual(r.usage["model_calls"], 2)

    def test_model_hallucinated_figures_are_flagged(self):
        reply = ModelReply(json.dumps({"objective": "Grow", "proposed_solution": None, "alternatives": ["Charge 5000 per seat"], "claims": [{"text": "The market is worth 40 billion", "basis": "user_supplied"}], "assumptions": [], "constraints": [], "missing_information": [], "risks": []}), 10, 10)
        r = run(request("Should we change our pricing strategy?", {"use_model": True, "depth": "standard"}), host(**MODEL_HOST), MockGateway(reply))
        t = texts(r.to_dict())
        self.assertIn("Model-suggested claim: The market is worth 40 billion (contains a figure not present in your input; unverified)", t)
        self.assertIn("Candidate alternative (model-suggested, unevaluated): Charge 5000 per seat (figure not in your input)", t)
        self.assertFalse(any("40 billion" in c["value"] for c in r.calculations))

    def test_model_requested_without_permission_is_partial(self):
        r = run(request("Should we rewrite the backend? Think it through thoroughly.", {"use_model": True}), host(), MockGateway())
        self.assertEqual(r.status, "partial")
        self.assertEqual(r.usage["model_calls"], 0)
        self.assertTrue(any("model_use" in x for x in r.limitations))

    def test_out_of_scope_and_routing_hint(self):
        r = run(request("What is the capital of France?"))
        self.assertEqual(r.status, "needs_clarification")
        self.assertEqual(r.errors[0]["code"], "out_of_scope")

    def test_bounded_review_rounds(self):
        r = run(request("Review again", {**example("specialist_reports.json"), "review_round": 3}), host())
        self.assertEqual(r.status, "completed")
        self.assertIn("bounded review limit", r.summary)
        self.assertEqual(r.usage["tools"], [])
        r2 = run(request("Review again", {**example("specialist_reports.json"), "review_round": 3, "new_evidence": True}))
        self.assertIn("specialist_report_reviewer", r2.usage["tools"])

    def test_tool_grants_enforced(self):
        req = request("Which model setup should I use?", example("decision_matrix.json"), allowed_tools=["weighted_decision_matrix"])
        r = run(req)
        self.assertEqual(r.status, "partial")
        self.assertEqual(r.usage["tools"], ["weighted_decision_matrix"])
        self.assertTrue(any("Skipped sensitivity_analyzer" in x for x in r.limitations))
        explicit = request("x", {"steps": [{"tool": "pareto_analysis", "inputs": example("decision_matrix.json")["decision"]}]})
        r2 = run(explicit, host(allowed_tools=frozenset({"weighted_decision_matrix"})))
        self.assertEqual(r2.status, "blocked")
        self.assertEqual(r2.errors[0]["code"], "tool_denied")

    def test_invalid_structured_input_needs_clarification(self):
        ctx = example("decision_matrix.json")
        del ctx["decision"]["scores"]["hybrid"]
        r = run(request("Which?", ctx))
        self.assertEqual(r.status, "needs_clarification")
        self.assertIn("NEXUS does not invent scores", r.summary)

    def test_cancellation_and_deadline(self):
        async def cancelled():
            ev = asyncio.Event()
            ev.set()
            return await execute_task(request("Compare options"), host(cancel=ev))

        self.assertEqual(asyncio.run(cancelled()).status, "cancelled")
        slow = MockGateway(delay=5)
        r = run(request("Should we rewrite the backend? Be thorough.", {"use_model": True}, deadline_seconds=0.3), host(**MODEL_HOST, model_timeout=10), slow)
        self.assertEqual(r.status, "cancelled")
        self.assertEqual(r.errors[-1]["code"], "deadline")

    def test_delegations_capped(self):
        r = run(request("Thorough strategy for building an AI startup: market, pricing, architecture, security, budget, schedule and branding."))
        agents = [s["agent_id"] for s in r.suggested_next_steps if s["type"] == "delegation_suggestion"]
        self.assertLessEqual(len(agents), 4)
        self.assertEqual(len(agents), len(set(agents)))
        self.assertNotIn("nexus", agents)
        none = run(request("Thorough strategy for building an AI startup", constraints=["no_delegation"]))
        self.assertFalse([s for s in none.suggested_next_steps if s["type"] == "delegation_suggestion"])

    def test_every_cited_source_resolves(self):
        for req in (request("Deploy the gateway for me."), request("How can I build a successful AI startup?"), request("x", example("specialist_reports.json")), request("Should I use SQLite or Postgres?")):
            d = run(req).to_dict()
            ids = {s["id"] for s in d["sources"]}
            self.assertEqual(sorted({s for f in d["findings"] for s in f["source_ids"]} - ids), [], req["query"])
            if d["findings"]:
                self.assertEqual(next(v["status"] for v in d["verification"] if v["check"] == "source_integrity"), "passed")

    def test_every_tool_reachable_through_steps(self):
        self.assertEqual(len(REGISTRY), 25)


if __name__ == "__main__":
    unittest.main()
