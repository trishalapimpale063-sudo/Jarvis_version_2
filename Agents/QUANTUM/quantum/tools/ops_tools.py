"""Visualization, drift, experiment design and tracking, resources, references, registry listing, reports."""

import json
from typing import Any

from .. import knowledge
from ..contracts import COLUMN, COLUMNS, DATASET_REF, arr, enum, obj, step
from ..experiments import design as exp_design
from ..experiments.tracking import Tracker, reproducibility
from ..mlops import drift as drift_mod
from ..mlops.artifacts import ArtifactStore
from ..mlops.registry import ModelRegistry
from ..runtime import budgets, hardware
from ..schemas import Status, TaskError
from ..state import TaskState
from ..viz import specs, svg
from .common import check, fmt, finding, start, stat_calc

CHART = obj({"chart": enum("histogram", "bar", "line", "scatter", "box", "heatmap"), "x": COLUMN, "y": COLUMN, "color": COLUMN, "columns": COLUMNS, "bins": {"type": "integer", "minimum": 2, "maximum": 100},
             "aggregate": enum("mean", "sum", "median", "count"), "method": enum("pearson", "spearman")}, ["chart"])
VIZ = obj({"dataset": DATASET_REF, "charts": arr(CHART, 12), "auto": {"type": "boolean"}, "target": COLUMN, "group_by": COLUMN, "export_svg": {"type": "boolean"}}, ["dataset"])


def visualize(inputs: dict, state: TaskState) -> dict:
    ds = state.dataset(inputs["dataset"])
    reqs = list(inputs.get("charts") or [])
    if inputs.get("auto") or not reqs:
        from ..data.profiling import suggest_charts

        reqs += suggest_charts(ds, inputs.get("target"), inputs.get("group_by"))
    out = start(state, ds)
    store = None
    if inputs.get("export_svg"):
        state.require("artifact_write", "export chart files")
        if state.ctx.workspace is None:
            raise TaskError("no_workspace", "The host has not configured a workspace for artifacts.", Status.BLOCKED)
        store = ArtifactStore(state.ctx.workspace, state.ctx.budget)
    made, written = [], 0.0
    for r in reqs[:12]:
        for key in ("x", "y", "color"):
            if r.get(key) and r[key] not in ds.frame.columns:
                raise TaskError("unknown_column", f"Chart column '{r[key]}' is not in the dataset.")
        try:
            spec = specs.clean(specs.from_request(ds, r))
        except (ValueError, KeyError, TypeError) as exc:
            out["limitations"].append(f"Chart {r.get('chart')} on {r.get('x')}/{r.get('y')} skipped: {str(exc)[:120]}")
            continue
        integrity = spec.get("integrity") or {}
        if integrity and not integrity.get("consistent", True):
            out["verification"].append(check(f"chart_integrity:{spec['title'][:60]}", "failed", f"Aggregates do not reconcile: {integrity}"))
        if store is not None:
            art = store.put(svg.render(spec), "svg", spec["title"], written)
            written += art["bytes"] / 2**20
            spec["artifact_id"] = art["id"]
        made.append(spec)
        out["calculations"].append(stat_calc(f"visualization:{spec['chart_type']}:{spec['title'][:80]}", spec["chart_type"], "-", spec["aggregation"], spec, ds))
    out["findings"].append(finding("analysis", f"Prepared {len(made)} chart specification(s) for the Visual Hub: " + "; ".join(f"{s['chart_type']} '{s['title']}'" for s in made[:8]) + "."
                                   + (f" SVG files stored as artifacts ({written:.2f} MB)." if store is not None else ""), [ds.source_id]))
    out["verification"].append(check("chart_integrity", "passed" if all((s.get("integrity") or {}).get("consistent", True) for s in made) else "failed",
                                     "Bar and histogram value axes start at zero; embedded marks capped at 500 (sampling stated); counts reconcile with the data where checked."))
    out["meta"] = {"headline": f"{len(made)} visualization spec(s) generated.", "specs": made}
    return out


DRIFT = obj({"baseline": DATASET_REF, "current": DATASET_REF, "columns": COLUMNS, "alpha": {"type": "number", "minimum": 0.0001, "maximum": 0.2},
             "performance": obj({"classification": {"type": "boolean"}, "baseline_truth": {"type": "array"}, "baseline_pred": {"type": "array"}, "current_truth": {"type": "array"}, "current_pred": {"type": "array"}})}, ["baseline", "current"])


