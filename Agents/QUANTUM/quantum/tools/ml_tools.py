"""Model training, evaluation, forecasting, anomaly detection and clustering tools."""

from typing import Any

import numpy as np

from ..contracts import COLUMN, COLUMNS, DATASET_REF, SEED, arr, enum, obj, step
from ..data import features as feat
from ..data.quality import target_checks
from ..experiments.tracking import Tracker
from ..ml import anomalies as anom
from ..ml import evaluation as ev
from ..ml import forecasting as fc
from ..ml.pipeline import CLASSIFIERS, REGRESSORS, choose_candidates, split_features
from ..mlops.artifacts import ArtifactStore
from ..mlops.registry import ModelRegistry
from ..runtime import budgets
from ..runtime.hardware import library_versions
from ..runtime.sandbox import run_job
from ..schemas import Status, TaskError
from ..state import TaskState
from ..viz import specs
from .common import NUMERIC, check, column, fmt, finding, start, stat_calc

TRAIN = obj({
    "dataset": DATASET_REF, "target": COLUMN, "features": COLUMNS, "exclude": COLUMNS, "task": enum("auto", "classification", "regression"),
    "candidates": arr(enum(*sorted(set(CLASSIFIERS) | set(REGRESSORS))), 12), "baseline_only": {"type": "boolean"},
    "split": enum("auto", "random", "group", "time"), "group_column": COLUMN, "time_column": COLUMN, "test_size": {"type": "number", "minimum": 0.1, "maximum": 0.5},
    "folds": {"type": "integer", "minimum": 2, "maximum": 10}, "seed": SEED, "search_iterations": {"type": "integer", "minimum": 0, "maximum": 200},
    "search_model": enum(*sorted(set(CLASSIFIERS) | set(REGRESSORS))), "interpretability": enum("high", "any"), "positive_label": {"type": ["string", "number", "boolean"]},
    "allow_leakage_risk": {"type": "boolean"}, "register_as": {"type": "string", "pattern": r"^[A-Za-z0-9][\w.-]{0,63}$"}, "experiment": {"type": "string", "maxLength": 80},
}, ["dataset", "target"])


async def train(inputs: dict, state: TaskState) -> dict:
    state.require("model_training", "train machine-learning models (substantial CPU use)")
    ds = state.dataset(inputs["dataset"])
    target = column(ds, inputs["target"])
    types = {c: m["type"] for c, m in ds.meta["columns"].items()}
    clf = feat.is_classification(ds, target) if inputs.get("task", "auto") == "auto" else inputs["task"] == "classification"
    if not clf and types[target] not in {"numeric", "integer", "binary"}:
        raise TaskError("invalid_inputs", f"Regression needs a numeric target; '{target}' is {types[target]}.")
    excluded = set(inputs.get("exclude", [])) | {target}
    for k in ("group_column", "time_column"):
        if inputs.get(k):
            column(ds, inputs[k])
            excluded.add(inputs[k])
    feats = [column(ds, c) for c in inputs["features"]] if inputs.get("features") else [c for c in ds.frame.columns if c not in excluded]
    feats = [c for c in feats if c not in excluded]
    out = start(state, ds)
    leak = [i for i in target_checks(ds, target) if i["check"] == "target_leakage" and i["columns"][0] in feats]
    if leak and not inputs.get("allow_leakage_risk"):
        dropped = [i["columns"][0] for i in leak]
        feats = [c for c in feats if c not in dropped]
        for i in leak:
            out["findings"].append(finding("warning", f"Leakage gate: {i['detail']} '{i['columns'][0]}' was EXCLUDED from training. Set allow_leakage_risk only if you have confirmed it is available at prediction time.", [ds.source_id]))
        out["risks"].append(f"Target leakage suspected in {', '.join(dropped)}; excluded automatically.")
    elif leak:
        out["risks"].append(f"Training INCLUDES leakage-risk feature(s) {', '.join(i['columns'][0] for i in leak)} at the caller's request; reported scores may be inflated.")
    ids = [c for c in feats if types[c] == "identifier"]
    if ids:
        feats = [c for c in feats if c not in ids]
        out["limitations"].append(f"Identifier column(s) {', '.join(ids)} excluded: unique per row, no generalisable signal.")
    num, cat, unsupported = split_features(types, feats)
    if unsupported:
        out["limitations"].append(f"Column(s) {', '.join(unsupported[:8])} have types the pipeline cannot use directly (dates/text); engineer features from them with feature_analyzer.")
    if not num and not cat:
        raise TaskError("no_usable_features", "No numeric or categorical features remain after exclusions.")
    rows = int(ds.frame[target].notna().sum())
    encoded = len(num) * 2 + sum(min(25, int(ds.frame[c].nunique())) for c in cat)
    interp = inputs.get("interpretability", "any")
    budget = state.ctx.budget
    if inputs.get("baseline_only"):
        cands, reasons = (["logistic_regression"] if clf else ["ridge"]), ["Baseline-only run: majority/mean dummy plus one linear model."]
    else:
        cands, reasons = choose_candidates(clf, rows, encoded, interp, budget.max_candidates if not inputs.get("candidates") else 99, inputs.get("candidates"))
    split = inputs.get("split", "auto")
    if split == "auto":
        split = "time" if inputs.get("time_column") else "group" if inputs.get("group_column") else "random"
    if split == "time" and not inputs.get("time_column") or split == "group" and not inputs.get("group_column"):
        raise TaskError("missing_inputs", f"split={split} needs {'time_column' if split == 'time' else 'group_column'}.")
    folds = int(inputs.get("folds", 5))
    iters = int(inputs.get("search_iterations", 0))
    est = budgets.estimate_training(rows, encoded, ["dummy", *cands], folds, iters)
    problems = budgets.violations(budget, rows=rows, columns=len(feats), candidates=len(cands), search_iterations=iters, estimate=est)
    if problems:
        raise TaskError("resource_budget", "Declined before starting: " + "; ".join(problems) + ". Reduce the workload (fewer candidates, fewer rows via sampling, fewer search iterations) or have the user authorise a larger budget.", Status.BLOCKED)
    state.checkpoint()
    payload = {"frame": ds.frame[[*feats, target, *([inputs["group_column"]] if inputs.get("group_column") else []), *([inputs["time_column"]] if inputs.get("time_column") else [])]].copy(),
               "types": types, "target": target, "features": feats, "classification": clf, "candidates": cands, "seed": int(inputs.get("seed", 0)), "folds": folds,
               "test_size": float(inputs.get("test_size", 0.25)), "split": split, "group_column": inputs.get("group_column"), "time_column": inputs.get("time_column"),
               "n_jobs": budget.max_workers, "search_iterations": iters, "search_model": inputs.get("search_model"), "positive_label": inputs.get("positive_label"),
               "time_budget_s": min(budget.max_train_seconds, max(5.0, state.remaining() - 3))}
    job = await run_job("quantum.ml.worker:supervised_job", payload, budget, state.ctx.cancel, seconds=min(budget.max_train_seconds, max(5.0, state.remaining() - 1)))
    r, res = job["result"], job["resources"]
    return report_training(out, r, res, est, reasons, inputs, state, ds, target, clf)


