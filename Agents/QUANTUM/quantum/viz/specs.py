"""Machine-readable visualization specifications for the JARVIS Visual Hub (provisional format).

Every spec states title, dataset (name + version), chart type, encodings with labels and
units, aggregation, data ranges, legend, provenance, limitations and ``data_kind``
(observed / computed / forecast / illustrative). Integrity rules: bar and histogram value
axes start at zero; at most 500 marks are embedded (a seeded sample beyond that, stated in
limitations); every aggregate is computed from the data and checked (e.g. histogram counts
sum to the non-missing count). Format: reports/DATA_SCIENCE_CAPABILITIES.md#visualization-specs.
"""

from typing import Any

import numpy as np

from ..contracts import jsonable
from ..state import Dataset

MAX_MARKS = 500
SPEC_VERSION = "quantum-viz-1"


def _axis(field: str | None, label: str | None, kind: str, unit: str | None = None) -> dict:
    return {"field": field, "label": (label or field or "") + (f" ({unit})" if unit else ""), "type": kind, "unit": unit}


def _base(ds: Dataset | None, chart: str, title: str, data_kind: str = "observed") -> dict:
    return {
        "spec_version": SPEC_VERSION,
        "chart_type": chart,
        "title": title,
        "dataset": {"ref": ds.ref, "name": ds.meta["name"], "version": ds.meta["version"], "synthetic": ds.meta.get("synthetic", False)} if ds else None,
        "data_kind": data_kind,
        "aggregation": "none",
        "legend": [],
        "limitations": [],
        "provenance": f"Computed by QUANTUM from dataset '{ds.meta['name']}' (version {ds.meta['version']})." if ds else "Computed by QUANTUM from task results.",
        "integrity": {},
    }


def _unit(ds: Dataset, col: str) -> str | None:
    return ds.meta["columns"].get(col, {}).get("unit")


def histogram(ds: Dataset, col: str, bins: int | str = "auto") -> dict:
    v = ds.frame[col].dropna().astype(float).to_numpy()
    if not len(v):
        raise ValueError(f"'{col}' has no values")
    counts, edges = np.histogram(v, bins=bins if bins != "auto" else min(50, max(5, len(np.histogram_bin_edges(v, "auto")) - 1)))
    spec = _base(ds, "histogram", f"Distribution of {col}")
    spec.update(x=_axis(col, col, "quantitative", _unit(ds, col)), y=_axis("count", "Count of rows", "quantitative"), aggregation="count per bin",
                data=[{"bin_start": float(edges[i]), "bin_end": float(edges[i + 1]), "count": int(counts[i])} for i in range(len(counts))],
                ranges={"x": [float(edges[0]), float(edges[-1])], "y": [0, int(counts.max())]}, scale={"y_zero_baseline": True})
    spec["integrity"] = {"counts_sum": int(counts.sum()), "non_missing": int(len(v)), "consistent": int(counts.sum()) == len(v)}
    if ds.frame[col].isna().any():
        spec["limitations"].append(f"{int(ds.frame[col].isna().sum())} missing value(s) excluded.")
    return spec


def bar(ds: Dataset, col: str, top: int = 20) -> dict:
    s = ds.frame[col].astype("string").fillna("<missing>")
    counts = s.value_counts()
    shown = counts.head(top)
    other = int(counts.iloc[top:].sum())
    rows = [{"category": k, "count": int(c)} for k, c in shown.items()] + ([{"category": "other (combined)", "count": other}] if other else [])
    spec = _base(ds, "bar", f"Frequency of {col}")
    spec.update(x=_axis("category", col, "nominal"), y=_axis("count", "Count of rows", "quantitative"), aggregation="count", data=rows,
                ranges={"y": [0, int(max(r["count"] for r in rows))]}, scale={"y_zero_baseline": True})
    spec["integrity"] = {"counts_sum": sum(r["count"] for r in rows), "rows": len(s), "consistent": sum(r["count"] for r in rows) == len(s)}
    if other:
        spec["limitations"].append(f"{len(counts) - top} rarer categories combined into 'other'.")
    return spec