def drift(inputs: dict, state: TaskState) -> dict:
    b, c = state.dataset(inputs["baseline"]), state.dataset(inputs["current"])
    types = {k: m["type"] for k, m in b.meta["columns"].items()}
    rep = drift_mod.compare(b.frame, c.frame, types, inputs.get("columns"), inputs.get("alpha", 0.01))
    out = start(state, b)
    out["sources"].append(c.source())
    sid = [b.source_id, c.source_id]
    out["findings"].append(finding("statistical", f"Drift check, baseline '{b.meta['name']}' ({len(b.frame)} rows) vs current '{c.meta['name']}' ({len(c.frame)} rows): {len(rep['drifted'])} of {len(rep['features'])} feature(s) shifted ({rep['rule']}).", sid))
    for col in rep["drifted"][:15]:
        e = rep["features"][col]
        detail = f"PSI {e['psi']:.3f} ({e['psi_label']})"
        if "ks_p_value" in e:
            detail += f", KS p {fmt(e['ks_p_value'])}, median {fmt(e['baseline_median'])} -> {fmt(e['current_median'])}"
        if e.get("new_categories"):
            detail += f", new categories {e['new_categories'][:5]}"
        if abs(e["missing_rate_current"] - e["missing_rate_baseline"]) > 0.1:
            detail += f", missing rate {e['missing_rate_baseline']:.1%} -> {e['missing_rate_current']:.1%}"
        out["findings"].append(finding("statistical", f"'{col}' drifted: {detail}.", sid))
    if rep["missing_columns"] or rep["new_columns"]:
        out["findings"].append(finding("quality", f"Schema change: missing {rep['missing_columns'][:10]}, new {rep['new_columns'][:10]}.", sid))
    out["calculations"].append(stat_calc("drift_report", len(rep["drifted"]), "features drifted", rep["rule"], rep, b))
    if inputs.get("performance"):
        p = inputs["performance"]
        pc = drift_mod.performance_change(p["baseline_truth"], p["baseline_pred"], p["current_truth"], p["current_pred"], bool(p.get("classification", True)))
        out["findings"].append(finding("evaluation", f"Performance {pc['metric']}: {fmt(pc['baseline'])} -> {fmt(pc['current'])}" + (" — deteriorated." if pc["deteriorated"] else " — no material deterioration."), sid))
        out["calculations"].append(stat_calc("performance_change", pc.get("change", pc.get("relative_change")), pc["metric"], "current - baseline", pc, b))
    out["limitations"].append("Drift is a reason to investigate and re-evaluate, not an automatic reason to retrain; QUANTUM did not retrain or change any model.")
    out["meta"] = {"headline": f"Drift: {len(rep['drifted'])} feature(s) shifted.", "report": rep}
    return out


EXPERIMENT = obj({"kind": enum(*exp_design.CONFOUNDERS), "objective": {"type": "string", "minLength": 3, "maxLength": 2000}, "hypothesis": {"type": "string", "maxLength": 2000},
                  "null_hypothesis": {"type": "string", "maxLength": 2000}, "independent_variables": arr({"type": "string", "maxLength": 200}, 10), "dependent_variables": arr({"type": "string", "maxLength": 200}, 10),
                  "control": {"type": "string", "maxLength": 500}, "primary_metric": {"type": "string", "maxLength": 200}, "unit": {"type": "string", "maxLength": 100}, "outcome_type": enum("continuous", "binary"),
                  "effect_size": {"type": "number", "exclusiveMinimum": 0}, "baseline_rate": {"type": "number", "exclusiveMinimum": 0, "exclusiveMaximum": 1}, "target_rate": {"type": "number", "exclusiveMinimum": 0, "exclusiveMaximum": 1},
                  "arms": {"type": "integer", "minimum": 2, "maximum": 10}, "alpha": {"type": "number", "minimum": 0.001, "maximum": 0.2}, "power": {"type": "number", "minimum": 0.5, "maximum": 0.99},
                  "known_confounders": arr({"type": "string", "maxLength": 200}, 20), "randomisation": {"type": "string", "maxLength": 500}, "stopping": arr({"type": "string", "maxLength": 500}, 10),
                  "resources": {"type": "object"}}, ["objective"])


