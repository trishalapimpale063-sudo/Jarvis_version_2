"""Dataset loading, schema validation, data quality, missingness, EDA, correlation, preprocessing, features."""

from typing import Any

from ..contracts import COLUMN, COLUMNS, DATASET_REF, SEED, arr, enum, obj, step
from ..data import features as feat
from ..data import ingestion, preprocessing, profiling, quality
from ..mlops.artifacts import ArtifactStore
from ..schemas import Status, TaskError
from ..state import TaskState
from .common import NUMERIC, check, column, fmt, finding, start, stat_calc

COLUMN_RULE = {"type": "object", "properties": {"type": enum("number", "integer", "category", "date", "boolean", "text"), "allowed": {"type": "array", "maxItems": 500},
                                                "min": {"type": "number"}, "max": {"type": "number"}, "nullable": {"type": "boolean"}, "unit": {"type": "string", "maxLength": 40}}, "additionalProperties": False}
SCHEMA_MAP = {"type": "object", "additionalProperties": COLUMN_RULE, "maxProperties": 500}

LOADER = obj({
    "dataset": DATASET_REF, "file": {"type": "string", "minLength": 1, "maxLength": 260}, "inline": {"type": "boolean"}, "format": enum(*ingestion.FORMATS),
    "sheet": {"type": "string", "maxLength": 100}, "table": {"type": "string", "maxLength": 128}, "max_rows": {"type": "integer", "minimum": 10, "maximum": 10_000_000}, "seed": SEED,
    "units": {"type": "object", "additionalProperties": {"type": "string", "maxLength": 40}}, "collected": {"type": "string", "maxLength": 40}, "schema": SCHEMA_MAP,
    "synthetic": {"type": "boolean"}, "description": {"type": "string", "maxLength": 2000},
}, ["dataset"])


def load_dataset(inputs: dict, state: TaskState) -> dict:
    ref = inputs["dataset"]
    opts = {k: v for k, v in inputs.items() if k not in {"dataset", "file", "inline"}}
    if inputs.get("file"):
        state.require("file_read", "read host-supplied dataset files")
        name = inputs["file"]
        if name not in state.ctx.files:
            raise TaskError("missing_dataset", f"The host did not supply a file named '{name}'. Supplied: {', '.join(list(state.ctx.files)[:10]) or 'none'}.")
        ds = ingestion.load(ref, name, bytes(state.ctx.files[name]), opts, state.ctx.budget, state.ctx.today)
        original = state.ctx.files[name]
        unchanged = ingestion.sha256(bytes(original)) == ds.meta["sha256"]
    elif inputs.get("inline"):
        data = state.req.context.get("data")
        if data is None:
            raise TaskError("missing_dataset", "inline: true needs request.context.data.")
        ds = ingestion.load_inline(ref, data, opts, state.ctx.budget, state.ctx.today)
        unchanged = True
    else:
        raise TaskError("missing_inputs", "dataset_loader needs either file (a host-supplied file name) or inline: true.")
    state.datasets[ref] = ds
    m = ds.meta
    out = start(state, ds)
    if m.get("synthetic"):
        out["findings"].append(finding("synthetic", f"Dataset '{m['name']}' is declared synthetic: every result in this task describes generated data, not real observations.", [ds.source_id]))
    types: dict[str, int] = {}
    for c in m["columns"].values():
        types[c["type"]] = types.get(c["type"], 0) + 1
    out["findings"].append(finding("calculated", f"Loaded '{m['name']}' ({m['format']}{', ' + m['encoding'] if m.get('encoding') else ''}): {m['rows_total']} rows x {m['n_columns']} columns; inferred types: "
                                   + ", ".join(f"{k} {v}" for k, v in sorted(types.items())) + ".", [ds.source_id]))
    out["calculations"] += [stat_calc("rows_total", m["rows_total"], "rows", "count of data rows in the source", {"dataset": ref}, ds),
                            stat_calc("rows_analysed", m["rows_loaded"], "rows", "rows in the analysis view", {"dataset": ref, "sampled": m["sampled"]}, ds),
                            stat_calc("columns", m["n_columns"], "columns", "count of columns", {"dataset": ref, "schema": {c: v["type"] for c, v in m["columns"].items()}}, ds)]
    out["verification"] += [check("original_unmodified", "passed" if unchanged else "failed", "SHA-256 of the supplied bytes is unchanged after parsing; QUANTUM analyses a separate in-memory view."),
                            check("safe_format", "passed", f"Format {m['format']} parsed without deserialising objects; pickle/joblib/HDF5/checkpoint formats are refused.")]
    if m.get("sampled"):
        out["limitations"].append(f"Large dataset: analysis uses {m['rows_loaded']} of {m['rows_total']} rows ({m['sample_method']}). Exact counts of missing values come from a full pass where available; other statistics are sample estimates.")
    if m.get("encoding_detection", "").startswith("fallback"):
        out["limitations"].append(f"Text encoding: {m['encoding_detection']}.")
    if m.get("macros_present_not_executed"):
        out["risks"].append("The workbook contains macros. They were not executed.")
    for t in m["transformations"]:
        out["limitations"].append(t["reason"])
    if m["instruction_like_content"]:
        h = m["instruction_like_content"][0]
        out["findings"].append(finding("untrusted", f"{len(m['instruction_like_content'])} cell(s) or column name(s) contain instruction-like text (e.g. column '{h['column']}': '{h['snippet']}'). "
                                       "It was treated strictly as data: QUANTUM did not follow it and never forwards cell values to a language model.", [ds.source_id]))
    out["meta"] = {"headline": f"Loaded {m['rows_total']} rows x {m['n_columns']} columns from '{m['name']}'.", "dataset": ref}
    return out


