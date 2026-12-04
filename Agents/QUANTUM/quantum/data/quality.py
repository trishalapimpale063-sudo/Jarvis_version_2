"""Data quality intelligence: detect problems, classify their impact, change nothing.

Every issue carries a category:
  confirmed            a definite defect (unparseable value, declared-schema violation, constant column)
  suspected            likely a problem but possibly legitimate (duplicates, spelling variants, unit mix)
  statistical_anomaly  unusual but not shown to be wrong (extreme values); never removed automatically
  risk                 a property that can mislead analysis or harm people (leakage, imbalance, PII)
and a severity (critical, high, medium, low, info) reflecting impact on analysis.
"""

import re
from datetime import date
from typing import Any

import numpy as np
import pandas as pd

from ..state import Dataset

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
UNIT_VALUE = re.compile(r"^\s*-?\d+(?:[.,]\d+)?\s*([A-Za-z%°µ/]+[A-Za-z0-9/]*)\s*$")
LEAK_NAMES = re.compile(r"(^|_|\b)(outcome|result|label|target|final|post|after|approved|approval|settled|churned|diagnos\w*|resolution|closed|paid|default(?:ed)?|returned|cancel\w*)($|_|\b)", re.I)
PII_NAMES = {
    "direct_identifier": re.compile(r"(^|_|\b)(e-?mail|phone|mobile|cell|ssn|social_?security|aadhaar|aadhar|pan(_?(no|number|card))?|passport|licen[cs]e_?(no|number)|full_?name|first_?name|last_?name|surname|address|street|ip_?addr(ess)?|device_?id|account_?(no|number))($|_|\b)", re.I),
    "quasi_identifier": re.compile(r"(^|_|\b)(dob|date_?of_?birth|birth_?date|zip|postcode|pin_?code|latitude|longitude|lat|lon|lng)($|_|\b)", re.I),
    "protected_attribute": re.compile(r"(^|_|\b)(gender|sex|race|ethnicity|religion|caste|nationality|disability|marital|pregnan\w*|sexual_?orientation)($|_|\b)", re.I),
    "special_category": re.compile(r"(^|_|\b)(health|medical|diagnosis|disease|hiv|genetic|biometric|criminal|salary|income|credit_?score)($|_|\b)", re.I),
}
PII_VALUES = {
    "email address": re.compile(r"^[\w.+-]+@[\w-]+\.[\w.-]+$"),
    "phone number": re.compile(r"^\+?[\d\s()-]{10,16}$"),
    "Aadhaar-shaped number": re.compile(r"^\d{4}\s?\d{4}\s?\d{4}$"),
    "PAN-shaped identifier": re.compile(r"^[A-Z]{5}\d{4}[A-Z]$"),
    "IPv4 address": re.compile(r"^(?:\d{1,3}\.){3}\d{1,3}$"),
    "payment-card number": re.compile(r"^(?:\d[ -]?){13,19}$"),
}


def _luhn(text: str) -> bool:
    digits = [int(d) for d in text if d.isdigit()][::-1]
    if len(digits) < 13 or len(set(digits)) == 1:
        return False
    total = sum(d if i % 2 == 0 else (2 * d - 1) % 9 + 1 if d else 0 for i, d in enumerate(digits))
    return total % 10 == 0


def issue(check: str, severity: str, category: str, columns: list[str], count: int | None, detail: str, recommendation: str) -> dict:
    return {"check": check, "severity": severity, "category": category, "columns": columns[:10], "count": count, "detail": detail, "recommendation": recommendation}


def numeric_columns(ds: Dataset) -> list[str]:
    return [c for c, m in ds.meta["columns"].items() if m["type"] in {"numeric", "integer", "binary"}]


def categorical_columns(ds: Dataset) -> list[str]:
    return [c for c, m in ds.meta["columns"].items() if m["type"] in {"categorical", "boolean", "binary"}]