def design_experiment(inputs: dict, state: TaskState) -> dict:
    plan = exp_design.design(inputs)
    out = start(state)
    size = plan["sampling"]
    n = f" Sample size: {size['per_group']} per group ({size['total']} total) for power {size['power_analysis'].get('power', size['power_analysis'].get('achieved_power', 0.8)):.0%}." if size.get("per_group") else f" {size.get('note', '')}"
    out["findings"].append(finding("proposed", f"{plan['kind'].replace('_', ' ').capitalize()} plan for: {plan['objective']}. Hypothesis: {plan['hypothesis']} (H0: {plan['null_hypothesis']}). "
                                   f"Change {', '.join(plan['independent_variables'])}; measure {', '.join(plan['dependent_variables'])} (primary: {plan['primary_metric']}); control: {plan['control_condition']}.{n} Analysis: {plan['analysis_plan']}.", ["task-input"]))
    out["findings"].append(finding("proposed", "Confounders and controls: " + "; ".join(f"{c['factor']} -> {c['control']}" for c in plan["confounders"]) + ".", ["task-input"]))
    out["calculations"].append(stat_calc("experiment_plan", plan["kind"], "-", "PROPOSED plan (not executed)", plan, None) | {"basis": "hypothetical"})
    out["limitations"].append("This is a proposed design. No experiment has been run and no result exists until the data are collected and analysed.")
    out["next_steps"].append(step("action_proposal", "Approve the plan, then schedule data collection (CHRONOS can coordinate timing and resources)."))
    out["meta"] = {"headline": f"Proposed {plan['kind'].replace('_', ' ')} design (not executed).", "plan": plan}
    return out


TRACKER = {"oneOf": [obj({"operation": {"const": "list"}, "experiment": {"type": "string", "maxLength": 80}, "limit": {"type": "integer", "minimum": 1, "maximum": 200}}, ["operation"]),
                     obj({"operation": {"const": "compare"}, "runs": arr({"type": "string", "pattern": r"^run-[0-9a-f]{12}$"}, 20), "metrics": arr({"type": "string", "maxLength": 120}, 20)}, ["operation", "runs", "metrics"]),
                     obj({"operation": {"const": "reproducibility"}, "runs": arr({"type": "string", "pattern": r"^run-[0-9a-f]{12}$"}, 2, 2), "metrics": arr({"type": "string", "maxLength": 120}, 20)}, ["operation", "runs", "metrics"])]}


def track(inputs: dict, state: TaskState) -> dict:
    if state.ctx.workspace is None:
        raise TaskError("no_workspace", "The host has not configured a workspace, so there is no experiment history.", Status.BLOCKED)
    t = Tracker(state.ctx.workspace)
    out = start(state)
    if inputs["operation"] == "list":
        runs = t.list_runs(inputs.get("experiment"), inputs.get("limit", 20))
        out["findings"].append(finding("calculated", f"{len(runs)} tracked run(s)" + (f" in '{inputs['experiment']}'" if inputs.get("experiment") else "") + ": " + ", ".join(f"{r['id']} ({r['experiment']}, {r['created'][:10]})" for r in runs[:15]) + ".", ["task-input"]))
        out["calculations"].append(stat_calc("tracked_runs", len(runs), "runs", "experiment tracker query", {"runs": [{k: r[k] for k in ("id", "experiment", "kind", "status", "dataset_version", "seed", "created")} for r in runs]}, None))
        out["meta"] = {"headline": f"{len(runs)} tracked run(s)."}
    elif inputs["operation"] == "compare":
        rows = t.compare(inputs["runs"], inputs["metrics"])
        for r in rows:
            out["findings"].append(finding("calculated", f"{r['run']} ({r['experiment']}, data {r['dataset_version']}, seed {r['seed']}): " + ", ".join(f"{k} = {fmt(v) if isinstance(v, (int, float)) else v}" for k, v in r["values"].items()) + ".", ["task-input"]))
        out["calculations"].append(stat_calc("run_comparison", len(rows), "runs", "metric lookup per run", {"rows": rows}, None))
        out["meta"] = {"headline": f"Compared {len(rows)} run(s)."}
    else:
        a, b = (t.get(r) for r in inputs["runs"])
        rep = reproducibility(a, b, inputs["metrics"])
        out["findings"].append(finding("evaluation", f"Reproducibility of {inputs['runs'][0]} vs {inputs['runs'][1]}: same inputs {rep['same_inputs']}, same environment {rep['same_environment']}, metric differences {rep['differences']} — "
                                       + ("reproduced." if rep["reproduced"] else "NOT reproduced.") + (f" {rep['note']}" if rep["note"] else ""), ["task-input"]))
        out["verification"].append(check("reproducibility", "passed" if rep["reproduced"] else "qualified", json.dumps(rep["differences"])[:500]))
        out["meta"] = {"headline": "Reproduced." if rep["reproduced"] else "Not reproduced.", "reproducibility": rep}
    return out


