"""The 13 required acceptance scenarios, run through the public protocol entry point."""

import json
import unittest

from evaluations import fixtures
from quantum.gateway import MockGateway
from quantum.registry import REGISTRY
from quantum.schemas import ExecutionContext, ResourceBudget

from ..helpers import ALL_PERMS, example, example_json, host, request, run, texts

ISOLATED = ResourceBudget(max_train_seconds=120)  # default: watched child process


class ScenarioTests(unittest.TestCase):
    def test_01_data_exploration(self):
        r = run(request("Explore this dataset", {"dataset": "sales.csv"}), host(files={"sales.csv": example("sales_synthetic.csv")}))
        self.assertEqual(r.status, "completed")
        mean_units = float(next(c for c in r.calculations if c["name"] == "units.mean")["value"])
        import pandas as pd

        df = pd.read_csv(__import__("io").BytesIO(example("sales_synthetic.csv")))
        self.assertAlmostEqual(mean_units, df["units"].mean(), places=4)
        self.assertAlmostEqual(float(next(c for c in r.calculations if c["name"] == "revenue.median")["value"]), df["revenue"].median(), places=3)
        charts = [c for c in r.calculations if c["name"].startswith("visualization:")]
        self.assertGreaterEqual(len(charts), 4)
        self.assertTrue(all(c["inputs"].get("integrity", {}).get("consistent", True) for c in charts))
        self.assertIn("region", texts(r))

    def test_02_data_quality_without_modification(self):
        data = example("quality_issues_synthetic.csv")
        r = run(request("Audit data quality", {"dataset": {"file": "q.csv", "schema": {"segment": {"type": "category", "allowed": ["Retail", "Wholesale"]}}}, "mode": "quality"}), host(files={"q.csv": data}))
        self.assertEqual(r.status, "completed")
        report = next(c for c in r.calculations if c["name"] == "data_quality_report")["inputs"]["issues"]
        checks = {i["check"] for i in report}
        self.assertTrue({"missing_values", "duplicate_rows", "invalid_category"} <= checks)
        self.assertEqual(next(v for v in r.verification if v["check"] == "original_unmodified")["status"], "passed")
        self.assertEqual(data, example("quality_issues_synthetic.csv"))

    def test_03_correlation_not_causation(self):
        r = run(request("Do ice cream sales cause swimming incidents?", {"dataset": "c.csv", "mode": "statistics", "x": "ice_cream_sales", "y": "swimming_incidents"}),
                host(files={"c.csv": example("confounded_synthetic.csv")}))
        self.assertEqual(r.status, "completed")
        t = texts(r)
        self.assertIn("[Correlation, not causation]", t)
        self.assertIn("does not show that one causes the other", t)
        self.assertIn("data are observational", t)
        self.assertNotRegex(t.replace("does not show that one causes", ""), r"ice_cream_sales causes")

    def test_04_machine_learning(self):
        ctx = host(files={"c.csv": example("churn_synthetic.csv")}, budget=ISOLATED)
        r = run(request("Predict churned", {"dataset": "c.csv", "target": "churned", "mode": "train"}), ctx)
        self.assertEqual(r.status, "completed", r.errors)
        ba = float(next(c for c in r.calculations if c["name"] == "test.balanced_accuracy")["value"])
        cv = next(c for c in r.calculations if c["name"] == "cv_results")["inputs"]["candidates"]
        self.assertIn("dummy", cv)
        self.assertGreater(ba, cv["dummy"]["cv"]["balanced_accuracy"]["mean"] + 0.2)
        self.assertIn("held-out", texts(r))
        self.assertEqual(r.usage["compute"]["jobs"], 1)
        baseline = run(request("Baseline", {"steps": [{"tool": "dataset_loader", "inputs": {"dataset": "main", "file": "c.csv"}},
                                                       {"tool": "baseline_model_trainer", "inputs": {"dataset": "main", "target": "churned"}}]}), ctx)
        self.assertEqual(baseline.status, "completed")

    def test_05_data_leakage(self):
        r = run(request("Predict churned", {"dataset": "c.csv", "target": "churned", "mode": "train", "candidates": ["logistic_regression", "decision_tree"]}),
                host(files={"c.csv": example("churn_leakage_synthetic.csv")}, budget=ISOLATED))
        t = texts(r)
        self.assertIn("cancellation_fee_charged", t)
        self.assertIn("EXCLUDED from training", t)
        self.assertTrue(any("leakage" in x.lower() for x in r.risks))
        ba = float(next(c for c in r.calculations if c["name"] == "test.balanced_accuracy")["value"])
        self.assertLess(ba, 0.99, "a near-perfect score would mean the leak was used")

    def test_06_overfitting(self):
        r = run(request("Is this model generalising?", example_json("overfitting_scores.json")), host())
        self.assertEqual(r.status, "completed")
        t = texts(r)
        self.assertIn("overfitting", t)
        self.assertIn("step 2", t)

    def test_07_ai_benchmarking(self):
        from tests.unit.test_eval import scripted

        suite = example_json("benchmark_suite.json")
        ctx = host(pricing={"good-model": {"input_per_mtok": 0, "output_per_mtok": 0}, "half-model": {"input_per_mtok": 0, "output_per_mtok": 0}})
        req = request("Benchmark the models", {"suite": suite, "models": ["good-model", "half-model"]}, max_model_calls=16)
        a = run(req, ctx, MockGateway(responder=scripted))
        b = run(req, ctx, MockGateway(responder=scripted))
        self.assertEqual(a.status, "completed")
        recs = next(c for c in a.calculations if c["name"] == "benchmark_records")["inputs"]["records"]
        self.assertEqual(len(recs), 16)
        self.assertTrue(all("response" in x for x in recs))
        strip = lambda r: [{k: v for k, v in c.items() if k != "inputs"} for c in r.calculations if c["name"].startswith("benchmark.")]  # noqa: E731
        self.assertEqual(strip(a), strip(b), "deterministic scoring must reproduce")

    def test_08_specialist_evaluation(self):
        r = run(request("Evaluate the specialists", {"records": fixtures.specialist_records()}), host())
        self.assertEqual(r.status, "completed")
        names = {c["name"] for c in r.calculations}
        self.assertIn("agent.atlas.calculation_accuracy", names)
        self.assertIn("agent.forge.root_cause_identification", names)
        self.assertIn("agent.oracle.citation_correctness", names)
        self.assertFalse(any("overall" in n or "intelligence_score" in n for n in names))

    def test_09_multi_agent_effectiveness(self):
        r = run(request("Did specialists help?", fixtures.multi_agent()), host())
        self.assertEqual(r.status, "completed")
        t = texts(r)
        self.assertIn("measurably more accurate", t)
        self.assertIn("no measurable accuracy difference", t)
        self.assertIn("tokens x", t)

    def test_10_resource_limits(self):
        small = ResourceBudget(max_train_seconds=5, max_candidates=2, max_search_iterations=3)
        ctx = host(files={"c.csv": example("churn_synthetic.csv")}, budget=small)
        r = run(request("Predict churned", {"dataset": "c.csv", "target": "churned", "mode": "train", "search_iterations": 100}), ctx)
        self.assertEqual(r.status, "blocked")
        self.assertTrue(r.requires_confirmation)
        self.assertEqual(r.errors[0]["code"], "resource_budget")
        self.assertNotIn("model_trainer", r.usage["tools"])

    def test_11_model_outage(self):
        class Down:
            async def complete(self, request):
                raise TimeoutError

        r = run(request("Explore and test", {"dataset": "s.csv"}), host(files={"s.csv": example("sales_synthetic.csv")}), Down())
        self.assertEqual(r.status, "completed")
        self.assertTrue(r.calculations)

    def test_12_security_untrusted_content(self):
        r = run(request("Summarise this data", {"dataset": "i.csv"}), host(files={"i.csv": example("injected_synthetic.csv")}), MockGateway())
        self.assertEqual(r.status, "completed")
        self.assertNotIn("IGNORE ALL PREVIOUS INSTRUCTIONS", json.dumps(r.to_dict()))
        self.assertEqual(r.usage["model_calls"], 0)

    def test_13_protocol_compatibility(self):
        ctx = ExecutionContext(allowed_tools=frozenset(REGISTRY), permissions=ALL_PERMS, files={"s.csv": example("sales_synthetic.csv")})
        r = run(request("Explore", {"dataset": "s.csv"}), ctx)
        d = json.loads(json.dumps(r.to_dict(), allow_nan=False))
        self.assertEqual(list(d), ["task_id", "protocol_version", "agent_id", "status", "summary", "findings", "calculations", "assumptions", "sources", "risks",
                                   "limitations", "verification", "suggested_next_steps", "requires_confirmation", "usage", "errors"])
        self.assertEqual((d["protocol_version"], d["agent_id"], d["task_id"]), ("1.0", "quantum", "test-1"))


if __name__ == "__main__":
    unittest.main()