def report_training(out: dict, r: dict, res: dict, est: dict, reasons: list[str], inputs: dict, state: TaskState, ds: Any, target: str, clf: bool) -> dict:
    sid = [ds.source_id]
    primary = "balanced_accuracy" if clf else "root_mean_squared_error"
    t, b = r["test"], r["baseline_test"]
    out["findings"].append(finding("evaluation", f"Trained on {r['train_rows']} rows, evaluated once on {r['test_rows']} held-out rows ({r['split']}); model selection used {r['cv']} on the training split only. "
                                   f"{r['selection_rule']}: selected {r['selected']} (best CV: {r['best_cv']}).", sid))
    if clf:
        auc = f", ROC-AUC {t['roc_auc']:.3f}, PR-AUC {t['pr_auc']:.3f} (no-skill {t['pr_auc_baseline']:.3f})" if "roc_auc" in t else (f", ROC-AUC (one-vs-rest) {t['roc_auc_ovr_macro']:.3f}" if "roc_auc_ovr_macro" in t else "")
        out["findings"].append(finding("evaluation", f"Held-out test: balanced accuracy {t['balanced_accuracy']:.3f}, accuracy {t['accuracy']:.3f}, macro F1 {t['f1_macro']:.3f}{auc}. "
                                       f"Baseline (always '{max(b['class_counts'], key=b['class_counts'].get)}'): balanced accuracy {b['balanced_accuracy']:.3f}, accuracy {b['accuracy']:.3f}.", sid))
        for k in ("balanced_accuracy", "accuracy", "f1_macro", "roc_auc", "pr_auc", "brier_score", "roc_auc_ovr_macro"):
            if k in t:
                out["calculations"].append(stat_calc(f"test.{k}", t[k], "fraction" if k != "brier_score" else "mean squared probability error", f"scikit-learn {k} on the held-out test split", {"model": r["selected"], "n": t["n"]}, ds))
        if t.get("majority_class_rate", 0) > 0.8:
            out["limitations"].append(f"Imbalanced classes (majority {t['majority_class_rate']:.1%}): accuracy alone would be misleading; balanced accuracy, per-class recall and PR-AUC are reported.")
        worst = min(t["per_class"].items(), key=lambda kv: kv[1]["recall"])
        out["findings"].append(finding("evaluation", f"Weakest class: '{worst[0]}' recall {worst[1]['recall']:.3f} (support {worst[1]['support']}).", sid))
        if "calibration" in t:
            out["calculations"].append(stat_calc("test.expected_calibration_error", t["calibration"]["expected_calibration_error"], "probability", "sum_b n_b/N |acc_b - conf_b| over 10 bins", t["calibration"], ds))
        conf_spec = specs.clean(specs.confusion(t))
        out["calculations"].append(stat_calc("visualization:confusion_matrix", "confusion_matrix", "-", "counts of actual x predicted on the test split", conf_spec, ds))
        lift = t["balanced_accuracy"] - b["balanced_accuracy"]
    else:
        out["findings"].append(finding("evaluation", f"Held-out test: RMSE {fmt(t['rmse'])}, MAE {fmt(t['mae'])}, R² {t['r2']:.3f} (n {t['n']}). Baseline (training mean): RMSE {fmt(b['rmse'])}, MAE {fmt(b['mae'])}, R² {b['r2']:.3f}. "
                                       f"90% of absolute errors are below {fmt(t['abs_error_p90'])}.", sid))
        for k in ("rmse", "mae", "r2", "median_absolute_error", "abs_error_p90"):
            out["calculations"].append(stat_calc(f"test.{k}", t[k], ds.meta["columns"][target].get("unit") or ("-" if k == "r2" else "target units"), f"scikit-learn {k} on the held-out test split", {"model": r["selected"], "n": t["n"]}, ds))
        if r.get("residuals"):
            out["calculations"].append(stat_calc("visualization:residuals", "residuals", "-", "predicted vs residual on the test split", specs.clean(specs.residuals(r["residuals"]["predicted"], r["residuals"]["residual"], target)), ds))
        lift = (b["rmse"] - t["rmse"]) / b["rmse"] if b["rmse"] else 0.0
    out["calculations"].append(stat_calc("visualization:model_comparison", "model_comparison", "-", "cross-validated score per candidate",
                                         specs.clean(specs.model_comparison(r["candidates"], "balanced_accuracy" if clf else "root_mean_squared_error", clf)), ds))
    out["calculations"].append(stat_calc("cv_results", len(r["candidates"]), "models", "k-fold cross-validation on the training split", {"candidates": r["candidates"], "skipped": r["skipped"], "search": r["search"]}, ds))
    g = r["generalization"]
    gap_txt = f"training {fmt(g['train_mean'])} vs cross-validation {fmt(g['validation_mean'])} vs test {fmt(g.get('test'))} ({g['metric']})"
    holds_up = g.get("test_vs_validation") is not None and g["test_vs_validation"] >= -g["tolerance"]
    if g["verdict"] in {"overfitting", "possible_overfitting"} and holds_up:
        # Flexible models (forests, boosting, kNN) often fit their training data almost perfectly; what matters is
        # whether held-out performance holds. Here it does, so this is variance to note, not a failure to warn about.
        out["findings"].append(finding("evaluation", f"Generalisation check: the model fits its training data much more closely than new data ({gap_txt}), which is common for flexible models. "
                                       "The held-out test score agrees with cross-validation, so the CV and test figures — not the training score — describe expected performance.", sid))
    elif g["verdict"] in {"overfitting", "possible_overfitting"}:
        out["findings"].append(finding("warning", f"Generalisation check: {g['verdict'].replace('_', ' ')} — {gap_txt}. Training performance is not evidence of real-world performance; prefer the CV and test figures, add regularisation or data.", sid))
    else:
        out["findings"].append(finding("evaluation", f"Generalisation check: {g['verdict'].replace('_', ' ')} — {gap_txt}.", sid))
    if clf and lift <= 0.02 or not clf and lift <= 0.02:
        out["findings"].append(finding("warning", f"The selected model barely beats the baseline ({'balanced accuracy +' + fmt(lift, 3) if clf else 'RMSE reduction ' + format(lift, '.1%')}). The features may not carry useful signal; a model may not be justified.", sid))
    interp = r.get("interpretation", {})
    if interp.get("permutation_importance"):
        top = interp["permutation_importance"][:6]
        out["findings"].append(finding("analysis", "Permutation importance on the test split (drop in score when shuffled): " + ", ".join(f"{p['feature']} {p['mean_drop']:.4f}±{p['std']:.4f}" for p in top) + ". " + interp["permutation_note"], sid))
        out["calculations"].append(stat_calc("permutation_importance", top[0]["mean_drop"], "score drop", "mean over 5 shuffles of (baseline score - shuffled score)", {"importance": interp["permutation_importance"]}, ds))
    if interp.get("coefficients"):
        out["calculations"].append(stat_calc("model_coefficients", len(interp["coefficients"]), "terms", interp["coefficient_note"], {"coefficients": interp["coefficients"]}, ds))
    if interp.get("partial_dependence"):
        out["calculations"].append(stat_calc("partial_dependence", len(interp["partial_dependence"]), "features", interp["partial_dependence_note"], {"curves": interp["partial_dependence"]}, ds))
    if r.get("failure_examples"):
        out["calculations"].append(stat_calc("failure_examples", len(r["failure_examples"]), "rows", "misclassified test rows" if clf else "largest absolute test errors", {"examples": r["failure_examples"]}, ds))
    if r.get("segments"):
        worst = sorted(r["segments"], key=lambda s: s.get("accuracy", -s.get("mae", 0)))[:3]
        out["findings"].append(finding("evaluation", "Error by segment (test split): " + "; ".join(f"{s['feature']}={s['value']} n {s['n']} " + (f"accuracy {s['accuracy']:.3f}" if clf else f"MAE {fmt(s['mae'])}") for s in worst) + ".", sid))
    for w in r.get("library_warnings", []):
        out["limitations"].append(f"Library warning during training ({w['count']}x {w['category']}): {w['message']}")
    out["assumptions"] += [f"Candidate rationale: {' '.join(reasons)}", "The held-out test split is representative of the data the model would face; distribution shift would invalidate the test estimate."]
    out["limitations"] += ["A score on one dataset and one split does not make a model production-ready; it needs validation on new data, monitoring and a human approval decision.",
                           f"Reproducibility: seed {r['seed']}, versions {r['versions']}. Results can differ slightly across library versions or hardware (floating-point and thread scheduling)."]
    if r.get("search"):
        out["limitations"].append(r["search"]["note"])
    out["verification"] += [check("test_split_isolated", "passed", "Preprocessing was fitted inside the pipeline on training folds; the test split was used once, after selection and tuning."),
                            check("resource_limits", "passed", f"Ran in {res['isolation']} in {res['elapsed_s']} s (estimate {est['estimated_seconds']} s), peak RSS {res['peak_rss_mb']} MB ({res['rss_method']}); budget {state.ctx.budget.max_train_seconds} s / {state.ctx.budget.max_ram_mb} MB.")]
    meta = {"headline": "", "training": {k: r[k] for k in ("selected", "best_cv", "test", "baseline_test", "generalization", "classes", "train_rows", "test_rows")}, "resources": res, "estimate": est}
    meta["headline"] = (f"Selected {r['selected']}: held-out balanced accuracy {t['balanced_accuracy']:.3f} vs baseline {b['balanced_accuracy']:.3f}." if clf
                        else f"Selected {r['selected']}: held-out RMSE {fmt(t['rmse'])} vs baseline {fmt(b['rmse'])} (R² {t['r2']:.3f}).")
    record(out, r, inputs, state, ds, target, clf)
    out["meta"] = meta
    out["next_steps"].append(step("validation_experiment", "Validate the selected model on data collected after this dataset (or from another source) before relying on it."))
    return out


