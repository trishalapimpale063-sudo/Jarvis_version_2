import unittest
import xml.etree.ElementTree as ET

import numpy as np
import pandas as pd

from quantum import knowledge
from quantum.experiments import design
from quantum.experiments.tracking import Tracker, reproducibility
from quantum.memory import ScopedMemory
from quantum.mlops import drift
from quantum.mlops.artifacts import ArtifactStore
from quantum.mlops.registry import ModelRegistry
from quantum.schemas import ResourceBudget, TaskError
from quantum.viz import specs, svg

from ..helpers import classification_frame, dataset, host, state, tempdir, tool


class VisualizationTests(unittest.TestCase):
    def test_specs_reconcile_and_render(self):
        rng = np.random.default_rng(0)
        df = pd.DataFrame({"v": rng.normal(size=300), "w": rng.normal(size=300), "cat": rng.choice(list("abcde"), 300), "t": pd.date_range("2025-01-01", periods=300).astype(str)})
        ds = dataset(df)
        for spec in (specs.histogram(ds, "v"), specs.bar(ds, "cat"), specs.line(ds, "t", "v"), specs.scatter(ds, "v", "w"), specs.box(ds, "cat", "v")):
            spec = specs.clean(spec)
            for key in ("title", "chart_type", "dataset", "x", "y", "aggregation", "legend", "limitations", "provenance", "data_kind"):
                self.assertIn(key, spec)
            if spec["chart_type"] in {"histogram", "bar"}:
                self.assertTrue(spec["integrity"]["consistent"])
                self.assertTrue(spec["scale"]["y_zero_baseline"])
            ET.fromstring(svg.render(spec))
        self.assertEqual(sum(r["count"] for r in specs.histogram(ds, "v")["data"]), 300)

    def test_large_scatter_sampled_and_disclosed(self):
        rng = np.random.default_rng(1)
        ds = dataset(pd.DataFrame({"a": rng.normal(size=2000), "b": rng.normal(size=2000)}))
        s = specs.scatter(ds, "a", "b")
        self.assertEqual(len(s["data"]), specs.MAX_MARKS)
        self.assertTrue(any("Random sample" in x for x in s["limitations"]))

    def test_forecast_chart_marks_forecast(self):
        from quantum.ml import forecasting

        r = forecasting.forecast(pd.Series(np.arange(60.0)), 5, None)
        s = specs.forecast_chart(r, "v")
        self.assertEqual({row["kind"] for row in s["data"]}, {"observed", "forecast"})
        ET.fromstring(svg.render(specs.clean(s)))

    def test_tool_exports_svg_artifacts(self):
        ws = tempdir()
        ds = dataset(pd.DataFrame({"a": range(50), "b": range(50)}))
        out = tool("visualization_generator", {"dataset": "main", "auto": True, "export_svg": True}, state({"m": ds}, ctx=host(workspace=ws)))
        self.assertTrue(all(s.get("artifact_id") for s in out["meta"]["specs"]))
        self.assertTrue(list((ws / "artifacts").glob("*.svg")))


class DriftTests(unittest.TestCase):
    def test_shift_detected_and_stable_not(self):
        rng = np.random.default_rng(0)
        base = pd.DataFrame({"x": rng.normal(0, 1, 2000), "c": rng.choice(["a", "b"], 2000, p=[0.5, 0.5])})
        same = pd.DataFrame({"x": rng.normal(0, 1, 2000), "c": rng.choice(["a", "b"], 2000, p=[0.5, 0.5])})
        shifted = pd.DataFrame({"x": rng.normal(1, 1, 2000), "c": rng.choice(["a", "b", "z"], 2000, p=[0.2, 0.5, 0.3])})
        t = {"x": "numeric", "c": "categorical"}
        self.assertEqual(drift.compare(base, same, t)["drifted"], [])
        rep = drift.compare(base, shifted, t)
        self.assertEqual(sorted(rep["drifted"]), ["c", "x"])
        self.assertIn("z", rep["features"]["c"]["new_categories"])

    def test_performance_change(self):
        pc = drift.performance_change(["1", "0"] * 50, ["1", "0"] * 50, ["1", "0"] * 50, ["0", "0"] * 50, True)
        self.assertTrue(pc["deteriorated"])


class ExperimentTests(unittest.TestCase):
    def test_plan_is_proposed_with_power(self):
        plan = design.design({"kind": "ab_test", "objective": "Does the new checkout raise conversion?", "independent_variables": ["checkout version"], "dependent_variables": ["conversion"],
                              "outcome_type": "binary", "baseline_rate": 0.10, "target_rate": 0.12})
        self.assertTrue(plan["status"].startswith("PROPOSED"))
        self.assertAlmostEqual(plan["sampling"]["per_group"], 3841, delta=40)  # classical formula for 10% vs 12%
        self.assertTrue(plan["confounders"])
        cont = design.design({"objective": "x", "independent_variables": ["a"], "dependent_variables": ["b"], "outcome_type": "continuous", "effect_size": 0.5})
        self.assertEqual(cont["sampling"]["per_group"], 64)
        with self.assertRaises(TaskError):
            design.design({"objective": "x"})