def line(ds: Dataset, x: str, y: str, agg: str = "mean") -> dict:
    d = ds.frame[[x, y]].dropna()
    dup = d[x].duplicated().any()
    if dup:
        d = d.groupby(x, as_index=False)[y].agg(agg)
    d = d.sort_values(x)
    note = None
    if len(d) > MAX_MARKS:
        step = int(np.ceil(len(d) / MAX_MARKS))
        d = d.iloc[::step]
        note = f"Every {step}th point shown ({len(d)} of the series); peaks between points may be hidden."
    spec = _base(ds, "line", f"{y} over {x}")
    kind = "temporal" if ds.meta["columns"][x]["type"] == "datetime" else "quantitative"
    spec.update(x=_axis(x, x, kind), y=_axis(y, y, "quantitative", _unit(ds, y)), aggregation=f"{agg} per {x}" if dup else "none",
                data=[{"x": jsonable(a), "y": float(b)} for a, b in zip(d[x], d[y], strict=True)], ranges={"y": [float(d[y].min()), float(d[y].max())]}, scale={"y_zero_baseline": False})
    if note:
        spec["limitations"].append(note)
    spec["limitations"].append("Value axis is not forced to zero for line charts; read changes against the axis labels.")
    return spec


def scatter(ds: Dataset, x: str, y: str, color: str | None = None, seed: int = 0) -> dict:
    cols = [x, y] + ([color] if color else [])
    d = ds.frame[cols].dropna()
    n = len(d)
    if n > MAX_MARKS:
        d = d.sample(MAX_MARKS, random_state=seed)
    spec = _base(ds, "scatter", f"{y} vs {x}")
    spec.update(x=_axis(x, x, "quantitative", _unit(ds, x)), y=_axis(y, y, "quantitative", _unit(ds, y)),
                data=[{"x": float(r[0]), "y": float(r[1]), **({"color": str(r[2])} if color else {})} for r in d.itertuples(index=False)],
                ranges={"x": [float(d[x].min()), float(d[x].max())], "y": [float(d[y].min()), float(d[y].max())]})
    if color:
        spec["legend"] = sorted(d[color].astype(str).unique().tolist())[:20]
    if n > MAX_MARKS:
        spec["limitations"].append(f"Random sample of {MAX_MARKS} of {n} points (seed {seed}).")
    spec["limitations"].append("Association shown here is not evidence of causation.")
    return spec


def box(ds: Dataset, group: str, y: str, top: int = 12) -> dict:
    d = ds.frame[[group, y]].dropna()
    rows = []
    for g in d[group].astype(str).value_counts().index[:top]:
        v = d.loc[d[group].astype(str) == g, y].astype(float).to_numpy()
        q1, med, q3 = np.percentile(v, [25, 50, 75])
        iqr = q3 - q1
        inside = v[(v >= q1 - 1.5 * iqr) & (v <= q3 + 1.5 * iqr)]
        rows.append({"group": g, "n": int(len(v)), "q1": float(q1), "median": float(med), "q3": float(q3), "whisker_low": float(inside.min()), "whisker_high": float(inside.max()),
                     "outliers": int(len(v) - len(inside)), "mean": float(v.mean())})
    spec = _base(ds, "box", f"{y} by {group}")
    spec.update(x=_axis("group", group, "nominal"), y=_axis(y, y, "quantitative", _unit(ds, y)), aggregation="five-number summary per group (Tukey whiskers 1.5 IQR)", data=rows)
    return spec


def heatmap(matrix: dict[str, list], columns: list[str], title: str, ds: Dataset | None = None, method: str = "pearson") -> dict:
    spec = _base(ds, "heatmap", title, "computed")
    spec.update(x=_axis("column", "Variable", "nominal"), y=_axis("row", "Variable", "nominal"), color={"field": "value", "label": f"{method} correlation", "domain": [-1, 1]},
                aggregation=f"{method} correlation (pairwise complete)", data=[{"row": r, "column": c, "value": jsonable(matrix[c][i])} for i, r in enumerate(columns) for c in columns])
    spec["limitations"].append("Correlation is not causation; strong pairs may reflect confounding or shared measurement.")
    return spec


