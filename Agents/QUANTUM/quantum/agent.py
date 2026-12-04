"""Public entry point. All authority comes from the host context, never from task data.

Workflow (reports/ARCHITECTURE.md): screen -> approved memory -> load data -> plan (mode +
smallest workflow) -> resolve the objective (deterministic, then optional model) -> grant
preflight -> deterministic tools -> optional model research -> method references ->
interpretation notes (causation, consequential use) -> summary -> delegation cap -> status.
"""

import asyncio
import inspect
import re
import time
from dataclasses import replace
from typing import Any

from . import knowledge
from .collaboration import cap, suggest
from .contracts import LABEL, METHOD, TASK_INPUT, check, check_schema, finding, fmt, merge, step
from .model_assist import MODEL_SOURCE, classify_mode, parse_objective, research
from .registry import REGISTRY
from .safety import INJECTION, causal_question, consequential, p_hacking, prohibited, sensitive
from .schemas import AgentResult, ExecutionContext, Status, TaskError, TaskRequest, valid_id
from .state import TaskState
from .workflow import Plan, dataset_steps, find_columns, plan

LIMITS = {"findings": 120, "calculations": 250, "sources": 100, "verification": 120, "risks": 100, "limitations": 100, "assumptions": 100}
STEP_ORDER = ("action_proposal", "clarification_question", "validation_experiment", "delegation_suggestion")
SUBJECT_CHECKS = {"schema_conformance", "experimental_control", "reproducibility"}
AUTHORISABLE = {"resource_budget", "spending_limit", "pricing_unknown", "model_budget", "permission_denied", "tool_denied", "no_workspace"}
BLOCKING = AUTHORISABLE | {"unsafe_format", "unsafe_archive", "optional_dependency", "forbidden_target", "artifact_integrity"}


def permitted(name: str, req: TaskRequest, ctx: ExecutionContext) -> None:
    spec = REGISTRY.get(name)
    if spec is None:
        raise TaskError("unknown_tool", f"QUANTUM has no tool named {name}.", Status.BLOCKED)
    if name not in req.allowed_tools or name not in ctx.allowed_tools:
        raise TaskError("tool_denied", f"The tool {name} lacks a task or host grant.", Status.BLOCKED)
    if spec.permission and spec.permission not in ctx.permissions:
        raise TaskError("permission_denied", f"The host permission {spec.permission} required by {name} is missing.", Status.BLOCKED)


async def call_tool(name: str, inputs: dict, state: TaskState, result: AgentResult) -> None:
    state.checkpoint()
    spec = REGISTRY[name]
    check_schema(inputs, spec.inputs)
    if getattr(state.ctx, "admit_tool", None):
        state.ctx.admit_tool(name)
    state.outputs["__result__"] = result
    if inspect.iscoroutinefunction(spec.run):
        out = await spec.run(inputs, state)
    else:
        out = await asyncio.to_thread(spec.run, inputs, state)
    meta = out.pop("meta", None) or {}
    for v in out["verification"]:
        if v["check"] in SUBJECT_CHECKS:
            v["check"] = ("subject:" + v["check"])[:240]  # about the analysed material, not about QUANTUM
    merge(result, out)
    result.usage["tools"].append(name)
    state.outputs.setdefault(name, []).append(meta)
    if meta.get("resources"):
        comp = result.usage.setdefault("compute", {"jobs": 0, "seconds": 0.0, "peak_rss_mb": 0.0})
        comp["jobs"] += 1
        comp["seconds"] = round(comp["seconds"] + (meta["resources"].get("elapsed_s") or 0), 3)
        comp["peak_rss_mb"] = max(comp["peak_rss_mb"], meta["resources"].get("peak_rss_mb") or 0)
    if meta.get("requires_confirmation"):
        state.outputs.setdefault("__flags__", []).append("requires_confirmation")


def memory_record(ctx: ExecutionContext, key: Any) -> dict:
    if not valid_id(key) or "memory_read" not in ctx.permissions or key not in ctx.approved_memory_ids or ctx.memory is None:
        raise TaskError("memory_denied", "The host must grant memory_read and approve this specific memory item.", Status.BLOCKED)
    item = ctx.memory.get(key)
    if not item:
        raise TaskError("missing_memory", f"Approved memory item {key} was not found or has expired.")
    return item


