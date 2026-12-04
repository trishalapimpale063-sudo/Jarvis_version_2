import unittest

import numpy as np
import pandas as pd
from sklearn.datasets import make_blobs
from sklearn.model_selection import StratifiedKFold, cross_val_score, train_test_split

from quantum.ml import anomalies, evaluation, forecasting
from quantum.ml.pipeline import build_model, choose_candidates, preprocessor
from quantum.ml.worker import supervised_job
from quantum.schemas import ExecutionContext, ResourceBudget, TaskError

from ..helpers import ALL_PERMS, FAST, classification_frame, dataset, host, state, texts, tool


def job(df: pd.DataFrame, target: str, candidates: list[str], **kw) -> dict:
    types = {"x1": "numeric", "x2": "numeric", "noise": "numeric", "group": "categorical", target: "binary" if kw.get("classification", True) else "numeric"}
    types.update(kw.pop("types", {}))
    p = {"frame": df, "types": types, "target": target, "features": kw.pop("features", ["x1", "x2", "noise", "group"]), "classification": True, "candidates": candidates, "seed": 0, "folds": 5,
         "test_size": 0.25, "split": "random", "group_column": None, "time_column": None, "n_jobs": 1, "search_iterations": 0, "time_budget_s": 120}
    p.update(kw)
    return supervised_job(p)


class TrainingTests(unittest.TestCase):
    def test_learns_signal_and_beats_baseline(self):
        r = job(classification_frame(400), "y", ["logistic_regression", "decision_tree", "random_forest"])
        self.assertGreater(r["test"]["balanced_accuracy"], 0.8)
        self.assertAlmostEqual(r["baseline_test"]["balanced_accuracy"], 0.5)
        self.assertEqual(r["train_rows"] + r["test_rows"], 400)
        imp = {d["feature"]: d["mean_drop"] for d in r["interpretation"]["permutation_importance"]}
        self.assertGreater(imp["x1"], imp["noise"])
        self.assertIsNotNone(r["safe_artifact"]) if r["selected"] == "logistic_regression" else None

    def test_one_se_rule_prefers_simpler_model(self):
        r = job(classification_frame(400), "y", ["logistic_regression", "random_forest"])
        pool = {k: v["cv"]["balanced_accuracy"] for k, v in r["candidates"].items() if k != "dummy"}
        best = max(pool, key=lambda k: pool[k]["mean"])
        se = pool[best]["std"] / np.sqrt(len(pool[best]["folds"]))
        if pool["logistic_regression"]["mean"] >= pool[best]["mean"] - se:
            self.assertEqual(r["selected"], "logistic_regression")

    def test_cv_runner_matches_sklearn(self):
        df = classification_frame(300, seed=4)
        r = job(df, "y", ["logistic_regression"])
        y = df["y"].astype(str)
        idx = np.arange(len(df))
        tr, _ = train_test_split(idx, test_size=0.25, random_state=0, stratify=y)
        types = {"x1": "numeric", "x2": "numeric", "noise": "numeric", "group": "categorical"}
        pipe = preprocessor(types, ["x1", "x2", "noise", "group"], build_model("logistic_regression", True, 0), "logistic_regression")
        ref = cross_val_score(pipe, df.iloc[tr][["x1", "x2", "noise", "group"]], y.iloc[tr], cv=StratifiedKFold(5, shuffle=True, random_state=0), scoring="balanced_accuracy")
        np.testing.assert_allclose(r["candidates"]["logistic_regression"]["cv"]["balanced_accuracy"]["folds"], ref, rtol=1e-12)

    def test_search_bounded(self):
        ds = dataset(classification_frame(200))
        with self.assertRaises(TaskError) as cm:
            tool("hyperparameter_search", {"dataset": "main", "target": "y", "model": "decision_tree", "iterations": 50}, state({"m": ds}))
        self.assertEqual(cm.exception.code, "resource_budget")
        out = tool("hyperparameter_search", {"dataset": "main", "target": "y", "model": "decision_tree", "iterations": 4}, state({"m": ds}))
        cands = out["meta"]["training"]
        self.assertIn(cands["selected"], {"decision_tree", "decision_tree_tuned"})

    def test_regression_and_time_split(self):
        rng = np.random.default_rng(1)
        n = 300
        df = pd.DataFrame({"x1": rng.normal(size=n), "x2": rng.normal(size=n), "noise": rng.normal(size=n), "group": rng.choice(["a", "b"], n), "t": np.arange(n)})
        df["y"] = 3 * df["x1"] - df["x2"] + rng.normal(0, 0.5, n)
        r = job(df, "y", ["ridge", "random_forest"], classification=False, split="time", time_column="t", types={"t": "integer"})
        self.assertIn("time-ordered", r["split"])
        self.assertLess(r["test"]["rmse"], r["baseline_test"]["rmse"] * 0.5)
        self.assertGreater(r["test"]["r2"], 0.8)

    def test_group_split_keeps_groups_apart(self):
        df = classification_frame(300)
        df["patient"] = np.repeat(np.arange(60), 5)
        r = job(df, "y", ["logistic_regression"], split="group", group_column="patient", types={"patient": "integer"})
        self.assertIn("group-aware", r["split"])
        self.assertTrue(r["cv"].startswith("GroupKFold"))

    def test_candidates_bounded_and_justified(self):
        c, why = choose_candidates(True, 100000, 30, "any", 3)
        self.assertLessEqual(len(c), 3)
        self.assertNotIn("svm", choose_candidates(True, 100000, 30, "any", 9)[0])
        hi, _ = choose_candidates(True, 500, 5, "high", 9)
        self.assertEqual(set(hi), {"logistic_regression", "decision_tree"})
        with self.assertRaises(TaskError):
            choose_candidates(True, 100, 5, "any", 5, ["deep_transformer"])

    def test_tool_requires_training_grant(self):
        st = state({"m": dataset(classification_frame(100))}, ctx=ExecutionContext(budget=FAST))
        with self.assertRaises(TaskError) as cm:
            tool("model_trainer", {"dataset": "main", "target": "y"}, st)
        self.assertEqual(cm.exception.code, "permission_denied")

    def test_leakage_gate_excludes_feature(self):
        df = classification_frame(300)
        df["leak"] = df["y"] * 5.0
        out = tool("model_trainer", {"dataset": "main", "target": "y", "candidates": ["logistic_regression"]}, state({"m": dataset(df)}))
        self.assertIn("EXCLUDED from training", texts(out))
        self.assertNotIn("leak", [p["feature"] for p in out["calculations"][0]["inputs"].get("importance", [])])


