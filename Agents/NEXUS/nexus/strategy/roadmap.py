"""Strategic roadmap generator.

Orders milestones by dependency, groups them into phases, adds validation checkpoints and
stop criteria, and computes a schedule only when every milestone has an effort estimate.
Duration is the larger of the critical path (unlimited parallelism) and total effort /
weekly capacity (one shared capacity pool), so parallel layers are not double-counted.
Detailed scheduling belongs to CHRONOS; engineering detail to FORGE; commercial to TITAN.
"""

import re
from fractions import Fraction

from ..contracts import ID, NOTE, NUM, SPECIALISTS, STR, arr, bundle, calc, check, enum, finding, obj, step
from ..numeric import fmt, num
from ..schemas import TaskError
from ..text import clip

MILESTONE = obj(
    {
        "id": ID,
        "name": STR,
        "depends_on": arr(ID, 10, 0),
        "effort_weeks": NUM,
        "effort_hours": NUM,
        "effort_basis": enum("estimated_from_past_work", "expert_estimate", "guess"),
        "validation": NOTE,
        "capability": STR,
        "owner_specialist": enum(*SPECIALISTS),
    },
    ["id", "name"],
)
INPUT = obj(
    {
        "objective": NOTE,
        "current_situation": NOTE,
        "target_outcome": NOTE,
        "horizon": enum("short", "medium", "long"),
        "constraints": arr(NOTE, 20, 0),
        "priorities": arr(NOTE, 10, 0),
        "capabilities_required": arr(STR, 20, 0),
        "capabilities_available": arr(STR, 20, 0),
        "milestones": arr(MILESTONE, 40, 1),
        "capacity_hours_per_week": NUM,
        "alternatives": arr(NOTE, 6, 0),
        "stop_criteria": arr(NOTE, 10, 0),
        "risks": arr(obj({"risk": NOTE, "mitigation": NOTE}, ["risk"]), 20, 0),
    },
    ["objective", "milestones"],
)
HORIZON_WEEKS = {"short": 13, "medium": 52, "long": 260}
TECH = re.compile(r"\b(?:build|implement|code|api|architecture|deploy|integrat\w*|prototype|backend|frontend|model|database)\b", re.I)
COMMERCIAL = re.compile(r"\b(?:customers?|market|pricing|launch|sales|marketing|go-to-market|users)\b", re.I)