def record(out: dict, r: dict, inputs: dict, state: TaskState, ds: Any, target: str, clf: bool) -> None:
    if state.ctx.workspace is None or not state.granted("artifact_write"):
        if inputs.get("register_as"):
            out["limitations"].append("Model not registered: the host granted no artifact_write permission or workspace.")
        return
    config = {k: v for k, v in inputs.items() if k != "dataset"}
    metrics = {"test": r["test"], "baseline_test": r["baseline_test"], "cv": {k: v["cv"] for k, v in r["candidates"].items()}, "generalization": r["generalization"]}
    run_id = Tracker(state.ctx.workspace).record(inputs.get("experiment") or f"train-{target}", "supervised", config, metrics, r["versions"], ds.meta["version"], r["seed"])
    out["sources"].append({"id": run_id, "name": f"Experiment run {run_id} (tracked in the workspace)", "date": state.ctx.today.isoformat(), "url": None, "kind": "experiment_run", "limitation": "Local tracking record written by QUANTUM."})
    out["verification"].append(check("experiment_tracked", "passed", f"Run {run_id} recorded with configuration, dataset version {ds.meta['version']}, seed and library versions."))
    if inputs.get("register_as"):
        art_id = None
        if r.get("safe_artifact"):
            import json

            art = ArtifactStore(state.ctx.workspace, state.ctx.budget).put(json.dumps(r["safe_artifact"]), "json", f"{inputs['register_as']} {r['selected']}")
            art_id = art["id"]
        reg = ModelRegistry(state.ctx.workspace).register(inputs["register_as"], "classification" if clf else "regression", r["selected"], ds.meta["version"], config, metrics, r["versions"], art_id, run_id)
        out["findings"].append(finding("analysis", f"Registered {reg['name']} v{reg['version']} as a CANDIDATE (not approved, not deployed)." + (f" JSON parameters stored as {art_id}." if art_id else
                                       " No safe serialised form exists for this model family without extra libraries, so only metadata was stored; retrain from the recorded configuration to reproduce it."), [run_id]))
        out["next_steps"].append(step("action_proposal", f"Review {reg['name']} v{reg['version']} and approve or reject it explicitly (python -m quantum --approve-model {reg['name']}:{reg['version']})."))