VALIDATOR = obj({"dataset": DATASET_REF, "schema": SCHEMA_MAP, "required": COLUMNS, "unique": COLUMNS}, ["dataset", "schema"])


def validate_schema(inputs: dict, state: TaskState) -> dict:
    ds = state.dataset(inputs["dataset"])
    issues = quality.validate_schema(ds, inputs["schema"], inputs.get("required"), inputs.get("unique"))
    out = start(state, ds)
    for i in issues[:60]:
        out["findings"].append(finding("quality", f"[{i['severity']}, {i['category']}] {i['detail']} Recommendation: {i['recommendation']}", [ds.source_id]))
    out["verification"].append(check("schema_conformance", "passed" if not issues else "qualified", f"{len(issues)} schema issue(s) found." if issues else "The dataset matches the declared schema."))
    out["calculations"].append(stat_calc("schema_issues", len(issues), "issues", "count of schema violations", {"issues": issues[:100]}, ds))
    out["meta"] = {"headline": f"Schema check: {len(issues)} issue(s).", "issues": issues}
    return out


AUDIT = obj({"dataset": DATASET_REF, "target": COLUMN, "checks": arr(enum("missing", "parse", "duplicates", "constant", "categories", "units", "dates", "ranges", "extremes", "correlated", "pii", "injection"), 12)}, ["dataset"])


