"""Validation experiment design: the smallest ethical test that would change a decision.

A demonstration is not a validation. Every design states the hypothesis, the metric and
threshold, the controls, the stopping condition and what each result would mean for the
decision. Missing pieces are asked for, not invented.
"""

from ..contracts import NOTE, PATTERN, STR, arr, bundle, check, enum, finding, obj, step
from ..patterns import EXPERIMENTS, categorize
from ..text import clip

INPUT = obj(
    {
        "unknown": NOTE,
        "hypothesis": NOTE,
        "decision": NOTE,
        "options": arr(STR, 6, 0),
        "metric": STR,
        "success_threshold": NOTE,
        "baseline": NOTE,
        "budget": NOTE,
        "max_duration": STR,
        "category": enum(*EXPERIMENTS),
    },
    ["unknown"],
)
MEASURES = {
    "model": ["correctness against a reference answer", "latency per task", "model calls and tokens per task", "task completion rate", "unsupported-claim rate"],
    "demand": ["share of interviewees describing a recent, costly attempt to solve the problem", "pre-orders or signed letters of intent"],
    "hardware": ["CPU %, RAM, disk active time and time per external call during the workload"],
    "technical": ["whether the riskiest component works at the needed quality", "engineering days spent"],
    "cost": ["full monthly cost by component"],
    "growth": ["referral rate", "30-day retention"],
}
CONTROLS = {
    "model": "Same underlying model, same information access and the same fixed, representative task set for every arm; blind scoring with a written rubric.",
    "hardware": "Same workload and inputs before and after; change one thing at a time.",
    "demand": "Ask about past behaviour, not hypothetical intent; avoid leading questions.",
}


def design(inputs: dict) -> dict:
    unknown = inputs["unknown"]
    cat = inputs.get("category") or categorize(unknown + " " + inputs.get("hypothesis", "") + " " + inputs.get("decision", ""))
    method, cost, ethics = EXPERIMENTS[cat]
    out = bundle([*bundle()["sources"], PATTERN])
    missing = []
    hypothesis = inputs.get("hypothesis")
    if not hypothesis:
        missing.append("hypothesis")
        hypothesis = f"(draft) {clip(unknown, 160).rstrip('?.')} — stated so that a specific observation could prove it false"
    metric, threshold = inputs.get("metric"), inputs.get("success_threshold")
    if not metric:
        missing.append("metric")
    if not threshold:
        missing.append("success threshold")
    measures = MEASURES.get(cat, [metric] if metric else ["the metric that would change the decision"])
    lines = [
        f"Most important unknown: {clip(unknown, 200)}.",
        f"Hypothesis: {clip(hypothesis, 240)}.",
        f"Success criterion: {metric or '<metric>'} reaches {threshold or '<threshold>'}" + (f" (baseline {clip(inputs['baseline'], 80)})." if inputs.get("baseline") else " — record a baseline first."),
        f"Method ({cat}): {method}. Typical cost: {inputs.get('budget') or cost}.",
        "Measure: " + "; ".join(m for m in measures if m) + ".",
        f"Controls: {CONTROLS.get(cat, 'Change one variable at a time and record the baseline under the same conditions.')}",
        f"Stopping condition: {inputs.get('max_duration') or 'a fixed time box agreed in advance'}, or earlier if the result is clearly above or below the threshold.",
    ]
    opts = inputs.get("options", [])
    if len(opts) >= 2:
        lines.append(f"Decision impact: success → {opts[0]}; failure → {opts[1]}.")
    elif opts:
        lines.append(f"Decision impact: success → {opts[0]}; failure → reconsider.")
    else:
        lines.append("Decision impact: state which option each result would select, before running the test.")
    if ethics:
        lines.append(f"Ethics: {ethics}")
    out["findings"].append(finding("recommendation", " ".join(lines), ["task-input", "nexus-method", "nexus-patterns"]))
    out["findings"].append(finding("analysis", "A successful demonstration is not a comprehensive validation: repeat on representative cases before generalising, and pre-register the threshold so the goalposts cannot move.", ["nexus-method"]))
    if missing:
        out["next_steps"].append(step("clarification_question", f"To finalise the experiment, state the {', '.join(missing)}."))
    out["next_steps"].append(step("validation_experiment", f"{method} — testing: {clip(hypothesis, 200)}"))
    if cat in {"model", "growth"}:
        out["next_steps"].append(step("delegation_suggestion", f"Design the measurement and statistical comparison for: {clip(unknown, 200)}", "quantum"))
    out["verification"].append(check("experiment_complete", "qualified" if missing else "passed", f"Missing: {', '.join(missing)}." if missing else "Hypothesis, metric and threshold are defined."))
    out["meta"] = {"category": cat, "missing": missing}
    return out
