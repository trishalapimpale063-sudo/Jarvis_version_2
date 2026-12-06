import json
import pickle
import sqlite3
import statistics
import tempfile
import unittest
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

from quantum.data import features, ingestion, preprocessing, profiling, quality
from quantum.schemas import ResourceBudget, TaskError

from importlib.util import find_spec

HAS_EXCEL = find_spec("openpyxl") is not None and find_spec("defusedxml") is not None
NEEDS_EXCEL = "openpyxl/defusedxml are not installed; install the test extra: pip install -e .[test]"

from ..helpers import classification_frame, csv_bytes, dataset, example, state, texts, tool

TODAY = date(2026, 12, 1)


class IngestionTests(unittest.TestCase):
    def load(self, name: str, data: bytes, **opts):
        return ingestion.load("main", name, data, opts, ResourceBudget(), TODAY)

    def test_csv_types_and_provenance(self):
        ds = self.load("sales.csv", example("sales_synthetic.csv"))
        cols = ds.meta["columns"]
        self.assertEqual((ds.meta["rows_total"], ds.meta["n_columns"]), (200, 6))
        self.assertEqual(cols["order_id"]["type"], "identifier")
        self.assertEqual(cols["region"]["type"], "categorical")
        self.assertEqual(cols["units"]["type"], "integer")
        self.assertEqual(cols["unit_price"]["type"], "numeric")
        self.assertEqual(cols["returned"]["type"], "boolean")
        self.assertEqual(ds.meta["sha256"], ingestion.sha256(example("sales_synthetic.csv")))
        self.assertEqual(ds.meta["version"], ds.meta["sha256"][:16])

    def test_encodings_and_delimiters(self):
        latin = "name;value\ncaf\xe9;1\nna\xefve;2\n".encode("cp1252")
        ds = self.load("x.csv", latin)
        self.assertEqual(ds.meta["delimiter"], ";")
        self.assertEqual(ds.meta["encoding"], "cp1252")
        self.assertIn("café", set(ds.frame["name"]))
        bom = "﻿a,b\n1,2\n3,4\n".encode()
        self.assertEqual(self.load("b.csv", bom).meta["encoding"], "utf-8-sig")
        tsv = b"a\tb\n1\t2\n3\t4\n"
        self.assertEqual(list(self.load("t.tsv", tsv).frame.columns), ["a", "b"])

    def test_numeric_with_stray_text_is_recorded(self):
        data = "x\n" + "\n".join(str(i) for i in range(40)) + "\nunknown\n"
        ds = self.load("x.csv", data.encode())
        self.assertEqual(ds.meta["columns"]["x"]["type"], "integer")
        self.assertEqual(ds.meta["columns"]["x"]["coerced_to_missing"], 1)
        self.assertEqual(ds.meta["transformations"][0]["affected_records"], 1)

    def test_json_jsonl_sqlite_xlsx(self):
        recs = [{"a": i, "b": f"k{i % 3}"} for i in range(30)]
        self.assertEqual(self.load("r.json", json.dumps(recs).encode()).meta["rows_total"], 30)
        self.assertEqual(self.load("r.json", json.dumps({"columns": ["a"], "rows": [[1], [2]]}).encode()).meta["rows_total"], 2)
        self.assertEqual(self.load("r.jsonl", "\n".join(json.dumps(r) for r in recs).encode()).meta["rows_total"], 30)
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "x.sqlite"
            con = sqlite3.connect(db)
            con.execute("CREATE TABLE t (a INTEGER, b TEXT)")
            con.executemany("INSERT INTO t VALUES (?, ?)", [(i, "x") for i in range(25)])
            con.commit()
            con.close()
            ds = self.load("x.sqlite", db.read_bytes())
            self.assertEqual((ds.meta["table"], ds.meta["rows_total"]), ("t", 25))
            if not HAS_EXCEL:                  # JSON, JSONL and SQLite above always run; only .xlsx needs the extra
                self.skipTest(NEEDS_EXCEL)
            xl = Path(d) / "x.xlsx"
            pd.DataFrame({"a": [1, 2, 3], "b": ["x", "y", "z"]}).to_excel(xl, index=False)
            ds = self.load("x.xlsx", xl.read_bytes())
            self.assertEqual((ds.meta["rows_total"], ds.meta["sheet"]), (3, "Sheet1"))

    def test_unsafe_formats_refused(self):
        for name, data in (("m.pkl", pickle.dumps({"a": 1})), ("m.joblib", b"anything"), ("x.csv", pickle.dumps([1, 2])), ("a.npy", b"\x93NUMPY\x01\x00"), ("w.h5", b"\x89HDF\r\n")):
            with self.subTest(name=name), self.assertRaises(TaskError) as cm:
                self.load(name, data)
            self.assertEqual(cm.exception.code, "unsafe_format")

    def test_parquet_reports_missing_optional_dependency(self):
        try:
            import pyarrow  # noqa: F401

            self.skipTest("pyarrow installed; missing-dependency path not testable")
        except ImportError:
            pass
        with self.assertRaises(TaskError) as cm:
            self.load("x.parquet", b"PAR1" + b"\0" * 20)
        self.assertEqual(cm.exception.code, "optional_dependency")

    def test_reservoir_sampling_is_uniform_and_seeded(self):
        df = pd.DataFrame({"i": range(5000)})
        a = ingestion.load("m", "x.csv", csv_bytes(df), {"max_rows": 500, "seed": 1}, ResourceBudget(), TODAY)
        b = ingestion.load("m", "x.csv", csv_bytes(df), {"max_rows": 500, "seed": 1}, ResourceBudget(), TODAY)
        self.assertTrue(a.meta["sampled"])
        self.assertEqual((a.meta["rows_total"], a.meta["rows_loaded"]), (5000, 500))
        self.assertTrue(a.frame["i"].equals(b.frame["i"]))
        self.assertGreater(stats.kstest(a.frame["i"] / 5000, "uniform").pvalue, 0.01)

    def test_file_size_budget(self):
        with self.assertRaises(TaskError) as cm:
            ingestion.load("m", "x.csv", b"a\n" + b"1\n" * 600_000, {}, ResourceBudget(max_file_mb=1), TODAY)
        self.assertEqual(cm.exception.code, "resource_budget")

    def test_loader_tool_requires_grant_and_named_file(self):
        from quantum.schemas import ExecutionContext

        st = state(ctx=ExecutionContext(files={"a.csv": b"x\n1\n2\n"}))
        with self.assertRaises(TaskError) as cm:
            tool("dataset_loader", {"dataset": "main", "file": "a.csv"}, st)
        self.assertEqual(cm.exception.code, "permission_denied")
        st = state(ctx=ExecutionContext(files={"a.csv": b"x\n1\n2\n"}, permissions=frozenset({"file_read"})))
        with self.assertRaises(TaskError) as cm:
            tool("dataset_loader", {"dataset": "main", "file": "../secret.csv"}, st)
        self.assertEqual(cm.exception.code, "missing_dataset")
        out = tool("dataset_loader", {"dataset": "main", "file": "a.csv"}, st)
        self.assertEqual(next(v for v in out["verification"] if v["check"] == "original_unmodified")["status"], "passed")