class EvaluationTests(unittest.TestCase):
    def test_classification_metrics_hand_computed(self):
        y = ["1", "1", "1", "0", "0", "0", "0", "0"]
        p = ["1", "0", "1", "0", "0", "1", "0", "0"]
        m = evaluation.classification_metrics(y, p, classes=["0", "1"])
        self.assertEqual(m["confusion_matrix"], [[4, 1], [1, 2]])
        self.assertAlmostEqual(m["accuracy"], 6 / 8)
        self.assertAlmostEqual(m["balanced_accuracy"], (4 / 5 + 2 / 3) / 2)
        self.assertAlmostEqual(m["per_class"]["1"]["precision"], 2 / 3)

    def test_probability_metrics_and_calibration(self):
        rng = np.random.default_rng(0)
        s = rng.random(2000)
        y = (rng.random(2000) < s).astype(int).astype(str)
        m = evaluation.classification_metrics(y, np.where(s > 0.5, "1", "0"), np.stack([1 - s, s], 1), ["0", "1"])
        self.assertLess(m["calibration"]["expected_calibration_error"], 0.05)
        self.assertAlmostEqual(m["brier_score"], float(np.mean((s - y.astype(int)) ** 2)))

    def test_regression_metrics(self):
        m = evaluation.regression_metrics([1, 2, 3, 4], [1.5, 2, 2.5, 5])
        self.assertAlmostEqual(m["mae"], (0.5 + 0 + 0.5 + 1) / 4)
        self.assertAlmostEqual(m["rmse"], np.sqrt((0.25 + 0 + 0.25 + 1) / 4))

    def test_overfitting_scenario(self):
        g = evaluation.generalization([0.70, 0.80, 0.88, 0.94, 0.98, 0.995], [0.68, 0.75, 0.78, 0.77, 0.74, 0.71], "accuracy")
        self.assertEqual(g["verdict"], "overfitting")
        self.assertEqual(g["best_validation_step"], 2)
        self.assertIn("classic overfitting", g["curve_verdict"])
        ok = evaluation.generalization(0.86, 0.85, "balanced_accuracy")
        self.assertEqual(ok["verdict"], "consistent")
        loss = evaluation.generalization(0.10, 0.40, "log_loss")
        self.assertEqual(loss["verdict"], "overfitting")
        with self.assertRaises(TaskError):
            evaluation.generalization(1, 2, "mystery_score")