def confusion(metrics: dict, title: str = "Confusion matrix (held-out test set)") -> dict:
    labels = metrics["labels"]
    spec = _base(None, "confusion_matrix", title, "computed")
    spec.update(x=_axis("predicted", "Predicted class", "nominal"), y=_axis("actual", "Actual class", "nominal"), aggregation="count",
                data=[{"actual": a, "predicted": p, "count": metrics["confusion_matrix"][i][j]} for i, a in enumerate(labels) for j, p in enumerate(labels)])
    spec["integrity"] = {"total": sum(map(sum, metrics["confusion_matrix"])), "n": metrics["n"], "consistent": sum(map(sum, metrics["confusion_matrix"])) == metrics["n"]}
    return spec


def residuals(pred: list[float], resid: list[float], target: str) -> dict:
    spec = _base(None, "residuals", f"Residuals vs predicted {target} (held-out test set)", "computed")
    spec.update(x=_axis("predicted", f"Predicted {target}", "quantitative"), y=_axis("residual", "Residual (predicted - actual)", "quantitative"),
                data=[{"predicted": float(p), "residual": float(r)} for p, r in list(zip(pred, resid, strict=True))[:MAX_MARKS]], reference_lines=[{"y": 0}])
    spec["limitations"].append("Patterns (curves, funnels) indicate non-linearity or non-constant error variance.")
    return spec


def forecast_chart(fc: dict, value: str) -> dict:
    spec = _base(None, "forecast", f"Forecast of {value} ({fc['horizon']} steps, model: {fc['selected']})", "forecast")
    hist = fc["history_tail"]
    rows = [{"x": x, "y": y, "kind": "observed"} for x, y in zip(hist["index"], hist["values"], strict=True)]
    ints = fc["forecast"]["intervals"]
    for i, (x, y) in enumerate(zip(fc["forecast"]["index"], fc["forecast"]["point"], strict=True)):
        rows.append({"x": x, "y": y, "kind": "forecast", **{f"low_{k}": v["low"][i] for k, v in ints.items()}, **{f"high_{k}": v["high"][i] for k, v in ints.items()}})
    spec.update(x=_axis("x", "Time", "temporal"), y=_axis("y", value, "quantitative"), data=rows, legend=["observed", "forecast", *[f"{float(k):.0%} interval" for k in ints]])
    spec["limitations"] += ["Forecast values are model extrapolations, not observations, and are marked kind = forecast.", "Intervals come from backtest errors and may under-cover new conditions."]
    return spec


def model_comparison(results: dict[str, dict], metric: str, higher_is_better: bool) -> dict:
    spec = _base(None, "model_comparison", f"Cross-validated {metric} by model (training split)", "computed")
    rows = [{"model": k, "mean": v["cv"][metric]["mean"], "std": v["cv"][metric]["std"]} for k, v in results.items() if metric in v["cv"]]
    spec.update(x=_axis("model", "Model", "nominal"), y=_axis("mean", f"{metric} ({'higher' if higher_is_better else 'lower'} is better)", "quantitative"), data=rows, error_bars="std", scale={"y_zero_baseline": True})
    spec["limitations"].append("Cross-validation scores on the training split; the held-out test score of the selected model is reported separately.")
    return spec


def generic_bars(rows: list[dict], category: str, value: str, title: str, label: str, data_kind: str = "computed") -> dict:
    spec = _base(None, "bar", title, data_kind)
    spec.update(x=_axis(category, category, "nominal"), y=_axis(value, label, "quantitative"), data=rows, scale={"y_zero_baseline": True})
    return spec


def clean(spec: dict) -> dict:
    spec["limitations"] = [x for x in spec.get("limitations", []) if x]
    return jsonable(spec)


def from_request(ds: Dataset, req: dict[str, Any]) -> dict:
    chart = req["chart"]
    if chart == "histogram":
        return histogram(ds, req["x"], req.get("bins", "auto"))
    if chart == "bar":
        return bar(ds, req["x"])
    if chart == "line":
        return line(ds, req["x"], req["y"], req.get("aggregate", "mean"))
    if chart == "scatter":
        return scatter(ds, req["x"], req["y"], req.get("color"))
    if chart == "box":
        return box(ds, req["x"], req["y"])
    if chart == "heatmap":
        from ..data.profiling import correlations

        c = correlations(ds, req.get("columns"), method=req.get("method", "pearson"))
        return heatmap(c["matrix"], c["columns"], "Correlation matrix", ds, req.get("method", "pearson"))
    raise ValueError(f"unknown chart {chart}")