EVALUATE = {"oneOf": [
    obj({"operation": {"const": "predictions"}, "task": enum("classification", "regression"), "y_true": arr({"type": ["number", "string", "boolean"]}, 1_000_000), "y_pred": arr({"type": ["number", "string", "boolean"]}, 1_000_000),
         "y_score": arr({"type": "number"}, 1_000_000), "labels": arr({"type": "string"}, 100)}, ["operation", "task", "y_true", "y_pred"]),
    obj({"operation": {"const": "generalization"}, "metric": {"type": "string", "minLength": 1, "maxLength": 60}, "train": {"oneOf": [{"type": "number"}, arr({"type": "number"}, 1000)]},
         "validation": {"oneOf": [{"type": "number"}, arr({"type": "number"}, 1000)]}, "test": {"type": "number"}, "higher_is_better": {"type": "boolean"}, "tolerance": {"type": "number", "minimum": 0, "maximum": 1}},
        ["operation", "metric", "train", "validation"]),
]}


def evaluate(inputs: dict, state: TaskState) -> dict:
    out = start(state)
    if inputs["operation"] == "generalization":
        g = ev.generalization(inputs["train"], inputs["validation"], inputs["metric"], inputs.get("higher_is_better"), inputs.get("test"), inputs.get("tolerance"))
        label = "warning" if g["verdict"] in {"overfitting", "possible_overfitting"} else "evaluation"
        text = (f"Training {g['metric']} {fmt(g['train_mean'])} vs validation {fmt(g['validation_mean'])} (gap {fmt(g['gap'])}, {('higher' if g['higher_is_better'] else 'lower')} is better): "
                f"{g['verdict'].replace('_', ' ')}.")
        if g["verdict"] == "overfitting":
            text += " The model fits the training data much better than unseen data: its training score says little about real-world performance. Regularise, simplify, add data or stop earlier."
        if g.get("curve_verdict"):
            text += " " + g["curve_verdict"]
        if g.get("underfitting_note"):
            text += " " + g["underfitting_note"]
        out["findings"].append(finding(label, text, ["task-input"]))
        out["calculations"].append(stat_calc("generalization_gap", g["gap"], g["metric"], "train - validation (direction-adjusted)", g, None))
        out["meta"] = {"headline": f"Generalisation: {g['verdict'].replace('_', ' ')} (gap {fmt(g['gap'])}).", "generalization": g}
        return out
    if len(inputs["y_true"]) != len(inputs["y_pred"]) or (inputs.get("y_score") and len(inputs["y_score"]) != len(inputs["y_true"])):
        raise TaskError("invalid_inputs", "y_true, y_pred and y_score must have the same length.")
    if inputs["task"] == "classification":
        proba = None
        if inputs.get("y_score"):
            s = np.asarray(inputs["y_score"], dtype=float)
            proba = np.stack([1 - s, s], axis=1)
        m = ev.classification_metrics([str(v) for v in inputs["y_true"]], [str(v) for v in inputs["y_pred"]], proba, inputs.get("labels"))
        extra = f", ROC-AUC {m['roc_auc']:.3f}, PR-AUC {m['pr_auc']:.3f}" if "roc_auc" in m else ""
        out["findings"].append(finding("evaluation", f"Supplied predictions (n {m['n']}): accuracy {m['accuracy']:.3f}, balanced accuracy {m['balanced_accuracy']:.3f}, macro F1 {m['f1_macro']:.3f}{extra}; majority-class rate {m['majority_class_rate']:.3f}.", ["task-input"]))
        out["calculations"].append(stat_calc("classification_metrics", m["balanced_accuracy"], "balanced accuracy", "scikit-learn metrics", m, None))
        out["calculations"].append(stat_calc("visualization:confusion_matrix", "confusion_matrix", "-", "counts of actual x predicted", specs.clean(specs.confusion(m, "Confusion matrix (supplied predictions)")), None))
        if m["majority_class_rate"] and m["accuracy"] <= m["majority_class_rate"] + 0.01:
            out["findings"].append(finding("warning", "Accuracy is no better than always predicting the majority class.", ["task-input"]))
    else:
        m = ev.regression_metrics(inputs["y_true"], inputs["y_pred"])
        out["findings"].append(finding("evaluation", f"Supplied predictions (n {m['n']}): RMSE {fmt(m['rmse'])}, MAE {fmt(m['mae'])}, R² {fmt(m['r2'])}, mean residual {fmt(m['residual_mean'])}.", ["task-input"]))
        out["calculations"].append(stat_calc("regression_metrics", m["rmse"], "target units", "scikit-learn metrics", m, None))
    out["limitations"].append("Metrics describe these predictions only; whether they generalise depends on how the evaluation data were chosen.")
    out["meta"] = {"headline": "Evaluated supplied predictions.", "metrics": m}
    return out


