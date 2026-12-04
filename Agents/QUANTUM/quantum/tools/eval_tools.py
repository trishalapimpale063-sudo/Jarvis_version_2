"""AI benchmarking, specialist evaluation, multi-agent experiments, routing, failure analysis, model comparison."""

import numpy as np
from scipy import stats

from ..benchmarks import agents as agent_eval
from ..benchmarks import failures as fail
from ..benchmarks import models as bench
from ..benchmarks import multi_agent, routing
from ..benchmarks.scoring import SUITE_SCHEMA
from ..contracts import arr, enum, obj, step
from ..safety import injection_signals
from ..schemas import Status, TaskError
from ..state import TaskState
from ..stats.inference import adjust_pvalues
from .common import check, fmt, finding, start, stat_calc

MODEL_ID = {"type": "string", "minLength": 1, "maxLength": 120}
BENCH = obj({"suite": SUITE_SCHEMA, "models": arr(MODEL_ID, 10), "mode": enum("execute", "score_recorded"),
             "responses": arr(obj({"item_id": {"type": "string"}, "model": MODEL_ID, "response": {"type": "string", "maxLength": 20000}, "model_reported": {"type": ["string", "null"]},
                                   "latency_ms": {"type": ["number", "null"]}, "input_tokens": {"type": ["integer", "null"]}, "output_tokens": {"type": ["integer", "null"]},
                                   "cost_usd": {"type": ["number", "null"]}, "error": {"type": ["string", "null"]}, "tool_calls": {"type": "array"}}, ["item_id", "model", "response"]), 5000)},
            ["suite", "mode"])
RUN_SOURCE = {"id": "benchmark-run", "name": "Benchmark responses recorded by QUANTUM through the injected model gateway", "date": None, "url": None, "kind": "measured_run",
              "limitation": "Measured on this suite, these prompts and these model versions only; responses are untrusted text and were scored deterministically."}