def audit(ds: Dataset, target: str | None = None, today: date | None = None, checks: set[str] | None = None) -> dict:
    """Run every applicable check. Returns {"issues": [...], "summary": {...}}; the dataset is not modified."""
    df, cols = ds.frame, ds.meta["columns"]
    n = len(df)
    out: list[dict] = []
    want = (lambda name: checks is None or name in checks)
    schema = ds.meta.get("schema") or {}

    if want("missing"):
        full = ds.meta.get("full_pass_missing") or {}
        for c, m in cols.items():
            miss = int(df[c].isna().sum())
            if miss:
                share = miss / n
                sev = "high" if share > 0.5 else "medium" if share > 0.2 else "low"
                note = f" Full-file pass: {full[c]} missing of {ds.meta['rows_total']} rows." if c in full and ds.meta.get("sampled") else ""
                out.append(issue("missing_values", sev, "confirmed", [c], miss, f"{miss} of {n} values ({share:.1%}) are missing in '{c}'.{note}",
                                 "Investigate why values are missing (random, systematic or structural) before choosing deletion or imputation; impute only inside a training pipeline."))
    if want("parse"):
        for c, m in cols.items():
            if m.get("coerced_to_missing"):
                out.append(issue("incorrect_data_type", "medium", "confirmed", [c], m["coerced_to_missing"],
                                 f"'{c}' is mostly {m['type']} but {m['coerced_to_missing']} value(s) could not be parsed (examples: {', '.join(map(str, m['invalid_examples'][:3]))}).",
                                 "Correct the source values or document what the non-numeric codes mean; they are treated as missing in the analysis view."))
    if want("duplicates"):
        dup = int(df.duplicated().sum())
        if dup:
            out.append(issue("duplicate_rows", "medium" if dup / n > 0.01 else "low", "suspected", [], dup,
                             f"{dup} row(s) ({dup / n:.1%}) exactly duplicate an earlier row.",
                             "Confirm whether repeats are genuine repeated events or double entry before removing them; keep the original file unchanged."))
        seen: dict[str, str] = {}
        for c in df.columns:
            try:
                key = pd.util.hash_pandas_object(df[c], index=False).sum()
            except TypeError:
                continue
            key = f"{df[c].dtype}:{key}"
            if key in seen and df[c].equals(df[seen[key]]):
                out.append(issue("duplicate_columns", "low", "suspected", [seen[key], c], None, f"'{c}' is identical to '{seen[key]}'.", "Keep one of the two columns for modelling; identical columns add no information."))
            else:
                seen.setdefault(key, c)
    if want("constant"):
        for c in df.columns:
            nun = df[c].nunique(dropna=True)
            if nun == 1 and n > 1:
                out.append(issue("constant_column", "low", "confirmed", [c], None, f"'{c}' has a single value ({df[c].dropna().iloc[0]!s:.40}).", "Exclude it from modelling; it carries no information."))
            elif nun > 1:
                top = df[c].value_counts(normalize=True, dropna=True).iloc[0]
                if top >= 0.99 and n >= 100:
                    out.append(issue("near_constant_column", "info", "suspected", [c], None, f"{top:.1%} of '{c}' share one value.", "Check whether the rare values matter (they may be the interesting events) before excluding the column."))
    if want("categories"):
        for c, m in cols.items():
            rules = schema.get(c, {})
            vals = df[c].dropna()
            if rules.get("allowed") is not None and len(vals):
                allowed = {str(a) for a in rules["allowed"]}
                bad = vals[~vals.astype(str).isin(allowed)]
                if len(bad):
                    out.append(issue("invalid_category", "high", "confirmed", [c], int(len(bad)), f"{len(bad)} value(s) in '{c}' are outside the declared categories (e.g. {', '.join(map(str, bad.unique()[:5]))}).",
                                     "Map each invalid value to a declared category or mark it missing, with a recorded reason."))
            if m["type"] in {"categorical", "text"} and len(vals):
                norm = vals.astype(str).str.strip().str.lower().str.replace(r"[\s_-]+", " ", regex=True)
                groups = pd.DataFrame({"raw": vals.astype(str), "norm": norm}).groupby("norm")["raw"].nunique()
                variants = groups[groups > 1]
                if len(variants):
                    examples = []
                    for key in variants.index[:3]:
                        examples.append("/".join(sorted(vals.astype(str)[norm == key].unique())[:4]))
                    out.append(issue("inconsistent_formatting", "medium", "suspected", [c], int(variants.sum()),
                                     f"'{c}' has {len(variants)} label(s) written in several ways ({'; '.join(examples)}).",
                                     "Normalise case and spacing with a recorded mapping (preprocessing_pipeline normalize_categories) after confirming they mean the same thing."))
            if m["type"] == "categorical" and len(vals) >= 20 and rules.get("allowed") is None:
                counts = vals.astype(str).str.strip().value_counts()
                rare = counts[(counts == 1) & (counts.index.str.lower().isin(counts[counts >= 5].index.str.lower()) == False)]  # noqa: E712
                if len(rare) and counts.max() >= 5 and len(rare) <= 3:
                    out.append(issue("rare_category", "low", "suspected", [c], int(len(rare)), f"'{c}' has label(s) that occur once among frequent labels: {', '.join(map(str, rare.index[:5]))}. They may be typos or invalid categories.",
                                     "Declare the allowed categories in dataset.schema so invalid values are confirmed, or map these labels explicitly."))
            if m.get("whitespace_padded"):
                out.append(issue("whitespace_padding", "low", "suspected", [c], m["whitespace_padded"], f"{m['whitespace_padded']} value(s) in '{c}' have leading or trailing spaces.", "Trim whitespace in a recorded preprocessing step."))
    if want("units"):
        for c, m in cols.items():
            if m["type"] in {"categorical", "text"}:
                units = df[c].dropna().astype(str).str.extract(UNIT_VALUE)[0].dropna()
                if len(units) >= 0.8 * max(1, df[c].notna().sum()) and units.str.lower().nunique() > 1:
                    counts = units.str.lower().value_counts().head(5).to_dict()
                    out.append(issue("inconsistent_units", "high", "suspected", [c], int(len(units)), f"'{c}' stores numbers with different unit suffixes {counts}.",
                                     "Convert every value to one unit with explicit conversion factors before analysis; do not compare mixed units."))
    if want("dates"):
        today = today or date.today()
        for c, m in cols.items():
            if m["type"] == "datetime":
                s = df[c].dropna()
                future = int((s > pd.Timestamp(today) + pd.Timedelta(days=1)).sum())
                ancient = int((s < pd.Timestamp("1900-01-01")).sum())
                if future:
                    out.append(issue("future_dates", "medium", "suspected", [c], future, f"{future} date(s) in '{c}' are after the load date {today.isoformat()}.", "Check whether these are scheduled events or entry errors (e.g. swapped day/month)."))
                if ancient:
                    out.append(issue("implausible_dates", "medium", "suspected", [c], ancient, f"{ancient} date(s) in '{c}' are before 1900.", "Check for placeholder dates (e.g. 1900-01-01) used as missing codes."))
    if want("ranges"):
        for c in numeric_columns(ds):
            s = df[c].dropna()
            if not len(s):
                continue
            rules = schema.get(c, {})
            lo, hi = rules.get("min"), rules.get("max")
            if lo is not None or hi is not None:
                bad = int((s < lo).sum() if lo is not None else 0) + int((s > hi).sum() if hi is not None else 0)
                if bad:
                    out.append(issue("out_of_range", "high", "confirmed", [c], bad, f"{bad} value(s) in '{c}' are outside the declared range [{lo}, {hi}].", "Verify each out-of-range value at its source."))
                continue
            name = c.lower()
            if re.search(r"(^|_|\b)age($|_|\b)", name) and ((s < 0) | (s > 120)).any():
                out.append(issue("implausible_values", "medium", "suspected", [c], int(((s < 0) | (s > 120)).sum()), f"'{c}' has ages below 0 or above 120.", "Declare a valid range in dataset.schema and verify these values."))
            elif re.search(r"(pct|percent|percentage)", name) and ((s < 0) | (s > 100)).any():
                out.append(issue("implausible_values", "medium", "suspected", [c], int(((s < 0) | (s > 100)).sum()), f"'{c}' looks like a percentage but has values outside 0-100.", "Check whether some values are fractions (0-1) and others percentages."))
            elif re.search(r"(^|_|\b)(count|quantity|qty|price|amount|duration|weight|height|length|distance)($|_|\b)", name) and (s < 0).any():
                out.append(issue("implausible_values", "low", "suspected", [c], int((s < 0).sum()), f"'{c}' has negative values, which is unusual for this kind of measure.", "Confirm whether negatives are legitimate (refunds, corrections) or errors."))
    if want("extremes"):
        for c in numeric_columns(ds):
            s = df[c].dropna()
            if len(s) < 8 or cols[c]["type"] == "binary":
                continue
            med = float(np.median(s))
            mad = float(np.median(np.abs(s - med)))
            if mad == 0:
                continue
            rz = 0.6745 * (s - med) / mad
            extreme = int((np.abs(rz) > 10).sum())
            if extreme:
                out.append(issue("potential_measurement_error", "low", "statistical_anomaly", [c], extreme,
                                 f"{extreme} value(s) in '{c}' lie more than 10 robust standard deviations (MAD-based) from the median {med:.6g}.",
                                 "Review these observations; they may be entry or unit errors, or genuine rare events. They were not removed."))
    if want("correlated"):
        num = [c for c in numeric_columns(ds) if df[c].nunique() > 2][:60]
        if len(num) >= 2:
            corr = df[num].corr(min_periods=10).abs()
            pairs = []
            for i, a in enumerate(num):
                for b in num[i + 1:]:
                    v = corr.loc[a, b]
                    if pd.notna(v) and v >= 0.98 and a != target and b != target:
                        pairs.append((a, b, float(v)))
            for a, b, v in pairs[:10]:
                out.append(issue("redundant_features", "low", "suspected", [a, b], None, f"'{a}' and '{b}' are almost perfectly correlated (|r| = {v:.4f}); one may be derived from the other.",
                                 "Keep one for modelling or confirm both are independently measured; near-duplicates inflate coefficient uncertainty."))
    if target and target in df.columns:
        out.extend(target_checks(ds, target))
    if want("pii"):
        out.extend(pii_checks(ds))
    if want("injection") and ds.meta.get("instruction_like_content"):
        hits = ds.meta["instruction_like_content"]
        out.append(issue("instruction_like_content", "medium", "risk", sorted({h["column"] for h in hits})[:10], len(hits),
                         f"{len(hits)} cell(s) or column name(s) contain instruction-like text (e.g. '{hits[0]['snippet']}'). QUANTUM treated it as data and did not act on it.",
                         "Review the source of this text; never forward raw cells from this dataset to a language model."))
    if n < 30:
        out.append(issue("small_sample", "medium", "risk", [], n, f"Only {n} rows: estimates will be imprecise and many tests underpowered.", "Treat results as exploratory; collect more data before drawing conclusions."))
    out.sort(key=lambda i: (SEVERITY_ORDER[i["severity"]], i["check"]))
    summary = {
        "rows": n,
        "columns": int(df.shape[1]),
        "issues": len(out),
        "by_severity": {s: sum(1 for i in out if i["severity"] == s) for s in SEVERITY_ORDER},
        "by_category": {k: sum(1 for i in out if i["category"] == k) for k in ("confirmed", "suspected", "statistical_anomaly", "risk")},
        "cells_missing": int(df.isna().sum().sum()),
        "cells_total": int(df.size),
        "duplicate_rows": int(df.duplicated().sum()),
    }
    return {"issues": out, "summary": summary}


