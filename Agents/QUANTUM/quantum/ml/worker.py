"""Compute-heavy jobs. Run inside the watched child process (runtime/sandbox.py) by default.

supervised_job protocol (reports/EXPERIMENTAL_METHODOLOGY.md):
 1. drop rows without a target; 2. split once into train / held-out test (stratified, group-
 aware or time-ordered); 3. cross-validate the baseline and each candidate on the training
 split only; 4. optional bounded randomized search, also on the training split; 5. select by
 the one-standard-error rule (simplest model within 1 SE of the best CV score); 6. refit the
 selected model and the baseline on the full training split; 7. evaluate both on the test
 split exactly once; 8. diagnostics: train-vs-CV gap, permutation importance on the test
 split, failure examples, per-segment errors, calibration. The test split never influences
 selection or tuning.
"""

import time
import warnings
from typing import Any

import numpy as np
import pandas as pd

from .evaluation import classification_metrics, clustering_metrics, generalization, regression_metrics
from .pipeline import COMPLEXITY, SEARCH_SPACES, build_model, preprocessor, split_features

PRIMARY = {True: ("balanced_accuracy", True), False: ("neg_root_mean_squared_error", True)}


class JobError(Exception):
    def __init__(self, code: str, message: str, status: str = "needs_clarification"):
        super().__init__(message)
        self.code, self.status = code, status


def class_labels(s: pd.Series) -> pd.Series:
    """String class labels; whole-number numeric labels render as '1', not '1.0'."""
    if pd.api.types.is_numeric_dtype(s.dtype) and not pd.api.types.is_bool_dtype(s.dtype):
        return s.astype(float).map(lambda v: str(int(v)) if float(v).is_integer() else str(v))
    return s.astype(str)


def _versions() -> dict:
    import sys

    import scipy
    import sklearn

    return {"python": sys.version.split()[0], "numpy": np.__version__, "pandas": pd.__version__, "scipy": scipy.__version__, "scikit-learn": sklearn.__version__}


def _split(df: pd.DataFrame, y: pd.Series, p: dict) -> tuple[np.ndarray, np.ndarray, str]:
    from sklearn.model_selection import GroupShuffleSplit, train_test_split

    idx = np.arange(len(df))
    test_size = p["test_size"]
    if p["split"] == "time":
        order = np.argsort(df[p["time_column"]].to_numpy(), kind="stable")
        cut = int(round(len(df) * (1 - test_size)))
        return order[:cut], order[cut:], f"time-ordered: earliest {cut} rows train, latest {len(df) - cut} rows test"
    if p["split"] == "group":
        gss = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=p["seed"])
        tr, te = next(gss.split(idx, groups=df[p["group_column"]].astype(str)))
        return tr, te, f"group-aware: no '{p['group_column']}' value appears in both train and test"
    strat = None
    if p["classification"]:
        counts = y.value_counts()
        if counts.min() >= 2 and int(len(y) * test_size) >= len(counts):
            strat = y
    tr, te = train_test_split(idx, test_size=test_size, random_state=p["seed"], stratify=strat)
    return tr, te, ("stratified random" if strat is not None else "random") + f" split, test fraction {test_size}"


def _cv(p: dict, y_train: pd.Series, groups: pd.Series | None, n_train: int) -> tuple[Any, str]:
    from sklearn.model_selection import GroupKFold, KFold, StratifiedKFold, TimeSeriesSplit

    folds = p["folds"]
    if p["split"] == "time":
        return TimeSeriesSplit(n_splits=folds), f"TimeSeriesSplit({folds}) on the time-ordered training rows"
    if p["split"] == "group":
        n_groups = groups.nunique()
        k = min(folds, n_groups)
        return GroupKFold(n_splits=k), f"GroupKFold({k})"
    if p["classification"]:
        k = min(folds, int(y_train.value_counts().min()))
        if k >= 2:
            return StratifiedKFold(k, shuffle=True, random_state=p["seed"]), f"StratifiedKFold({k}, shuffled, seed {p['seed']})"
    k = min(folds, n_train)
    return KFold(k, shuffle=True, random_state=p["seed"]), f"KFold({k}, shuffled, seed {p['seed']})"