def apply_memory(req: TaskRequest, ctx: ExecutionContext, result: AgentResult) -> TaskRequest:
    context = dict(req.context)
    ids = context.pop("memory_ids", [])
    if not isinstance(ids, list) or len(ids) > 10:
        raise TaskError("context_fields", "memory_ids must be a list of up to ten approved IDs.")
    for key in ids:
        item = memory_record(ctx, key)
        p, kind, ref = item["payload"], item["kind"], f"memory-{item['id']}-v{item['version']}"
        result.sources.append({"id": ref, "name": f"Approved memory {item['id']} ({kind})", "date": item["updated"][:10], "url": None, "kind": "approved_memory",
                               "limitation": f"Stored with provenance: {item['provenance'][:200]}. Past context, which may be outdated."})
        if kind == "analytical_preference":
            for k in ("alpha", "folds", "seed", "interpretability"):
                if k in p and k not in context:
                    context[k] = p[k]
            result.assumptions.append(f"Applied stored analytical preferences {p} (memory {item['id']}).")
        elif kind == "preprocessing_config" and "preprocess" not in context:
            context["preprocess"] = p["steps"]
            result.assumptions.append(f"Using stored preprocessing configuration '{p['name']}' (memory {item['id']}).")
        elif kind == "experiment_config" and "experiment" not in context:
            context["experiment"] = p["config"]
        elif kind == "dataset_metadata":
            if isinstance(context.get("dataset"), dict) and p.get("units") and "units" not in context["dataset"]:
                context["dataset"] = {**context["dataset"], "units": p["units"]}
            result.findings.append(finding("assumption", f"Stored metadata for dataset '{p['name']}' version {p['version']}" + (f" (collected {p['collected']})" if p.get("collected") else "") + "; it describes a past version.", [ref]))
        elif kind == "quality_issue":
            result.findings.append(finding("quality", f"Previously recorded issue for dataset version {p['dataset_version']}: {p['check']} on {', '.join(p.get('columns', [])) or 'the dataset'} — {p['status']}.", [ref]))
        elif kind in {"evaluation_result", "benchmark_history"}:
            desc = f"{p.get('subject', p.get('model'))} {p.get('metric', p.get('category', ''))} = {p.get('value', p.get('accuracy'))} on {p['date']}"
            result.findings.append(finding("measured", f"Past result (from memory, not re-measured): {desc}.", [ref]))
        elif kind == "routing_recommendation":
            result.findings.append(finding("assumption", f"Stored routing recommendation ({p['status']}, {p['date']}): {p['category']} -> {p['model']}.", [ref]))
        elif kind == "analysis_objective":
            result.assumptions.append(f"Stored objective: {p['objective']} (memory {item['id']}).")
    return replace(req, context=context)


def can_use_model(req: TaskRequest, ctx: ExecutionContext, gateway: Any) -> tuple[bool, str]:
    if gateway is None:
        return False, "no gateway was supplied"
    if "model_use" not in ctx.permissions:
        return False, "the host did not grant model_use"
    if {"offline", "no_model"} & set(req.constraints):
        return False, "the task constraints exclude model use"
    if req.max_model_calls <= 0 or req.max_output_tokens <= 0:
        return False, "the task budget allows no model calls"
    return True, ""


async def run_list(steps: list[tuple[str, dict]], state: TaskState, result: AgentResult, flags: dict, strict: bool) -> None:
    if strict:  # explicit steps: every grant and schema is checked before any runs
        for name, inputs in steps:
            permitted(name, state.req, state.ctx)
            check_schema(inputs, REGISTRY[name].inputs)
    for name, inputs in steps:
        if not strict:
            try:
                permitted(name, state.req, state.ctx)
            except TaskError as exc:
                flags["skipped"] = True
                result.limitations.append(f"Skipped {name}: {exc}")
                if exc.code == "permission_denied":  # the requested workload itself could not run: blocked, with the reason in errors
                    flags.setdefault("blocked", []).append(exc)
                    result.errors.append({"code": exc.code, "message": f"{name}: {exc}"})
                continue
        try:
            await call_tool(name, inputs, state, result)
        except TaskError as exc:
            if name == "dataset_loader" or (strict and exc.code not in BLOCKING and exc.status != Status.BLOCKED):
                raise
            result.errors.append({"code": exc.code, "message": f"{name}: {exc}"})
            if exc.code in BLOCKING or exc.status == Status.BLOCKED:
                flags.setdefault("blocked", []).append(exc)
            else:
                flags.setdefault("step_errors", []).append(exc)
                result.limitations.append(f"{name} could not complete: {exc}")


