"""Data and model drift against a documented baseline (both datasets supplied by the host).

Numeric features: population stability index (PSI, 10 quantile bins from the baseline;
< 0.1 stable, 0.1-0.25 moderate, > 0.25 major) and the two-sample Kolmogorov-Smirnov test.
Categorical features: PSI over categories and a chi-square test. Also: missing-rate changes,
new / vanished categories, and (when labels and predictions exist) performance change.
Drift is a reason to investigate, not an automatic reason to retrain.
"""

import numpy as np
import pandas as pd
from scipy import stats

EPS = 1e-6


def _psi(expected: np.ndarray, actual: np.ndarray) -> float:
    e = np.clip(expected, EPS, None)
    a = np.clip(actual, EPS, None)
    return float(np.sum((a - e) * np.log(a / e)))


def psi_label(v: float) -> str:
    return "stable" if v < 0.1 else "moderate shift" if v < 0.25 else "major shift"


def numeric(base: pd.Series, cur: pd.Series) -> dict:
    b, c = base.dropna().astype(float).to_numpy(), cur.dropna().astype(float).to_numpy()
    if len(b) < 10 or len(c) < 10:
        return {"note": "fewer than 10 values in one of the samples"}
    edges = np.unique(np.quantile(b, np.linspace(0, 1, 11)))
    if len(edges) < 3:
        return {"note": "baseline has too few distinct values for binning"}
    edges[0], edges[-1] = -np.inf, np.inf
    eb = np.histogram(b, edges)[0] / len(b)
    ec = np.histogram(c, edges)[0] / len(c)
    ks = stats.ks_2samp(b, c)
    psi = _psi(eb, ec)
    return {"psi": psi, "psi_label": psi_label(psi), "ks_statistic": float(ks.statistic), "ks_p_value": float(ks.pvalue), "baseline_mean": float(b.mean()), "current_mean": float(c.mean()),
            "baseline_median": float(np.median(b)), "current_median": float(np.median(c)), "baseline_n": len(b), "current_n": len(c)}


def categorical(base: pd.Series, cur: pd.Series) -> dict:
    b, c = base.dropna().astype(str), cur.dropna().astype(str)
    if len(b) < 10 or len(c) < 10:
        return {"note": "fewer than 10 values in one of the samples"}
    cats = sorted(set(b) | set(c))
    eb = b.value_counts().reindex(cats, fill_value=0).to_numpy()
    ec = c.value_counts().reindex(cats, fill_value=0).to_numpy()
    psi = _psi(eb / eb.sum(), ec / ec.sum())
    table = np.vstack([eb, ec])
    table = table[:, table.sum(axis=0) > 0]
    chi = stats.chi2_contingency(table) if table.shape[1] > 1 else None
    return {"psi": psi, "psi_label": psi_label(psi), "chi2_p_value": float(chi.pvalue) if chi else None, "new_categories": sorted(set(c) - set(b))[:20], "vanished_categories": sorted(set(b) - set(c))[:20]}


def compare(base: pd.DataFrame, cur: pd.DataFrame, types: dict[str, str], columns: list[str] | None = None, alpha: float = 0.01) -> dict:
    cols = [col for col in (columns or base.columns) if col in cur.columns]
    out = {"features": {}, "missing_columns": [col for col in base.columns if col not in cur.columns], "new_columns": [col for col in cur.columns if col not in base.columns]}
    for col in cols[:200]:
        t = types.get(col)
        entry = numeric(base[col], cur[col]) if t in {"numeric", "integer"} else categorical(base[col], cur[col]) if t in {"categorical", "boolean", "binary"} else None
        if entry is None:
            continue
        entry["missing_rate_baseline"] = float(base[col].isna().mean())
        entry["missing_rate_current"] = float(cur[col].isna().mean())
        p = entry.get("ks_p_value", entry.get("chi2_p_value"))
        entry["drift"] = bool(entry.get("psi", 0) >= 0.25 or (p is not None and p < alpha and entry.get("psi", 0) >= 0.1) or abs(entry["missing_rate_current"] - entry["missing_rate_baseline"]) > 0.1)
        out["features"][col] = entry
    out["drifted"] = [k for k, v in out["features"].items() if v.get("drift")]
    out["rule"] = f"drift = PSI >= 0.25, or PSI >= 0.1 with test p < {alpha}, or missing rate changed by > 10 points"
    return out


def performance_change(base_truth: list, base_pred: list, cur_truth: list, cur_pred: list, classification: bool) -> dict:
    from ..ml.evaluation import classification_metrics, regression_metrics

    if classification:
        b, c = classification_metrics(base_truth, base_pred), classification_metrics(cur_truth, cur_pred)
        key = "balanced_accuracy"
        change = c[key] - b[key]
        return {"metric": key, "baseline": b[key], "current": c[key], "change": change, "deteriorated": change < -0.05}
    b, c = regression_metrics(base_truth, base_pred), regression_metrics(cur_truth, cur_pred)
    change = (c["rmse"] - b["rmse"]) / b["rmse"] if b["rmse"] else 0.0
    return {"metric": "rmse", "baseline": b["rmse"], "current": c["rmse"], "relative_change": change, "deteriorated": change > 0.10}