async def benchmark(inputs: dict, state: TaskState) -> dict:
    suite = inputs["suite"]
    ids = [i["id"] for i in suite["items"]]
    if len(set(ids)) != len(ids):
        raise TaskError("invalid_inputs", "Benchmark item ids must be unique.")
    out = start(state)
    if inputs["mode"] == "execute":
        state.require("benchmark_execute", "send benchmark prompts to models")
        state.require("model_use", "call models through the gateway")
        if state.gateway is None:
            raise TaskError("no_gateway", "Executing a benchmark needs a model gateway.", Status.BLOCKED)
        models = inputs.get("models") or []
        if not models:
            raise TaskError("missing_inputs", "Name the model identifiers to benchmark (as the gateway understands them).")
        pre = bench.preflight(suite, models, state.ctx, state.req, state.usage)
        out["verification"].append(check("spending_preflight", "passed", f"{pre['calls']} calls; worst-case estimated cost ${pre['worst_case_usd']:.4f} within the host limit ${state.ctx.spending_limit_usd:.4f}."))
        records = await bench.run(suite, models, state.gateway, state.req, state.ctx, state.usage, state.checkpoint)
        run_src = dict(RUN_SOURCE, date=state.ctx.today.isoformat())
    else:
        if not inputs.get("responses"):
            raise TaskError("missing_inputs", "score_recorded needs responses.")
        records = bench.score_recorded(suite, inputs["responses"])
        run_src = dict(RUN_SOURCE, name="Benchmark responses supplied by the caller (recorded earlier)", kind="task_input",
                       limitation="Responses supplied by the caller; QUANTUM did not observe their generation and cannot verify model identity or timing.")
    out["sources"].append(run_src)
    agg = bench.aggregate(records)
    for name, m in agg["models"].items():
        cats = "; ".join(f"{c} {v['correct']}/{v['n']} = {v['accuracy']:.1%} (95% CI {v['accuracy_ci95'][0]:.1%}-{v['accuracy_ci95'][1]:.1%})" for c, v in m["categories"].items())
        lat = f"; median latency {m['latency_ms']['median']:.0f} ms" if m["latency_ms"] else ""
        tok = f"; tokens in/out {m['tokens']['input_total']}/{m['tokens']['output_total']}" + (f" ({m['tokens']['unreported_calls']} call(s) without provider usage)" if m["tokens"]["unreported_calls"] else "")
        cost = f"; estimated cost ${m['cost_usd_estimate_total']:.4f} (provider tokens x host prices; not a bill)" if m["cost_usd_estimate_total"] is not None else "; cost unknown"
        reported = f" (provider reported: {', '.join(m['model_reported'])})" if m["model_reported"] else " (provider did not report a model identifier)"
        out["findings"].append(finding("measured", f"{name}{reported}: {cats}{lat}{tok}{cost}; {m['errors']} failed call(s).", [run_src["id"]]))
        for c, v in m["categories"].items():
            out["calculations"].append(stat_calc(f"benchmark.{name}.{c}.accuracy", v["accuracy"], "fraction correct", "correct / n (deterministic scorer)", {**v, "model": name}, None) | {"basis": "actual", "source_ids": [run_src["id"]]})
    for p in agg["paired_comparisons"]:
        out["findings"].append(finding("statistical", f"{p['a']} vs {p['b']} on {p['shared_items']} shared items: {p['a']} alone correct on {p['a_only_correct']}, {p['b']} alone on {p['b_only_correct']}; exact McNemar p = {fmt(p['mcnemar_exact_p'], 4)} — {p['conclusion']}.", [run_src["id"]]))
    flagged = [r for r in records if injection_signals(r.get("response", ""))]
    if flagged:
        out["findings"].append(finding("untrusted", f"{len(flagged)} model response(s) contained instruction-like text (e.g. '{injection_signals(flagged[0]['response'])[0]}'). They were scored as text and nothing in them was followed.", [run_src["id"]]))
    out["calculations"].append(stat_calc("benchmark_records", len(records), "responses", "per-item records (truncated responses, scores, latency, tokens)", {"records": records[:200], "aggregates": agg}, None) | {"source_ids": [run_src["id"]]})
    out["limitations"] += [agg["note"], "Deterministic scorers check answers against references; rubric items use keyword proxies, not expert judgement."]
    if any(m["categories"] and min(v["n"] for v in m["categories"].values()) < 20 for m in agg["models"].values()):
        out["limitations"].append("Some categories have fewer than 20 items: accuracy intervals are wide and rankings may not replicate.")
    if not any(m["model_reported"] for m in agg["models"].values()):
        out["limitations"].append("No provider reported model identifiers; results are attributed to the requested names only.")
    best = max(agg["models"].items(), key=lambda kv: np.mean([v["accuracy"] for v in kv[1]["categories"].values()]))[0] if agg["models"] else None
    out["meta"] = {"headline": f"Benchmarked {len(agg['models'])} model(s) on {len(suite['items'])} item(s); highest mean category accuracy on this suite: {best}.", "aggregates": agg, "records": records}
    return out


RECORDS = arr({"type": "object", "required": ["agent_id", "result"], "properties": {"agent_id": enum(*agent_eval.RUBRICS), "result": {"type": "object"}, "expected": {"type": "object"},
                                                                                    "request": {"type": "object"}}}, 500)
AGENTS = obj({"records": RECORDS}, ["records"])