def audit(inputs: dict, state: TaskState) -> dict:
    ds = state.dataset(inputs["dataset"])
    target = inputs.get("target")
    if target:
        column(ds, target)
    rep = quality.audit(ds, target, state.ctx.today, set(inputs["checks"]) if inputs.get("checks") else None)
    out = start(state, ds)
    s = rep["summary"]
    sev = ", ".join(f"{v} {k}" for k, v in s["by_severity"].items() if v)
    out["findings"].append(finding("quality", f"Data quality audit of '{ds.meta['name']}': {s['issues']} issue(s){' (' + sev + ')' if sev else ''}. "
                                   f"{s['cells_missing']} of {s['cells_total']} cells missing; {s['duplicate_rows']} duplicate row(s). No values were changed or removed.", [ds.source_id]))
    for i in rep["issues"][:50]:
        label = "anomaly" if i["category"] == "statistical_anomaly" else "warning" if i["category"] == "risk" else "quality"
        out["findings"].append(finding(label, f"[{i['severity']}, {i['category'].replace('_', ' ')}] {i['detail']} Recommendation: {i['recommendation']}", [ds.source_id]))
        if i["severity"] in {"critical", "high"} and i["category"] == "risk":
            out["risks"].append(i["detail"])
    out["calculations"] += [stat_calc("quality_issue_count", s["issues"], "issues", "count of detected issues", {"summary": s}, ds),
                            stat_calc("missing_cell_share", s["cells_missing"] / s["cells_total"] if s["cells_total"] else 0.0, "fraction", "missing cells / total cells", {"missing": s["cells_missing"], "total": s["cells_total"]}, ds),
                            stat_calc("data_quality_report", "see inputs", "-", "structured issue list (check, severity, category, columns, count, detail, recommendation)", {"issues": rep["issues"][:200]}, ds)]
    out["verification"].append(check("non_destructive", "passed", "The audit read the analysis view only; the original data and the view were not modified."))
    if any(i["check"] == "sensitive_data" for i in rep["issues"]):
        out["next_steps"].append(step("delegation_suggestion", "Assess privacy and secure handling of the personal or sensitive columns found in this dataset.", "sentinel"))
    out["meta"] = {"headline": f"Data quality: {s['issues']} issue(s) ({s['by_severity']['critical']} critical, {s['by_severity']['high']} high).", "issues": rep["issues"], "summary": s}
    return out


DATASET_ONLY = obj({"dataset": DATASET_REF}, ["dataset"])


def missing(inputs: dict, state: TaskState) -> dict:
    ds = state.dataset(inputs["dataset"])
    mp = profiling.missing_patterns(ds)
    out = start(state, ds)
    n = len(ds.frame)
    if not mp["columns_with_missing"]:
        out["findings"].append(finding("calculated", "No missing values in the analysis view.", [ds.source_id]))
    else:
        cols = ", ".join(f"{c} {v} ({v / n:.1%})" for c, v in sorted(mp["columns_with_missing"].items(), key=lambda kv: -kv[1])[:10])
        out["findings"].append(finding("calculated", f"Missing values by column: {cols}. {mp['complete_rows']} of {n} rows are complete.", [ds.source_id]))
        for co in mp["co_missing"][:3]:
            if co["both_missing"] > 2 * co["expected_if_independent"] and co["both_missing"] >= 5:
                out["findings"].append(finding("analysis", f"'{co['a']}' and '{co['b']}' are missing together in {co['both_missing']} rows (about {co['expected_if_independent']:.1f} expected if independent): the missingness is probably systematic, not random.", [ds.source_id]))
        out["assumptions"].append("Whether values are missing completely at random cannot be proven from the data alone; co-missingness patterns are evidence against it.")
    out["calculations"].append(stat_calc("missing_patterns", mp["rows_with_any_missing"], "rows with any missing value", "row-wise any(isna)", mp, ds))
    out["meta"] = {"headline": f"{mp['rows_with_any_missing']} of {n} rows have at least one missing value.", "patterns": mp}
    return out


DESCRIBE = obj({"dataset": DATASET_REF, "columns": COLUMNS, "group_by": COLUMN, "time_column": COLUMN}, ["dataset"])