FORECAST = obj({"dataset": DATASET_REF, "time_column": COLUMN, "value_column": COLUMN, "horizon": {"type": "integer", "minimum": 1, "maximum": 365}, "season_length": {"type": "integer", "minimum": 2, "maximum": 366},
                "folds": {"type": "integer", "minimum": 1, "maximum": 10}, "aggregate": enum("mean", "sum", "last")}, ["dataset", "time_column", "value_column", "horizon"])


def forecast(inputs: dict, state: TaskState) -> dict:
    ds = state.dataset(inputs["dataset"])
    t = column(ds, inputs["time_column"], {"datetime", "integer", "numeric"})
    v = column(ds, inputs["value_column"], NUMERIC)
    series, notes = fc.prepare(ds.frame, t, v, inputs.get("aggregate", "mean"))
    season = inputs.get("season_length") or fc.season_for(notes.get("frequency"))
    res = fc.forecast(series, inputs["horizon"], season, inputs.get("folds", 3))
    out = start(state, ds)
    sid = [ds.source_id]
    bt = res["backtest"]["results"]
    out["findings"].append(finding("evaluation", f"Backtest ({res['backtest']['folds']} fold(s), {res['backtest']['scheme']}) of {', '.join(bt)}: lowest MAE {res['selected']} ({fmt(bt[res['selected']]['mae'])}) vs "
                                   f"{res['baseline']} baseline {fmt(bt[res['baseline']]['mae'])} ({res['improvement_over_baseline_mae']:+.1%} MAE improvement)" + (f"; MASE {bt[res['selected']]['mase']:.3f}" if "mase" in bt[res["selected"]] else "") + ".", sid))
    if res["improvement_over_baseline_mae"] <= 0.02:
        out["findings"].append(finding("warning", "No method beat the naive baseline by more than 2%: the series may be close to a random walk, and the naive forecast is the honest choice.", sid))
    pt, ints = res["forecast"]["point"], res["forecast"]["intervals"]
    key = "0.8" if "0.8" in ints else next(iter(ints))
    out["findings"].append(finding("forecast", f"{res['horizon']}-step forecast of '{v}' with {res['selected']}: first step {fmt(pt[0])} ({float(key):.0%} interval {fmt(ints[key]['low'][0])} to {fmt(ints[key]['high'][0])}), "
                                   f"last step {fmt(pt[-1])}. These are model extrapolations from {res['observations']} observations, not guaranteed outcomes.", sid))
    for i, (idx, p) in enumerate(zip(res["forecast"]["index"], pt, strict=True)):
        if i < 24:
            out["calculations"].append({**stat_calc(f"forecast[{idx}]", p, ds.meta["columns"][v].get("unit") or "-", f"{res['selected']} point forecast", {k: {"low": ints[k]["low"][i], "high": ints[k]["high"][i]} for k in ints}, ds), "basis": "hypothetical"})
    out["calculations"].append(stat_calc("forecast_backtest", bt[res["selected"]]["mae"], "MAE", "mean absolute error over rolling-origin folds", res["backtest"], ds))
    out["calculations"].append({**stat_calc("visualization:forecast", "forecast", "-", "observed history + forecast with intervals", specs.clean(specs.forecast_chart(res, v)), ds), "basis": "hypothetical"})
    out["limitations"] += [f"Prediction intervals: {res['interval_method']}; backtest coverage " + ", ".join(f"{float(k):.0%} -> {c:.0%}" for k, c in res["interval_backtest_coverage"].items()) + " (in-sample, optimistic).",
                           "Historical patterns do not guarantee future values; structural changes (policy, market, outages) are not in the data."]
    for k, msg in notes.items():
        if k in {"irregular_spacing"}:
            out["limitations"].append(msg)
    if notes.get("duplicate_timestamps_aggregated"):
        out["assumptions"].append(f"Duplicate timestamps aggregated by {notes['duplicate_timestamps_aggregated']['method']} ({notes['duplicate_timestamps_aggregated']['count']} rows).")
    out["verification"].append(check("time_ordered_validation", "passed", "Every backtest fold trained only on observations before its test window."))
    out["meta"] = {"headline": f"Forecast with {res['selected']} ({res['improvement_over_baseline_mae']:+.1%} MAE vs {res['baseline']}).", "forecast": res}
    return out