RESOURCES = obj({"estimate": obj({"rows": {"type": "integer", "minimum": 1}, "features": {"type": "integer", "minimum": 1}, "candidates": arr({"type": "string"}, 12),
                                  "folds": {"type": "integer", "minimum": 1, "maximum": 20}, "search_iterations": {"type": "integer", "minimum": 0, "maximum": 1000}}, ["rows", "features"])}, [])


def resources(inputs: dict, state: TaskState) -> dict:
    hw = hardware.inspect(state.ctx.workspace)
    b = state.ctx.budget
    out = start(state)
    gpu = "usable CUDA GPU detected" if hw["gpu"]["usable_for_training"] else "no usable CUDA GPU (CPU-only classical ML)"
    out["findings"].append(finding("measured", f"Hardware: {hw['cpu_logical']} logical CPU(s), RAM {hw['ram_total_mb']} MB total / {hw['ram_available_mb']} MB available, {hw['disk_free_mb']} MB free disk at {hw['disk_path']}; {gpu}. "
                                   f"Python {hw['python']}; deep-learning frameworks installed: {hw['deep_learning_available']}.", ["task-input"]))
    out["findings"].append(finding("analysis", f"Authorised budget: {b.max_workers} worker(s), {b.max_ram_mb} MB RAM and {b.max_train_seconds:g} s per training job, {b.max_disk_mb} MB artifacts, {b.max_candidates} candidate models, "
                                   f"{b.max_search_iterations} search iterations, GPU {'allowed' if b.allow_gpu else 'not allowed'}, isolation {'child process' if b.isolate_training else 'in-process'}.", ["task-input"]))
    out["calculations"].append(stat_calc("hardware", hw["cpu_logical"], "logical CPUs", "runtime inspection (psutil / OS APIs)", hw, None) | {"basis": "actual"})
    meta: dict[str, Any] = {"hardware": hw}
    if inputs.get("estimate"):
        e = inputs["estimate"]
        est = budgets.estimate_training(e["rows"], e["features"], e.get("candidates") or ["dummy", "logistic_regression", "random_forest"], e.get("folds", 5), e.get("search_iterations", 0))
        v = budgets.violations(b, rows=e["rows"], columns=e["features"], candidates=len(e.get("candidates") or []), search_iterations=e.get("search_iterations", 0), estimate=est)
        out["findings"].append(finding("calculated", f"Estimated workload: about {est['estimated_seconds']} s and {est['estimated_peak_ram_mb']} MB peak RAM ({est['method']}). "
                                       + ("Within budget." if not v else "Exceeds budget: " + "; ".join(v) + "."), ["quantum-method"]))
        out["calculations"].append(stat_calc("workload_estimate", est["estimated_seconds"], "seconds (estimate)", est["method"], est, None) | {"basis": "hypothetical"})
        meta["violations"] = v
    if hw["ram_available_mb"] and hw["ram_available_mb"] < b.max_ram_mb:
        out["risks"].append(f"Available RAM ({hw['ram_available_mb']} MB) is below the authorised training budget ({b.max_ram_mb} MB); large jobs may slow the machine.")
    out["meta"] = {**meta, "headline": f"{hw['cpu_logical']} CPUs, {hw['ram_available_mb']} MB RAM free, {gpu}."}
    return out


REFERENCE = obj({"query": {"type": "string", "minLength": 2, "maxLength": 500}, "limit": {"type": "integer", "minimum": 1, "maximum": 8}}, ["query"])