def _scorers(classification: bool, binary: bool) -> dict:
    if classification:
        s = {"balanced_accuracy": "balanced_accuracy", "accuracy": "accuracy", "f1_macro": "f1_macro"}
        if binary:
            s["roc_auc"] = "roc_auc"
        return s
    return {"neg_root_mean_squared_error": "neg_root_mean_squared_error", "neg_mean_absolute_error": "neg_mean_absolute_error", "r2": "r2"}


def supervised_job(p: dict) -> dict:
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        out = _supervised(p)
    out["library_warnings"] = _summarise_warnings(caught)
    return out


def _summarise_warnings(caught: list) -> list[dict]:
    counts: dict[tuple[str, str], int] = {}
    for w in caught:
        key = (w.category.__name__, str(w.message).splitlines()[0][:200] if str(w.message) else "")
        counts[key] = counts.get(key, 0) + 1
    return [{"category": k[0], "message": k[1], "count": n} for k, n in sorted(counts.items(), key=lambda kv: -kv[1])[:10]]


def _supervised(p: dict) -> dict:
    from sklearn.model_selection import RandomizedSearchCV, cross_validate

    started = time.monotonic()
    budget_s = float(p.get("time_budget_s", 120)) * 0.9
    df: pd.DataFrame = p["frame"]
    target, features, types, clf = p["target"], p["features"], p["types"], p["classification"]
    df = df[df[target].notna()].reset_index(drop=True)
    dropped_target = int(len(p["frame"]) - len(df))
    if len(df) < 20:
        raise JobError("insufficient_data", f"Only {len(df)} labelled rows; at least 20 are needed for a train/test evaluation.")
    y = class_labels(df[target]) if clf else df[target].astype(float)
    if clf and y.nunique() < 2:
        raise JobError("insufficient_data", "The target has a single class; nothing to learn.")
    binary = clf and y.nunique() == 2
    classes = sorted(y.unique().tolist()) if clf else None
    if binary and p.get("positive_label") is not None and str(p["positive_label"]) in classes:
        classes = [c for c in classes if c != str(p["positive_label"])] + [str(p["positive_label"])]
    tr, te, split_desc = _split(df, y, p)
    X_train, X_test = df.iloc[tr][features], df.iloc[te][features]
    y_train, y_test = y.iloc[tr], y.iloc[te]
    groups = df.iloc[tr][p["group_column"]].astype(str) if p["split"] == "group" else None
    cv, cv_desc = _cv(p, y_train, groups, len(tr))
    scorers = _scorers(clf, binary)
    primary = "balanced_accuracy" if clf else "neg_root_mean_squared_error"
    results: dict[str, dict] = {}
    skipped: list[dict] = []
    for name in ["dummy", *p["candidates"]]:
        if time.monotonic() - started > budget_s:
            skipped.append({"model": name, "reason": "time budget reached before this candidate started"})
            continue
        t0 = time.monotonic()
        pipe = preprocessor(types, features, build_model(name, clf, p["seed"], p["n_jobs"]), name)
        try:
            cvr = cross_validate(pipe, X_train, y_train, cv=cv, groups=groups, scoring=scorers, return_train_score=True, error_score="raise")
        except (ValueError, np.linalg.LinAlgError) as exc:
            skipped.append({"model": name, "reason": f"failed: {str(exc)[:160]}"})
            continue
        entry = {"fit_seconds": round(time.monotonic() - t0, 3), "cv": {}, "complexity": COMPLEXITY[name]}
        for metric in scorers:
            val, trn = cvr[f"test_{metric}"], cvr[f"train_{metric}"]
            sign = -1 if metric.startswith("neg_") else 1
            label = metric.removeprefix("neg_")
            entry["cv"][label] = {"mean": float(sign * val.mean()), "std": float(val.std(ddof=1)) if len(val) > 1 else 0.0, "train_mean": float(sign * trn.mean()), "folds": (sign * val).tolist()}
        results[name] = entry
    if not results or set(results) == {"dummy"} and p["candidates"]:
        raise JobError("training_failed", "No candidate model completed cross-validation. " + "; ".join(f"{s['model']}: {s['reason']}" for s in skipped[:4]), "partial")
    search = None
    if p.get("search_iterations") and time.monotonic() - started < budget_s:
        family = p.get("search_model") or max((n for n in results if n != "dummy"), key=lambda n: _score(results[n], clf), default=None)
        key = "svm_classifier" if family == "svm" and clf else family
        if key in SEARCH_SPACES:
            space = SEARCH_SPACES[key]
            n_iter = min(int(p["search_iterations"]), int(np.prod([len(v) for v in space.values()])))
            rs = RandomizedSearchCV(preprocessor(types, features, build_model(family, clf, p["seed"], p["n_jobs"]), family), space, n_iter=n_iter, cv=cv,
                                    scoring=scorers[primary], random_state=p["seed"], error_score=np.nan)
            t0 = time.monotonic()
            rs.fit(X_train, y_train, groups=groups) if groups is not None else rs.fit(X_train, y_train)
            sign = -1 if primary.startswith("neg_") else 1
            best_i = int(rs.best_index_)
            std = float(rs.cv_results_["std_test_score"][best_i])
            name = f"{family}_tuned"
            results[name] = {"fit_seconds": round(time.monotonic() - t0, 3), "complexity": COMPLEXITY[family] + 0.5, "params": {k.removeprefix("model__").removeprefix("estimator__"): v for k, v in rs.best_params_.items()},
                             "cv": {primary.removeprefix("neg_"): {"mean": float(sign * rs.best_score_), "std": std, "train_mean": None, "folds": None}}}
            search = {"model": family, "iterations": n_iter, "space": {k.removeprefix("model__").removeprefix("estimator__"): v for k, v in space.items()}, "best_params": results[name]["params"],
                      "note": "Randomized search on the training split's CV folds only; the test split was not used. The best-of-n CV score is optimistically biased."}
    # Selection: one-standard-error rule over non-baseline candidates.
    pool = {n: r for n, r in results.items() if n != "dummy"}
    best = max(pool, key=lambda n: _score(pool[n], clf))
    best_mean, best_se = _score(pool[best], clf), _se(pool[best], clf)
    within = [n for n in pool if _score(pool[n], clf) >= best_mean - best_se]
    selected = min(within, key=lambda n: (pool[n]["complexity"], -_score(pool[n], clf)))
    # Refit selected and baseline on the full training split; evaluate once on test.
    family = selected.removesuffix("_tuned")
    params = {k: v for k, v in pool[selected].get("params", {}).items()}
    final = preprocessor(types, features, build_model(family, clf, p["seed"], p["n_jobs"], params=params), family)
    final.fit(X_train, y_train)
    base = preprocessor(types, features, build_model("dummy", clf, p["seed"]), "dummy").fit(X_train, y_train)
    out: dict[str, Any] = {"rows_used": len(df), "rows_dropped_missing_target": dropped_target, "train_rows": len(tr), "test_rows": len(te), "split": split_desc, "cv": cv_desc,
                           "classification": clf, "classes": classes, "candidates": results, "skipped": skipped, "search": search, "best_cv": best, "selected": selected,
                           "selection_rule": f"one-standard-error rule: best CV {primary.removeprefix('neg_')} {best_mean:.4f} (SE {best_se:.4f}); simplest model within one SE selected",
                           "selected_params": params, "versions": _versions(), "seed": p["seed"]}
    num, cat, excluded = split_features(types, features)
    out["features"] = {"numeric": num, "categorical": cat, "excluded_unsupported_type": excluded}
    if clf:
        pred = final.predict(X_test).astype(str)
        proba = _proba(final, X_test, classes)
        out["test"] = classification_metrics(y_test, pred, proba, classes)
        out["baseline_test"] = classification_metrics(y_test, base.predict(X_test).astype(str), _proba(base, X_test, classes), classes)
        train_pred = final.predict(X_train).astype(str)
        out["train_fit"] = classification_metrics(y_train, train_pred, None, classes)
        out["generalization"] = generalization(out["train_fit"]["balanced_accuracy"], results[selected]["cv"]["balanced_accuracy"]["mean"], "balanced_accuracy", True, out["test"]["balanced_accuracy"])
        wrong = np.where(pred != y_test.to_numpy())[0][:10]
        out["failure_examples"] = [{"row": int(te[i]), "true": y_test.iloc[i], "predicted": pred[i], "confidence": (float(proba[i].max()) if proba is not None else None)} for i in wrong]
    else:
        pred = final.predict(X_test)
        out["test"] = regression_metrics(y_test, pred)
        out["baseline_test"] = regression_metrics(y_test, base.predict(X_test))
        out["train_fit"] = regression_metrics(y_train, final.predict(X_train))
        out["generalization"] = generalization(out["train_fit"]["rmse"], results[selected]["cv"]["root_mean_squared_error"]["mean"], "rmse", False, out["test"]["rmse"])
        worst = np.argsort(-np.abs(pred - y_test.to_numpy()))[:10]
        out["failure_examples"] = [{"row": int(te[i]), "true": float(y_test.iloc[i]), "predicted": float(pred[i]), "abs_error": float(abs(pred[i] - y_test.iloc[i]))} for i in worst]
        out["residuals"] = {"predicted": pred[:500].tolist(), "residual": (pred - y_test.to_numpy())[:500].tolist()}
    out["segments"] = _segments(X_test, y_test, pred, cat, clf)
    out["interpretation"] = _interpret(final, family, X_test, y_test, features, num, clf, p, started, budget_s)
    out["safe_artifact"] = _linear_artifact(final, family, classes) if family in {"linear_regression", "ridge", "logistic_regression"} else None
    out["elapsed_s"] = round(time.monotonic() - started, 3)
    return out