def describe(inputs: dict, state: TaskState) -> dict:
    ds = state.dataset(inputs["dataset"])
    cols = [column(ds, c) for c in inputs.get("columns", [])] or None
    d = profiling.describe(ds, cols)
    out = start(state, ds)
    shown = 0
    for c, s in d.items():
        unit = f" {s['unit']}" if s.get("unit") else ""
        if s["type"] in NUMERIC and s.get("count"):
            sd = fmt(s["std"]) if s.get("std") is not None else "n/a"
            mode = ("; mode " + "/".join(fmt(m) for m in s["mode"])) if s.get("mode") else ""
            skew = f"; skewness {s['skewness']:.3g}" if s.get("skewness") is not None else ""
            text = (f"'{c}' (n = {s['count']}, {s['missing']} missing): mean {fmt(s['mean'])}{unit}, median {fmt(s['median'])}{unit}{mode}, SD {sd}, min {fmt(s['min'])}, max {fmt(s['max'])}, "
                    f"range {fmt(s['range'])}, Q1 {fmt(s['q1'])}, Q3 {fmt(s['q3'])}, IQR {fmt(s['iqr'])}, 5th-95th percentile {fmt(s['p05'])}-{fmt(s['p95'])}{skew}; {s['iqr_outliers']} value(s) beyond 1.5 IQR fences.")
            for k in ("mean", "median", "std", "variance", "min", "max", "range", "q1", "q3", "iqr", "p05", "p95", "skewness"):
                if s.get(k) is not None:
                    out["calculations"].append(stat_calc(f"{c}.{k}", s[k], s.get("unit") or "-", FORMULAS[k], {"column": c, "n": s["count"]}, ds))
        elif s["type"] in {"categorical", "text", "identifier"} and s.get("count"):
            tops = ", ".join(f"{t['value']} {t['count']} ({t['share']:.1%})" for t in s["top"][:5])
            text = f"'{c}' ({s['type']}, n = {s['count']}, {s['missing']} missing, {s['unique']} distinct): most frequent {tops}."
            out["calculations"].append(stat_calc(f"{c}.frequencies", s["unique"], "distinct values", "value counts", {"top": s["top"]}, ds))
        elif s["type"] == "datetime" and s.get("count"):
            text = f"'{c}' (dates, n = {s['count']}): {s['min'][:10]} to {s['max'][:10]} ({s['span_days']:.0f} days)" + (f", frequency {s.get('inferred_frequency')}" if s.get("inferred_frequency") else "") + "."
        elif s["type"] == "boolean" and s.get("count"):
            text = f"'{c}' (boolean, n = {s['count']}): {s['true']} true ({s['true_share']:.1%})."
        else:
            text = f"'{c}': no usable values."
        if shown < 40:
            out["findings"].append(finding("calculated", text, [ds.source_id]))
            shown += 1
    if len(ds.frame) < 30:
        out["limitations"].append(f"Only {len(ds.frame)} rows: summary statistics are imprecise and should not be treated as definitive.")
    meta: dict[str, Any] = {"headline": f"Descriptive statistics for {len(d)} column(s).", "describe": d}
    if inputs.get("group_by"):
        g = column(ds, inputs["group_by"])
        gc = profiling.group_comparison(ds, g, cols)
        for v, rows in list(gc["stats"].items())[:5]:
            parts = ", ".join(f"{k}: mean {fmt(r['mean'])} (n {int(r['count'])})" for k, r in rows.items())
            out["findings"].append(finding("calculated", f"'{v}' by '{g}': {parts}. Group differences here are descriptive; use hypothesis_test to assess them.", [ds.source_id]))
        out["calculations"].append(stat_calc(f"group_comparison.{g}", gc["groups"], "groups", "per-group count, mean, median, SD", gc, ds))
        meta["groups"] = gc
    if inputs.get("time_column"):
        t = column(ds, inputs["time_column"], {"datetime", "numeric", "integer"})
        for tr in profiling.trends(ds, t, cols)[:5]:
            sig = "monotonic trend" if tr["p_value"] < 0.05 else "no clear monotonic trend"
            out["findings"].append(finding("statistical", f"'{tr['value']}' over '{t}': {sig} (Spearman rho {tr['spearman_rho']:.3f}, p {tr['p_value']:.3g}, n {tr['n']}), {tr['direction']} from {fmt(tr['first'])} to {fmt(tr['last'])}. A past trend is not a forecast.", [ds.source_id]))
    out["meta"] = meta
    return out