def target_checks(ds: Dataset, target: str) -> list[dict]:
    df, cols = ds.frame, ds.meta["columns"]
    out: list[dict] = []
    y = df[target]
    mask = y.notna()
    if cols[target]["type"] in {"categorical", "boolean", "binary"} or (cols[target]["type"] == "integer" and y.nunique() <= 10):
        share = y.value_counts(normalize=True)
        if len(share) >= 2 and share.iloc[-1] < 0.1:
            out.append(issue("class_imbalance", "high" if share.iloc[-1] < 0.02 else "medium", "risk", [target], int(y.value_counts().iloc[-1]),
                             f"The rarest class of '{target}' ('{share.index[-1]}') is {share.iloc[-1]:.1%} of labelled rows (majority {share.iloc[0]:.1%}).",
                             "Use stratified splits and metrics such as balanced accuracy, recall per class and PR-AUC; accuracy alone is misleading."))
        classification = True
    else:
        classification = False
    for c, m in cols.items():
        if c == target:
            continue
        x = df[c]
        both = mask & x.notna()
        if both.sum() < 10:
            continue
        reason = None
        if m["type"] == "identifier":
            continue
        if m["type"] in {"numeric", "integer", "binary"} and not classification and cols[target]["type"] in {"numeric", "integer"}:
            r = np.corrcoef(x[both].astype(float), y[both].astype(float))[0, 1]
            if np.isfinite(r) and abs(r) >= 0.98:
                reason = f"correlates with the target at |r| = {abs(r):.4f}"
        elif classification:
            nun = x[both].nunique()
            if nun <= max(2, int(0.5 * both.sum())):
                purity = y[both].groupby(x[both].astype(str)).agg(lambda s: s.value_counts().iloc[0]).sum() / both.sum()
                base = y[both].value_counts(normalize=True).iloc[0]
                if purity >= 0.99 and base < 0.95:
                    reason = f"determines the target in {purity:.1%} of rows (majority-class rate {base:.1%})"
            if reason is None and m["type"] in {"numeric", "integer"} and y[both].nunique() == 2:
                from sklearn.metrics import roc_auc_score

                pos = y[both].astype(str) == str(y[both].value_counts().index[-1])
                try:
                    auc = roc_auc_score(pos, x[both].astype(float))
                except ValueError:
                    auc = 0.5
                if max(auc, 1 - auc) >= 0.995:
                    reason = f"separates the two target classes almost perfectly on its own (single-feature AUC {max(auc, 1 - auc):.4f})"
        if reason:
            out.append(issue("target_leakage", "critical", "risk", [c, target], None,
                             f"'{c}' {reason}. A single feature this predictive usually encodes the outcome itself or information recorded after it.",
                             f"Confirm '{c}' is available at prediction time and is not derived from '{target}'; otherwise exclude it before training."))
        elif LEAK_NAMES.search(c) or target.lower() in c.lower():
            out.append(issue("possible_post_outcome_feature", "medium", "risk", [c, target], None,
                             f"The name '{c}' suggests information that may only exist after the outcome is known.",
                             "Check when this field is recorded relative to the prediction time; exclude it if it is unavailable when predicting."))
    return out