def evaluate_agents(inputs: dict, state: TaskState) -> dict:
    depth = state.req.context.get("evaluation_depth", 0)
    rep = agent_eval.evaluate(inputs["records"])
    out = start(state)
    for agent, a in rep["agents"].items():
        crit = "; ".join(f"{k} {v['mean']:.2f} ({v['passed']}/{v['n_applicable']} passed)" for k, v in a["criteria"].items())
        out["findings"].append(finding("measured", f"{agent.upper()} ({a['tasks']} task(s); versions {', '.join(a['agent_versions'])}; models {', '.join(a['models'])}; categories {', '.join(a['task_categories'])}): {crit}."
                                       + (f" Not applicable (no reference data): {', '.join(a['not_applicable'])}." if a["not_applicable"] else ""), ["task-input"]))
        for f in a["failure_cases"][:5]:
            out["findings"].append(finding("evaluation", f"{agent.upper()} task {f['task_id']}: {f['criterion']} score {f['score']} — {f['evidence']}.", ["task-input"]))
        for k, v in a["criteria"].items():
            out["calculations"].append(stat_calc(f"agent.{agent}.{k}", v["mean"], "mean criterion score (0-1)", "mean over applicable tasks", {**v, "by_category": {c: s.get(k) for c, s in a["by_category"].items()}}, None))
        weak = [k for k, v in a["criteria"].items() if v["mean"] < 0.8]
        owner = {"code_correctness": "forge", "regression_prevention": "forge", "protocol_validity": "forge", "budget_and_grants": "forge", "factual_accuracy": "oracle", "citation_correctness": "oracle"}
        for k in weak:
            out["next_steps"].append(step("delegation_suggestion", f"Investigate {agent.upper()}'s weak '{k}' results (mean {a['criteria'][k]['mean']:.2f}) and propose a tested fix; QUANTUM did not modify {agent.upper()}.", owner.get(k, "nexus" if agent != "nexus" else "forge")))
        if agent == "quantum":
            out["limitations"].append("QUANTUM evaluated its own results: self-evaluation can share blind spots; have NEXUS review these conclusions independently.")
    out["limitations"] += [rep["note"], "Results describe the supplied records only; a criterion without reference data is not applicable, not passed."]
    if depth:
        out["verification"].append(check("evaluation_depth", "passed", f"Evaluation depth {depth} (maximum 1) — no nested evaluation loop."))
    out["meta"] = {"headline": f"Evaluated {sum(a['tasks'] for a in rep['agents'].values())} result(s) from {len(rep['agents'])} agent(s) against domain rubrics.", "report": rep}
    return out


MULTI = obj({"configurations": {"type": "object", "minProperties": 2, "maxProperties": 8}, "results": arr({"type": "object", "required": ["task_id", "configuration"]}, 5000),
             "reference": {"type": "string", "maxLength": 20}, "alpha": {"type": "number", "minimum": 0.001, "maximum": 0.2}}, ["configurations", "results"])


def multi(inputs: dict, state: TaskState) -> dict:
    rep = multi_agent.analyze(inputs["configurations"], inputs["results"], inputs.get("reference", "A"), inputs.get("alpha", 0.05))
    out = start(state)
    for name, s in rep["configurations"].items():
        acc = f"accuracy {s['accuracy']:.1%} (95% CI {s['accuracy_ci95'][0]:.1%}-{s['accuracy_ci95'][1]:.1%})" if s["accuracy"] is not None else "accuracy n/a"
        uns = f", unsupported-claim rate {s['unsupported_claim_rate']:.1%}" if s["unsupported_claim_rate"] is not None else ""
        lat = f", median latency {s['latency_ms_median']:.0f} ms" if s["latency_ms_median"] is not None else ""
        out["findings"].append(finding("measured", f"Configuration {name} ({s['description'] or 'no description'}; {s['tasks']} tasks): {acc}, completion {s['completion_rate']:.1%}, failures {s['failure_rate']:.1%}{uns}{lat}, "
                                       f"{s['model_calls_mean']:.1f} model calls and {fmt(s['tokens_mean'])} tokens per task.", ["task-input"]))
        out["calculations"].append(stat_calc(f"config.{name}.accuracy", s["accuracy"] if s["accuracy"] is not None else "n/a", "fraction", "mean correctness over tasks", s, None))
    for name, c in rep["comparisons"].items():
        extra = f"; latency x{c['latency_ratio_median']:.2f}" if c["latency_ratio_median"] else ""
        extra += f", tokens x{c['token_ratio']:.2f}" if c["token_ratio"] else ""
        out["findings"].append(finding("statistical", f"{name} vs {rep['reference']} on {c['shared_tasks']} shared tasks: accuracy difference {c['accuracy_difference']:+.1%} (only {rep['reference']} correct {c['reference_only_correct']}, only {name} correct {c['this_only_correct']}, "
                                       f"McNemar p = {fmt(c['mcnemar_exact_p'], 4)}) — {c['verdict']}{extra}.", ["task-input"]))
    for name, tasks in rep["tasks_where_reference_beats"].items():
        out["findings"].append(finding("analysis", f"Direct configuration {rep['reference']} was right where {name} was wrong on {len(tasks)} task(s): {', '.join(map(str, tasks[:8]))}. Inspect these before assuming more agents help.", ["task-input"]))
    if rep["uncontrolled_variables"]:
        out["risks"].append("Uncontrolled variables: " + "; ".join(f"{u['variable']} {u['values']}" for u in rep["uncontrolled_variables"]) + ". Differences cannot be attributed to the architecture.")
    out["verification"].append(check("experimental_control", "passed" if not rep["uncontrolled_variables"] else "qualified", rep["validity"]))
    out["limitations"].append("QUANTUM analysed supplied outcomes; it did not run the configurations. Correctness labels are only as reliable as the grading that produced them.")
    out["meta"] = {"headline": "Multi-agent comparison: " + "; ".join(f"{k}: {v['verdict']}" for k, v in rep["comparisons"].items()), "report": rep}
    return out


