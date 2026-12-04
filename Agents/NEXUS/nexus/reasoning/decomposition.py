"""Problem decomposition into an issue tree of workstreams with dependencies, parallel
layers, measurable outcomes and suggested specialists. NEXUS suggests; JARVIS decides
which specialists to run. Suggestions are capped by the agent, never fanned out freely.
"""

from ..contracts import ID, NOTE, PATTERN, SPECIALISTS, STR, arr, bundle, calc, check, enum, finding, obj, step
from ..patterns import GENERIC_TEMPLATE, TEMPLATES_RE
from ..schemas import TaskError
from ..text import clip

INPUT = obj(
    {
        "objective": NOTE,
        "subproblems": arr(obj({"id": ID, "name": STR, "question": NOTE, "depends_on": arr(ID, 10, 0), "specialists": arr(enum(*SPECIALISTS), 4, 0), "outcome": NOTE}, ["id", "name"]), 20, 0),
    },
    ["objective"],
)
ROLE = {
    "atlas": "financial feasibility",
    "titan": "commercial strategy and customers",
    "forge": "engineering feasibility",
    "oracle": "current evidence and research",
    "athena": "learning and concepts",
    "quantum": "statistics and measurement",
    "muse": "design and creative options",
    "sentinel": "security and privacy",
    "chronos": "scheduling and coordination",
    "nexus": "decision analysis",
}


def decompose(inputs: dict) -> dict:
    objective = inputs["objective"]
    if inputs.get("subproblems"):
        template = "user-defined"
        rows = [(s["id"], s["name"], s.get("question", ""), s.get("specialists", []), s.get("depends_on", []), s.get("outcome", "")) for s in inputs["subproblems"]]
    else:
        template, rows = next(((n, r) for rx, n, r in TEMPLATES_RE if rx.search(objective)), GENERIC_TEMPLATE)
    ids = [r[0] for r in rows]
    if len(set(ids)) != len(ids):
        raise TaskError("invalid_inputs", "Subproblem IDs must be unique.")
    deps = {r[0]: list(r[4]) for r in rows}
    for k, ds in deps.items():
        bad = [d for d in ds if d not in deps]
        if bad:
            raise TaskError("invalid_inputs", f"Subproblem {k} depends on unknown subproblem(s): {', '.join(bad)}.")
    layers: list[list[str]] = []
    done: set[str] = set()
    while len(done) < len(ids):
        ready = [k for k in ids if k not in done and set(deps[k]) <= done]
        if not ready:
            raise TaskError("cycle", "The subproblems depend on each other in a cycle: " + ", ".join(k for k in ids if k not in done) + ".")
        layers.append(ready)
        done |= set(ready)
    out = bundle([*bundle()["sources"], PATTERN])
    name = {r[0]: r[1] for r in rows}
    out["findings"].append(finding("analysis", f"Objective: {clip(objective, 300)}. Decomposed ({template} template) into {len(rows)} workstreams.", ["task-input", "nexus-method"]))
    missing_outcomes = []
    for _id, n, q, spec, d, outcome in rows:
        text = f"Workstream '{n}': {q or 'question not stated'}"
        text += f" Depends on: {', '.join(name[x] for x in d)}." if d else " Can start now."
        text += f" Measurable outcome: {outcome}." if outcome else " Measurable outcome: not defined."
        if spec:
            text += " Suggested specialist(s): " + ", ".join(f"{s.upper()} ({ROLE[s]})" for s in spec) + "."
        if not outcome:
            missing_outcomes.append(n)
        out["findings"].append(finding("analysis", text, ["nexus-method"] + (["task-input"] if template == "user-defined" else ["nexus-patterns"])))
    out["findings"].append(
        finding("analysis", "Execution order: " + " → ".join("[" + ", ".join(name[k] for k in layer) + "]" for layer in layers) + ". Workstreams inside one bracket are independent and can run in parallel.", ["nexus-method"])
    )
    out["calculations"].append(
        calc("issue_tree", f"{len(rows)} workstreams in {len(layers)} layers", "structure", "topological layering of the dependency graph (Visual Hub: inputs.tree)", {"objective": clip(objective, 200), "tree": [{"id": r[0], "name": r[1], "depends_on": list(r[4]), "specialists": list(r[3])} for r in rows], "layers": layers}, "user_supplied" if template == "user-defined" else "hypothetical", ["nexus-method"])
    )
    wanted: list[tuple[str, str]] = []
    for _id, n, _q, spec, _deps, _outcome in rows:
        for s in spec:
            if s != "nexus" and s not in {w[0] for w in wanted}:
                wanted.append((s, f"{ROLE[s].capitalize()} for workstream '{n}' of: {clip(objective, 200)}"))
    for s, objective_text in wanted:
        out["next_steps"].append(step("delegation_suggestion", objective_text, s))
    if missing_outcomes:
        out["next_steps"].append(step("clarification_question", f"How will success be measured for: {', '.join(missing_outcomes)}?"))
    out["verification"].append(check("outcomes_defined", "qualified" if missing_outcomes else "passed", f"{len(missing_outcomes)} workstream(s) lack a measurable outcome." if missing_outcomes else "Every workstream has a measurable outcome."))
    if template != "user-defined":
        out["limitations"].append(f"Workstreams come from NEXUS's general '{template}' template; adjust them to your situation.")
    out["meta"] = {"layers": layers, "template": template, "specialists": [w[0] for w in wanted]}
    return out
