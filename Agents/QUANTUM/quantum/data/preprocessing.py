"""Reproducible preprocessing on a copy of the analysis view. The original data are never changed.

Each step records: input dataset version, method, affected columns, affected records,
parameters, reason, output dataset version and known limitations. A pipeline is a JSON list
of steps; ``replay`` re-applies it to the original view and must reproduce the same output
hash (checked by the preprocessing_pipeline tool).

Statistics that would be *learned* (imputation values, scaling parameters) are computed here
on the whole dataset for exploration only. For modelling, the trainer fits them inside a
scikit-learn Pipeline on the training split alone, so evaluation data never leak into them.
"""

import hashlib

import numpy as np
import pandas as pd

from ..schemas import TaskError
from ..state import Dataset
from .ingestion import infer_column

DESTRUCTIVE = {"drop_duplicates", "drop_columns", "drop_rows_with_missing", "clip_outliers"}
LEARNED = {"impute", "scale"}


def frame_hash(df: pd.DataFrame) -> str:
    h = hashlib.sha256()
    h.update("|".join(map(str, df.columns)).encode())
    h.update(pd.util.hash_pandas_object(df, index=True).to_numpy().tobytes())
    return h.hexdigest()


def _cols(df: pd.DataFrame, names: list[str]) -> list[str]:
    missing = [c for c in names if c not in df.columns]
    if missing:
        raise TaskError("unknown_column", f"Unknown column(s): {', '.join(missing[:5])}. Available: {', '.join(map(str, df.columns[:20]))}.")
    return names


def _numeric(df: pd.DataFrame, c: str) -> pd.Series:
    if not pd.api.types.is_numeric_dtype(df[c].dtype):
        raise TaskError("invalid_inputs", f"'{c}' is not numeric.")
    return df[c].astype(float)


