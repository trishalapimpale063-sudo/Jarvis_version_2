"""First-principles analysis: separate the objective from a proposed solution, keep facts
apart from claims, sort constraints into necessities and conventions, list the
fundamental factors that could limit the outcome and pick the smallest experiment that
tells them apart. Valid constraints are kept; only unevidenced ones are questioned.
"""

import re

from ..contracts import NOTE, NUM, PATTERN, STR, arr, bundle, check, enum, finding, obj, step
from ..patterns import FACTORS_RE, REMEDIES, SOLUTION_FRAME
from ..text import clip

CONSTRAINT = obj({"text": NOTE, "type": enum("physical", "technical", "economic", "legal", "time", "convention", "preference"), "evidence": NOTE}, ["text", "type"])
INPUT = obj(
    {
        "problem": NOTE,
        "desired_outcome": NOTE,
        "proposed_solution": NOTE,
        "facts": arr(obj({"text": NOTE, "evidence": NOTE}, ["text"]), 20, 0),
        "constraints": arr(CONSTRAINT, 20, 0),
        "measurements": {"type": "object", "maxProperties": 20, "additionalProperties": {"oneOf": [NUM, STR]}},
    },
    ["problem"],
)
SPEND = re.compile(
    r"\b(?:buy|purchase|upgrade|get a (?:new|better)|hire|subscribe|pay for|replace)\b"
    r"|\b(?:computer|laptop|pc|gpu|graphics card|server|hardware|machine|ram|subscription|licen[cs]e|premium (?:plan|tier|model)|api plan)\b",
    re.I,
)
OUTCOMES = {
    "performance": "faster, smoother operation of the application",
    "storage": "less disk use",
    "cost": "lower running cost for the same value",
    "growth": "more customers or revenue",
    "reliability": "fewer failures",
}
MEASURE_KEYS = {
    "Disk storage": ("disk", "storage", "free_space"),
    "RAM": ("ram", "memory", "mem"),
    "CPU": ("cpu", "processor"),
    "GPU": ("gpu", "vram"),
    "Network latency": ("network", "latency", "ping", "rtt"),
    "Model response time": ("model", "llm", "api_time", "response"),
}


def analyze(inputs: dict) -> dict:
    problem = inputs["problem"]
    out = bundle([*bundle()["sources"], PATTERN])
    m = SOLUTION_FRAME.search(problem)
    proposed = inputs.get("proposed_solution") or (m and clip((m.group("sol") or m.group("sol2") or m.group("sol3") or "").strip(), 160))
    domains = [(name, factors, exp) for rx, name, factors, exp in FACTORS_RE if rx.search(problem + " " + (proposed or ""))]
    objective = inputs.get("desired_outcome")
    if proposed and not objective:
        guess = OUTCOMES.get(domains[0][0]) if domains else None
        out["findings"].append(
            finding(
                "analysis",
                f"The request names a proposed solution ('{proposed}') rather than the outcome it should achieve."
                + (f" The likely underlying objective is {guess}; confirm it, because a solution is only right relative to the objective." if guess else " State the outcome you want, measured how."),
                ["task-input", "nexus-method"],
            )
        )
        out["next_steps"].append(step("clarification_question", "What outcome do you want (e.g. response time under N seconds), and how will you measure it?"))
    elif objective:
        out["findings"].append(finding("analysis", f"Objective: {clip(objective, 300)}." + (f" Proposed solution under test: {proposed}." if proposed else ""), ["task-input"]))
    for f in inputs.get("facts", []):
        out["findings"].append(finding("partial" if f.get("evidence") else "unverified", f"Stated fact: {clip(f['text'], 200)}" + (f" (evidence: {clip(f['evidence'], 120)})." if f.get("evidence") else " — no evidence given."), ["task-input"]))
    sizes = re.findall(r"\b\d+(?:\.\d+)?\s?(?:gb|mb|tb)\b", problem, re.I)
    if sizes and domains and domains[0][0] == "performance":
        out["findings"].append(
            finding(
                "analysis",
                f"The only quantity given ({', '.join(sizes)}) describes size on disk. Disk size is not evidence that compute power limits the application; it would matter only if the disk is nearly full.",
                ["task-input", "nexus-method"],
            )
        )
    necessities, conventions, unproven = [], [], []
    for c in inputs.get("constraints", []):
        if c["type"] in {"convention", "preference"}:
            conventions.append(c["text"])
        elif c.get("evidence"):
            necessities.append(c["text"])
        else:
            unproven.append(c["text"])
    if necessities:
        out["findings"].append(finding("partial", "Constraints with evidence (keep them): " + "; ".join(clip(t, 100) for t in necessities) + ".", ["task-input"]))
    if unproven:
        out["findings"].append(finding("unverified", "Claimed hard constraints without evidence (check before designing around them): " + "; ".join(clip(t, 100) for t in unproven) + ".", ["task-input"]))
    if conventions:
        out["findings"].append(finding("analysis", "Conventions or preferences (changeable if the objective requires): " + "; ".join(clip(t, 100) for t in conventions) + ".", ["task-input"]))
    measured = {k.lower(): v for k, v in inputs.get("measurements", {}).items()}
    candidates = []
    if domains:
        name, factors, experiment = domains[0]
        for factor, why, how in factors:
            keys = MEASURE_KEYS.get(factor, ())
            hit = next((f"{k}={v}" for k, v in measured.items() if any(x in k for x in keys)), None)
            candidates.append(factor)
            state = f"measured ({hit})" if hit else "not measured"
            out["findings"].append(
                finding("hypothesis" if not hit else "partial", f"Candidate limiting factor — {factor}: {why} Status: {state}. Measure: {how} If confirmed: {REMEDIES.get(factor, 'address it directly')}.", ["nexus-patterns"] + (["task-input"] if hit else []))
            )
        out["findings"].append(finding("recommendation", f"Smallest useful experiment: {experiment}", ["nexus-method", "nexus-patterns"]))
        out["next_steps"].append(step("validation_experiment", experiment))
    else:
        out["findings"].append(
            finding(
                "analysis",
                "No factor checklist matches this problem. Reduce it to first principles by answering: what outcome is wanted; which facts are measured rather than assumed; which constraints are physical, legal or economic versus habitual; and what is the cheapest observation that would change the plan.",
                ["nexus-method"],
            )
        )
        out["next_steps"].append(step("clarification_question", "Which facts about the current situation are measured, and which constraints are truly fixed?"))
    if proposed and SPEND.search(proposed):
        out["findings"].append(
            finding("recommendation", "Do not commit money to the proposed solution until a measurement shows it addresses the actual limiting factor; the purchase is harder to reverse than the measurement.", ["nexus-method"])
        )
    out["verification"].append(
        check(
            "objective_identified",
            "passed" if objective else "qualified",
            "Objective stated by the user." if objective else "Objective inferred or missing; confirm it before acting.",
        )
    )
    out["limitations"].append("Candidate factors come from a general checklist; NEXUS has not measured your system. Treat them as hypotheses until measured.")
    out["meta"] = {"proposed": proposed, "objective": objective, "domain": domains[0][0] if domains else None, "candidates": candidates, "experiment": domains[0][2] if domains else None}
    return out