class QualityTests(unittest.TestCase):
    def test_planted_problems(self):
        ds = ingestion.load("m", "q.csv", example("quality_issues_synthetic.csv"), {}, ResourceBudget(), TODAY)
        before = ds.frame.copy()
        rep = quality.audit(ds, today=TODAY)
        checks = {i["check"] for i in rep["issues"]}
        for expected in ("missing_values", "duplicate_rows", "inconsistent_units", "inconsistent_formatting", "incorrect_data_type", "implausible_values", "rare_category", "whitespace_padding"):
            self.assertIn(expected, checks)
        self.assertEqual(rep["summary"]["duplicate_rows"], 3)
        missing_age = next(i for i in rep["issues"] if i["check"] == "missing_values" and i["columns"] == ["age"])
        self.assertEqual(missing_age["count"], 4)
        self.assertTrue(ds.frame.equals(before), "audit must not modify the analysis view")

    def test_schema_validation(self):
        ds = ingestion.load("m", "q.csv", example("quality_issues_synthetic.csv"), {}, ResourceBudget(), TODAY)
        issues = quality.validate_schema(ds, {"segment": {"type": "category", "allowed": ["Retail", "Wholesale"]}, "age": {"type": "number", "min": 0, "max": 120, "nullable": False},
                                              "missing_col": {"type": "number"}}, required=["customer_id", "email"], unique=["customer_id"])
        checks = {i["check"] for i in issues}
        self.assertTrue({"missing_column", "invalid_category", "out_of_range", "null_violation", "uniqueness_violation"} <= checks)
        bad_cat = next(i for i in issues if i["check"] == "invalid_category")
        self.assertEqual(bad_cat["count"], 3)  # "retail" (stripped), "RETAIL", "Unknwn"

    def test_constant_redundant_pii_and_imbalance(self):
        rng = np.random.default_rng(0)
        x = rng.normal(size=200)
        df = pd.DataFrame({"x": x, "x_copy_scaled": x * 2 + 1, "const": 5, "email": [f"user{i}@example.com" for i in range(200)], "gender": rng.choice(["f", "m"], 200),
                           "label": np.where(rng.random(200) < 0.05, "fraud", "ok")})
        rep = quality.audit(dataset(df), target="label", today=TODAY)
        checks = [i["check"] for i in rep["issues"]]
        self.assertIn("constant_column", checks)
        self.assertIn("redundant_features", checks)
        self.assertIn("class_imbalance", checks)
        self.assertGreaterEqual(checks.count("sensitive_data"), 2)

    def test_leakage_detection(self):
        df = classification_frame(300)
        df["leak"] = df["y"] * 10 + np.random.default_rng(1).normal(0, 0.1, len(df)).round(3)
        df["outcome_code"] = df["y"]
        issues = quality.target_checks(dataset(df), "y")
        leaked = {i["columns"][0] for i in issues if i["check"] == "target_leakage"}
        self.assertEqual(leaked, {"leak", "outcome_code"})
        self.assertNotIn("x1", leaked)

    def test_outliers_flagged_not_removed(self):
        df = pd.DataFrame({"v": [10.0] * 30 + [11.0] * 30 + [10000.0]})
        ds = dataset(df)
        rep = quality.audit(ds, today=TODAY)
        anomaly = next(i for i in rep["issues"] if i["check"] == "potential_measurement_error")
        self.assertEqual((anomaly["category"], anomaly["count"]), ("statistical_anomaly", 1))
        self.assertEqual(len(ds.frame), 61)


