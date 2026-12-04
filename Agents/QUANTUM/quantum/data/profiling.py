"""Exploratory data analysis: descriptive statistics, distributions, correlations, missingness,
group comparisons, trends and chart suggestions.

Conventions (reports/STATISTICAL_VALIDATION.md): variance and standard deviation are sample
statistics (ddof = 1); quartiles use linear interpolation (NumPy default, type 7); skewness
and excess kurtosis are bias-corrected (SciPy ``bias=False``) and reported only for n >= 3
and n >= 4 respectively. Correlations use pairwise-complete observations and report n.
"""

from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from ..state import Dataset
from .quality import categorical_columns, numeric_columns

MAX_CORR_COLUMNS = 30


def numeric_summary(s: pd.Series) -> dict:
    v = s.dropna().astype(float).to_numpy()
    n = len(v)
    out: dict[str, Any] = {"count": n, "missing": int(s.isna().sum())}
    if n == 0:
        return out
    q = np.percentile(v, [5, 25, 50, 75, 95])
    vals, counts = np.unique(v, return_counts=True)
    top = counts.max()
    modes = vals[counts == top][:3].tolist() if top > 1 else []
    out.update({
        "mean": float(np.mean(v)),
        "median": float(q[2]),
        "mode": modes if modes else None,
        "mode_note": None if modes else "no value repeats (continuous data have no meaningful mode)",
        "min": float(v.min()),
        "max": float(v.max()),
        "range": float(v.max() - v.min()),
        "variance": float(np.var(v, ddof=1)) if n > 1 else None,
        "std": float(np.std(v, ddof=1)) if n > 1 else None,
        "q1": float(q[1]),
        "q3": float(q[3]),
        "iqr": float(q[3] - q[1]),
        "p05": float(q[0]),
        "p95": float(q[4]),
        "skewness": float(stats.skew(v, bias=False)) if n >= 3 and np.ptp(v) > 0 else None,
        "excess_kurtosis": float(stats.kurtosis(v, bias=False)) if n >= 4 and np.ptp(v) > 0 else None,
        "sum": float(v.sum()),
        "unique": int(len(vals)),
    })
    lo, hi = q[1] - 1.5 * (q[3] - q[1]), q[3] + 1.5 * (q[3] - q[1])
    out["iqr_outliers"] = int(((v < lo) | (v > hi)).sum())
    return out


def categorical_summary(s: pd.Series, top: int = 10) -> dict:
    v = s.dropna()
    counts = v.astype(str).value_counts()
    n = len(v)
    return {
        "count": int(n),
        "missing": int(s.isna().sum()),
        "unique": int(counts.size),
        "mode": counts.index[0] if n else None,
        "top": [{"value": k, "count": int(c), "share": float(c / n)} for k, c in counts.head(top).items()],
        "singletons": int((counts == 1).sum()),
    }


def datetime_summary(s: pd.Series) -> dict:
    v = s.dropna().sort_values()
    out: dict[str, Any] = {"count": int(len(v)), "missing": int(s.isna().sum())}
    if not len(v):
        return out
    out.update({"min": v.iloc[0].isoformat(), "max": v.iloc[-1].isoformat(), "span_days": float((v.iloc[-1] - v.iloc[0]).total_seconds() / 86400)})
    uniq = pd.DatetimeIndex(v.unique())
    if len(uniq) >= 3:
        try:
            from ..ml.forecasting import infer_freq

            out["inferred_frequency"] = infer_freq(uniq)
        except (TypeError, ValueError):
            out["inferred_frequency"] = None
        gaps = np.diff(uniq.asi8) / 1e9 / 86400
        out["median_gap_days"] = float(np.median(gaps))
        out["max_gap_days"] = float(gaps.max())
    return out


def describe(ds: Dataset, columns: list[str] | None = None) -> dict:
    df, cols = ds.frame, ds.meta["columns"]
    chosen = columns or list(df.columns)
    out = {}
    for c in chosen:
        t = cols[c]["type"]
        if t in {"numeric", "integer", "binary"}:
            summary = numeric_summary(df[c])
        elif t == "datetime":
            summary = datetime_summary(df[c])
        elif t == "boolean":
            v = df[c].dropna()
            summary = {"count": int(len(v)), "missing": int(df[c].isna().sum()), "true": int(v.sum()), "true_share": float(v.mean()) if len(v) else None}
        elif t in {"categorical", "text", "identifier"}:
            summary = categorical_summary(df[c])
            if t == "text":
                lengths = df[c].dropna().astype(str).str.len()
                summary["mean_length"] = float(lengths.mean()) if len(lengths) else None
        else:
            summary = {"count": 0, "missing": int(df[c].isna().sum())}
        out[c] = {"type": t, "unit": cols[c].get("unit"), **summary}
    return out


