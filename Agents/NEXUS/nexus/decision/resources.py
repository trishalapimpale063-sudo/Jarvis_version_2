"""Resource allocation, opportunity cost and decision reversibility.

Allocation is an exact 0/1 search over at most 16 options (65,536 subsets) under budget
and time limits, maximising the caller's stated benefit. Opportunity cost is the value of
the best alternative given up. Reversibility is a rule-based classification of the
factors the caller declares; it does not guess unknown factors.
"""

import itertools
from fractions import Fraction

from ..contracts import CCY, ID, NOTE, NUM, STR, UNCERTAINTY, arr, bundle, calc, check, enum, finding, obj, step
from ..numeric import fmt, num
from ..schemas import TaskError

OPTION = obj(
    {
        "id": ID,
        "name": STR,
        "cost": NUM,
        "hours": NUM,
        "benefit": NUM,
        "recurring_cost_monthly": NUM,
        "switching_cost": NUM,
        "maintenance_hours_monthly": NUM,
        "reversibility": enum("reversible", "partially_reversible", "irreversible"),
        "dependencies": arr(STR, 10, 0),
        "obligations": arr(NOTE, 10, 0),
        "requires": arr(ID, 10, 0),
        "excludes": arr(ID, 10, 0),
    },
    ["id", "name"],
)
ALLOC_INPUT = obj(
    {
        "currency": CCY,
        "budget": NUM,
        "hours_available": NUM,
        "horizon_months": {"type": "integer", "minimum": 1, "maximum": 120},
        "benefit_unit": STR,
        "benefit_basis": enum("measured", "user_supplied", "estimated", "illustrative"),
        "options": arr(OPTION, 16, 1),
    },
    ["options"],
)
FACTOR = enum("none", "low", "medium", "high")
DECISION = obj(
    {
        "id": ID,
        "name": STR,
        "cost_to_reverse": FACTOR,
        "time_to_recover": FACTOR,
        "lock_in": FACTOR,
        "data_migration": enum("none", "simple", "complex"),
        "irreversible_consequences": arr(NOTE, 10, 0),
        "rollback_available": {"type": "boolean"},
        "can_pilot": {"type": "boolean"},
        "uncertainty": UNCERTAINTY,
        "cost_of_failure": FACTOR,
    },
    ["id", "name"],
)
REVERSIBILITY_INPUT = obj({"decisions": arr(DECISION, 12, 1)})


