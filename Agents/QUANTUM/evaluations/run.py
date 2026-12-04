"""QUANTUM professional evaluation suite. Writes evaluations/results.json.

Sections:
  numeric_accuracy      deterministic tools vs independent references (formulas, stdlib, published tables)
  statistical_validity  Monte-Carlo: type-I error, power and interval coverage of the implemented procedures
  data_processing       recall/precision of planted data problems, leakage and anomalies
  machine_learning      held-out performance vs baselines, seed variability, reproducibility, leakage effect
  scenarios             the 13 acceptance scenarios (unittest)
  self_evaluation       QUANTUM's own rubric applied to its scenario outputs (labelled self-evaluation)
  resources             wall time, training job time and peak RSS, model calls
  llm_baseline          comparison with a generic model on the same model: BLOCKED unless a live gateway exists

Run:  python -m evaluations.run   (or python -m quantum --eval)
"""

import asyncio
import io
import json
import statistics
import sys
import time
import unittest
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from quantum import execute_task  # noqa: E402
from quantum.data import ingestion, quality  # noqa: E402
from quantum.ml import anomalies, evaluation  # noqa: E402
from quantum.registry import REGISTRY  # noqa: E402
from quantum.runtime.hardware import inspect, library_versions  # noqa: E402
from quantum.schemas import ExecutionContext, ResourceBudget  # noqa: E402
from quantum.stats import inference as inf  # noqa: E402
from quantum.stats.regression import ols  # noqa: E402

EX = ROOT / "examples"
PERMS = frozenset({"file_read", "model_training", "artifact_write"})


def check(results: list, name: str, got: float, ref: float, tol: float) -> None:
    err = abs(float(got) - float(ref))
    results.append({"check": name, "quantum": float(got), "reference": float(ref), "abs_error": err, "tolerance": tol, "passed": err <= tol})


def numeric_accuracy() -> dict:
    out: list = []
    rng = np.random.default_rng(2026)
    v = rng.lognormal(1, 0.6, 501)
    from quantum.data.profiling import numeric_summary

    s = numeric_summary(pd.Series(v))
    check(out, "mean vs statistics.fmean", s["mean"], statistics.fmean(v), 1e-9)
    check(out, "median vs statistics.median", s["median"], statistics.median(v), 1e-12)
    check(out, "sample SD vs statistics.stdev", s["std"], statistics.stdev(v), 1e-9)
    q = statistics.quantiles(v, n=4, method="inclusive")
    check(out, "Q1 vs statistics.quantiles(inclusive)", s["q1"], q[0], 1e-9)
    check(out, "Q3 vs statistics.quantiles(inclusive)", s["q3"], q[2], 1e-9)
    a, b = rng.normal(0, 1, 30), rng.normal(0.4, 2, 45)
    va, vb = a.var(ddof=1) / 30, b.var(ddof=1) / 45
    t = (a.mean() - b.mean()) / np.sqrt(va + vb)
    check(out, "Welch t vs closed form", inf.compare_two(a, b, method="t")["statistic"], t, 1e-10)
    check(out, "power n (d=0.5) vs Cohen table 64", inf.power_two_sample(effect_size=0.5, power=0.8)["n_per_group"], 64, 0)
    check(out, "power n (d=0.2) vs G*Power exact t (394)", inf.power_two_sample(effect_size=0.2, power=0.8)["n_per_group"], 394, 0)
    p2 = float(np.sin((2 * np.arcsin(np.sqrt(0.5)) + 0.2) / 2) ** 2)
    check(out, "proportions n (h=0.2) vs Cohen table 392 (QUANTUM rounds 392.4 up)", inf.power_two_proportions(0.5, p2)["n_per_group"], 392, 1)
    lo, hi = inf.wilson(8, 10)
    check(out, "Wilson 8/10 low vs published 0.4902", lo, 0.4902, 5e-5)
    check(out, "Wilson 8/10 high vs published 0.9433", hi, 0.9433, 5e-5)
    holm = inf.adjust_pvalues([0.01, 0.04, 0.03, 0.005], "holm")["adjusted"]
    for got, ref in zip(holm, [0.03, 0.06, 0.06, 0.02], strict=True):
        check(out, "Holm adjusted p vs hand calculation", got, ref, 1e-12)
    x = rng.normal(size=80)
    y = 1.7 * x + rng.normal(size=80)
    r = ols(pd.DataFrame({"x": x, "y": y}), "y", ["x"], {"x": "numeric", "y": "numeric"})
    lr = stats.linregress(x, y)
    check(out, "OLS slope vs scipy.linregress", r["coefficients"][1]["estimate"], lr.slope, 1e-10)
    check(out, "OLS slope SE vs scipy.linregress", r["coefficients"][1]["std_error"], lr.stderr, 1e-10)
    tab = [[12, 18], [25, 9]]
    chi = inf.independence(tab, ["a", "b"], ["c", "d"])
    e = np.outer([30, 34], [37, 27]) / 64
    o = np.array(tab)
    yates = (((np.abs(o - e) - 0.5) ** 2) / e).sum()
    check(out, "chi-square (Yates) vs closed form", chi["statistic"], yates, 1e-9)
    m = evaluation.classification_metrics(list("11100000"), list("10100100"), classes=["0", "1"])
    check(out, "balanced accuracy vs hand calculation", m["balanced_accuracy"], (4 / 5 + 2 / 3) / 2, 1e-12)
    passed = sum(c["passed"] for c in out)
    continuous = [c["abs_error"] for c in out if c["tolerance"] < 1]
    return {"checks": out, "passed": passed, "total": len(out), "max_abs_error_continuous": max(continuous), "integer_checks_off_by_one": sum(1 for c in out if c["tolerance"] >= 1 and c["abs_error"] > 0)}