class ForecastTests(unittest.TestCase):
    def test_seasonal_series_beats_naive(self):
        days = pd.date_range("2025-01-01", periods=120, freq="D")
        rng = np.random.default_rng(0)
        y = 50 + 10 * np.array([0, 3, 5, 6, 4, -9, -9])[days.day_of_week] + rng.normal(0, 1, 120)
        series, notes = forecasting.prepare(pd.DataFrame({"d": days, "v": y}), "d", "v")
        self.assertEqual(notes["frequency"], "D")
        r = forecasting.forecast(series, 14, forecasting.season_for("D"))
        self.assertEqual(r["season_length"], 7)
        bt = r["backtest"]["results"]
        self.assertLess(bt[r["selected"]]["mae"], bt["naive"]["mae"])
        self.assertLess(bt[r["selected"]]["mase"], 1)
        self.assertEqual(len(r["forecast"]["point"]), 14)
        self.assertEqual(r["forecast"]["index"][0][:10], "2025-05-01")
        for lv, band in r["forecast"]["intervals"].items():
            self.assertTrue(all(lo <= hi for lo, hi in zip(band["low"], band["high"], strict=True)), lv)

    def test_random_walk_naive_is_honest(self):
        rng = np.random.default_rng(3)
        y = np.cumsum(rng.normal(size=150))
        r = forecasting.forecast(pd.Series(y), 5, None)
        self.assertLess(r["improvement_over_baseline_mae"], 0.25)

    def test_too_short(self):
        with self.assertRaises(TaskError):
            forecasting.forecast(pd.Series(np.arange(6.0)), 5, None)


class AnomalyTests(unittest.TestCase):
    def test_planted_outliers(self):
        rng = np.random.default_rng(0)
        v = rng.normal(100, 5, 200)
        v[[17, 120]] = [180, 20]
        res = anomalies.univariate(pd.Series(v), "robust_z")
        self.assertEqual(sorted(f["row"] for f in res["flagged"]), [17, 120])
        iqr = anomalies.univariate(pd.Series(v), "iqr")
        self.assertTrue({17, 120} <= {f["row"] for f in iqr["flagged"]})
        d = anomalies.describe(res["flagged"][0], "v", res["method"], res["baseline"], res["deviation_unit"])
        self.assertIn("possible_explanations", d)
        self.assertNotIn("attack", " ".join(d["possible_explanations"]))

    def test_rolling_and_isolation_forest(self):
        t = np.arange(200)
        v = np.sin(t / 10) * 10 + 50
        v[150] += 30
        res = anomalies.rolling(pd.Series(v), 9)
        self.assertEqual(res["flagged"][0]["row"], 150)
        rng = np.random.default_rng(1)
        df = pd.DataFrame({"a": rng.normal(size=300), "b": rng.normal(size=300)})
        df.loc[5, ["a", "b"]] = [8, -8]
        out = tool("anomaly_detector", {"dataset": "main", "method": "isolation_forest", "contamination": 0.01}, state({"m": dataset(df)}))
        self.assertEqual(out["meta"]["top"][0]["row"], 5)


class ClusteringTests(unittest.TestCase):
    def test_blobs_recover_k(self):
        X, y = make_blobs(n_samples=300, centers=3, n_features=4, cluster_std=0.8, random_state=0)
        df = pd.DataFrame(X, columns=list("abcd"))
        df["truth"] = y
        out = tool("clustering_analyzer", {"dataset": "main", "features": list("abcd"), "truth_column": "truth"}, state({"m": dataset(df)}))
        c = out["meta"]["clustering"]
        self.assertEqual(c["selected_k"], 3)
        self.assertGreater(c["metrics"]["silhouette"], 0.5)
        self.assertGreater(c["metrics"]["adjusted_rand_index"], 0.9)

    def test_no_structure_warning(self):
        rng = np.random.default_rng(2)
        df = pd.DataFrame(rng.uniform(size=(300, 3)), columns=["a", "b", "c"])
        out = tool("clustering_analyzer", {"dataset": "main"}, state({"m": dataset(df)}))
        self.assertIn("no substantial cluster structure", texts(out))


if __name__ == "__main__":
    unittest.main()