def _score(entry: dict, clf: bool) -> float:
    cv = entry["cv"]
    return cv["balanced_accuracy"]["mean"] if clf else -cv["root_mean_squared_error"]["mean"]


def _se(entry: dict, clf: bool) -> float:
    cv = entry["cv"]["balanced_accuracy" if clf else "root_mean_squared_error"]
    folds = cv.get("folds") or []
    return float(cv["std"] / np.sqrt(len(folds))) if len(folds) > 1 else float(cv["std"] or 0)


def _proba(model: Any, X: pd.DataFrame, classes: list | None) -> np.ndarray | None:
    if not hasattr(model, "predict_proba"):
        return None
    try:
        raw = model.predict_proba(X)
    except (AttributeError, ValueError):
        return None
    order = [str(c) for c in model.classes_]
    return np.stack([raw[:, order.index(c)] if c in order else np.zeros(len(X)) for c in classes], axis=1)


def _segments(X: pd.DataFrame, y: pd.Series, pred: np.ndarray, cat: list[str], clf: bool) -> list[dict]:
    out = []
    for c in cat[:3]:
        groups = X[c].astype("string").fillna("<missing>")
        for g in groups.value_counts().index[:8]:
            mask = (groups == g).to_numpy()
            if mask.sum() < 5:
                continue
            if clf:
                out.append({"feature": c, "value": str(g), "n": int(mask.sum()), "accuracy": float((pred[mask] == y.to_numpy()[mask]).mean())})
            else:
                out.append({"feature": c, "value": str(g), "n": int(mask.sum()), "mae": float(np.abs(pred[mask] - y.to_numpy()[mask]).mean())})
    return out