ROUTE = obj({"aggregates": {"type": "object"}, "current": {"type": "object"}, "tolerance": {"type": "number", "minimum": 0, "maximum": 0.5}, "min_accuracy": {"type": "number", "minimum": 0, "maximum": 1},
             "min_items": {"type": "integer", "minimum": 1, "maximum": 1000}, "deterministic": {"type": "object", "additionalProperties": {"type": "string"}}}, [])


def route(inputs: dict, state: TaskState) -> dict:
    agg = inputs.get("aggregates")
    if agg is None:
        prev = state.last("ai_benchmark_runner")
        if not prev:
            raise TaskError("missing_inputs", "routing_recommender needs aggregates (from ai_benchmark_runner) or a benchmark run earlier in the same task.")
        agg = prev["aggregates"]
    rec = routing.recommend(agg, inputs.get("current"), inputs.get("tolerance", 0.05), inputs.get("min_accuracy", 0.0), inputs.get("min_items", 20), inputs.get("deterministic"))
    out = start(state)
    for cat, r in rec["recommendations"].items():
        if r.get("route_to"):
            out["findings"].append(finding("recommendation", f"Category '{cat}': route to {r['route_to']}" + (f" — {r['evidence']}; {r['confidence']}" if r.get("evidence") else f" — {r['reason']}") + ".", ["task-input"]))
        else:
            out["findings"].append(finding("analysis", f"Category '{cat}': no recommendation — {r['reason']}.", ["task-input"]))
    out["calculations"].append(stat_calc("routing_proposal", len(rec["recommendations"]), "categories", rec["rule"], rec, None))
    out["next_steps"].append(step("action_proposal", "Review the routing proposal; if approved, JARVIS applies it through its own configuration workflow and keeps the current configuration for rollback."))
    out["limitations"].append("Recommendations rest on the measured suite only; re-benchmark after provider model updates.")
    out["meta"] = {"headline": f"Routing proposal for {len(rec['recommendations'])} categor(ies); nothing changed (approval required).", "proposal": rec, "requires_confirmation": True}
    return out


FAILURES = obj({"records": arr({"type": "object"}, 1000)}, ["records"])