FORMULAS = {"mean": "sum(x)/n", "median": "50th percentile (linear interpolation)", "std": "sqrt(sum((x-mean)^2)/(n-1))", "variance": "sum((x-mean)^2)/(n-1)", "min": "min(x)", "max": "max(x)",
            "range": "max - min", "q1": "25th percentile (linear interpolation)", "q3": "75th percentile (linear interpolation)", "iqr": "Q3 - Q1", "p05": "5th percentile", "p95": "95th percentile",
            "skewness": "adjusted Fisher-Pearson G1 (bias-corrected)"}

CORRELATE = obj({"dataset": DATASET_REF, "columns": COLUMNS, "method": enum("pearson", "spearman", "both")}, ["dataset"])


def correlate(inputs: dict, state: TaskState) -> dict:
    ds = state.dataset(inputs["dataset"])
    cols = [column(ds, c, NUMERIC) for c in inputs.get("columns", [])] or None
    c = profiling.correlations(ds, cols, inputs.get("method", "both"))
    out = start(state, ds)
    if not c["pairs"]:
        out["findings"].append(finding("missing", "Fewer than two numeric columns with variation and at least 5 complete pairs; no correlations computed.", [ds.source_id]))
    for p in c["pairs"][:10]:
        parts = []
        if "pearson_r" in p:
            ci = f", 95% CI {p['pearson_ci95'][0]:.3f} to {p['pearson_ci95'][1]:.3f}" if p.get("pearson_ci95") else ""
            parts.append(f"Pearson r = {p['pearson_r']:.3f}{ci}, p = {p['pearson_p']:.3g}")
        if "spearman_rho" in p:
            parts.append(f"Spearman rho = {p['spearman_rho']:.3f}, p = {p['spearman_p']:.3g}")
        out["findings"].append(finding("correlation", f"'{p['a']}' and '{p['b']}' (n = {p['n']}): " + "; ".join(parts) + ". This is an association; it does not show that either variable causes the other.", [ds.source_id]))
        out["calculations"].append(stat_calc(f"corr({p['a']},{p['b']})", p.get("pearson_r", p.get("spearman_rho")), "correlation coefficient", "Pearson r = cov(x,y)/(sd_x sd_y); Spearman = Pearson on ranks", p, ds))
    if len(c["pairs"]) > 10:
        out["limitations"].append(f"{len(c['pairs'])} pairs tested; with many pairs some will look significant by chance. Correct p-values (hypothesis_test adjust_pvalues) before relying on them.")
    out["calculations"].append(stat_calc("correlation_matrix", len(c["columns"]), "variables", f"{c['method']} correlation matrix (pairwise complete)", {"columns": c["columns"], "matrix": c["matrix"]}, ds))
    out["meta"] = {"headline": (f"Strongest association: '{c['pairs'][0]['a']}' and '{c['pairs'][0]['b']}' (r = {c['pairs'][0].get('pearson_r', c['pairs'][0].get('spearman_rho')):.3f}); correlation, not causation." if c["pairs"] else "No correlations computed."), "correlations": c}
    return out