def _interpret(model: Any, family: str, X: pd.DataFrame, y: pd.Series, features: list[str], num: list[str], clf: bool, p: dict, started: float, budget_s: float) -> dict:
    from sklearn.inspection import partial_dependence, permutation_importance

    out: dict[str, Any] = {}
    if time.monotonic() - started < budget_s:
        sample = X if len(X) <= 3000 else X.sample(3000, random_state=p["seed"])
        ys = y.loc[sample.index]
        imp = permutation_importance(model, sample, ys, n_repeats=5, random_state=p["seed"], scoring="balanced_accuracy" if clf else "neg_root_mean_squared_error")
        order = np.argsort(-imp.importances_mean)
        out["permutation_importance"] = [{"feature": features[i], "mean_drop": float(imp.importances_mean[i]), "std": float(imp.importances_std[i])} for i in order[:20]]
        out["permutation_note"] = "Drop in held-out score when the feature is shuffled (5 repeats). Measures reliance of this model, not causal effect; correlated features share importance."
    est = model.named_steps["model"]
    names = model.named_steps["prep"].get_feature_names_out().tolist()
    if family in {"linear_regression", "ridge", "logistic_regression"}:
        coef = np.atleast_2d(est.coef_)
        rows = coef[0] if coef.shape[0] == 1 else np.abs(coef).mean(axis=0)
        order = np.argsort(-np.abs(rows))[:20]
        out["coefficients"] = [{"feature": names[i], "coefficient": float(rows[i])} for i in order]
        out["coefficient_note"] = "Coefficients on standardised numeric inputs and one-hot categories" + (" (log-odds of the positive class)" if clf and coef.shape[0] == 1 else "") + "; associations conditional on the other inputs, not causal effects."
    elif hasattr(est, "feature_importances_"):
        fi = est.feature_importances_
        order = np.argsort(-fi)[:20]
        out["impurity_importance"] = [{"feature": names[i], "importance": float(fi[i])} for i in order]
        out["impurity_note"] = "Impurity-based importance is computed on training data and is biased toward high-cardinality features; prefer permutation importance."
    top_num = [d["feature"] for d in out.get("permutation_importance", []) if d["feature"] in num][:2]
    pdp = []
    for f in top_num:
        if time.monotonic() - started > budget_s:
            break
        try:
            res = partial_dependence(model, X.iloc[:2000], [f], grid_resolution=10, kind="average")
            avg = res["average"]
            pdp.append({"feature": f, "grid": res["grid_values"][0].tolist(), "average_prediction": (avg[-1] if avg.ndim > 1 else avg).tolist()})
        except (ValueError, IndexError):
            continue
    if pdp:
        out["partial_dependence"] = pdp
        out["partial_dependence_note"] = "Average model output as one feature varies with the others held at their observed values; unreliable where features are strongly correlated."
    return out