ANOMALY = obj({"dataset": DATASET_REF, "columns": COLUMNS, "method": enum("robust_z", "iqr", "zscore", "isolation_forest", "rolling"), "threshold": {"type": "number", "minimum": 0.5, "maximum": 20},
               "time_column": COLUMN, "window": {"type": "integer", "minimum": 3, "maximum": 365}, "contamination": {"type": "number", "minimum": 0.001, "maximum": 0.5}, "seed": SEED}, ["dataset"])


async def anomalies(inputs: dict, state: TaskState) -> dict:
    ds = state.dataset(inputs["dataset"])
    method = inputs.get("method", "robust_z")
    cols = [column(ds, c, NUMERIC) for c in inputs.get("columns", [])] or [c for c, m in ds.meta["columns"].items() if m["type"] in {"numeric", "integer"}][:20]
    out = start(state, ds)
    sid = [ds.source_id]
    total = 0
    meta: dict[str, Any] = {"by_column": {}}
    if method == "isolation_forest":
        types = {c: m["type"] for c, m in ds.meta["columns"].items()}
        payload = {"frame": ds.frame[cols].copy(), "types": types, "features": cols, "seed": int(inputs.get("seed", 0)), "contamination": inputs.get("contamination", "auto")}
        job = await run_job("quantum.ml.worker:anomaly_job", payload, state.ctx.budget, state.ctx.cancel, seconds=min(state.ctx.budget.max_train_seconds, max(5.0, state.remaining() - 1)))
        r = job["result"]
        flagged = r["flagged"]
        total = len(flagged)
        idx = ds.frame.index.to_numpy()
        top = [{"row": int(idx[i]) if isinstance(idx[i], (int, np.integer)) else str(idx[i]), "score": float(r["scores"][i]), **{c: float(ds.frame[c].iloc[i]) for c in cols[:6]}} for i in r["top"][:10] if i in set(flagged)]
        out["findings"].append(finding("anomaly", f"IsolationForest over {len(cols)} column(s) flagged {total} of {len(ds.frame)} rows ({total / len(ds.frame):.1%}; {r['threshold']}). Most unusual rows: "
                                       + "; ".join(f"row {t['row']} (score {t['score']:.3f})" for t in top[:5]) + ". Each needs investigation; none is assumed to be an error or attack.", sid))
        out["calculations"].append(stat_calc("anomalies.isolation_forest", total, "rows flagged", "IsolationForest(n_estimators=200, seeded); score = -score_samples", {"top": top, "columns": cols}, ds))
        meta["top"] = top
    else:
        for c in cols:
            if method == "rolling":
                t = column(ds, inputs["time_column"]) if inputs.get("time_column") else None
                series = ds.frame.sort_values(t)[c] if t else ds.frame[c]
                res = anom.rolling(series, inputs.get("window", 7), inputs.get("threshold", 3.5))
            else:
                res = anom.univariate(ds.frame[c], method, inputs.get("threshold"))
            flagged = res.get("flagged", [])
            meta["by_column"][c] = res
            if not flagged:
                continue
            total += len(flagged)
            items = [anom.describe(f, c, res["method"], res["baseline"], res["deviation_unit"]) for f in flagged[:5]]
            out["findings"].append(finding("anomaly", f"'{c}': {len(flagged)} unusual value(s) by {res['method']} ({res['rate']:.1%} of values); most extreme: "
                                           + "; ".join(f"row {it['observation']['row']} = {fmt(it['observation']['value'])} ({it['deviation']})" for it in items[:3])
                                           + f". Possible explanations include {items[0]['possible_explanations'][0]} or {items[0]['possible_explanations'][1]}. {items[0]['recommended_investigation']}", sid))
            out["calculations"].append(stat_calc(f"anomalies.{c}", len(flagged), "values flagged", res["deviation_unit"], {"baseline": res["baseline"], "anomalies": items}, ds))
            if res["baseline"].get("warning"):
                out["limitations"].append(f"'{c}': {res['baseline']['warning']}")
        if not total:
            out["findings"].append(finding("calculated", f"No values exceeded the {method} threshold in {len(cols)} column(s).", sid))
    out["limitations"].append("Anomalies are deviations from a statistical baseline. They are not classified as errors, fraud, attacks or failures without investigation.")
    if any(k in (state.req.query + state.req.objective).lower() for k in ("intrusion", "attack", "breach", "malware", "security")):
        out["next_steps"].append(step("delegation_suggestion", "Assess whether the flagged events indicate a security incident (defensive investigation).", "sentinel"))
    out["meta"] = {**meta, "headline": f"{total} anomalous value(s)/row(s) flagged by {method} for investigation (nothing removed).", "notes": ["isolation-forest"] if method == "isolation_forest" else ["robust-outliers"]}
    return out