def allocate(inputs: dict) -> dict:
    opts = inputs["options"]
    ids = [o["id"] for o in opts]
    if len(set(ids)) != len(ids):
        raise TaskError("invalid_inputs", "Option IDs must be unique.")
    ccy = inputs.get("currency", "")
    months = inputs.get("horizon_months", 12)
    budget = num(inputs["budget"], "budget") if "budget" in inputs else None
    hours = num(inputs["hours_available"], "hours_available") if "hours_available" in inputs else None
    if budget is not None and budget < 0 or hours is not None and hours < 0:
        raise TaskError("invalid_inputs", "Available budget and hours cannot be negative.")
    out = bundle()
    names = {o["id"]: o["name"] for o in opts}
    cost: dict[str, Fraction] = {}
    for o in opts:
        direct = num(o.get("cost", 0), f"{o['id']}.cost")
        recurring = num(o.get("recurring_cost_monthly", 0), f"{o['id']}.recurring_cost_monthly")
        cost[o["id"]] = direct + recurring * months
        if min(direct, recurring) < 0:
            raise TaskError("invalid_inputs", f"{o['id']} has a negative cost.")
        out["calculations"].append(
            calc(
                f"total_cost:{o['id']}",
                fmt(cost[o["id"]], 2),
                ccy or "currency units",
                "direct cost + recurring monthly cost * horizon months",
                {"direct": fmt(direct, 2), "recurring_monthly": fmt(recurring, 2), "horizon_months": months, "switching_cost": o.get("switching_cost"), "maintenance_hours_monthly": o.get("maintenance_hours_monthly")},
                "user_supplied",
                ["task-input", "nexus-method"],
            )
        )
        notes = []
        if o.get("obligations"):
            notes.append("long-term obligations: " + "; ".join(o["obligations"]))
        if o.get("reversibility") == "irreversible":
            notes.append("cannot be undone")
        if o.get("maintenance_hours_monthly"):
            notes.append(f"{o['maintenance_hours_monthly']} h/month of maintenance")
        if notes:
            out["findings"].append(finding("analysis", f"{o['name']} carries indirect costs: {', '.join(notes)}.", ["task-input"]))
    hours_of = {o["id"]: num(o.get("hours", 0), f"{o['id']}.hours") for o in opts}
    has_benefit = all("benefit" in o for o in opts)
    meta: dict = {"cost": cost}
    if not has_benefit:
        missing = [o["id"] for o in opts if "benefit" not in o]
        out["findings"].append(
            finding("missing", f"Benefits are not stated for {', '.join(missing)}, so NEXUS compared costs and obligations only. State the measurable benefit of each option (and how it was measured) to optimise the allocation.", ["task-input"])
        )
        out["next_steps"].append(step("clarification_question", "What measurable benefit does each option deliver (and is it measured or estimated)?"))
        out["meta"] = meta
        return out
    benefit = {o["id"]: num(o["benefit"], f"{o['id']}.benefit") for o in opts}
    requires = {o["id"]: set(o.get("requires", [])) for o in opts}
    excludes = {o["id"]: set(o.get("excludes", [])) for o in opts}
    best: tuple[Fraction, Fraction, tuple[str, ...]] | None = None
    feasible_count = 0
    for r in range(len(ids) + 1):
        for combo in itertools.combinations(ids, r):
            chosen = set(combo)
            if any(not requires[i] <= chosen or excludes[i] & chosen for i in chosen):
                continue
            c = sum((cost[i] for i in combo), Fraction(0))
            h = sum((hours_of[i] for i in combo), Fraction(0))
            if (budget is not None and c > budget) or (hours is not None and h > hours):
                continue
            feasible_count += 1
            b = sum((benefit[i] for i in combo), Fraction(0))
            if best is None or b > best[0] or (b == best[0] and c < best[1]):
                best = (b, c, combo)
    assert best is not None  # the empty set is always feasible
    b, c, combo = best
    h = sum((hours_of[i] for i in combo), Fraction(0))
    unit = inputs.get("benefit_unit", "benefit units")
    basis = "hypothetical" if inputs.get("benefit_basis") in {"estimated", "illustrative"} else "user_supplied"
    out["calculations"].append(
        calc(
            "optimal_allocation",
            fmt(b),
            unit,
            "exhaustive 0/1 search: maximise sum(benefit) s.t. sum(cost) <= budget, sum(hours) <= hours, requires/excludes rules",
            {"selected": [names[i] for i in combo], "cost": fmt(c, 2), "hours": fmt(h), "budget": fmt(budget, 2) if budget is not None else None, "hours_available": fmt(hours) if hours is not None else None, "feasible_portfolios": feasible_count},
            basis,
            ["task-input", "nexus-method"],
        )
    )
    left = []
    if budget is not None:
        left.append(f"{fmt(budget - c, 2)} {ccy} unspent".strip())
    if hours is not None:
        left.append(f"{fmt(hours - h)} h unused")
    out["findings"].append(finding("calculated", f"Best allocation within the limits: {', '.join(names[i] for i in combo) or 'nothing'} — total benefit {fmt(b)} {unit}, cost {fmt(c, 2)} {ccy}{'; ' + ', '.join(left) if left else ''}.", ["task-input", "nexus-method"]))
    excluded = [i for i in ids if i not in combo]
    if excluded:
        top = max(excluded, key=lambda i: benefit[i])
        out["calculations"].append(calc("opportunity_cost", fmt(benefit[top]), unit, "benefit of the best option not selected", {"option": names[top]}, basis, ["task-input", "nexus-method"]))
        out["findings"].append(finding("analysis", f"Opportunity cost: choosing this portfolio forgoes {names[top]} ({fmt(benefit[top])} {unit}), the most valuable excluded option.", ["nexus-method"]))
    if basis == "hypothetical":
        out["limitations"].append("Benefits are estimates or illustrations; the optimal portfolio changes if they are wrong. Validate the largest benefit first.")
    for i in excluded:
        rival = next(
            (j for j in ids if j != i and j not in requires[i] and i not in requires[j] and cost[j] <= cost[i] and benefit[j] >= benefit[i] and (cost[j], benefit[j]) != (cost[i], benefit[i])),
            None,
        )
        if rival:
            out["findings"].append(
                finding("analysis", f"{names[i]} is dominated by {names[rival]}: it costs at least as much for no more stated benefit. A higher price is not evidence of more value.", ["task-input", "nexus-method"])
            )
    meta.update({"selected": list(combo), "benefit": b})
    out["meta"] = meta
    return out


