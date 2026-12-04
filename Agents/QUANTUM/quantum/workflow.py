"""Mode selection and planning: the smallest workflow that answers the question.

Pipeline: problem definition -> data acquisition -> validation -> exploration -> preprocessing
-> method selection -> experimentation -> evaluation -> verification -> interpretation ->
reporting. Each mode uses only the stages it needs; a model is trained only when the request
asks for prediction, never when a summary statistic or a test answers it.

Mode selection order: explicit ``context.mode``; the shape of the supplied context (a
benchmark suite, agent results, configuration results, failure records, train/validation
scores, two datasets); then weighted intent phrases in the query (deterministic semantic
routing); finally, when ambiguous and a model is allowed, model classification (agent.py).
"""

import re
from dataclasses import dataclass, field
from typing import Any

from .schemas import TaskError, TaskRequest

MODES = ("explore", "quality", "statistics", "train", "forecast", "anomaly", "cluster", "preprocess", "visualize", "benchmark", "evaluate_agent",
         "multi_agent", "routing", "failure_analysis", "experiment_design", "drift", "evaluate_model", "research", "resources")
ALIASES = {"exploration": "explore", "data_exploration": "explore", "eda": "explore", "data_quality": "quality", "audit": "quality", "statistical": "statistics", "stats": "statistics",
           "machine_learning": "train", "ml": "train", "predictive": "train", "prediction": "train", "classify": "train", "regression": "train", "ai_research": "research",
           "model_benchmark": "benchmark", "agent_evaluation": "evaluate_agent", "evaluate-agent": "evaluate_agent", "predictive_analytics": "forecast", "forecasting": "forecast",
           "visual_analytics": "visualize", "visualization": "visualize", "experiment": "experiment_design", "design": "experiment_design", "anomalies": "anomaly",
           "clustering": "cluster", "hardware": "resources", "failures": "failure_analysis", "multi-agent": "multi_agent", "overfitting": "evaluate_model"}
INTENT: dict[str, list[tuple[str, float]]] = {
    "train": [(r"\b(?:predict\w*|classif\w+|train\w* (?:a |an )?(?:model|classifier)|build (?:a |an )?(?:model|classifier|predictor)|machine learning|ml model|regression model|which model)\b", 3)],
    "forecast": [(r"\b(?:forecast\w*|next (?:week|month|quarter|year|\d+ (?:days|weeks|months))|future (?:demand|sales|values)|time[- ]series)\b", 3)],
    "statistics": [(r"\b(?:significan\w+|hypothes\w+|t-?test|anova|chi-?square|p-?value|difference between|differ\w*|compare (?:the )?(?:means|groups)|correlat\w+|associat\w+|confidence interval|regress\w+ on|effect (?:size|of))\b", 2)],
    "quality": [(r"\b(?:data quality|clean\w*|missing values?|duplicat\w+|invalid|inconsisten\w+|audit|errors? in (?:the )?data)\b", 2)],
    "anomaly": [(r"\b(?:anomal\w+|outliers?|unusual|spikes?|abnormal)\b", 2)],
    "cluster": [(r"\b(?:cluster\w*|segment (?:the|our)|group similar|unsupervised)\b", 2)],
    "visualize": [(r"\b(?:chart|plot|graph|visuali[sz]\w+|histogram|dashboard)\b", 2)],
    "explore": [(r"\b(?:explore|summar\w+|describe|overview|profile|eda|average|mean|median|mode|distribution|what does the data|standard deviation|std|variance|percentile|quartile|iqr|range|"
                 r"minimum|maximum|min|max|how many|count|total|sum|most (?:common|frequent|orders)|proportion|share|skew\w*)\b", 1)],
    "experiment_design": [(r"\b(?:design (?:an? )?(?:experiment|study|test)|a/b test|ab test|ablation|how many (?:samples|users|participants)|sample size)\b", 3)],
    "research": [(r"\b(?:what is|explain|how does|difference between \w+ and \w+ (?:models?|algorithms?)|when should i use|pros and cons of|architecture of)\b", 1)],
    "resources": [(r"\b(?:hardware|gpu|ram|memory available|can my (?:laptop|machine|pc))\b", 2)],
    "drift": [(r"\b(?:drift|distribution (?:shift|change)|data shift)\b", 3)],
    "benchmark": [(r"\b(?:benchmark|compare (?:the )?(?:llms?|ai models|language models))\b", 3)],
}