def apply_step(df: pd.DataFrame, meta_cols: dict, step: dict) -> tuple[pd.DataFrame, dict, int, list[str]]:
    """Apply one step to a copy. Returns (frame, column meta, affected records, limitations)."""
    op = step["operation"]
    df = df.copy()
    meta_cols = {k: dict(v) for k, v in meta_cols.items()}
    lim: list[str] = []
    affected = 0
    if op == "drop_duplicates":
        subset = _cols(df, step.get("columns") or list(df.columns))
        mask = df.duplicated(subset=subset, keep="first")
        affected = int(mask.sum())
        df = df[~mask]
        lim.append("The first occurrence of each duplicate is kept; genuine repeated events would be lost if the duplicates were real.")
    elif op == "drop_columns":
        cols = _cols(df, step["columns"])
        affected = len(df)
        df = df.drop(columns=cols)
        for c in cols:
            meta_cols.pop(c, None)
    elif op == "drop_rows_with_missing":
        cols = _cols(df, step["columns"])
        mask = df[cols].isna().any(axis=1)
        affected = int(mask.sum())
        df = df[~mask]
        lim.append("Complete-case analysis is unbiased only if values are missing completely at random.")
    elif op == "impute":
        strategy = step["strategy"]
        for c in _cols(df, step["columns"]):
            miss = df[c].isna()
            if not miss.any():
                continue
            if strategy in {"mean", "median"}:
                value = getattr(_numeric(df, c), strategy)()
            elif strategy == "most_frequent":
                counts = df[c].dropna().value_counts()
                value = counts.index[0] if len(counts) else None
            else:
                value = step.get("value")
            if value is None:
                continue
            df.loc[miss, c] = value
            affected += int(miss.sum())
            meta_cols[c]["imputed"] = {"strategy": strategy, "value": value if not isinstance(value, (np.floating, np.integer)) else value.item()}
        lim.append(f"{strategy} imputation shrinks variance and can bias relationships; for modelling, impute inside the training pipeline instead.")
        if strategy == "mean":
            lim.append("Mean imputation is sensitive to outliers and skew.")
    elif op == "convert_type":
        c = _cols(df, [step["column"]])[0]
        to = step["to"]
        before = df[c].isna().sum()
        if to == "number":
            df[c] = pd.to_numeric(df[c].astype("string").str.replace(",", "", regex=False), errors="coerce")
        elif to == "date":
            df[c] = pd.to_datetime(df[c].astype("string"), errors="coerce", format=step.get("format") or "mixed", dayfirst=bool(step.get("dayfirst")))
        elif to == "boolean":
            low = df[c].astype("string").str.strip().str.lower()
            df[c] = low.map({"true": True, "yes": True, "1": True, "y": True, "false": False, "no": False, "0": False, "n": False}).astype("boolean")
        else:
            df[c] = df[c].astype("string")
        affected = int(df[c].isna().sum() - before)
        meta_cols[c]["type"] = {"number": "numeric", "date": "datetime", "boolean": "boolean", "category": "categorical", "text": "text"}[to]
        if affected:
            lim.append(f"{affected} value(s) in '{c}' could not be converted and became missing.")
    elif op == "normalize_categories":
        mapping = {str(k): v for k, v in (step.get("mapping") or {}).items()}
        for c in _cols(df, step["columns"]):
            s = df[c].astype("string")
            new = s
            if step.get("strip", True):
                new = new.str.strip().str.replace(r"\s+", " ", regex=True)
            if step.get("case", "lower") == "lower":
                new = new.str.lower()
            elif step.get("case") == "title":
                new = new.str.title()
            if mapping:
                new = new.map(lambda v, m=mapping: m.get(v, v) if v is not pd.NA else v).astype("string")
            changed = (new.fillna("<NA>") != s.fillna("<NA>"))
            affected += int(changed.sum())
            df[c] = new
    elif op == "convert_units":
        c = _cols(df, [step["column"]])[0]
        factors = {str(k).lower(): float(v) for k, v in step["factors"].items()}
        parts = df[c].astype("string").str.extract(r"^\s*(-?\d+(?:\.\d+)?)\s*([A-Za-z%°µ/]+[A-Za-z0-9/]*)?\s*$")
        value = pd.to_numeric(parts[0], errors="coerce")
        unit = parts[1].str.lower().fillna(str(step.get("assume_unit", "")).lower())
        factor = unit.map(factors)
        unknown = df[c].notna() & factor.isna()
        if unknown.any():
            raise TaskError("unknown_unit", f"No conversion factor for unit(s) {sorted(set(unit[unknown].dropna()))[:5]} in '{c}'.")
        df[c] = (value * factor).astype(float)
        affected = int(df[c].notna().sum())
        meta_cols[c].update(type="numeric", unit=step["target_unit"])
    elif op == "scale":
        method = step["method"]
        for c in _cols(df, step["columns"]):
            s = _numeric(df, c)
            if method == "standard":
                sd = s.std(ddof=0)
                df[c] = (s - s.mean()) / sd if sd else s * 0
                params = {"mean": float(s.mean()), "std": float(sd)}
            elif method == "minmax":
                rng = s.max() - s.min()
                df[c] = (s - s.min()) / rng if rng else s * 0
                params = {"min": float(s.min()), "max": float(s.max())}
            else:
                q1, q3 = s.quantile(0.25), s.quantile(0.75)
                iqr = q3 - q1
                df[c] = (s - s.median()) / iqr if iqr else s * 0
                params = {"median": float(s.median()), "iqr": float(iqr)}
            meta_cols[c]["scaled"] = {"method": method, **params}
            affected = max(affected, int(s.notna().sum()))
        lim.append("Scaling parameters were fitted on the whole dataset (exploration only). Modelling pipelines refit them on the training split.")
    elif op == "encode":
        cols = _cols(df, step["columns"])
        if step["method"] == "one_hot":
            max_cat = int(step.get("max_categories", 20))
            for c in cols:
                top = df[c].astype("string").value_counts().index[:max_cat]
                reduced = df[c].astype("string").where(df[c].astype("string").isin(top), "other")
                dummies = pd.get_dummies(reduced, prefix=c, dummy_na=False, dtype=float)
                df = pd.concat([df.drop(columns=[c]), dummies], axis=1)
                meta_cols.pop(c, None)
                for d in dummies.columns:
                    meta_cols[d] = {"type": "binary", "derived_from": c}
            affected = len(df)
        else:
            for c in cols:
                order = step.get("order", {}).get(c) or sorted(df[c].dropna().astype(str).unique())
                df[c] = df[c].astype("string").map({v: i for i, v in enumerate(order)}).astype(float)
                meta_cols[c].update(type="integer", ordinal_order=list(order))
            affected = len(df)
            lim.append("Ordinal codes impose an order; use them only for genuinely ordered categories.")
    elif op == "transform":
        fn = step["function"]
        for c in _cols(df, step["columns"]):
            s = _numeric(df, c)
            if fn in {"log", "log1p", "sqrt"} and (s.dropna() < (1e-300 if fn == "log" else 0)).any():
                raise TaskError("invalid_transform", f"{fn} needs {'positive' if fn == 'log' else 'non-negative'} values; '{c}' has values outside that domain.")
            df[c] = {"log": np.log, "log1p": np.log1p, "sqrt": np.sqrt, "square": np.square}[fn](s)
            meta_cols[c]["transform"] = fn
            affected = max(affected, int(s.notna().sum()))
    elif op == "normalize_text":
        for c in _cols(df, step["columns"]):
            s = df[c].astype("string")
            new = s.str.strip().str.replace(r"\s+", " ", regex=True)
            if step.get("lower", True):
                new = new.str.lower()
            if step.get("strip_punctuation"):
                new = new.str.replace(r"[^\w\s]", "", regex=True)
            affected += int((new.fillna("") != s.fillna("")).sum())
            df[c] = new
    elif op == "clip_outliers":
        method = step.get("method", "iqr")
        for c in _cols(df, step["columns"]):
            s = _numeric(df, c)
            if method == "iqr":
                q1, q3 = s.quantile(0.25), s.quantile(0.75)
                lo, hi = q1 - 1.5 * (q3 - q1), q3 + 1.5 * (q3 - q1)
            else:
                lo, hi = s.quantile(step.get("lower", 0.01)), s.quantile(step.get("upper", 0.99))
            n_clip = int(((s < lo) | (s > hi)).sum())
            df[c] = s.clip(lo, hi)
            affected += n_clip
            meta_cols[c]["clipped"] = {"method": method, "lower": float(lo), "upper": float(hi), "values_clipped": n_clip}
        lim.append("Clipping changes genuine extreme events as well as errors; summary statistics and models will understate tails.")
    else:
        raise TaskError("invalid_inputs", f"Unknown preprocessing operation {op}.")
    return df, meta_cols, affected, lim