def resolve_target(req: TaskRequest, columns: dict[str, str]) -> dict:
    """Deterministic objective parsing from column names in the request text."""
    text = f"{req.objective}\n{req.query}"
    ctx = req.context
    out: dict[str, Any] = {}
    names = list(columns)
    m = re.search(r"\b(?:predict|predicting|classify|classifying|forecast|forecasting|estimate|model)\s+(?:the\s+|whether\s+|which\s+|future\s+)?(.{1,80})", text, re.I)
    if m and not ctx.get("target") and not ctx.get("value_column"):
        first = re.split(r"[\s,.;:?!]+", m.group(1).strip(), maxsplit=1)[0].lower()
        exact = [c for c in names if c.lower() == first]  # the word right after "predict" may be a one-letter column
        hits = exact or find_columns(m.group(1), names)
        if hits:
            out["target"] = hits[0]
    if not out.get("target") and not ctx.get("target"):
        hits = find_columns(text, names)
        if len(hits) == 1:
            out["target"] = hits[0]
    dates = [c for c, t in columns.items() if t == "datetime"]
    if not ctx.get("time_column") and len(dates) == 1:
        out["time_column"] = dates[0]
    return out


async def analyze(req: TaskRequest, ctx: ExecutionContext, gateway: Any, result: AgentResult, flags: dict, state: TaskState) -> None:
    text = f"{req.objective}\n{req.query}"
    if sensitive([req.query, req.objective, req.constraints]) or sensitive({k: v for k, v in req.context.items() if k not in {"data", "records", "results", "responses", "suite"}}):
        raise TaskError("sensitive_input", "Remove credentials, card numbers or account identifiers before analysis.", Status.BLOCKED)
    banned = prohibited(text)
    if banned:
        raise TaskError("prohibited_use", f"Declined: QUANTUM does not support {banned}. It can help with lawful, consent-based analysis of aggregate data.", Status.BLOCKED)
    depth = req.context.get("evaluation_depth", 0)
    if type(depth) is not int or depth < 0 or depth > 1:
        raise TaskError("evaluation_loop", "Nested evaluation (an evaluation of an evaluation) beyond depth 1 is refused to prevent recursive evaluation loops.", Status.BLOCKED)
    if p_hacking(text):
        result.findings.append(finding("warning", "The request asks to search for significance (testing until a result appears). That inflates false positives. QUANTUM runs the pre-specified analysis once and reports every test with a multiple-comparison correction.", ["task-input"]))
        result.limitations.append("Exploratory testing: treat any significant result as a hypothesis to confirm on new data.")
    req = apply_memory(req, ctx, result)
    state.req = req
    usable, why_not = can_use_model(req, ctx, gateway)
    if req.context.get("steps") is not None:
        p = plan(req)
        flags["plan"] = p
        result.verification.append(check("mode_selection", "passed", "Explicit steps supplied by the caller."))
        await run_list(p.steps, state, result, flags, strict=True)
    else:
        loads = dataset_steps(req.context)
        await run_list(loads, state, result, flags, strict=False)
        main = state.datasets.get("main")
        columns = {c: m["type"] for c, m in main.meta["columns"].items()} if main else {}
        p = plan(req, columns)
        if p.mode is None and usable:
            try:
                mode = await classify_mode(req, ctx, gateway, result.usage)
                flags["model_used"] = True
            except TaskError as exc:
                mode = None
                result.errors.append({"code": exc.code, "message": str(exc)})
            if mode:
                req = replace(req, context={**req.context, "mode": mode})
                state.req = req
                p = plan(req, columns)
                p.reason = "model classification (deterministic routing found no mode)"
        if p.mode is None:
            result.suggested_next_steps.extend(suggest(text, req.objective, set()))
            raise TaskError("out_of_scope", "This request does not ask for data analysis, statistics, machine learning or AI evaluation, or it does not say what to analyse. Supply a dataset and a question, or a benchmark suite / agent results to evaluate.")
        if p.parse_objective and columns:
            found = resolve_target(req, columns)
            if not found.get("target") and usable and p.mode in {"train", "forecast", "statistics"}:
                try:
                    parsed = await parse_objective(req, ctx, gateway, result.usage, columns)
                    flags["model_used"] = True
                    if parsed.get("target"):
                        found["target"] = parsed["target"]
                        result.sources.append(dict(MODEL_SOURCE))
                        result.findings.append(finding("unverified", f"The model interpreted the request as targeting column '{parsed['target']}'" + (f" grouped by '{parsed['group_column']}'" if parsed.get("group_column") else "") + ". Confirm this is what you meant.", ["model-analysis"]))
                    for k in ("group_column", "time_column"):
                        if parsed.get(k) and not found.get(k):
                            found[k] = parsed[k]
                except TaskError as exc:
                    result.errors.append({"code": exc.code, "message": str(exc)})
            if p.mode == "statistics" and found.get("target") and found.get("group_column"):
                found = {"outcome": found["target"], "group": found["group_column"]}
            if found:
                new_ctx = {**req.context, **{k: v for k, v in found.items() if k not in req.context}}
                if p.mode == "forecast" and "value_column" not in new_ctx and found.get("target"):
                    new_ctx["value_column"] = found["target"]
                req = replace(req, context=new_ctx)
                state.req = req
                p = plan(req, columns)
            if p.mode in {"train", "forecast"} and p.parse_objective:
                cols = ", ".join(f"{c} ({t})" for c, t in list(columns.items())[:30])
                result.suggested_next_steps.append(step("clarification_question", f"Which column should be {'predicted' if p.mode == 'train' else 'forecast'}" + (" and which is the time column" if p.mode == "forecast" else "") + f"? Columns: {cols}."))
                raise TaskError("missing_target", "The request does not identify the column to " + ("predict." if p.mode == "train" else "forecast (and its time column)."))
        flags["plan"] = p
        if p.ignored:
            result.limitations.append(f"Ignored unrecognised context keys: {', '.join(p.ignored[:10])}.")
        result.verification.append(check("mode_selection", "passed", f"Mode: {p.mode} ({p.reason})."))
        loaded = {i["dataset"] for _, i in loads}
        await run_list([(n, i) for n, i in p.auto if not (n == "dataset_loader" and i["dataset"] in loaded)], state, result, flags, strict=False)
    if p.use_model and p.mode == "research":
        notes = knowledge.by_id(state.last("method_reference").get("notes", [])) if state.last("method_reference") else []
        if usable and notes:
            try:
                out = await research(req, ctx, gateway, result.usage, notes)
                flags["model_used"] = True
                result.sources.append(dict(MODEL_SOURCE))
                warn = f" Numbers not found in the reference notes or question (unverified): {', '.join(out['ungrounded_numbers'])}." if out["ungrounded_numbers"] else ""
                result.findings.append(finding("unverified", f"Model explanation (grounded in notes {', '.join(out['note_ids']) or 'none'}): {out['explanation']}{warn}", ["model-analysis", *[f"kb-{i}" for i in out["note_ids"]]]))
                for q in out["open_questions"][:3]:
                    result.suggested_next_steps.append(step("delegation_suggestion", f"Research current evidence on: {q}", "oracle"))
            except TaskError as exc:
                flags["model_unavailable"] = True
                result.errors.append({"code": exc.code, "message": str(exc)})
                result.limitations.append(f"Model explanation unavailable ({exc}); the curated reference notes are returned instead.")
        elif not usable:
            result.limitations.append(f"Model explanation skipped: {why_not}. Curated reference notes only.")
    if causal_question(text) and p.mode in {"statistics", "explore", "train"} and not (p.mode == "train" and not re.search(r"\b(?:cause|causal|effect of)\b", text, re.I)):
        result.findings.append(finding("correlation", "The question is causal, but the data are observational: QUANTUM can measure associations and predictive relationships, not establish that one variable causes another. A randomised experiment (experiment_designer) or an explicit causal design is needed for that.", ["task-input"]))
    if consequential(text):
        result.risks.append("Consequential domain (medical, legal, employment, credit, insurance, justice or admissions): statistical results and predictions must be reviewed by a qualified professional before they affect any person, and checked for unfair treatment of protected groups.")
        result.suggested_next_steps.append(step("action_proposal", "Have a qualified professional review these results, including error rates for affected groups, before any decision about a person relies on them."))
    add_methods(result, state)
    flags["summary"] = summarise(state, result, p)
    if result.calculations:
        result.verification.append(check("deterministic_calculations", "passed", f"All {len(result.calculations)} calculation(s) came from deterministic tools on the supplied inputs; none came from a language model."))
    result.verification.append(check("model_budget", "passed", f"{result.usage['model_calls']} of {req.max_model_calls} permitted model call(s) used."))
    present = {s["agent_id"] for s in result.suggested_next_steps if s["type"] == "delegation_suggestion"}
    result.suggested_next_steps.extend(suggest(text, req.objective, present))
    errors = flags.get("step_errors", [])
    if errors and not result.findings and not result.calculations:
        raise errors[0]