def correlations(ds: Dataset, columns: list[str] | None = None, method: str = "both", min_n: int = 5) -> dict:
    df = ds.frame
    num = [c for c in (columns or numeric_columns(ds)) if c in df.columns and df[c].nunique() > 1][:MAX_CORR_COLUMNS]
    pairs = []
    for i, a in enumerate(num):
        for b in num[i + 1:]:
            both = df[[a, b]].dropna()
            n = len(both)
            if n < min_n:
                continue
            x, y = both[a].astype(float).to_numpy(), both[b].astype(float).to_numpy()
            if np.ptp(x) == 0 or np.ptp(y) == 0:
                continue
            entry: dict[str, Any] = {"a": a, "b": b, "n": n}
            if method in {"pearson", "both"}:
                r = stats.pearsonr(x, y)
                entry["pearson_r"] = float(r.statistic)
                entry["pearson_p"] = float(r.pvalue)
                if n > 3:
                    ci = r.confidence_interval(0.95)
                    entry["pearson_ci95"] = [float(ci.low), float(ci.high)]
            if method in {"spearman", "both"}:
                rs = stats.spearmanr(x, y)
                entry["spearman_rho"] = float(rs.statistic)
                entry["spearman_p"] = float(rs.pvalue)
            pairs.append(entry)
    key = "pearson_r" if method != "spearman" else "spearman_rho"
    pairs.sort(key=lambda e: -abs(e.get(key, 0) or 0))
    matrix = df[num].corr(method="pearson" if method != "spearman" else "spearman", min_periods=min_n).round(6) if len(num) >= 2 else pd.DataFrame()
    return {"columns": num, "pairs": pairs, "matrix": {c: matrix[c].tolist() for c in matrix.columns} if len(matrix) else {}, "method": method}


def missing_patterns(ds: Dataset) -> dict:
    df = ds.frame
    miss = df.isna()
    per_col = miss.sum()
    cols = [c for c in df.columns if per_col[c] > 0]
    rows_any = int(miss.any(axis=1).sum())
    co = []
    for i, a in enumerate(cols):
        for b in cols[i + 1:]:
            both = int((miss[a] & miss[b]).sum())
            if both:
                expected = per_col[a] * per_col[b] / len(df)
                co.append({"a": a, "b": b, "both_missing": both, "expected_if_independent": float(expected)})
    co.sort(key=lambda e: -e["both_missing"])
    patterns = miss[cols].value_counts().head(10) if cols else pd.Series(dtype=int)
    return {
        "columns_with_missing": {c: int(per_col[c]) for c in cols},
        "rows_with_any_missing": rows_any,
        "complete_rows": int(len(df) - rows_any),
        "co_missing": co[:15],
        "top_patterns": [{"missing_columns": [c for c, m in zip(cols, key, strict=True) if m], "rows": int(cnt)} for key, cnt in patterns.items()] if cols else [],
    }


def group_comparison(ds: Dataset, group: str, values: list[str] | None = None, top: int = 10) -> dict:
    df = ds.frame
    vals = [v for v in (values or numeric_columns(ds)) if v != group][:10]
    g = df.groupby(df[group].astype(str), dropna=True)
    sizes = g.size().sort_values(ascending=False)
    keep = list(sizes.index[:top])
    out = {"group": group, "groups": len(sizes), "shown": keep, "sizes": {k: int(sizes[k]) for k in keep}, "stats": {}}
    for v in vals:
        agg = g[v].agg(["count", "mean", "median", "std"]).loc[keep]
        out["stats"][v] = {k: {m: (None if pd.isna(x) else float(x)) for m, x in row.items()} for k, row in agg.iterrows()}
    return out


def trends(ds: Dataset, time_col: str, values: list[str] | None = None) -> list[dict]:
    """Monotonic association with time (Spearman rho on time order). Descriptive, not a forecast."""
    df = ds.frame
    out = []
    for v in [c for c in (values or numeric_columns(ds)) if c != time_col][:10]:
        both = df[[time_col, v]].dropna()
        if len(both) < 8 or both[v].nunique() < 2:
            continue
        t = both[time_col].astype("int64") if str(both[time_col].dtype).startswith("datetime") else both[time_col].astype(float)
        rho = stats.spearmanr(t, both[v].astype(float))
        out.append({"value": v, "n": len(both), "spearman_rho": float(rho.statistic), "p_value": float(rho.pvalue),
                    "direction": "increasing" if rho.statistic > 0 else "decreasing", "first": float(both.sort_values(time_col)[v].iloc[0]), "last": float(both.sort_values(time_col)[v].iloc[-1])})
    return out


def suggest_charts(ds: Dataset, target: str | None = None, group: str | None = None, max_charts: int = 8) -> list[dict]:
    """Choose charts that fit each column type. Returns visualization requests, not data."""
    cols = ds.meta["columns"]
    num = [c for c in numeric_columns(ds) if cols[c]["type"] != "binary"]
    cat = [c for c in categorical_columns(ds) if 2 <= (cols[c].get("unique") or ds.frame[c].nunique()) <= 30]
    dates = [c for c, m in cols.items() if m["type"] == "datetime"]
    out: list[dict] = []
    if dates and num:
        out.append({"chart": "line", "x": dates[0], "y": num[0], "reason": "a numeric measure recorded over time"})
    for c in num[:3]:
        out.append({"chart": "histogram", "x": c, "reason": f"distribution of {c}"})
    for c in cat[:2]:
        out.append({"chart": "bar", "x": c, "reason": f"category frequencies of {c}"})
    if len(num) >= 3:
        out.append({"chart": "heatmap", "columns": num[:12], "reason": "correlation structure of numeric variables"})
    if len(num) >= 2:
        corr = correlations(ds, num[:12], method="pearson")["pairs"]
        if corr:
            out.append({"chart": "scatter", "x": corr[0]["a"], "y": corr[0]["b"], "reason": f"strongest linear association (r = {corr[0]['pearson_r']:.3f})"})
    if group and num:
        out.append({"chart": "box", "x": group, "y": num[0], "reason": f"{num[0]} by {group}"})
    elif target and target in cat and num:
        out.append({"chart": "box", "x": target, "y": num[0], "reason": f"{num[0]} by target class"})
    return out[:max_charts]