@dataclass
class Plan:
    mode: str | None
    reason: str
    auto: list[tuple[str, dict]] = field(default_factory=list)
    steps: list[tuple[str, dict]] = field(default_factory=list)
    use_model: bool = False
    parse_objective: bool = False
    ignored: list[str] = field(default_factory=list)


def shape_mode(ctx: dict) -> tuple[str | None, str]:
    if ctx.get("suite"):
        return "benchmark", "context supplies a benchmark suite"
    if isinstance(ctx.get("records"), list) and ctx["records"] and isinstance(ctx["records"][0], dict):
        first = ctx["records"][0]
        if "result" in first and "agent_id" in first:
            return "evaluate_agent", "context supplies specialist results"
        if "actual" in first or "expected" in first:
            return "failure_analysis", "context supplies expected/actual task records"
    if ctx.get("configurations") and ctx.get("results"):
        return "multi_agent", "context supplies configuration results"
    if ctx.get("aggregates"):
        return "routing", "context supplies benchmark aggregates"
    if "train" in ctx and "validation" in ctx or ctx.get("y_true") is not None:
        return "evaluate_model", "context supplies model scores or predictions"
    if ctx.get("baseline_dataset") and ctx.get("dataset"):
        return "drift", "context supplies baseline and current datasets"
    if ctx.get("experiment"):
        return "experiment_design", "context supplies an experiment specification"
    if dataless_test(ctx):
        return "statistics", "context supplies a statistical calculation that needs no dataset"
    return None, ""


def dataless_test(ctx: dict) -> bool:
    test = ctx.get("test")
    return isinstance(test, dict) and (test.get("operation") in {"proportion", "adjust_pvalues", "power"} or bool(test.get("samples")))


def intent_mode(text: str, has_data: bool) -> tuple[str | None, str]:
    scores: dict[str, float] = {}
    for mode, pats in INTENT.items():
        for pat, w in pats:
            n = len(re.findall(pat, text, re.I))
            if n:
                scores[mode] = scores.get(mode, 0) + w * n
    if not has_data:
        for m in ("explore", "quality", "anomaly", "cluster", "visualize", "train", "forecast", "drift"):
            scores.pop(m, None)
        if "statistics" in scores:  # without data a statistics question is conceptual; calculations come via context.test
            scores["research"] = scores.get("research", 0) + scores.pop("statistics")
    if not scores:
        return None, ""
    best = max(scores, key=lambda k: (scores[k], k == "statistics"))
    return best, f"intent phrases ({', '.join(f'{k} {v:g}' for k, v in sorted(scores.items(), key=lambda kv: -kv[1])[:3])})"


def dataset_steps(ctx: dict) -> list[tuple[str, dict]]:
    out = []
    for ref, spec in (("main", ctx.get("dataset")), ("baseline", ctx.get("baseline_dataset"))):
        if spec is None:
            continue
        if isinstance(spec, str):
            spec = {"file": spec}
        if not isinstance(spec, dict):
            raise TaskError("context_fields", "context.dataset must be a file name or an object {file, format, sheet, table, units, schema, ...}.")
        out.append(("dataset_loader", {"dataset": spec.get("ref", ref), **{k: v for k, v in spec.items() if k != "ref"}}))
    if ctx.get("data") is not None and not any(i["dataset"] == "main" for _, i in out):
        out.insert(0, ("dataset_loader", {"dataset": "main", "inline": True, **({"synthetic": True} if ctx.get("synthetic") else {})}))
    return out


def find_columns(text: str, columns: list[str]) -> list[str]:
    """Columns named in the text (case-insensitive, underscores as spaces), longest names first."""
    low = text.lower()
    hits = []
    for c in sorted(columns, key=len, reverse=True):
        variants = {c.lower(), c.lower().replace("_", " ")}
        if any(re.search(r"(?<![\w])" + re.escape(v) + r"(?![\w])", low) for v in variants if len(v) >= 2):
            hits.append(c)
    return hits