def add_methods(result: AgentResult, state: TaskState) -> None:
    ids = []
    for name, metas in state.outputs.items():
        if name.startswith("__"):
            continue
        used = [i for m in metas if isinstance(m, dict) for i in m.get("notes", [])]
        ids += used or knowledge.TOOL_NOTES.get(name, [])
    notes = knowledge.by_id(ids)[:5]
    if not notes:
        return
    for n in notes:
        if not any(s["id"] == f"kb-{n['id']}" for s in result.sources):
            result.sources.append(knowledge.source(n))
    result.findings.append(finding("analysis", "Methods applied follow: " + "; ".join(f"{n['title']} ({n['source']['author'].split(',')[0]} {n['source']['year']})" for n in notes) + ".", [f"kb-{n['id']}" for n in notes]))


SUPPORTING = {"dataset_loader", "analytical_report_generator", "visualization_generator"}  # never the answer to the question
PRIMARY_TOOL = {"train": "model_trainer", "statistics": "hypothesis_test", "forecast": "forecasting_analyzer", "anomaly": "anomaly_detector", "cluster": "clustering_analyzer",
                "benchmark": "ai_benchmark_runner", "evaluate_agent": "specialist_evaluation_runner", "multi_agent": "multi_agent_experiment_analyzer",
                "failure_analysis": "failure_analyzer", "evaluate_model": "model_evaluator", "drift": "drift_detector", "quality": "data_quality_auditor"}