def _linear_artifact(model: Any, family: str, classes: list | None) -> dict:
    """JSON-only description sufficient to recompute predictions without unpickling anything."""
    prep = model.named_steps["prep"]
    est = model.named_steps["model"]
    spec: dict[str, Any] = {"family": family, "format": "quantum-linear-json-v1", "feature_names": prep.get_feature_names_out().tolist(),
                            "coef": np.atleast_2d(est.coef_).tolist(), "intercept": np.atleast_1d(est.intercept_).tolist(), "classes": classes, "transformers": {}}
    for name, pipe, cols in prep.transformers_:
        if name == "num":
            imp = pipe.named_steps["impute"]
            spec["transformers"]["num"] = {"columns": list(cols), "median": imp.statistics_.tolist(), "indicator_features": imp.indicator_.features_.tolist() if imp.indicator_ is not None else []}
            if "scale" in pipe.named_steps:
                sc = pipe.named_steps["scale"]
                spec["transformers"]["num"]["scale_mean"] = sc.mean_.tolist()
                spec["transformers"]["num"]["scale_std"] = sc.scale_.tolist()
        elif name == "cat":
            enc = pipe.named_steps["onehot"]
            spec["transformers"]["cat"] = {"columns": list(cols), "categories": [list(map(str, c)) for c in enc.categories_],
                                           "infrequent": [list(map(str, c)) if c is not None else [] for c in (enc.infrequent_categories_ or [None] * len(cols))]}
    return spec