CLUSTER = obj({"dataset": DATASET_REF, "features": COLUMNS, "k": {"type": "integer", "minimum": 2, "maximum": 30}, "max_k": {"type": "integer", "minimum": 2, "maximum": 15}, "seed": SEED,
               "truth_column": COLUMN}, ["dataset"])


async def cluster(inputs: dict, state: TaskState) -> dict:
    state.require("model_training", "fit clustering models")
    ds = state.dataset(inputs["dataset"])
    types = {c: m["type"] for c, m in ds.meta["columns"].items()}
    feats = [column(ds, c) for c in inputs.get("features", [])] or [c for c, t in types.items() if t in {"numeric", "integer", "binary", "categorical", "boolean"} and c != inputs.get("truth_column")][:50]
    num, cat, _ = split_features(types, feats)
    if not num and not cat:
        raise TaskError("no_usable_features", "No numeric or categorical features to cluster.")
    est = budgets.estimate_training(len(ds.frame), len(num) + len(cat) * 5, ["kmeans", "pca"], 1, (inputs.get("max_k", 8)) * 10)
    problems = budgets.violations(state.ctx.budget, rows=len(ds.frame), columns=len(feats), estimate=est)
    if problems:
        raise TaskError("resource_budget", "Declined before starting: " + "; ".join(problems) + ".", Status.BLOCKED)
    truth = ds.frame[column(ds, inputs["truth_column"])].astype(str).tolist() if inputs.get("truth_column") else None
    frame = ds.frame[feats].dropna(subset=num) if num else ds.frame[feats]
    payload = {"frame": frame.copy(), "types": types, "features": feats, "seed": int(inputs.get("seed", 0)), "k": inputs.get("k"), "max_k": inputs.get("max_k", 8),
               "truth": [truth[i] for i in range(len(truth)) if ds.frame.index[i] in frame.index] if truth else None}
    job = await run_job("quantum.ml.worker:clustering_job", payload, state.ctx.budget, state.ctx.cancel, seconds=min(state.ctx.budget.max_train_seconds, max(5.0, state.remaining() - 1)))
    r = job["result"]
    out = start(state, ds)
    sid = [ds.source_id]
    m = r["metrics"]
    out["findings"].append(finding("evaluation", f"K-means on {r['rows']} rows ({len(feats)} features, standardised, PCA keeping {r['pca']['components_kept']} components = {r['pca']['cumulative'][-1]:.1%} of variance): "
                                   f"selected k = {r['selected_k']} by {r['selection_rule']} (silhouette {m.get('silhouette', float('nan')):.3f}, Davies-Bouldin {m.get('davies_bouldin', float('nan')):.3f}). Cluster sizes {m['sizes']}.", sid))
    sil = m.get("silhouette") or 0
    ref = r.get("null_reference_silhouette")
    if ref is not None and sil - ref < 0.05:
        out["findings"].append(finding("warning", f"Silhouette {sil:.3f} is no better than for k-means on structureless uniform data of the same shape ({ref:.3f}): no substantial cluster structure; "
                                       "these clusters are likely arbitrary partitions of continuous data.", sid))
    elif sil < 0.25:
        out["findings"].append(finding("warning", f"Silhouette {sil:.3f} < 0.25: no substantial cluster structure (Kaufman and Rousseeuw).", sid))
    elif sil <= 0.5:
        out["findings"].append(finding("warning", f"Silhouette {sil:.3f} (0.26-0.50): weak structure that could be artificial; validate the clusters on new data before relying on them.", sid))
    if "adjusted_rand_index" in m:
        out["findings"].append(finding("evaluation", f"Agreement with the supplied labels: adjusted Rand index {m['adjusted_rand_index']:.3f}, NMI {m['normalized_mutual_information']:.3f}.", sid))
    out["calculations"] += [stat_calc("clustering.k_search", r["selected_k"], "clusters", "silhouette over k", {"k_search": r["k_search"]}, ds),
                            stat_calc("clustering.profiles", len(r["cluster_profiles"]), "clusters", "feature means per cluster", r["cluster_profiles"], ds)]
    out["limitations"].append("Clusters are descriptive groupings that depend on scaling, feature choice and k; they are not natural kinds and should not be used to profile individuals.")
    out["meta"] = {"headline": f"K-means selected k = {r['selected_k']} (silhouette {sil:.3f}; uniform-data reference {ref:.3f}).", "clustering": {k: r[k] for k in ("selected_k", "metrics", "k_search", "null_reference_silhouette")}}
    return out