def causal_answer(state: TaskState, named: list[str]) -> list[str]:
    """For 'does X cause Y': the X-Y association and third variables correlated with both (candidate common causes)."""
    corr = (state.last("correlation_calculator") or {}).get("correlations")
    if not corr or len(named) < 2:
        return []
    r = {frozenset((p["a"], p["b"])): p.get("pearson_r", p.get("spearman_rho")) for p in corr["pairs"]}
    pv = {frozenset((p["a"], p["b"])): p.get("pearson_p", p.get("spearman_p")) for p in corr["pairs"]}
    x, y = named[0], named[1]
    key = frozenset((x, y))
    if key not in r:
        return []
    if abs(r[key]) < 0.1 or (pv.get(key) is not None and pv[key] >= 0.05):
        return [f"'{x}' and '{y}' show no meaningful linear association in these data (r = {r[key]:.3f}, p = {fmt(pv.get(key), 3)}), so there is no association here for a causal story to explain."]
    out = [f"'{x}' and '{y}' are associated (r = {r[key]:.3f}, p = {fmt(pv.get(key), 3)})."]
    third = [(z, r[frozenset((z, x))], r[frozenset((z, y))]) for z in corr["columns"] if z not in (x, y)
             and frozenset((z, x)) in r and frozenset((z, y)) in r and abs(r[frozenset((z, x))]) >= 0.5 and abs(r[frozenset((z, y))]) >= 0.5]
    if third:
        out.append("A third variable is strongly related to both: " + "; ".join(f"'{z}' (r = {a:.2f} with '{x}', {b:.2f} with '{y}')" for z, a, b in third[:2])
                   + ". It may be a common cause of both, or a consequence of them (such as a total computed from them); how it is measured decides which.")
    return out


def direct_answers(state: TaskState, causal: bool = False) -> list[str]:
    """Key statistics for the columns the question names, so the summary answers what was asked."""
    main = state.datasets.get("main")
    described = state.last("descriptive_statistics")
    if main is None or not described or "describe" not in described:
        return []
    named = find_columns(f"{state.req.objective}\n{state.req.query}", list(main.frame.columns))
    if causal:
        return causal_answer(state, named)
    out = []
    for col in named[:4]:
        s = described["describe"].get(col)
        if not s or not s.get("count"):
            continue
        unit = f" {s['unit']}" if s.get("unit") else ""
        if s.get("mean") is not None:
            out.append(f"'{col}': mean {fmt(s['mean'])}{unit}, median {fmt(s['median'])}{unit}, SD {fmt(s.get('std'))} (n = {s['count']}).")
        elif s.get("top"):
            t = s["top"][0]
            out.append(f"'{col}': most frequent '{t['value']}' ({t['count']} of {s['count']}, {t['share']:.1%}).")
        elif s.get("true") is not None:
            out.append(f"'{col}': {s['true']} of {s['count']} true ({s['true_share']:.1%}).")
    return out