def reference(inputs: dict, state: TaskState) -> dict:
    hits = knowledge.retrieve(inputs["query"], inputs.get("limit", 4))
    out = start(state)
    for n in hits:
        out["sources"].append(knowledge.source(n))
        out["findings"].append(finding("analysis", f"{n['title']}: {n['text']} (Applies when: {n['applies_when']})", [f"kb-{n['id']}"]))
    if not hits:
        out["findings"].append(finding("missing", "No note in QUANTUM's reference base matches this query.", ["task-input"]))
        out["next_steps"].append(step("delegation_suggestion", f"Research current literature and documentation on: {inputs['query'][:300]}", "oracle"))
    out["meta"] = {"headline": f"{len(hits)} reference note(s): " + ", ".join(n["title"] for n in hits) if hits else "No matching reference notes.", "notes": [n["id"] for n in hits]}
    return out


REGISTRY_LIST = obj({"name": {"type": "string", "maxLength": 64}}, [])


def registry_list(inputs: dict, state: TaskState) -> dict:
    if state.ctx.workspace is None:
        raise TaskError("no_workspace", "The host has not configured a workspace, so there is no model registry.", Status.BLOCKED)
    models = ModelRegistry(state.ctx.workspace).list_models(inputs.get("name"))
    out = start(state)
    out["findings"].append(finding("calculated", f"{len(models)} registered model version(s): " + ", ".join(f"{m['name']} v{m['version']} {m['status']} ({m['family']}, data {m['dataset_version']})" + (f", rollback to v{m['rollback_to']}" if m["rollback_to"] else "") for m in models[:20]) + ".", ["task-input"]))
    out["calculations"].append(stat_calc("model_registry", len(models), "versions", "registry listing", {"models": [{k: m[k] for k in ("name", "version", "status", "family", "task", "dataset_version", "artifact_id", "run_id", "rollback_to", "created", "decided", "decided_by")} for m in models]}, None))
    out["limitations"].append("QUANTUM registers candidates only. Approval, deployment and rollback are user decisions taken outside execute_task.")
    out["meta"] = {"headline": f"{len(models)} registered model version(s)."}
    return out


REPORT = obj({"title": {"type": "string", "maxLength": 200}, "export": {"type": "boolean"}}, [])


def report(inputs: dict, state: TaskState) -> dict:
    """Assemble a Markdown report from the findings produced so far in this task."""
    result = state.outputs.get("__result__")
    if result is None:
        raise TaskError("missing_inputs", "analytical_report_generator summarises earlier steps; run it after other tools.")
    title = inputs.get("title") or f"QUANTUM analysis: {state.req.objective[:120]}"
    lines = [f"# {title}", "", f"Task `{state.req.task_id}` · {state.ctx.today.isoformat()} · QUANTUM 1.0.0", "", "## Findings", ""]
    lines += [f"- {f['text']}" for f in result.findings[:80]]
    if result.calculations:
        lines += ["", "## Key calculations", "", "| Name | Value | Unit | Basis |", "|---|---|---|---|"]
        lines += [f"| {c['name'][:60]} | {c['value'][:40]} | {c['unit'][:30]} | {c['basis']} |" for c in result.calculations[:60] if not c["name"].startswith("visualization:")]
    for head, items in (("Assumptions", result.assumptions), ("Risks", result.risks), ("Limitations", result.limitations)):
        if items:
            lines += ["", f"## {head}", ""] + [f"- {x}" for x in items[:40]]
    lines += ["", "## Sources", ""] + [f"- `{s['id']}` {s['name']} — {s['limitation'][:200]}" for s in result.sources[:40]]
    lines += ["", "## Verification", ""] + [f"- {v['check']}: {v['status']} — {v['detail'][:200]}" for v in result.verification[:40]]
    text = "\n".join(lines) + "\n"
    out = start(state)
    if inputs.get("export"):
        state.require("artifact_write", "write the report file")
        if state.ctx.workspace is None:
            raise TaskError("no_workspace", "The host has not configured a workspace for artifacts.", Status.BLOCKED)
        art = ArtifactStore(state.ctx.workspace, state.ctx.budget).put(text, "markdown", title)
        out["sources"].append({"id": art["id"], "name": f"Analytical report '{title}'", "date": art["created"][:10], "url": None, "kind": "artifact", "limitation": "Generated from this task's findings; inherits their limitations."})
        out["findings"].append(finding("analysis", f"Report written as artifact {art['id']} ({art['bytes']} bytes, Markdown).", [art["id"]]))
    out["calculations"].append(stat_calc("report_markdown", len(text), "characters", "assembled from task findings", {"markdown": text[:60000]}, None))
    out["meta"] = {"headline": f"Report assembled ({len(text)} characters)."}
    return out