ORDER = {"none": 0, "low": 1, "medium": 2, "high": 3}


def reversibility(inputs: dict) -> dict:
    out = bundle()
    classes: dict[str, str] = {}
    for d in inputs["decisions"]:
        unknown = [k for k in ("cost_to_reverse", "time_to_recover", "lock_in", "data_migration", "rollback_available") if k not in d]
        reasons = []
        if d.get("irreversible_consequences"):
            cls = "irreversible"
            reasons.append("irreversible consequences: " + "; ".join(d["irreversible_consequences"]))
        else:
            heavy = [k for k in ("cost_to_reverse", "time_to_recover", "lock_in") if ORDER.get(d.get(k, "none"), 0) >= 3]
            if d.get("data_migration") == "complex":
                heavy.append("complex data migration")
            if d.get("rollback_available") is False:
                heavy.append("no rollback")
            if heavy:
                cls = "costly_to_reverse"
                reasons.append(", ".join(h.replace("_", " ") for h in heavy))
            elif any(ORDER.get(d.get(k, "none"), 0) == 2 for k in ("cost_to_reverse", "time_to_recover", "lock_in")):
                cls = "partially_reversible"
                reasons.append("moderate cost, time or lock-in to undo")
            else:
                cls = "reversible"
        if unknown and cls in {"reversible", "partially_reversible"}:
            cls += "_unconfirmed"
        classes[d["id"]] = cls
        label = cls.replace("_", " ")
        text = f"{d['name']}: {label}" + (f" ({'; '.join(reasons)})" if reasons else "") + "."
        if unknown:
            text += f" Not stated: {', '.join(u.replace('_', ' ') for u in unknown)}."
        out["findings"].append(finding("analysis", text, ["task-input", "nexus-method"]))
        hard = cls in {"irreversible", "costly_to_reverse"}
        uncertain = d.get("uncertainty", "medium") != "low"
        if hard and uncertain:
            pilot = "A pilot is possible: " if d.get("can_pilot") else "Look for a smaller reversible step: "
            out["findings"].append(finding("recommendation", f"{pilot}uncertainty is not low and {d['name']} is hard to undo, so test it with a small, reversible experiment before committing.", ["nexus-method"]))
            out["next_steps"].append(step("validation_experiment", f"Design a reversible pilot for '{d['name']}' before the full commitment."))
        elif not hard and uncertain:
            out["findings"].append(finding("analysis", f"{d['name']} can be undone cheaply; deciding quickly and learning from the result is usually better than extended analysis.", ["nexus-method"]))
        out["verification"].append(check(f"reversibility:{d['id']}", "qualified" if unknown else "passed", "Classification uses only the stated factors." + (f" Missing: {', '.join(unknown)}." if unknown else "")))
    out["meta"] = {"classes": classes}
    return out
