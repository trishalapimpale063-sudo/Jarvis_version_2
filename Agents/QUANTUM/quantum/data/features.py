"""Controlled feature engineering and feature analysis.

Analysis flags leakage, duplicates, near-constant and sparse features, identifiers,
high-cardinality categories, sensitive attributes and features that may be unavailable at
prediction time, and ranks features by mutual information with the target (seeded).
Engineering creates a small, declared set of features (date parts, explicit interactions,
lags, text length) with provenance; ``evaluate_added`` measures whether they improve
cross-validated performance instead of assuming they do.
"""

import numpy as np
import pandas as pd

from ..schemas import TaskError
from ..state import Dataset
from .ingestion import infer_column
from .quality import LEAK_NAMES, pii_checks, target_checks

MAX_NEW_FEATURES = 40


def is_classification(ds: Dataset, target: str) -> bool:
    m = ds.meta["columns"][target]
    y = ds.frame[target].dropna()
    return m["type"] in {"categorical", "boolean", "binary"} or (m["type"] == "integer" and y.nunique() <= 10)


def analyze(ds: Dataset, target: str | None, features: list[str] | None, unavailable: list[str] | None, seed: int = 0) -> dict:
    df, cols = ds.frame, ds.meta["columns"]
    feats = [c for c in (features or df.columns) if c != target]
    flags: dict[str, list[str]] = {c: [] for c in feats}
    for c in feats:
        m = cols[c]
        s = df[c]
        if m["type"] == "identifier":
            flags[c].append("identifier: unique per row, carries no generalisable signal")
        if m["type"] == "empty":
            flags[c].append("empty")
        nun = s.nunique(dropna=True)
        if nun <= 1:
            flags[c].append("constant")
        elif s.value_counts(normalize=True, dropna=True).iloc[0] >= 0.99:
            flags[c].append("near-constant (one value >= 99%)")
        miss = s.isna().mean()
        if miss > 0.5:
            flags[c].append(f"sparse: {miss:.0%} missing")
        if m["type"] in {"numeric", "integer"} and (s.fillna(0) == 0).mean() > 0.95:
            flags[c].append("sparse: > 95% zeros")
        if m["type"] in {"categorical", "text"} and nun > max(50, 0.5 * len(df)):
            flags[c].append(f"high cardinality: {nun} distinct values")
        if c in (unavailable or []):
            flags[c].append("declared unavailable at prediction time")
        elif LEAK_NAMES.search(c):
            flags[c].append("name suggests post-outcome information; confirm availability at prediction time")
    for i in pii_checks(Dataset(ds.ref, df[feats], {**ds.meta, "columns": {c: cols[c] for c in feats}})):
        for c in i["columns"]:
            if c in flags:
                flags[c].append(f"sensitive: {i['detail']}")
    leakage = []
    if target:
        for i in target_checks(ds, target):
            if i["check"] == "target_leakage" and i["columns"][0] in flags:
                flags[i["columns"][0]].append("LEAKAGE RISK: " + i["detail"])
                leakage.append(i["columns"][0])
    seen: dict[str, str] = {}
    for c in feats:
        try:
            key = str(pd.util.hash_pandas_object(df[c], index=False).sum())
        except TypeError:
            continue
        if key in seen and df[c].equals(df[seen[key]]):
            flags[c].append(f"duplicate of '{seen[key]}'")
        seen.setdefault(key, c)
    ranking = mutual_information(ds, target, [c for c in feats if not any(f.startswith(("identifier", "constant", "empty")) for f in flags[c])], seed) if target else []
    drop = {c: f for c, f in flags.items() if any(x.startswith(("identifier", "constant", "LEAKAGE", "declared unavailable", "duplicate", "empty")) for x in f)}
    return {"flags": {c: f for c, f in flags.items() if f}, "recommended_exclusions": drop, "leakage": leakage, "mutual_information": ranking, "features_considered": len(feats)}


def mutual_information(ds: Dataset, target: str, feats: list[str], seed: int = 0, max_rows: int = 20000) -> list[dict]:
    from sklearn.feature_selection import mutual_info_classif, mutual_info_regression

    df = ds.frame
    use = [c for c in feats if ds.meta["columns"][c]["type"] in {"numeric", "integer", "binary", "boolean", "categorical"}][:200]
    data = df[[*use, target]].dropna(subset=[target])
    if len(data) > max_rows:
        data = data.sample(max_rows, random_state=seed)
    if len(data) < 10 or not use:
        return []
    X = pd.DataFrame(index=data.index)
    discrete = []
    for c in use:
        if ds.meta["columns"][c]["type"] in {"categorical", "boolean"}:
            X[c] = data[c].astype("string").fillna("<NA>").astype("category").cat.codes
            discrete.append(True)
        else:
            X[c] = data[c].astype(float).fillna(data[c].astype(float).median())
            discrete.append(False)
    if is_classification(ds, target):
        y = data[target].astype("string").fillna("<NA>")
        mi = mutual_info_classif(X, y, discrete_features=discrete, random_state=seed)
    else:
        mi = mutual_info_regression(X, data[target].astype(float), discrete_features=discrete, random_state=seed)
    order = np.argsort(-mi)
    return [{"feature": use[i], "mutual_information_nats": float(mi[i])} for i in order]


