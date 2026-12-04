"""Second-order consequence analysis.

Stated effects are validated as chains (a second-order effect must name the first-order
effect it follows from) and labelled by their evidence. Pattern-based consequences for
common decision types are offered as plausible effects with controls, never as
predictions. Chains stop at second order plus long-term effects.
"""

from ..contracts import ID, NOTE, PATTERN, STR, arr, bundle, check, enum, finding, obj, step
from ..patterns import CONSEQUENCE_RE
from ..schemas import TaskError
from ..text import clip

EFFECT = obj(
    {"id": ID, "effect": NOTE, "order": enum("first", "second", "long_term"), "caused_by": ID, "evidence": NOTE, "valence": enum("positive", "negative", "mixed")},
    ["id", "effect", "order"],
)
INPUT = obj({"decision": NOTE, "effects": arr(EFFECT, 30, 0), "horizon": STR}, ["decision"])


def analyze(inputs: dict) -> dict:
    decision = inputs["decision"]
    effects = inputs.get("effects", [])
    ids = {e["id"]: e for e in effects}
    if len(ids) != len(effects):
        raise TaskError("invalid_inputs", "Effect IDs must be unique.")
    out = bundle([*bundle()["sources"], PATTERN])
    orphans = []
    for order in ("first", "second", "long_term"):
        for e in (x for x in effects if x["order"] == order):
            parent = e.get("caused_by")
            if order == "second" and (not parent or parent not in ids or ids[parent]["order"] == "long_term"):
                orphans.append(e["id"])
                continue
            via = f" (follows from: {clip(ids[parent]['effect'], 80)})" if parent in ids else ""
            label = "partial" if e.get("evidence") else "assumption"
            out["findings"].append(
                finding(label, f"{order.replace('_', '-').capitalize()}-order effect{via}: {clip(e['effect'], 240)}" + (f" Evidence: {clip(e['evidence'], 120)}." if e.get("evidence") else " No evidence given."), ["task-input"])
            )
    if orphans:
        out["findings"].append(finding("issue", f"Second-order effects without a valid first-order cause: {', '.join(orphans)}. A consequence chain needs each link stated; otherwise it is speculation.", ["task-input", "nexus-method"]))
    matched = [(t, f, s, lt, c) for rx, t, f, s, lt, c in CONSEQUENCE_RE if rx.search(decision)]
    for kind, first, second, long_term, controls in matched[:2]:
        out["findings"].append(finding("hypothesis", f"Pattern: {kind}. Likely first-order effect: {first}", ["nexus-patterns"]))
        out["findings"].append(finding("hypothesis", "Plausible second-order effects (check which apply): " + "; ".join(second) + ".", ["nexus-patterns"]))
        out["findings"].append(finding("hypothesis", "Possible long-term effects: " + "; ".join(long_term) + ".", ["nexus-patterns"]))
        out["findings"].append(finding("recommendation", "Controls that keep the trade-off manageable: " + "; ".join(controls) + ".", ["nexus-patterns"]))
        for s in second[:2]:
            out["risks"].append(f"{s} (plausible consequence of {kind}; not a prediction).")
    if not matched and not effects:
        out["findings"].append(finding("missing", "No consequence pattern matched and no effects were supplied. List the immediate effects of the decision to trace second-order consequences.", ["nexus-method"]))
        out["next_steps"].append(step("clarification_question", "What do you expect to change immediately after this decision?"))
    out["verification"].append(check("consequence_chains", "qualified" if orphans or matched else "passed", f"{len(orphans)} broken chain(s); {len(matched)} pattern-based (unverified) consequence set(s)."))
    out["limitations"].append("Consequences are plausible effects to check, not forecasts; their size depends on your system and was not measured.")
    out["meta"] = {"patterns": [m[0] for m in matched], "orphans": orphans}
    return out