def plan(req: TaskRequest, columns: dict[str, str] | None = None) -> Plan:
    ctx = dict(req.context)
    text = f"{req.objective}\n{req.query}"
    if ctx.get("steps") is not None:
        steps = ctx["steps"]
        if not isinstance(steps, list) or len(steps) > 30 or not all(isinstance(s, dict) and isinstance(s.get("tool"), str) and isinstance(s.get("inputs", {}), dict) for s in steps):
            raise TaskError("context_fields", "context.steps must be a list of up to 30 {tool, inputs} objects.")
        return Plan("custom", "explicit steps supplied", steps=[(s["tool"], s.get("inputs", {})) for s in steps])
    raw = ctx.get("mode")
    has_data = ctx.get("dataset") is not None or ctx.get("data") is not None
    if raw is not None:
        if not isinstance(raw, str):
            raise TaskError("context_fields", "context.mode must be a string.")
        mode = ALIASES.get(raw.strip().lower().replace(" ", "_"), raw.strip().lower().replace(" ", "_"))
        if mode not in MODES:
            raise TaskError("context_fields", f"Unknown mode '{raw}'. Choose from: {', '.join(MODES)}.")
        reason = "mode requested explicitly"
    else:
        mode, reason = shape_mode(ctx)
        if mode is None:
            mode, reason = intent_mode(text, has_data)
            if mode == "research" and has_data and columns and find_columns(text, list(columns)):
                mode, reason = "explore", "question names a column of the supplied dataset: compute the answer rather than explain the concept"
        if mode is None and has_data:
            mode, reason = "explore", "dataset supplied without a specific question: exploration is the smallest useful analysis"
    p = Plan(mode, reason or "no mode could be determined")
    if mode is None:
        p.use_model = True
        return p
    known = {"mode", "dataset", "data", "synthetic", "target", "features", "exclude", "group", "group_by", "outcome", "time_column", "value_column", "horizon", "season_length", "test",
             "candidates", "split", "group_column", "seed", "folds", "search_iterations", "interpretability", "positive_label", "allow_leakage_risk", "register_as", "experiment",
             "schema", "required", "unique", "unavailable_at_prediction", "engineer", "preprocess", "charts", "export", "report", "use_model", "memory_ids", "method", "columns",
             "suite", "models", "responses", "records", "configurations", "results", "reference", "aggregates", "current", "baseline_dataset", "train", "validation", "metric",
             "higher_is_better", "y_true", "y_pred", "y_score", "task", "predictors", "estimate", "evaluation_depth", "steps", "alpha", "k", "max_k", "contamination", "threshold",
             "window", "deterministic", "tolerance", "min_items", "min_accuracy", "x", "y", "baseline_only", "test_size", "labels", "performance", "run_ids", "metrics", "operation", "limit"}
    p.ignored = sorted(k for k in ctx if k not in known)
    loads = dataset_steps(ctx)
    p.auto.extend(loads)
    seed = {"seed": ctx["seed"]} if isinstance(ctx.get("seed"), int) else {}
    target = ctx.get("target")
    cols = columns or {}
    named = find_columns(text, list(cols)) if cols else []
    needs_data = {"explore", "quality", "train", "forecast", "anomaly", "cluster", "preprocess", "visualize", "drift"} | (set() if dataless_test(ctx) else {"statistics"})
    if mode in needs_data and not loads:
        raise TaskError("missing_dataset", f"Mode '{mode}' needs data: supply context.dataset (a host-supplied file) or context.data (a small inline table).")
    if mode == "explore":
        p.auto += [("data_quality_auditor", {"dataset": "main", "checks": ["missing", "parse", "duplicates", "constant", "categories", "injection"]}),
                   ("descriptive_statistics", {"dataset": "main", **({"group_by": ctx["group_by"]} if ctx.get("group_by") else {}), **({"time_column": ctx["time_column"]} if ctx.get("time_column") else {})}),
                   ("correlation_calculator", {"dataset": "main"}),
                   ("visualization_generator", {"dataset": "main", "auto": True, **({"group_by": ctx["group_by"]} if ctx.get("group_by") else {}), **({"export_svg": True} if ctx.get("export") else {})})]
    elif mode == "quality":
        if ctx.get("schema"):
            p.auto.append(("data_schema_validator", {"dataset": "main", "schema": ctx["schema"], **{k: ctx[k] for k in ("required", "unique") if ctx.get(k)}}))
        p.auto += [("data_quality_auditor", {"dataset": "main", **({"target": target} if target else {})}), ("missing_value_analyzer", {"dataset": "main"})]
    elif mode == "statistics":
        test = ctx.get("test")
        if isinstance(test, dict):
            p.auto.append(("hypothesis_test", {"dataset": "main", **test} if loads and not dataless_test(ctx) else test))
        elif ctx.get("predictors") and (ctx.get("outcome") or target):
            p.auto.append(("regression_analyzer", {"dataset": "main", "outcome": ctx.get("outcome") or target, "predictors": ctx["predictors"]}))
        elif (ctx.get("outcome") or target) and (ctx.get("group") or ctx.get("group_by")):
            o, g = ctx.get("outcome") or target, ctx.get("group") or ctx.get("group_by")
            p.auto += [("statistical_test_selector", {"dataset": "main", "outcome": o, "group": g}),
                       ("descriptive_statistics", {"dataset": "main", "columns": [o], "group_by": g}),
                       ("hypothesis_test", {"operation": "compare_groups", "dataset": "main", "outcome": o, "group": g})]
        elif ctx.get("x") and ctx.get("y"):
            p.auto.append(("hypothesis_test", {"operation": "correlation", "dataset": "main", "x": ctx["x"], "y": ctx["y"]}))
        elif len(named) >= 2 and cols:
            a, b = named[0], named[1]
            ta, tb = cols.get(a), cols.get(b)
            num = {"numeric", "integer"}
            if ta in num and tb in num:
                p.auto.append(("hypothesis_test", {"operation": "correlation", "dataset": "main", "x": a, "y": b}))
            elif ta in num or tb in num:
                o, g = (a, b) if ta in num else (b, a)
                p.auto += [("statistical_test_selector", {"dataset": "main", "outcome": o, "group": g}), ("hypothesis_test", {"operation": "compare_groups", "dataset": "main", "outcome": o, "group": g})]
            else:
                p.auto.append(("hypothesis_test", {"operation": "independence", "dataset": "main", "row": a, "column": b}))
        else:
            p.auto += [("descriptive_statistics", {"dataset": "main"}), ("correlation_calculator", {"dataset": "main"})]
            p.parse_objective = True
    elif mode == "train":
        if not target and len(named) >= 1:
            p.parse_objective = True
        if target:
            p.auto += [("data_quality_auditor", {"dataset": "main", "target": target, "checks": ["missing", "parse", "duplicates", "constant", "pii", "injection"]}),
                       ("feature_analyzer", {"dataset": "main", "target": target, **{k: ctx[k] for k in ("features", "unavailable_at_prediction") if ctx.get(k)}, **seed}),
                       ("model_trainer", {"dataset": "main", "target": target, **{k: ctx[k] for k in ("features", "exclude", "candidates", "split", "group_column", "time_column", "folds", "search_iterations",
                                                                                                         "interpretability", "positive_label", "allow_leakage_risk", "register_as", "experiment", "test_size", "baseline_only", "task")
                                                                                   if ctx.get(k) is not None}, **seed})]
        else:
            p.parse_objective = True
    elif mode == "forecast":
        tc, vc = ctx.get("time_column"), ctx.get("value_column") or target
        if not tc or not vc:
            p.parse_objective = True
        else:
            p.auto.append(("forecasting_analyzer", {"dataset": "main", "time_column": tc, "value_column": vc, "horizon": int(ctx.get("horizon", 7)), **({"season_length": ctx["season_length"]} if ctx.get("season_length") else {})}))
    elif mode == "anomaly":
        p.auto.append(("anomaly_detector", {"dataset": "main", **{k: ctx[k] for k in ("columns", "method", "threshold", "time_column", "window", "contamination") if ctx.get(k) is not None}, **seed}))
    elif mode == "cluster":
        p.auto.append(("clustering_analyzer", {"dataset": "main", **{k: ctx[k] for k in ("features", "k", "max_k") if ctx.get(k) is not None}, **seed}))
    elif mode == "preprocess":
        if not isinstance(ctx.get("preprocess"), list):
            raise TaskError("context_fields", "Preprocess mode needs context.preprocess: a list of steps.")
        p.auto.append(("preprocessing_pipeline", {"dataset": "main", "output": "processed", "steps": ctx["preprocess"], **({"export": True} if ctx.get("export") else {})}))
    elif mode == "visualize":
        p.auto.append(("visualization_generator", {"dataset": "main", **({"charts": ctx["charts"]} if ctx.get("charts") else {"auto": True}), **({"export_svg": True} if ctx.get("export") else {})}))
    elif mode == "drift":
        p.auto.append(("drift_detector", {"baseline": "baseline", "current": "main", **({"columns": ctx["columns"]} if ctx.get("columns") else {}), **({"performance": ctx["performance"]} if ctx.get("performance") else {})}))
    elif mode == "benchmark":
        if not ctx.get("suite"):
            raise TaskError("context_fields", "Benchmark mode needs context.suite.")
        bench = {"suite": ctx["suite"], "mode": "score_recorded" if ctx.get("responses") else "execute", **{k: ctx[k] for k in ("models", "responses") if ctx.get(k)}}
        p.auto.append(("ai_benchmark_runner", bench))
        if ctx.get("current") is not None or ctx.get("deterministic"):
            p.auto.append(("routing_recommender", {k: ctx[k] for k in ("current", "deterministic", "tolerance", "min_items", "min_accuracy") if ctx.get(k) is not None}))
    elif mode == "evaluate_agent":
        p.auto.append(("specialist_evaluation_runner", {"records": ctx.get("records", [])}))
    elif mode == "multi_agent":
        p.auto.append(("multi_agent_experiment_analyzer", {"configurations": ctx.get("configurations", {}), "results": ctx.get("results", []), **({"reference": ctx["reference"]} if ctx.get("reference") else {})}))
    elif mode == "routing":
        p.auto.append(("routing_recommender", {k: ctx[k] for k in ("aggregates", "current", "deterministic", "tolerance", "min_items", "min_accuracy") if ctx.get(k) is not None}))
    elif mode == "failure_analysis":
        p.auto.append(("failure_analyzer", {"records": ctx.get("records", [])}))
    elif mode == "experiment_design":
        spec = ctx.get("experiment") if isinstance(ctx.get("experiment"), dict) else None
        if spec is None:
            raise TaskError("context_fields", "Experiment design needs context.experiment {objective, independent_variables, dependent_variables, kind, ...}.")
        p.auto.append(("experiment_designer", {"objective": req.objective, **spec}))
    elif mode == "evaluate_model":
        if ctx.get("y_true") is not None:
            p.auto.append(("model_evaluator", {"operation": "predictions", **{k: ctx[k] for k in ("task", "y_true", "y_pred", "y_score", "labels") if ctx.get(k) is not None}}))
        else:
            p.auto.append(("model_evaluator", {"operation": "generalization", **{k: ctx[k] for k in ("train", "validation", "metric", "higher_is_better") if ctx.get(k) is not None}, **({"test": ctx["test"]} if isinstance(ctx.get("test"), (int, float)) else {})}))
    elif mode == "research":
        p.auto.append(("method_reference", {"query": req.query[:500]}))
        p.use_model = True
    elif mode == "resources":
        p.auto.append(("resource_profiler", {"estimate": ctx["estimate"]} if isinstance(ctx.get("estimate"), dict) else {}))
    if ctx.get("report") and mode not in {"research", "resources"}:
        p.auto.append(("analytical_report_generator", {"export": bool(ctx.get("export"))}))
    return p


def describe_columns(columns: dict[str, Any]) -> dict[str, str]:
    return {c: m["type"] for c, m in columns.items()}