def run_pipeline(ds: Dataset, steps: list[dict], output_ref: str) -> tuple[Dataset, list[dict]]:
    """Apply steps in order to a copy of ``ds``; return the derived dataset and its log."""
    df, cols = ds.frame, ds.meta["columns"]
    log = []
    version = ds.meta["version"]
    for i, step in enumerate(steps, 1):
        if step["operation"] in DESTRUCTIVE and not str(step.get("reason", "")).strip():
            raise TaskError("missing_reason", f"Step {i} ({step['operation']}) removes or alters observations; state the reason for it.")
        rows_before, cols_before = len(df), list(df.columns)
        df, cols, affected, lim = apply_step(df, cols, step)
        out_version = frame_hash(df)[:16]
        log.append({
            "step": i,
            "operation": step["operation"],
            "input_version": version,
            "columns": step.get("columns") or ([step["column"]] if step.get("column") else cols_before),
            "affected_records": affected,
            "rows_before": rows_before,
            "rows_after": len(df),
            "parameters": {k: v for k, v in step.items() if k not in {"operation", "reason"}},
            "reason": step.get("reason") or "not stated",
            "output_version": out_version,
            "limitations": lim,
            "learned_from_full_data": step["operation"] in LEARNED,
        })
        version = out_version
    for c in df.columns:
        if c not in cols:
            _, cols[c] = infer_column(df[c])
    meta = {**ds.meta, "name": f"{ds.meta['name']} (preprocessed)", "version": version, "derived_from": ds.meta["version"],
            "rows_total": len(df), "rows_loaded": len(df), "n_columns": df.shape[1], "columns": cols, "sampled": ds.meta.get("sampled", False),
            "transformations": [*ds.meta.get("transformations", []), *log], "sha256": frame_hash(df)}
    return Dataset(output_ref, df, meta), log


def replay_matches(ds: Dataset, steps: list[dict], expected_version: str) -> bool:
    again, _ = run_pipeline(ds, steps, "replay")
    return again.meta["version"] == expected_version