def summarise(state: TaskState, result: AgentResult, p: Plan) -> str:
    """Lead with what answers the question: a causal caveat, the named columns' statistics, then the primary tool's result."""
    lead: list[str] = []
    causal = any(f["text"].startswith(LABEL["correlation"] + " The question is causal") for f in result.findings)
    if causal:
        lead.append("The question is causal, but these are observational data: they can show association, not that one variable causes the other.")
    lead += direct_answers(state, causal)
    if p.mode == "research":  # answer a concept question with the explanation itself, not the note titles
        explanation = next((f["text"] for f in result.findings if f["text"].startswith(LABEL["unverified"] + " Model explanation")), None)
        note = next((f["text"] for f in result.findings if f["text"].startswith(LABEL["analysis"]) and not f["text"].startswith(LABEL["analysis"] + " Methods applied")), None)
        text = (explanation or note or "").split("] ", 1)[-1]
        if text:
            lead.append(text.split(" (Applies when:")[0][:700])

    def noise(name: str, meta: dict) -> bool:
        if name == "data_quality_auditor":  # a clean audit is not news unless quality was the question
            return p.mode != "quality" and (meta.get("summary") or {}).get("issues") == 0
        if name == "feature_analyzer":
            rep = meta.get("report") or {}
            return not rep.get("flags") and not rep.get("leakage")
        if name == "descriptive_statistics" or (name == "method_reference" and p.mode == "research"):
            return bool(lead)  # the direct answer already says it
        return False

    heads: list[tuple[str, str]] = [(name, m["headline"]) for name, items in state.outputs.items() if not name.startswith("__") and name not in SUPPORTING
                                    for m in items if isinstance(m, dict) and m.get("headline") and not noise(name, m)]
    primary = PRIMARY_TOOL.get(p.mode or "")
    ordered = [h for n, h in heads if n == primary] + [h for n, h in heads if n != primary]
    text = " ".join([*lead, *ordered[: max(1, 3 - len(lead))]])
    return text[:1000] or (result.findings[0]["text"].split("] ", 1)[-1][:1000] if result.findings else "")


def sanitize(value: Any, counter: list[int]) -> Any:
    """Mask instruction-like fragments in everything QUANTUM returns, so text copied from
    untrusted data or model responses cannot steer the orchestrator's language model."""
    if isinstance(value, str):
        masked, n = INJECTION.subn("[instruction-like text removed]", value)
        counter[0] += n
        return masked
    if isinstance(value, dict):
        return {k: sanitize(v, counter) for k, v in value.items()}
    if isinstance(value, list):
        return [sanitize(v, counter) for v in value]
    return value


def finalize(result: AgentResult, req: TaskRequest, state: TaskState) -> None:
    masked = [0]
    for key in ("findings", "calculations", "sources", "risks", "limitations", "assumptions", "verification", "suggested_next_steps"):
        setattr(result, key, sanitize(getattr(result, key), masked))
    result.summary = sanitize(result.summary, masked)
    if masked[0]:
        result.verification.append(check("outbound_sanitization", "passed", f"{masked[0]} instruction-like fragment(s) from untrusted content were masked in the returned result."))
    cited = {s for f in result.findings for s in f["source_ids"]} | {s for c in result.calculations for s in c["source_ids"]}
    known = {s["id"] for s in result.sources}
    for s in (METHOD, TASK_INPUT):
        if s["id"] in cited and s["id"] not in known:
            result.sources.insert(0, dict(s))
    for key, n in LIMITS.items():
        items = getattr(result, key)
        if len(items) > n:
            del items[n:]
            if key != "limitations":
                result.limitations.append(f"Output trimmed: only the first {n} {key} are included.")
    result.limitations[:] = list(dict.fromkeys(result.limitations))[: LIMITS["limitations"]]
    if result.findings or result.calculations:
        known = {s["id"] for s in result.sources}
        missing = sorted(cited - known)
        if len(result.verification) < LIMITS["verification"]:
            result.verification.append(check("source_integrity", "qualified" if missing else "passed", f"Cited sources not included: {', '.join(missing[:5])}." if missing else "Every cited source ID resolves to a listed source."))
    result.suggested_next_steps[:] = cap(result.suggested_next_steps, req.constraints)
    result.suggested_next_steps.sort(key=lambda s: STEP_ORDER.index(s["type"]))
    del result.suggested_next_steps[60:]
    if "requires_confirmation" in state.outputs.get("__flags__", []):
        result.requires_confirmation = True