def clustering_job(p: dict) -> dict:
    from sklearn.cluster import KMeans
    from sklearn.decomposition import PCA
    df: pd.DataFrame = p["frame"]
    types, features = p["types"], p["features"]
    prep = preprocessor(types, features, PCA(n_components=0.95, random_state=p["seed"]), "pca")  # scaling forced below
    from sklearn.preprocessing import StandardScaler

    prep.steps.insert(1, ("scale_all", StandardScaler()))
    data = df[features]
    Z = prep.fit_transform(data)
    pca = prep.named_steps["model"]
    out: dict[str, Any] = {"rows": len(df), "features": features, "pca": {"components_kept": int(pca.n_components_), "explained_variance_ratio": pca.explained_variance_ratio_.tolist(),
                                                                          "cumulative": np.cumsum(pca.explained_variance_ratio_).tolist()}}
    ks = list(range(2, min(p.get("max_k", 8), len(df) - 1) + 1)) if not p.get("k") else [int(p["k"])]
    scores = []
    best = None
    for k in ks:
        km = KMeans(n_clusters=k, n_init=10, random_state=p["seed"]).fit(Z)
        m = clustering_metrics(Z, km.labels_, p.get("truth"))
        scores.append({"k": k, "inertia": float(km.inertia_), **{key: m.get(key) for key in ("silhouette", "davies_bouldin", "calinski_harabasz", "adjusted_rand_index")}})
        if best is None or (m.get("silhouette") or -1) > (best[1].get("silhouette") or -1):
            best = (k, m, km.labels_)
    k, metrics, labels = best
    # Null reference: the same k on uniform data spanning the same box. Real structure should beat it clearly.
    from sklearn.metrics import silhouette_score

    rng = np.random.default_rng(p["seed"])
    ref = rng.uniform(Z.min(axis=0), Z.max(axis=0), size=Z.shape)
    ref_labels = KMeans(n_clusters=k, n_init=10, random_state=p["seed"]).fit_predict(ref)
    out["null_reference_silhouette"] = float(silhouette_score(ref, ref_labels, sample_size=min(len(ref), 5000), random_state=0))
    out["k_search"] = scores
    out["selected_k"] = k
    out["metrics"] = metrics
    out["selection_rule"] = "highest silhouette score" if len(ks) > 1 else "k supplied"
    num = [f for f in features if types.get(f) in {"numeric", "integer", "binary"}]
    prof = df[num].assign(_cluster=labels).groupby("_cluster").mean(numeric_only=True)
    out["cluster_profiles"] = {str(c): {f: float(v) for f, v in row.items()} for c, row in prof.iterrows()}
    out["projection"] = {"pc1": Z[:500, 0].tolist(), "pc2": (Z[:500, 1] if Z.shape[1] > 1 else np.zeros(min(500, len(Z)))).tolist(), "cluster": labels[:500].tolist()}
    out["versions"] = _versions()
    return out


def anomaly_job(p: dict) -> dict:
    from sklearn.ensemble import IsolationForest

    df: pd.DataFrame = p["frame"]
    pipe = preprocessor(p["types"], p["features"], IsolationForest(n_estimators=200, contamination=p.get("contamination", "auto"), random_state=p["seed"]), "isolation_forest")
    pipe.fit(df[p["features"]])
    score = -pipe.score_samples(df[p["features"]])  # higher = more anomalous
    flag = pipe.predict(df[p["features"]]) == -1
    order = np.argsort(-score)
    return {"scores": score.tolist(), "flagged": np.where(flag)[0].tolist(), "top": order[:50].tolist(), "threshold": "IsolationForest contamination=" + str(p.get("contamination", "auto")), "versions": _versions()}