def generate(inputs: dict) -> dict:
    ms = {m["id"]: m for m in inputs["milestones"]}
    if len(ms) != len(inputs["milestones"]):
        raise TaskError("invalid_inputs", "Milestone IDs must be unique.")
    for m in ms.values():
        bad = [d for d in m.get("depends_on", []) if d not in ms]
        if bad:
            raise TaskError("invalid_inputs", f"Milestone {m['id']} depends on unknown milestone(s): {', '.join(bad)}.")
    order: list[list[str]] = []
    done: set[str] = set()
    while len(done) < len(ms):
        ready = [k for k in ms if k not in done and set(ms[k].get("depends_on", [])) <= done]
        if not ready:
            raise TaskError("cycle", "Milestones depend on each other in a cycle: " + ", ".join(k for k in ms if k not in done) + ".")
        order.append(ready)
        done |= set(ready)
    out = bundle()
    head = f"Objective: {clip(inputs['objective'], 200)}."
    if inputs.get("current_situation"):
        head += f" From: {clip(inputs['current_situation'], 160)}."
    if inputs.get("target_outcome"):
        head += f" To: {clip(inputs['target_outcome'], 160)}."
    out["findings"].append(finding("analysis", head, ["task-input"]))
    if inputs.get("priorities"):
        out["findings"].append(finding("analysis", "Strategic priorities (in order): " + "; ".join(inputs["priorities"]) + ".", ["task-input"]))
    if inputs.get("constraints"):
        out["findings"].append(finding("analysis", "Constraints the roadmap must respect: " + "; ".join(inputs["constraints"]) + ".", ["task-input"]))
    gap = sorted(set(inputs.get("capabilities_required", [])) - set(inputs.get("capabilities_available", [])))
    if gap:
        out["findings"].append(finding("missing", f"Required capabilities not yet available: {', '.join(gap)}. Plan how to acquire them (learn, hire, or delegate) before the milestones that need them.", ["task-input"]))
    no_check = []
    for i, layer in enumerate(order, 1):
        parts = []
        for k in layer:
            m = ms[k]
            v = m.get("validation")
            if not v:
                no_check.append(m["name"])
            parts.append(f"{m['name']}" + (f" [checkpoint: {clip(v, 100)}]" if v else " [no checkpoint]"))
        out["findings"].append(finding("analysis", f"Phase {i}: " + "; ".join(parts) + ".", ["task-input", "nexus-method"]))
    if no_check:
        out["findings"].append(finding("missing", f"Milestones without a validation checkpoint: {', '.join(no_check)}. Define an observable acceptance check for each so problems surface early.", ["task-input"]))
    cap = num(inputs["capacity_hours_per_week"], "capacity_hours_per_week") if "capacity_hours_per_week" in inputs else None
    if cap is not None and cap <= 0:
        raise TaskError("invalid_denominator", "capacity_hours_per_week must be positive.")
    dur: dict[str, Fraction] = {}
    unestimated = []
    for k, m in ms.items():
        if "effort_weeks" in m:
            dur[k] = num(m["effort_weeks"], f"{k}.effort_weeks")
        elif "effort_hours" in m and cap:
            dur[k] = num(m["effort_hours"], f"{k}.effort_hours") / cap
        else:
            unestimated.append(m["name"])
        if k in dur and dur[k] < 0:
            raise TaskError("invalid_inputs", f"Milestone {k} has negative effort.")
    meta: dict = {"phases": order, "duration_weeks": None}
    if unestimated:
        out["findings"].append(finding("missing", f"No schedule was produced: {len(unestimated)} milestone(s) have no effort estimate ({', '.join(unestimated[:6])}). NEXUS does not invent durations.", ["task-input"]))
        out["next_steps"].append(step("delegation_suggestion", f"Estimate effort and build a dated schedule for: {clip(inputs['objective'], 200)}", "chronos"))
    else:
        es: dict[str, Fraction] = {}
        for layer in order:
            for k in layer:
                es[k] = max((es[d] + dur[d] for d in ms[k].get("depends_on", [])), default=Fraction(0))
        finish = max(es[k] + dur[k] for k in ms)
        lf: dict[str, Fraction] = {}
        for layer in reversed(order):
            for k in layer:
                succ = [s for s in ms if k in ms[s].get("depends_on", [])]
                lf[k] = min((lf[s] - dur[s] for s in succ), default=finish)
        critical = [ms[k]["name"] for layer in order for k in layer if lf[k] - dur[k] == es[k]]
        total_effort_h = None
        bound = finish
        if cap:
            hours = sum((num(m["effort_hours"]) if "effort_hours" in m else dur[k] * cap for k, m in ms.items()), Fraction(0))
            total_effort_h = hours
            bound = max(finish, hours / cap)
        out["calculations"].append(
            calc(
                "roadmap_duration",
                fmt(bound, 1),
                "weeks",
                "max(critical path with parallel work, total effort hours / weekly capacity)",
                {"critical_path_weeks": fmt(finish, 1), "total_effort_hours": fmt(total_effort_h, 1) if total_effort_h is not None else None, "capacity_hours_per_week": fmt(cap) if cap else None, "critical_path": critical},
                "hypothetical" if any(m.get("effort_basis") == "guess" or "effort_basis" not in m for m in ms.values()) else "user_supplied",
                ["task-input", "nexus-method"],
            )
        )
        out["findings"].append(finding("calculated", f"Minimum duration about {fmt(bound, 1)} weeks; critical path: {' → '.join(critical)}. Any delay on the critical path delays the whole roadmap.", ["task-input", "nexus-method"]))
        if any(m.get("effort_basis", "guess") == "guess" for m in ms.values()):
            out["limitations"].append("Some effort figures are guesses or have no stated basis; plans based on guesses typically underestimate (planning fallacy). Add a buffer or estimate from past work.")
        horizon = inputs.get("horizon")
        if horizon and bound > HORIZON_WEEKS[horizon]:
            out["findings"].append(finding("issue", f"The estimated {fmt(bound, 1)} weeks exceed the {horizon}-term horizon (~{HORIZON_WEEKS[horizon]} weeks). Cut scope or extend the horizon.", ["task-input", "nexus-method"]))
        meta["duration_weeks"] = bound
    stops = inputs.get("stop_criteria") or [f"Stop or reconsider if '{clip(ms[k]['validation'], 100)}' is not met." for layer in order for k in layer if ms[k].get("validation")][:4]
    if stops:
        out["findings"].append(finding("recommendation", "Stop / reconsideration criteria: " + " ".join(stops), ["task-input", "nexus-method"]))
    else:
        out["findings"].append(finding("missing", "No stop or reconsideration criteria: define the evidence that would make you change course.", ["nexus-method"]))
    if inputs.get("alternatives"):
        out["findings"].append(finding("analysis", "Alternative pathways if a checkpoint fails: " + "; ".join(inputs["alternatives"]) + ".", ["task-input"]))
    else:
        out["findings"].append(finding("missing", "No alternative pathway is defined for a failed checkpoint.", ["nexus-method"]))
    for r in inputs.get("risks", []):
        out["risks"].append(f"{clip(r['risk'], 200)}" + (f" — mitigation: {clip(r['mitigation'], 160)}" if r.get("mitigation") else " — no mitigation stated"))
    blob = " ".join([inputs["objective"], *(m["name"] + " " + m.get("capability", "") for m in ms.values())])
    if TECH.search(blob):
        out["next_steps"].append(step("delegation_suggestion", f"Review engineering feasibility and effort of the technical milestones in: {clip(inputs['objective'], 200)}", "forge"))
    if COMMERCIAL.search(blob):
        out["next_steps"].append(step("delegation_suggestion", f"Review the commercial assumptions behind: {clip(inputs['objective'], 200)}", "titan"))
    out["verification"].append(check("checkpoints_defined", "qualified" if no_check else "passed", f"{len(no_check)} milestone(s) without validation." if no_check else "Every milestone has a validation checkpoint."))
    out["meta"] = meta
    return out