class TrackingTests(unittest.TestCase):
    def test_identical_seeded_runs_reproduce(self):
        ws = tempdir()
        ds = dataset(classification_frame(200))
        ctx = host(workspace=ws)
        for _ in range(2):
            tool("model_trainer", {"dataset": "main", "target": "y", "candidates": ["logistic_regression"], "seed": 3, "experiment": "repro"}, state({"m": ds}, ctx=ctx))
        runs = Tracker(ws).list_runs("repro")
        self.assertEqual(len(runs), 2)
        rep = reproducibility(runs[0], runs[1], ["test.balanced_accuracy", "test.roc_auc"])
        self.assertTrue(rep["reproduced"], rep)
        out = tool("experiment_tracker", {"operation": "reproducibility", "runs": [runs[0]["id"], runs[1]["id"]], "metrics": ["test.balanced_accuracy"]}, state(ctx=ctx))
        self.assertEqual(out["meta"]["headline"], "Reproduced.")


class RegistryTests(unittest.TestCase):
    def test_register_approve_rollback(self):
        ws = tempdir()
        reg = ModelRegistry(ws)
        v1 = reg.register("churn", "classification", "logistic_regression", "abc", {}, {"acc": 0.8}, {}, None, None)
        v2 = reg.register("churn", "classification", "random_forest", "abc", {}, {"acc": 0.82}, {}, None, None)
        self.assertEqual((v1["status"], v2["version"]), ("candidate", 2))
        reg.decide("churn", 1, "approved", "tester")
        out = reg.decide("churn", 2, "approved", "tester")
        self.assertEqual(out["rollback_to"], 1)
        status = {m["version"]: m["status"] for m in reg.list_models("churn")}
        self.assertEqual(status, {1: "retired", 2: "approved"})

    def test_trainer_registers_candidate_with_json_artifact(self):
        ws = tempdir()
        ds = dataset(classification_frame(200))
        out = tool("model_trainer", {"dataset": "main", "target": "y", "candidates": ["logistic_regression"], "interpretability": "high", "register_as": "churn"}, state({"m": ds}, ctx=host(workspace=ws)))
        models = ModelRegistry(ws).list_models("churn")
        self.assertEqual(models[0]["status"], "candidate")
        if models[0]["family"] == "logistic_regression":
            raw, meta = ArtifactStore(ws, ResourceBudget()).get(models[0]["artifact_id"])
            self.assertIn(b"quantum-linear-json-v1", raw)
        self.assertTrue(any(s["type"] == "action_proposal" for s in out["next_steps"]))


class ArtifactTests(unittest.TestCase):
    def test_inert_kinds_integrity_and_budget(self):
        ws = tempdir()
        store = ArtifactStore(ws, ResourceBudget(max_disk_mb=1))
        art = store.put('{"a": 1}', "json", "x")
        raw, _ = store.get(art["id"])
        self.assertEqual(raw, b'{"a": 1}')
        with self.assertRaises(TaskError):
            store.put(b"\x80\x04", "pickle", "x")
        with self.assertRaises(TaskError):
            store.put("x" * (2 * 2**20), "csv", "big")
        (ws / "artifacts" / f"{art['id']}.json").write_text("tampered")
        with self.assertRaises(TaskError) as cm:
            store.get(art["id"])
        self.assertEqual(cm.exception.code, "artifact_integrity")
        with self.assertRaises(TaskError):
            store.get("../../etc/passwd")


class MemoryTests(unittest.TestCase):
    def test_approval_versioning_limits(self):
        mem = ScopedMemory(tempdir() / "m.sqlite3", "proj")
        with self.assertRaises(TaskError):
            mem.put("pref", "analytical_preference", {"alpha": 0.01}, "user said so")
        self.assertEqual(mem.put("pref", "analytical_preference", {"alpha": 0.01}, "user said so", approved=True), 1)
        self.assertEqual(mem.put("pref", "analytical_preference", {"alpha": 0.02}, "corrected", approved=True), 2)
        self.assertEqual(mem.get("pref")["payload"]["alpha"], 0.02)
        self.assertEqual(len(mem.history("pref")), 2)
        with self.assertRaises(TaskError):
            mem.put("pw", "analysis_objective", {"objective": "my password is hunter2"}, "x", approved=True)
        with self.assertRaises(TaskError):
            mem.put("big", "preprocessing_config", {"name": "x", "steps": [{"rows": list(range(6000))}]}, "x", approved=True)
        self.assertIn("pref", mem.export()["items"])
        self.assertEqual(mem.delete("pref"), 2)
        self.assertIsNone(mem.get("pref"))


class KnowledgeTests(unittest.TestCase):
    def test_retrieval_and_sources(self):
        self.assertEqual(len(knowledge.notes()), 27)
        ids = [n["id"] for n in knowledge.retrieve("what does a p-value mean")]
        self.assertEqual(ids[0], "p-values")
        self.assertIn("leakage", [n["id"] for n in knowledge.retrieve("data leakage in train test split")])
        for n in knowledge.notes():
            s = knowledge.source(n)
            self.assertTrue(s["name"] and s["limitation"].startswith("Original QUANTUM summary"))

    def test_reference_tool_delegates_unknowns(self):
        out = tool("method_reference", {"query": "quantum chromodynamics lattice gauge"}, state())
        self.assertTrue(any(s.get("agent_id") == "oracle" for s in out["next_steps"]))


if __name__ == "__main__":
    unittest.main()