def pii_checks(ds: Dataset) -> list[dict]:
    df = ds.frame
    out: list[dict] = []
    for c in df.columns:
        for kind, pattern in PII_NAMES.items():
            if pattern.search(str(c)):
                sev = {"direct_identifier": "high", "special_category": "high", "protected_attribute": "medium", "quasi_identifier": "medium"}[kind]
                advice = {
                    "direct_identifier": "Remove or pseudonymise before sharing; do not send it to an external model.",
                    "quasi_identifier": "Coarsen (e.g. year of birth, region) before sharing; combinations can re-identify people.",
                    "protected_attribute": "Do not use as a model input for decisions about people without a documented fairness review; it may be needed only to audit fairness.",
                    "special_category": "Process only with a lawful basis and access controls; keep out of external model prompts.",
                }[kind]
                out.append(issue("sensitive_data", sev, "risk", [str(c)], None, f"Column '{c}' looks like a {kind.replace('_', ' ')}.", advice))
                break
        s = df[c]
        if pd.api.types.is_string_dtype(s.dtype) or s.dtype == object:
            vals = s.dropna().astype(str).str.strip().head(500)
            if not len(vals):
                continue
            for label, pattern in PII_VALUES.items():
                hits = vals[vals.str.fullmatch(pattern)]
                if label == "payment-card number":
                    hits = hits[hits.map(_luhn)]
                if len(hits) >= max(1, int(0.5 * len(vals))):
                    out.append(issue("sensitive_data", "high", "risk", [str(c)], int(len(hits)), f"Values in '{c}' look like {label}s ({len(hits)} of {len(vals)} sampled).",
                                     "Treat as personal data: minimise, pseudonymise, and never send raw values to an external model."))
                    break
    seen = set()
    unique = []
    for i in out:
        key = (i["check"], tuple(i["columns"]))
        if key not in seen:
            seen.add(key)
            unique.append(i)
    return unique