class ProfilingTests(unittest.TestCase):
    def test_descriptives_match_independent_calculation(self):
        rng = np.random.default_rng(42)
        v = rng.gamma(2.0, 3.0, 157).round(3)
        ds = dataset(pd.DataFrame({"v": v}))
        s = profiling.describe(ds)["v"]
        self.assertAlmostEqual(s["mean"], statistics.fmean(v), places=10)
        self.assertAlmostEqual(s["median"], statistics.median(v), places=10)
        self.assertAlmostEqual(s["std"], statistics.stdev(v), places=10)
        self.assertAlmostEqual(s["variance"], statistics.variance(v), places=8)
        q = statistics.quantiles(v, n=4, method="inclusive")
        self.assertAlmostEqual(s["q1"], q[0], places=10)
        self.assertAlmostEqual(s["q3"], q[2], places=10)
        self.assertAlmostEqual(s["iqr"], q[2] - q[0], places=10)
        self.assertEqual((s["min"], s["max"]), (float(v.min()), float(v.max())))
        n, m = len(v), v.mean()
        g1 = (np.sum((v - m) ** 3) / n) / (np.sum((v - m) ** 2) / n) ** 1.5
        self.assertAlmostEqual(s["skewness"], g1 * np.sqrt(n * (n - 1)) / (n - 2), places=10)

    def test_mode_handling(self):
        ds = dataset(pd.DataFrame({"a": [1, 2, 2, 3, 3, 4], "b": [1.1, 2.2, 3.3, 4.4, 5.5, 6.6]}))
        d = profiling.describe(ds)
        self.assertEqual(d["a"]["mode"], [2.0, 3.0])
        self.assertIsNone(d["b"]["mode"])

    def test_correlation(self):
        rng = np.random.default_rng(3)
        x = rng.normal(size=100)
        y = 3 * x + rng.normal(size=100)
        ds = dataset(pd.DataFrame({"x": x, "y": y}))
        out = tool("correlation_calculator", {"dataset": "main"}, state({"m": ds}))
        pair = out["meta"]["correlations"]["pairs"][0]
        self.assertAlmostEqual(pair["pearson_r"], float(np.corrcoef(x, y)[0, 1]), places=10)
        self.assertIn("does not show that either variable causes", texts(out))

    def test_missing_patterns(self):
        df = pd.DataFrame({"a": [1, None, 3, None, 5, 6, None, 8, 9, 10], "b": [1, None, 3, None, 5, 6, None, 8, 9, 10], "c": range(10)})
        mp = profiling.missing_patterns(dataset(df))
        self.assertEqual(mp["columns_with_missing"], {"a": 3, "b": 3})
        self.assertEqual((mp["complete_rows"], mp["co_missing"][0]["both_missing"]), (7, 3))

    def test_group_comparison_and_trend(self):
        df = pd.DataFrame({"g": ["x"] * 10 + ["y"] * 10, "v": list(range(10)) + list(range(10, 20)), "t": pd.date_range("2025-01-01", periods=20).astype(str)})
        ds = dataset(df)
        gc = profiling.group_comparison(ds, "g", ["v"])
        self.assertEqual((gc["stats"]["v"]["x"]["mean"], gc["stats"]["v"]["y"]["mean"]), (4.5, 14.5))
        tr = profiling.trends(ds, "t", ["v"])[0]
        self.assertAlmostEqual(tr["spearman_rho"], 1.0)