def engineer(ds: Dataset, spec: dict, output_ref: str) -> tuple[Dataset, list[dict]]:
    """Create declared features on a copy. Returns (derived dataset, provenance log)."""
    df = ds.frame.copy()
    cols = {k: dict(v) for k, v in ds.meta["columns"].items()}
    log: list[dict] = []

    def add(name: str, values: pd.Series, how: str, sources: list[str]) -> None:
        if name in df.columns:
            raise TaskError("invalid_inputs", f"Feature name '{name}' already exists.")
        df[name] = values
        _, cols[name] = infer_column(values)
        cols[name]["derived_from"] = sources
        log.append({"feature": name, "method": how, "sources": sources})

    for c in spec.get("date_parts", []):
        if c not in df.columns or cols[c]["type"] != "datetime":
            raise TaskError("invalid_inputs", f"date_parts needs a datetime column; '{c}' is not one.")
        s = df[c]
        for part in ("year", "month", "dayofweek"):
            add(f"{c}_{part}", getattr(s.dt, part).astype("float64"), f"{part} of {c}", [c])
        if (s.dt.hour.fillna(0) != 0).any():
            add(f"{c}_hour", s.dt.hour.astype("float64"), f"hour of {c}", [c])
    for pair in spec.get("interactions", []):
        a, b = pair
        for c in pair:
            if c not in df.columns or not pd.api.types.is_numeric_dtype(df[c].dtype):
                raise TaskError("invalid_inputs", f"Interaction needs numeric columns; '{c}' is not numeric.")
        add(f"{a}_x_{b}", df[a].astype(float) * df[b].astype(float), f"product {a} * {b}", [a, b])
    if spec.get("lags"):
        time_col, value, lags = spec["lags"]["time_column"], spec["lags"]["column"], spec["lags"]["lags"]
        if time_col not in df.columns or value not in df.columns:
            raise TaskError("unknown_column", "lags.time_column and lags.column must exist.")
        order = df[time_col].sort_values(kind="stable").index
        for k in lags:
            lagged = df.loc[order, value].shift(int(k)).reindex(df.index)
            add(f"{value}_lag{k}", lagged.astype(float), f"value of {value} {k} step(s) earlier in {time_col} order", [value, time_col])
    for c in spec.get("text_length", []):
        if c not in df.columns:
            raise TaskError("unknown_column", f"Unknown column '{c}'.")
        text = df[c].astype("string")
        add(f"{c}_chars", text.str.len().astype("float64"), f"character count of {c}", [c])
        add(f"{c}_words", text.str.split().str.len().astype("float64"), f"word count of {c}", [c])
    if len(log) > MAX_NEW_FEATURES:
        raise TaskError("resource_budget", f"{len(log)} new features exceed the limit of {MAX_NEW_FEATURES}; add features deliberately, not exhaustively.")
    meta = {**ds.meta, "name": f"{ds.meta['name']} (+{len(log)} engineered)", "columns": cols, "n_columns": df.shape[1], "derived_from": ds.meta["version"],
            "transformations": [*ds.meta.get("transformations", []), *({"step": "feature_engineering", **e} for e in log)]}
    return Dataset(output_ref, df, meta), log


def evaluate_added(ds: Dataset, target: str, base: list[str], added: list[str], seed: int = 0, folds: int = 5, max_rows: int = 20000) -> dict:
    """Cross-validated score with and without the added features, same folds and model."""
    from sklearn.model_selection import KFold, StratifiedKFold, cross_val_score

    from ..ml.pipeline import build_model, preprocessor

    data = ds.frame.dropna(subset=[target])
    if len(data) > max_rows:
        data = data.sample(max_rows, random_state=seed)
    clf = is_classification(ds, target)
    y = data[target].astype("string") if clf else data[target].astype(float)
    if clf and y.value_counts().min() < folds:
        folds = max(2, int(y.value_counts().min()))
    cv = StratifiedKFold(folds, shuffle=True, random_state=seed) if clf else KFold(folds, shuffle=True, random_state=seed)
    scoring = "balanced_accuracy" if clf else "neg_root_mean_squared_error"
    out = {}
    for label, feats in (("without", base), ("with", [*base, *added])):
        model = build_model("random_forest", clf, seed, n_jobs=1, small=True)
        pipe = preprocessor(ds, feats, model)
        scores = cross_val_score(pipe, data[feats], y, cv=cv, scoring=scoring)
        if not clf:
            scores = -scores
        out[label] = {"mean": float(scores.mean()), "std": float(scores.std(ddof=1)), "folds": scores.tolist()}
    diff = np.array(out["with"]["folds"]) - np.array(out["without"]["folds"])
    better = diff.mean() > 0 if clf else diff.mean() < 0
    out["metric"] = "balanced_accuracy (higher is better)" if clf else "RMSE (lower is better)"
    out["mean_difference"] = float(diff.mean())
    out["difference_std"] = float(diff.std(ddof=1))
    out["improves"] = bool(better and abs(diff.mean()) > diff.std(ddof=1) / np.sqrt(len(diff)))
    return out