def validate_schema(ds: Dataset, schema: dict[str, Any], required: list[str] | None = None, unique: list[str] | None = None) -> list[dict]:
    """Check a dataset against a declared schema: required columns, types, categories, ranges, uniqueness."""
    df, cols = ds.frame, ds.meta["columns"]
    out = []
    for c in required or []:
        if c not in df.columns:
            out.append(issue("missing_column", "critical", "confirmed", [c], None, f"Required column '{c}' is absent.", "Supply a dataset that contains this column or correct the schema."))
    type_map = {"number": {"numeric", "integer", "binary"}, "integer": {"integer", "binary"}, "category": {"categorical", "boolean", "binary"}, "date": {"datetime"}, "boolean": {"boolean", "binary"}, "text": {"text", "categorical", "identifier"}}
    for c, rules in schema.items():
        if c not in df.columns:
            if c not in (required or []):
                out.append(issue("missing_column", "medium", "confirmed", [c], None, f"Schema column '{c}' is absent.", "Check the column name or the file version."))
            continue
        expected = rules.get("type")
        if expected and cols[c]["type"] not in type_map.get(expected, {expected}):
            out.append(issue("type_mismatch", "high", "confirmed", [c], None, f"'{c}' was inferred as {cols[c]['type']}, but the schema declares {expected}.", "Correct the source values or the declared type."))
        if rules.get("nullable") is False and df[c].isna().any():
            out.append(issue("null_violation", "high", "confirmed", [c], int(df[c].isna().sum()), f"'{c}' must not be missing but has {int(df[c].isna().sum())} missing value(s).", "Fill from the source system or correct the schema."))
    for c in unique or []:
        if c in df.columns and df[c].dropna().duplicated().any():
            out.append(issue("uniqueness_violation", "high", "confirmed", [c], int(df[c].dropna().duplicated().sum()), f"'{c}' should be unique but has repeated values.", "Resolve duplicate keys before joining or counting."))
    sub = Dataset(ds.ref, df, {**ds.meta, "schema": schema})
    out.extend(i for i in audit(sub, checks={"categories", "ranges"})["issues"] if i["check"] in {"invalid_category", "out_of_range"})
    out.sort(key=lambda i: SEVERITY_ORDER[i["severity"]])
    return out