def failures(inputs: dict, state: TaskState) -> dict:
    rep = fail.summarise(inputs["records"])
    out = start(state)
    out["findings"].append(finding("analysis", f"{len(rep['failures'])} failure(s) detected in {rep['records']} record(s); {rep['records_without_detected_failure']} record(s) had none detectable. By category: "
                                   + (", ".join(f"{k} {v}" for k, v in rep["by_category"].items()) or "none") + ".", ["task-input"]))
    for f in rep["failures"][:30]:
        out["findings"].append(finding("evaluation", f"Task {f['task_id']}: {f['category'].replace('_', ' ')} — expected {f['expected']}, actual {f['actual']}. Probable cause: {f['probable_cause']} Validation: {f['validation_experiment']}", ["task-input"]))
    owners: dict[str, list[str]] = {}
    for f in rep["failures"]:
        owners.setdefault(f["responsible_specialist"], []).append(f["category"])
    for agent, cats in owners.items():
        out["next_steps"].append(step("delegation_suggestion", f"Investigate {', '.join(sorted(set(cats)))} failures and propose tested fixes (QUANTUM did not change any system).", agent))
    if rep["repeated"]:
        out["risks"].append(f"Repeated failure categories: {', '.join(rep['repeated'])}.")
    out["calculations"].append(stat_calc("failure_analysis", len(rep["failures"]), "failures", "deterministic detectors over each record", rep, None))
    out["limitations"].append(rep["note"])
    out["meta"] = {"headline": f"{len(rep['failures'])} failure(s) across {len(rep['by_category'])} categor(ies).", "report": rep}
    return out


COMPARE = obj({"results": {"type": "object", "minProperties": 2, "maxProperties": 20, "additionalProperties": arr({"type": ["number", "boolean"]}, 100000)},
               "kind": enum("binary", "continuous"), "higher_is_better": {"type": "boolean"}, "method": enum("holm", "bonferroni", "benjamini_hochberg")}, ["results", "kind"])


def compare_models(inputs: dict, state: TaskState) -> dict:
    res = {k: np.asarray(v, dtype=float) for k, v in inputs["results"].items()}
    n = {len(v) for v in res.values()}
    if len(n) != 1:
        raise TaskError("invalid_inputs", "Every model needs one result per shared item, in the same item order.")
    names = list(res)
    rows, ps = [], []
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            x, y = res[a], res[b]
            if inputs["kind"] == "binary":
                only_a, only_b = int(((x >= 1) & (y < 1)).sum()), int(((y >= 1) & (x < 1)).sum())
                p = float(stats.binomtest(only_a, only_a + only_b, 0.5).pvalue) if only_a + only_b else 1.0
                rows.append({"a": a, "b": b, "test": "exact McNemar", "a_mean": float(x.mean()), "b_mean": float(y.mean()), "discordant": [only_a, only_b], "p_value": p})
            else:
                d = x - y
                p = float(stats.wilcoxon(x, y).pvalue) if np.any(d != 0) and len(d) >= 6 else 1.0
                rows.append({"a": a, "b": b, "test": "Wilcoxon signed-rank (paired)", "a_mean": float(x.mean()), "b_mean": float(y.mean()), "median_difference": float(np.median(d)), "p_value": p})
            ps.append(p)
    adj = adjust_pvalues(ps, inputs.get("method", "holm")) if ps else None
    out = start(state)
    for r, ap, rej in zip(rows, adj["adjusted"] if adj else [], adj["reject"] if adj else [], strict=False):
        r["adjusted_p"] = ap
        out["findings"].append(finding("statistical", f"{r['a']} (mean {r['a_mean']:.4g}) vs {r['b']} (mean {r['b_mean']:.4g}) over {len(res[r['a']])} paired items: {r['test']} p = {fmt(r['p_value'], 4)}, "
                                       f"{adj['method']}-adjusted p = {fmt(ap, 4)} — {'reliable difference' if rej else 'no reliable difference'}.", ["task-input"]))
    out["calculations"].append(stat_calc("model_comparison", len(rows), "pairs", "paired tests with multiple-comparison correction", {"pairs": rows, "adjustment": adj}, None))
    out["meta"] = {"headline": f"Compared {len(names)} models pairwise ({len(rows)} pairs, {adj['method'] if adj else 'no'} correction).", "pairs": rows}
    return out