def decide(result: AgentResult, flags: dict) -> None:
    blocked = flags.get("blocked", [])
    if blocked:
        result.status = Status.BLOCKED
        first = blocked[0]
        if any(e.code in AUTHORISABLE for e in blocked):
            result.requires_confirmation = True
            result.suggested_next_steps.insert(0, step("action_proposal", f"The requested workload needs an authorisation the host has not given ({first}). The user can approve a larger budget or the missing permission, then re-run."))
        result.summary = (f"Blocked: {first}" + (f" Completed parts: {flags['summary']}" if flags.get("summary") else ""))[:1000]
        return
    own_failed = [v for v in result.verification if v["status"] == "failed" and not v["check"].startswith("subject:")]
    if own_failed or flags.get("skipped") or flags.get("model_unavailable") or flags.get("step_errors"):
        result.status = Status.PARTIAL
    elif not result.findings and not result.calculations:
        result.status = Status.NEEDS_CLARIFICATION
    else:
        result.status = Status.COMPLETED


async def run_bounded(req: TaskRequest, ctx: ExecutionContext, gateway: Any, result: AgentResult, flags: dict, state: TaskState) -> None:
    if ctx.cancel is not None and ctx.cancel.is_set():
        raise asyncio.CancelledError
    work = asyncio.create_task(analyze(req, ctx, gateway, result, flags, state))
    stop = asyncio.create_task(ctx.cancel.wait()) if ctx.cancel is not None else None
    tasks = {work, stop} if stop else {work}
    try:
        ready, _ = await asyncio.wait(tasks, timeout=req.deadline_seconds, return_when=asyncio.FIRST_COMPLETED)
        if stop in ready:
            raise asyncio.CancelledError
        if work not in ready:
            raise TimeoutError
        await work
    finally:
        for t in tasks:
            if not t.done():
                t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)


async def execute_task(request: Any, context: Any, gateway: Any = None) -> AgentResult:
    start = time.monotonic()
    task_id = request.get("task_id") if isinstance(request, dict) else getattr(request, "task_id", None)
    result = AgentResult(task_id if valid_id(task_id) else "invalid-request")
    flags: dict = {}
    req: TaskRequest | None = None
    state: TaskState | None = None
    try:
        req = TaskRequest.parse(request)
        ctx = ExecutionContext.adopt(context)
        state = TaskState(req, ctx, gateway, result.usage)
        await run_bounded(req, ctx, gateway, result, flags, state)
        result.summary = flags.get("summary", "")
        decide(result, flags)
    except asyncio.CancelledError:
        result.status, result.summary = Status.CANCELLED, "Task cancelled; any running training job was terminated."
        result.errors.append({"code": "cancelled", "message": result.summary})
    except TimeoutError:
        result.status, result.summary = Status.CANCELLED, "Task deadline expired; any running training job was terminated."
        result.errors.append({"code": "deadline", "message": result.summary})
    except TaskError as exc:
        if exc.status in {Status.BLOCKED, Status.NEEDS_CLARIFICATION, Status.FAILED}:
            result.status = exc.status
        else:
            result.status = Status.PARTIAL if result.findings or result.calculations else exc.status
        if exc.code in AUTHORISABLE:
            result.requires_confirmation = True
        result.summary = str(exc)[:1000]
        result.errors.append({"code": exc.code, "message": str(exc)})
        result.limitations.append(str(exc))
    except Exception as exc:  # never crash the host; report a structured failure
        result.status = Status.PARTIAL if result.findings or result.calculations else Status.FAILED
        result.summary = "Analysis stopped after an unexpected execution error."
        result.errors.append({"code": "execution_error", "message": f"{type(exc).__name__}: {str(exc)[:300]}"})
    if req is not None and state is not None:
        finalize(result, state.req, state)
    result.usage["elapsed_ms"] = round((time.monotonic() - start) * 1000, 3)
    return result