class PreprocessingTests(unittest.TestCase):
    def test_pipeline_logs_and_replays(self):
        ds = ingestion.load("m", "q.csv", example("quality_issues_synthetic.csv"), {}, ResourceBudget(), TODAY)
        original = ds.frame.copy()
        steps = [{"operation": "drop_duplicates", "reason": "double entry confirmed"},
                 {"operation": "normalize_categories", "columns": ["segment"], "case": "lower"},
                 {"operation": "convert_units", "column": "weight", "factors": {"kg": 1, "g": 0.001}, "target_unit": "kg"},
                 {"operation": "impute", "columns": ["age"], "strategy": "median"}]
        new, log = preprocessing.run_pipeline(ds, steps, "clean")
        self.assertEqual([e["affected_records"] for e in log][:1], [3])
        self.assertEqual(len(new.frame), 60)
        self.assertAlmostEqual(float(new.frame.loc[12, "weight"]), 4.5)
        self.assertEqual(new.frame["age"].isna().sum(), 0)
        self.assertTrue(ds.frame.equals(original), "input dataset must be unchanged")
        self.assertTrue(preprocessing.replay_matches(ds, steps, new.meta["version"]))
        for e in log:
            self.assertTrue({"input_version", "output_version", "parameters", "reason", "limitations", "affected_records"} <= set(e))

    def test_destructive_step_needs_reason(self):
        ds = dataset(pd.DataFrame({"a": [1, 1, 2]}))
        with self.assertRaises(TaskError) as cm:
            preprocessing.run_pipeline(ds, [{"operation": "drop_duplicates"}], "x")
        self.assertEqual(cm.exception.code, "missing_reason")

    def test_log_transform_domain_checked(self):
        ds = dataset(pd.DataFrame({"a": [-1.0, 2.0, 3.0]}))
        with self.assertRaises(TaskError):
            preprocessing.run_pipeline(ds, [{"operation": "transform", "columns": ["a"], "function": "log"}], "x")

    def test_tool_refuses_overwrite(self):
        ds = dataset(pd.DataFrame({"a": [1, 2]}))
        with self.assertRaises(TaskError):
            tool("preprocessing_pipeline", {"dataset": "main", "output": "main", "steps": [{"operation": "scale", "columns": ["a"], "method": "standard"}]}, state({"m": ds}))


class FeatureTests(unittest.TestCase):
    def test_flags_and_mutual_information(self):
        df = classification_frame(300)
        df["row_id"] = [f"R{i:05d}" for i in range(len(df))]
        df["const"] = 1
        df["settled_flag"] = df["y"]
        rep = features.analyze(dataset(df), "y", None, ["x2"], seed=0)
        self.assertIn("settled_flag", rep["leakage"])
        self.assertTrue(any(f.startswith("identifier") for f in rep["flags"]["row_id"]))
        self.assertIn("constant", rep["flags"]["const"])
        self.assertIn("declared unavailable at prediction time", rep["flags"]["x2"])
        mi = {r["feature"]: r["mutual_information_nats"] for r in rep["mutual_information"]}
        self.assertGreater(mi["x1"], mi["noise"])

    def test_engineered_features_are_evaluated(self):
        rng = np.random.default_rng(5)
        a, b, junk = rng.uniform(-3, 3, 400), rng.uniform(-3, 3, 400), rng.normal(size=400)
        df = pd.DataFrame({"a": a, "b": b, "junk": junk, "y": 3 * a * b + rng.normal(0, 0.1, 400)})
        ds = dataset(df)
        new, log = features.engineer(ds, {"interactions": [["a", "b"]]}, "fe")
        self.assertEqual(log[0]["feature"], "a_x_b")
        ev = features.evaluate_added(new, "y", ["a", "b"], ["a_x_b"], seed=0)
        self.assertTrue(ev["improves"])
        self.assertLess(ev["with"]["mean"], ev["without"]["mean"])  # RMSE: lower is better
        noise = features.evaluate_added(new, "y", ["a", "b", "a_x_b"], ["junk"], seed=0)
        self.assertFalse(noise["improves"], "a pure-noise feature must not be credited with an improvement")


if __name__ == "__main__":
    unittest.main()