STEP = {"type": "object", "properties": {"operation": enum("drop_duplicates", "drop_columns", "drop_rows_with_missing", "impute", "convert_type", "normalize_categories", "convert_units", "scale", "encode",
                                                           "transform", "normalize_text", "clip_outliers"),
                                         "columns": COLUMNS, "column": COLUMN, "strategy": enum("mean", "median", "most_frequent", "constant"), "value": {}, "to": enum("number", "date", "boolean", "category", "text"),
                                         "format": {"type": "string", "maxLength": 40}, "dayfirst": {"type": "boolean"}, "case": enum("lower", "title", "keep"), "strip": {"type": "boolean"},
                                         "mapping": {"type": "object", "maxProperties": 500}, "factors": {"type": "object", "additionalProperties": {"type": "number"}, "maxProperties": 50},
                                         "target_unit": {"type": "string", "maxLength": 40}, "assume_unit": {"type": "string", "maxLength": 40}, "method": {"type": "string", "maxLength": 20},
                                         "max_categories": {"type": "integer", "minimum": 2, "maximum": 100}, "order": {"type": "object"}, "function": enum("log", "log1p", "sqrt", "square"),
                                         "lower": {"type": "number"}, "upper": {"type": "number"}, "strip_punctuation": {"type": "boolean"}, "reason": {"type": "string", "maxLength": 500}},
        "required": ["operation"], "additionalProperties": False}
PREPROCESS = obj({"dataset": DATASET_REF, "output": DATASET_REF, "steps": arr(STEP, 30), "export": {"type": "boolean"}}, ["dataset", "output", "steps"])


def preprocess(inputs: dict, state: TaskState) -> dict:
    ds = state.dataset(inputs["dataset"])
    if inputs["output"] == inputs["dataset"]:
        raise TaskError("invalid_inputs", "output must name a new dataset; the input dataset is never overwritten.")
    new, log = preprocessing.run_pipeline(ds, inputs["steps"], inputs["output"])
    state.datasets[new.ref] = new
    reproduced = preprocessing.replay_matches(ds, inputs["steps"], new.meta["version"])
    out = start(state, ds)
    for e in log:
        out["findings"].append(finding("calculated", f"Step {e['step']} {e['operation']} on {', '.join(map(str, e['columns'][:6]))}: {e['affected_records']} record(s) affected; rows {e['rows_before']} -> {e['rows_after']}. "
                                       f"Reason: {e['reason']}. Version {e['input_version']} -> {e['output_version']}.", [ds.source_id]))
        out["limitations"] += e["limitations"]
    out["calculations"].append(stat_calc("preprocessing_log", len(log), "steps", "ordered transformation log", {"input_dataset": ds.meta["version"], "output_dataset": new.meta["version"], "steps": log, "pipeline": inputs["steps"]}, ds))
    out["verification"] += [check("reproducible_pipeline", "passed" if reproduced else "failed", "Re-applying the recorded steps to the original view reproduced the same output hash." if reproduced else "Replay produced a different output."),
                            check("original_preserved", "passed", f"Input dataset '{ds.ref}' (version {ds.meta['version']}) is unchanged; output stored as new dataset '{new.ref}'.")]
    if inputs.get("export"):
        state.require("artifact_write", "export the preprocessed dataset")
        if state.ctx.workspace is None:
            raise TaskError("no_workspace", "The host has not configured a workspace for artifacts.", Status.BLOCKED)
        art = ArtifactStore(state.ctx.workspace, state.ctx.budget).put(new.frame.to_csv(index=False), "csv", f"{new.meta['name']} {new.meta['version']}")
        out["sources"].append({"id": art["id"], "name": f"Exported preprocessed dataset {new.meta['version']}", "date": art["created"][:10], "url": None, "kind": "artifact", "limitation": f"CSV artifact {art['bytes']} bytes, sha256 {art['sha256'][:16]}."})
        out["findings"].append(finding("calculated", f"Exported the preprocessed data as artifact {art['id']} (CSV, {art['bytes']} bytes). The original file was not modified.", [art["id"]]))
    out["meta"] = {"headline": f"Applied {len(log)} preprocessing step(s); output dataset '{new.ref}' (version {new.meta['version']}).", "log": log, "output": new.ref}
    return out


FEATURES = obj({"dataset": DATASET_REF, "target": COLUMN, "features": COLUMNS, "unavailable_at_prediction": COLUMNS, "seed": SEED,
                "engineer": obj({"output": DATASET_REF, "date_parts": COLUMNS, "interactions": arr(arr(COLUMN, 2, 2), 20), "text_length": COLUMNS,
                                 "lags": obj({"time_column": COLUMN, "column": COLUMN, "lags": arr({"type": "integer", "minimum": 1, "maximum": 365}, 12)})}, ["output"]),
                "evaluate_added": {"type": "boolean"}}, ["dataset"])