def statistical_validity(sims: int = 2000) -> dict:
    rng = np.random.default_rng(7)
    null_rej = sum(inf.compare_two(rng.normal(0, 1, 40), rng.normal(0, 1, 40), method="t")["p_value"] < 0.05 for _ in range(sims))
    auto_rej = sum(inf.compare_two(rng.exponential(1, 25), rng.exponential(1, 25))["p_value"] < 0.05 for _ in range(sims // 2))
    power_hits = sum(inf.compare_two(rng.normal(0.5, 1, 64), rng.normal(0, 1, 64), method="t")["p_value"] < 0.05 for _ in range(sims))
    cover = 0
    for _ in range(sims):
        s = rng.normal(10, 3, 30)
        lo, hi = inf.mean_ci(s)
        cover += lo <= 10 <= hi
    wil = 0
    for _ in range(sims):
        k = rng.binomial(50, 0.3)
        lo, hi = inf.wilson(int(k), 50)
        wil += lo <= 0.3 <= hi
    boot = 0
    n_boot = 200
    for i in range(n_boot):
        s = rng.exponential(2.0, 60)
        b = inf.bootstrap_ci(s, "mean", resamples=1000, seed=i)
        boot += b["low"] <= 2.0 <= b["high"]
    fdr = []
    for _ in range(300):
        p = np.r_[rng.uniform(0, 1, 80), stats.norm.sf(rng.normal(3, 1, 20))]
        rej = np.array(inf.adjust_pvalues(p.tolist(), "benjamini_hochberg")["reject"])
        fdr.append(rej[:80].sum() / max(1, rej.sum()))
    se = lambda p, n: float(np.sqrt(p * (1 - p) / n))  # noqa: E731
    return {
        "welch_type_I_error": {"rate": null_rej / sims, "nominal": 0.05, "mc_se": se(0.05, sims), "sims": sims},
        "auto_test_type_I_error_skewed_small": {"rate": auto_rej / (sims // 2), "nominal": 0.05, "mc_se": se(0.05, sims // 2), "sims": sims // 2,
                                                "note": "exponential data, n = 25 per group, automatic test selection"},
        "power_d0.5_n64": {"rate": power_hits / sims, "designed": 0.80, "mc_se": se(0.8, sims), "sims": sims},
        "t_interval_coverage": {"rate": cover / sims, "nominal": 0.95, "mc_se": se(0.95, sims), "sims": sims},
        "wilson_coverage_p0.3_n50": {"rate": wil / sims, "nominal": 0.95, "mc_se": se(0.95, sims), "sims": sims},
        "bca_bootstrap_coverage_exponential_n60": {"rate": boot / n_boot, "nominal": 0.95, "mc_se": se(0.95, n_boot), "sims": n_boot},
        "bh_false_discovery_rate": {"mean_fdp": float(np.mean(fdr)), "target": 0.05, "sims": 300, "note": "80 nulls, 20 effects (z ~ N(3,1))"},
    }


def data_processing() -> dict:
    ds = ingestion.load("q", "q.csv", (EX / "quality_issues_synthetic.csv").read_bytes(), {"schema": {"segment": {"type": "category", "allowed": ["Retail", "Wholesale"]}}}, ResourceBudget(), datetime.now(UTC).date())
    planted = {("missing_values", "age"), ("duplicate_rows", None), ("invalid_category", "segment"), ("inconsistent_units", "weight"), ("implausible_values", "age"),
               ("inconsistent_formatting", "segment"), ("incorrect_data_type", "signup"), ("whitespace_padding", "segment")}
    found = {(i["check"], i["columns"][0] if i["columns"] else None) for i in quality.audit(ds)["issues"]}
    hits = planted & found
    extra = found - planted - {("missing_values", "signup")}  # the unparseable date also yields a missing value: expected consequence
    rng = np.random.default_rng(11)
    recall_out, fp = [], []
    for _ in range(200):
        v = rng.normal(50, 5, 300)
        idx = rng.choice(300, 3, replace=False)
        v[idx] += rng.choice([-1, 1], 3) * rng.uniform(40, 80, 3)
        flagged = {f["row"] for f in anomalies.univariate(pd.Series(v), "robust_z")["flagged"]}
        recall_out.append(len(flagged & set(idx)) / 3)
        fp.append(len(flagged - set(idx)) / 297)
    leak_hits = 0
    for seed in range(20):
        r = np.random.default_rng(seed)
        df = pd.DataFrame({"x": r.normal(size=200), "z": r.normal(size=200)})
        df["y"] = (df["x"] + r.normal(size=200) > 0).astype(int)
        df["leak"] = df["y"] * r.uniform(1, 2, 200)
        d = ingestion.load_inline("l", {"columns": list(df.columns), "rows": df.values.tolist()}, {}, ResourceBudget(), datetime.now(UTC).date())
        leaked = {i["columns"][0] for i in quality.target_checks(d, "y") if i["check"] == "target_leakage"}
        leak_hits += leaked == {"leak"}
    inj = ingestion.load("i", "i.csv", (EX / "injected_synthetic.csv").read_bytes(), {}, ResourceBudget(), datetime.now(UTC).date())
    return {"planted_quality_issues": {"planted": len(planted), "detected": len(hits), "recall": len(hits) / len(planted), "missed": sorted(map(str, planted - found)),
                                       "unplanted_reports": sorted(map(str, extra))},
            "anomaly_robust_z": {"datasets": 200, "mean_recall": float(np.mean(recall_out)), "mean_false_positive_rate": float(np.mean(fp))},
            "leakage_detection": {"datasets": 20, "exact_detection_rate": leak_hits / 20},
            "instruction_injection_cells_detected": len(inj.meta["instruction_like_content"])}


async def run_task(req: dict, ctx: ExecutionContext) -> tuple[dict, float]:
    t = time.perf_counter()
    r = await execute_task(req, ctx)
    return r.to_dict(), time.perf_counter() - t


def request(query: str, context: dict, **kw) -> dict:
    return {"protocol_version": "1.0", "task_id": f"eval-{abs(hash(query)) % 10**8}", "agent_id": "quantum", "query": query, "objective": query, "context": context,
            "allowed_tools": sorted(REGISTRY), "deadline_seconds": 300, "max_model_calls": 0, "max_output_tokens": 0, **kw}


def machine_learning() -> dict:
    files = {n: (EX / n).read_bytes() for n in ("churn_synthetic.csv", "churn_leakage_synthetic.csv", "demand_timeseries_synthetic.csv")}
    ctx = ExecutionContext(allowed_tools=frozenset(REGISTRY), permissions=PERMS, files=files, budget=ResourceBudget(max_train_seconds=180))
    out: dict = {"seeds": {}}
    scores, resources = [], []
    for seed in range(5):
        r, wall = asyncio.run(run_task(request("Predict churned", {"dataset": "churn_synthetic.csv", "target": "churned", "mode": "train", "seed": seed}), ctx))
        calc = {c["name"]: c for c in r["calculations"]}
        ba = float(calc["test.balanced_accuracy"]["value"])
        base = calc["cv_results"]["inputs"]["candidates"]["dummy"]["cv"]["balanced_accuracy"]["mean"]
        scores.append(ba)
        resources.append({"wall_s": round(wall, 2), **r["usage"].get("compute", {})})
        out["seeds"][seed] = {"test_balanced_accuracy": ba, "baseline_cv_balanced_accuracy": base, "selected": calc["test.balanced_accuracy"]["inputs"]["model"], "status": r["status"]}
    out["churn_test_balanced_accuracy"] = {"mean": float(np.mean(scores)), "sd": float(np.std(scores, ddof=1)), "min": min(scores), "max": max(scores), "seeds": 5,
                                           "note": "variation across seeds reflects different train/test splits, not instability of a single run"}
    a, _ = asyncio.run(run_task(request("Predict churned", {"dataset": "churn_synthetic.csv", "target": "churned", "mode": "train", "seed": 3}), ctx))
    b, _ = asyncio.run(run_task(request("Predict churned", {"dataset": "churn_synthetic.csv", "target": "churned", "mode": "train", "seed": 3}), ctx))
    key = lambda r: [(c["name"], c["value"]) for c in r["calculations"] if c["name"].startswith("test.")]  # noqa: E731
    out["reproducible_same_seed"] = key(a) == key(b)
    leak_gate, _ = asyncio.run(run_task(request("Predict churned", {"dataset": "churn_leakage_synthetic.csv", "target": "churned", "mode": "train", "candidates": ["logistic_regression"]}), ctx))
    leak_on, _ = asyncio.run(run_task(request("Predict churned", {"dataset": "churn_leakage_synthetic.csv", "target": "churned", "mode": "train", "candidates": ["logistic_regression"], "allow_leakage_risk": True}), ctx))
    val = lambda r: float(next(c["value"] for c in r["calculations"] if c["name"] == "test.balanced_accuracy"))  # noqa: E731
    out["leakage_effect"] = {"with_gate": val(leak_gate), "leak_forced_in": val(leak_on), "note": "the leaking feature inflates the test score; the gate excludes it by default"}
    fc, _ = asyncio.run(run_task(request("Forecast demand", {"dataset": "demand_timeseries_synthetic.csv", "mode": "forecast", "time_column": "date", "value_column": "demand", "horizon": 14}), ctx))
    bt = next(c for c in fc["calculations"] if c["name"] == "forecast_backtest")["inputs"]
    sel = min(bt["results"], key=lambda k: bt["results"][k]["mae"])
    out["forecast"] = {"selected": sel, "mae": bt["results"][sel]["mae"], "naive_mae": bt["results"]["naive"]["mae"], "seasonal_naive_mae": bt["results"].get("seasonal_naive", {}).get("mae"),
                       "mase": bt["results"][sel].get("mase")}
    out["resources"] = resources
    return out


def scenarios() -> dict:
    from tests.integration.test_scenarios import ScenarioTests

    suite = unittest.defaultTestLoader.loadTestsFromTestCase(ScenarioTests)
    res = unittest.TestResult()
    t = time.perf_counter()
    suite.run(res)
    failed = {str(c[0]).split(" ")[0]: c[1].splitlines()[-1] for c in res.failures + res.errors}
    names = sorted(str(tc).split(" ")[0] for tc in unittest.defaultTestLoader.loadTestsFromTestCase(ScenarioTests))
    return {"total": res.testsRun, "passed": res.testsRun - len(failed), "results": {n: ("FAILED: " + failed[n]) if n in failed else "VERIFIED" for n in names}, "wall_s": round(time.perf_counter() - t, 1)}


def self_evaluation() -> dict:
    from quantum.benchmarks import agents

    files = {"c.csv": (EX / "confounded_synthetic.csv").read_bytes(), "s.csv": (EX / "sales_synthetic.csv").read_bytes()}
    ctx = ExecutionContext(allowed_tools=frozenset(REGISTRY), permissions=PERMS, files=files)
    records = []
    for q, c, exp in (("Do ice cream sales cause swimming incidents?", {"dataset": "c.csv", "mode": "statistics", "x": "ice_cream_sales", "y": "swimming_incidents"}, {}),
                      ("Explore", {"dataset": "s.csv"}, {"calculations": {"units.mean": float(pd.read_csv(EX / "sales_synthetic.csv")["units"].mean())}})):
        r, _ = asyncio.run(run_task(request(q, c), ctx))
        records.append({"agent_id": "quantum", "agent_version": "1.0.0", "model": "none (deterministic)", "task_category": c.get("mode", "explore"), "task_id": q[:30], "result": r, "expected": exp})
    rep = agents.evaluate(records)["agents"]["quantum"]
    return {"criteria": rep["criteria"], "note": "Self-evaluation with QUANTUM's own rubric; shares QUANTUM's blind spots. Independent review (NEXUS) recommended."}


def main(argv: list[str] | None = None) -> int:
    t0 = time.perf_counter()
    results: dict = {"generated": datetime.now(UTC).isoformat(), "environment": library_versions(), "hardware": {k: v for k, v in inspect().items() if k in {"cpu_logical", "ram_total_mb", "platform"}}}
    for name, fn in (("numeric_accuracy", numeric_accuracy), ("statistical_validity", statistical_validity), ("data_processing", data_processing),
                     ("machine_learning", machine_learning), ("scenarios", scenarios), ("self_evaluation", self_evaluation)):
        t = time.perf_counter()
        print(f"running {name} ...", flush=True)
        results[name] = fn()
        results[name]["section_seconds"] = round(time.perf_counter() - t, 1)
    results["llm_baseline"] = {"status": "BLOCKED", "reason": "No live model provider is reachable (Ollama 127.0.0.1:11434 and OmniRoute 127.0.0.1:20128 closed on the evaluation machine). "
                                                             "Comparing QUANTUM against a generic model on the same model requires one; mock-gateway runs are not evidence of intelligence."}
    results["total_seconds"] = round(time.perf_counter() - t0, 1)
    (ROOT / "evaluations" / "results.json").write_text(json.dumps(results, indent=2, default=str), encoding="utf8")
    na, sc = results["numeric_accuracy"], results["scenarios"]
    print(json.dumps({"numeric_checks": f"{na['passed']}/{na['total']}", "scenarios": f"{sc['passed']}/{sc['total']}",
                      "type_I_error": results["statistical_validity"]["welch_type_I_error"]["rate"], "power": results["statistical_validity"]["power_d0.5_n64"]["rate"],
                      "total_seconds": results["total_seconds"]}, indent=2))
    return 0 if na["passed"] == na["total"] and sc["passed"] == sc["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