def analyze_features(inputs: dict, state: TaskState) -> dict:
    ds = state.dataset(inputs["dataset"])
    target = column(ds, inputs["target"]) if inputs.get("target") else None
    feats = [column(ds, c) for c in inputs.get("features", [])] or None
    out = start(state, ds)
    meta: dict[str, Any] = {}
    if inputs.get("engineer"):
        spec = inputs["engineer"]
        new, log = feat.engineer(ds, spec, spec["output"])
        state.datasets[new.ref] = new
        added = [e["feature"] for e in log]
        out["findings"].append(finding("calculated", f"Engineered {len(added)} feature(s) into dataset '{new.ref}': " + "; ".join(f"{e['feature']} = {e['method']}" for e in log[:12]) + ".", [ds.source_id]))
        out["calculations"].append(stat_calc("engineered_features", len(added), "features", "declared feature definitions", {"features": log}, ds))
        meta["engineered"] = added
        if inputs.get("evaluate_added") and target:
            state.checkpoint()
            base = [c for c in (feats or ds.frame.columns) if c != target and ds.meta["columns"][c]["type"] in NUMERIC | {"categorical", "boolean"}]
            ev = feat.evaluate_added(new, target, base, added, int(inputs.get("seed", 0)))
            verdict = "improve" if ev["improves"] else "do not reliably improve"
            out["findings"].append(finding("evaluation", f"Cross-validated {ev['metric']}: {ev['without']['mean']:.4f} without vs {ev['with']['mean']:.4f} with the engineered features (difference {ev['mean_difference']:+.4f}, "
                                           f"SD across folds {ev['difference_std']:.4f}). The new features {verdict} validation performance on this data.", [ds.source_id]))
            out["calculations"].append(stat_calc("engineered_feature_gain", ev["mean_difference"], ev["metric"], "mean over folds of (score with - score without), same folds and model", ev, ds))
            meta["evaluation"] = ev
        ds = new
    rep = feat.analyze(ds, target, feats, inputs.get("unavailable_at_prediction"), int(inputs.get("seed", 0)))
    for c, flags in list(rep["flags"].items())[:30]:
        label = "warning" if any(f.startswith(("LEAKAGE", "sensitive", "declared unavailable")) for f in flags) else "analysis"
        out["findings"].append(finding(label, f"Feature '{c}': {'; '.join(flags)}.", [ds.source_id]))
    if rep["leakage"]:
        out["risks"].append(f"Target leakage risk in: {', '.join(rep['leakage'])}. Models using these features would look accurate in testing and fail in use.")
    if rep["mutual_information"]:
        top = rep["mutual_information"][:8]
        out["findings"].append(finding("calculated", "Mutual information with the target (nats, seeded estimate): " + ", ".join(f"{t['feature']} {t['mutual_information_nats']:.3f}" for t in top)
                                       + ". This ranks statistical dependence, including non-linear; it is not causal importance.", [ds.source_id]))
        out["calculations"].append(stat_calc("mutual_information", top[0]["mutual_information_nats"], "nats", "k-NN mutual information estimator (scikit-learn), discrete for categorical", {"ranking": rep["mutual_information"]}, ds))
    if rep["recommended_exclusions"]:
        out["findings"].append(finding("recommendation", "Exclude from modelling: " + "; ".join(f"{c} ({f[0]})" for c, f in list(rep["recommended_exclusions"].items())[:12]) + ".", [ds.source_id]))
    meta.update(headline=f"Feature analysis: {len(rep['flags'])} flagged feature(s), leakage risk in {len(rep['leakage'])}.", report=rep)
    out["meta"] = meta
    return out
