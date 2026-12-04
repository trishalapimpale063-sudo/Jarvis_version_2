"""Multi-criteria tools: weighted decision matrix, hard-constraint filtering, Pareto
dominance, pairwise (AHP geometric-mean) weighting and weight sensitivity.

Methodology (reports/DECISION_METHODS.md):
* Scores are normalised per criterion to [0, 1]: with a declared scale, (x-min)/(max-min)
  for benefit criteria and (max-x)/(max-min) for cost criteria; without a scale, min-max
  across the alternatives (documented rank-reversal caveat). A criterion on which all
  alternatives score the same contributes equally to all and cannot change the ranking.
* Weights must be non-negative and are normalised to sum to 1.
* Hard constraints eliminate options regardless of score. The recommendation is the best
  feasible option, never the best infeasible one.
* Weight sensitivity rescales the other weights proportionally while one weight moves
  from 0 to 1; the leader's scores are linear in that weight, so breakpoints are exact.
"""

import math
from fractions import Fraction
from typing import Any

from ..contracts import DIRECTION, ID, NOTE, NUM, STR, arr, bundle, calc, check, enum, finding, obj, step
from ..numeric import fmt, num, pct
from ..schemas import TaskError

VALUE = {"type": ["number", "string", "boolean", "array"]}
ALT = obj({"id": ID, "name": STR, "description": NOTE, "attributes": {"type": "object", "maxProperties": 40}}, ["id", "name"])
CRITERION = obj(
    {"id": ID, "name": STR, "weight": NUM, "direction": DIRECTION, "scale": obj({"min": NUM, "max": NUM}), "rubric": NOTE, "unit": STR},
    ["id", "name"],
)
CONSTRAINT = obj(
    {"target": STR, "op": enum("<=", "<", ">=", ">", "==", "!=", "in"), "value": VALUE, "unit": STR, "hard": {"type": "boolean"}, "reason": NOTE},
    ["target", "op", "value"],
)
SCORES = {"type": "object", "maxProperties": 30, "additionalProperties": {"type": "object", "maxProperties": 20, "additionalProperties": NUM}}
MATRIX_FIELDS = {
    "alternatives": arr(ALT, 30, 2),
    "criteria": arr(CRITERION, 20, 1),
    "scores": SCORES,
    "weights_basis": enum("user_supplied", "illustrative"),
    "score_basis": enum("measured", "user_supplied", "illustrative"),
    "scoring_rubric": NOTE,
    "constraints": arr(CONSTRAINT, 30, 0),
    "evidence": {"type": "object", "maxProperties": 30},
    "weight_scenarios": arr(obj({"name": STR, "weights": {"type": "object", "maxProperties": 20, "additionalProperties": NUM}}), 6, 0),
}
MATRIX = obj(MATRIX_FIELDS, ["alternatives", "criteria", "scores"])
CONSTRAINT_INPUT = obj({"alternatives": arr(ALT, 60, 1), "constraints": arr(CONSTRAINT, 40, 1)})
PAIRWISE = obj(
    {
        "items": arr(ID, 10, 2),
        "comparisons": arr(obj({"a": ID, "b": ID, "value": NUM}), 45, 1),
        "judgement_basis": enum("user_supplied", "illustrative"),
    },
    ["items", "comparisons"],
)
FRAGILE_MARGIN = Fraction(1, 10)  # a weight breakpoint within 10 percentage points is "fragile"
RI = {1: 0, 2: 0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32, 8: 1.41, 9: 1.45, 10: 1.49}  # Saaty random indices


# --------------------------------------------------------------------------- constraints


def _attr(alt: dict, target: str, scores: dict | None) -> tuple[Any, str | None, bool]:
    """Return (value, unit, found). Criterion scores win over same-named attributes."""
    if scores is not None and target in scores.get(alt["id"], {}):
        return scores[alt["id"]][target], None, True
    attrs = alt.get("attributes", {})
    if target not in attrs:
        return None, None, False
    raw = attrs[target]
    if isinstance(raw, dict):
        if "value" not in raw:
            raise TaskError("invalid_inputs", f"Attribute {target} of {alt['id']} needs a value.")
        return raw["value"], raw.get("unit"), True
    return raw, None, True


def _compare(value: Any, op: str, target: Any) -> bool:
    if op == "in":
        if not isinstance(target, list):
            raise TaskError("invalid_inputs", "The 'in' operator needs a list value.")
        return value in target
    if op in {"==", "!="} and (isinstance(value, (str, bool)) or isinstance(target, (str, bool))):
        same = value == target
        return same if op == "==" else not same
    a, b = num(value, "constraint attribute"), num(target, "constraint value")
    return {"<=": a <= b, "<": a < b, ">=": a >= b, ">": a > b, "==": a == b, "!=": a != b}[op]


def constraint_conflicts(constraints: list[dict]) -> list[str]:
    """Detect hard numeric constraints on one target that no value can satisfy together."""
    out = []
    by_target: dict[str, list[dict]] = {}
    for c in constraints:
        if c.get("hard", True) and c["op"] in {"<=", "<", ">=", ">", "=="} and not isinstance(c["value"], (bool, list)):
            try:
                num(c["value"])
            except TaskError:
                continue
            by_target.setdefault(c["target"], []).append(c)
    for target, items in by_target.items():
        units = {c.get("unit") for c in items if c.get("unit")}
        if len(units) > 1:
            raise TaskError("unit_mismatch", f"Constraints on {target} use different units: {', '.join(sorted(units))}.")
        lo, lo_strict, hi, hi_strict = None, False, None, False
        for c in items:
            v = num(c["value"])
            if c["op"] in {">=", ">", "=="} and (lo is None or v > lo or (v == lo and c["op"] == ">")):
                lo, lo_strict = v, c["op"] == ">"
            if c["op"] in {"<=", "<", "=="} and (hi is None or v < hi or (v == hi and c["op"] == "<")):
                hi, hi_strict = v, c["op"] == "<"
        if lo is not None and hi is not None and (lo > hi or (lo == hi and (lo_strict or hi_strict))):
            out.append(f"Hard constraints on '{target}' conflict: they require a value of at least {fmt(lo)} and at most {fmt(hi)}.")
    return out


def apply_constraints(alternatives: list[dict], constraints: list[dict], scores: dict | None = None) -> dict:
    """Classify each alternative as feasible, eliminated (hard violation) or unverified."""
    status: dict[str, dict] = {}
    for alt in alternatives:
        row = {"violations": [], "soft_violations": [], "unknown": []}
        for c in constraints:
            value, unit, found = _attr(alt, c["target"], scores)
            label = f"{c['target']} {c['op']} {c['value']}{(' ' + c['unit']) if c.get('unit') else ''}"
            if not found:
                row["unknown"].append(label)
                continue
            if c.get("unit") and unit and c["unit"] != unit:
                raise TaskError("unit_mismatch", f"{alt['id']}.{c['target']} is in {unit} but the constraint uses {c['unit']}.")
            ok = _compare(value, c["op"], c["value"])
            if not ok:
                reason = f"{label} (actual {value}{(' ' + unit) if unit else ''})" + (f" — {c['reason']}" if c.get("reason") else "")
                row["violations" if c.get("hard", True) else "soft_violations"].append(reason)
        row["state"] = "eliminated" if row["violations"] else ("unverified" if any(True for _ in row["unknown"]) else "feasible")
        status[alt["id"]] = row
    return status


def constraint_filter(inputs: dict) -> dict:
    alts, cons = inputs["alternatives"], inputs["constraints"]
    _unique(alts)
    out = bundle()
    conflicts = constraint_conflicts(cons)
    status = apply_constraints(alts, cons)
    names = {a["id"]: a["name"] for a in alts}
    for text in conflicts:
        out["findings"].append(finding("contradicted", text + " Every option fails until one of them is relaxed.", ["task-input", "nexus-method"]))
    out["verification"].append(check("constraint_consistency", "failed" if conflicts else "passed", "; ".join(conflicts) or "No contradictory hard constraints."))
    for aid, row in status.items():
        if row["state"] == "eliminated":
            out["findings"].append(finding("analysis", f"{names[aid]} is eliminated: violates {'; '.join(row['violations'])}.", ["task-input", "nexus-method"]))
        elif row["state"] == "unverified":
            out["findings"].append(finding("missing", f"{names[aid]} cannot be confirmed feasible: no data for {', '.join(row['unknown'])}.", ["task-input"]))
        if row["soft_violations"]:
            out["findings"].append(finding("analysis", f"{names[aid]} misses preferences (not disqualifying): {'; '.join(row['soft_violations'])}.", ["task-input"]))
    feasible = [names[a] for a, r in status.items() if r["state"] == "feasible"]
    out["calculations"].append(
        calc("feasible_alternatives", str(len(feasible)), "count", "count of alternatives with no hard violation and complete data", {"feasible": feasible}, "user_supplied", ["task-input", "nexus-method"])
    )
    out["findings"].insert(0, finding("calculated", f"Feasible after hard constraints: {', '.join(feasible) or 'none'}.", ["task-input", "nexus-method"]))
    if not feasible:
        out["next_steps"].append(step("clarification_question", "No option satisfies every hard constraint. Which constraint can be relaxed, or are there other options to consider?"))
    out["meta"] = {"status": status, "conflicts": conflicts, "feasible": [a for a, r in status.items() if r["state"] == "feasible"]}
    return out


# --------------------------------------------------------------------------- weighted matrix


def _unique(alts: list[dict]) -> None:
    ids = [a["id"] for a in alts]
    if len(set(ids)) != len(ids):
        raise TaskError("invalid_inputs", "Alternative IDs must be unique.")


def normalise(inputs: dict) -> tuple[dict[str, dict[str, Fraction]], dict[str, Fraction]]:
    """Return per-alternative normalised scores in [0, 1] and raw Fractions."""
    alts, crits, scores = inputs["alternatives"], inputs["criteria"], inputs["scores"]
    _unique(alts)
    if len({c["id"] for c in crits}) != len(crits):
        raise TaskError("invalid_inputs", "Criterion IDs must be unique.")
    missing = [f"{a['id']}.{c['id']}" for a in alts for c in crits if c["id"] not in scores.get(a["id"], {})]
    if missing:
        raise TaskError("missing_inputs", f"Scores are missing for {', '.join(missing[:12])}. NEXUS does not invent scores; supply them or remove the criterion.")
    extra = [k for k in scores if k not in {a["id"] for a in alts}]
    if extra:
        raise TaskError("invalid_inputs", f"Scores refer to unknown alternatives: {', '.join(extra[:5])}.")
    norm: dict[str, dict[str, Fraction]] = {a["id"]: {} for a in alts}
    raw = {a["id"]: {c["id"]: num(scores[a["id"]][c["id"]], f"score {a['id']}.{c['id']}") for c in crits} for a in alts}
    for c in crits:
        vals = [raw[a["id"]][c["id"]] for a in alts]
        cost = c.get("direction", "benefit") == "cost"
        if "scale" in c:
            lo, hi = num(c["scale"]["min"]), num(c["scale"]["max"])
            if hi <= lo:
                raise TaskError("invalid_inputs", f"Scale of {c['id']} needs max > min.")
            out_of = [a["id"] for a in alts if not lo <= raw[a["id"]][c["id"]] <= hi]
            if out_of:
                raise TaskError("invalid_inputs", f"Scores for {c['id']} fall outside its declared scale {fmt(lo)}-{fmt(hi)}: {', '.join(out_of)}.")
        else:
            lo, hi = min(vals), max(vals)
        for a in alts:
            x = raw[a["id"]][c["id"]]
            if hi == lo:
                norm[a["id"]][c["id"]] = Fraction(1)
            else:
                norm[a["id"]][c["id"]] = (hi - x) / (hi - lo) if cost else (x - lo) / (hi - lo)
    return norm, raw


def weights_of(crits: list[dict], override: dict | None = None) -> tuple[dict[str, Fraction], Fraction]:
    raw = {}
    for c in crits:
        w = (override or {}).get(c["id"], c.get("weight"))
        if w is None:
            raise TaskError("missing_inputs", f"Criterion {c['id']} needs a weight. Supply your priorities or mark illustrative weights explicitly.")
        w = num(w, f"weight of {c['id']}")
        if w < 0:
            raise TaskError("invalid_inputs", f"Weight of {c['id']} is negative.")
        raw[c["id"]] = w
    total = sum(raw.values(), Fraction(0))
    if total == 0:
        raise TaskError("invalid_denominator", "Criterion weights sum to zero; at least one weight must be positive.")
    return {k: v / total for k, v in raw.items()}, total


def scores_of(norm: dict, w: dict) -> dict[str, Fraction]:
    return {a: sum((w[c] * n[c] for c in w), Fraction(0)) for a, n in norm.items()}


def ranking(total: dict[str, Fraction], allowed: list[str]) -> list[str]:
    return sorted(allowed, key=lambda a: (-total[a], allowed.index(a)))


def weighted_matrix(inputs: dict) -> dict:
    alts, crits = inputs["alternatives"], inputs["criteria"]
    names = {a["id"]: a["name"] for a in alts}
    cnames = {c["id"]: c["name"] for c in crits}
    norm, raw = normalise(inputs)
    w, wsum = weights_of(crits)
    total = scores_of(norm, w)
    cons = inputs.get("constraints", [])
    conflicts = constraint_conflicts(cons)
    status = apply_constraints(alts, cons, inputs["scores"])
    order = [a["id"] for a in alts]
    overall = ranking(total, order)
    feasible = [a for a in overall if status[a]["state"] != "eliminated"]
    illustrative_w = inputs.get("weights_basis") == "illustrative"
    subjective = inputs.get("score_basis", "user_supplied") != "measured"
    basis = "hypothetical" if illustrative_w or inputs.get("score_basis") == "illustrative" else "user_supplied"

    out = bundle()
    out["calculations"].append(
        calc(
            "weight_normalisation",
            fmt(wsum),
            "sum of raw weights",
            "w_i' = w_i / sum(w)",
            {cnames[k]: fmt(v, 6) for k, v in w.items()},
            "hypothetical" if illustrative_w else "user_supplied",
            ["task-input", "nexus-method"],
        )
    )
    for a in overall:
        contrib = {cnames[c]: {"raw": fmt(raw[a][c]), "normalised": fmt(norm[a][c]), "weight": fmt(w[c]), "contribution": fmt(w[c] * norm[a][c])} for c in w}
        out["calculations"].append(
            calc(f"weighted_score:{a}", fmt(total[a]), "score (0-1)", "S_a = sum_i w_i * n_ai, n = normalised score", contrib, basis, ["task-input", "nexus-method"])
        )
    lines = ", ".join(f"{names[a]} {fmt(total[a], 4)}" for a in overall)
    out["findings"].append(finding("calculated", f"Weighted scores (0-1): {lines}.", ["task-input", "nexus-method"]))
    meta: dict[str, Any] = {"scores": total, "overall": overall, "feasible": feasible, "status": status, "weights": w, "norm": norm, "names": names, "leader": None, "tie": False}
    for text in conflicts:
        out["findings"].append(finding("contradicted", text, ["task-input"]))
    out["verification"].append(check("constraint_consistency", "failed" if conflicts else "passed", "; ".join(conflicts) or "Hard constraints are mutually consistent."))
    for a in overall:
        if status[a]["state"] == "eliminated":
            out["findings"].append(finding("analysis", f"{names[a]} is excluded by a hard constraint: {'; '.join(status[a]['violations'])}.", ["task-input", "nexus-method"]))
        elif status[a]["state"] == "unverified":
            out["findings"].append(finding("missing", f"{names[a]} lacks data for constraint(s): {', '.join(status[a]['unknown'])}. Feasibility is unconfirmed.", ["task-input"]))
    if overall and status[overall[0]]["state"] == "eliminated":
        best = names[feasible[0]] if feasible else "none"
        out["findings"].append(
            finding(
                "analysis",
                f"The highest weighted score ({names[overall[0]]}, {fmt(total[overall[0]], 4)}) violates a hard constraint, so it cannot be recommended. Best feasible option: {best}.",
                ["task-input", "nexus-method"],
            )
        )
        meta["top_infeasible"] = overall[0]
    if feasible:
        lead = feasible[0]
        meta["leader"] = lead
        if len(feasible) > 1:
            margin = total[lead] - total[feasible[1]]
            meta["margin"] = margin
            if margin == 0:
                meta["tie"] = True
                out["findings"].append(finding("analysis", f"{names[lead]} and {names[feasible[1]]} tie on weighted score; the matrix does not separate them.", ["nexus-method"]))
            else:
                out["calculations"].append(
                    calc("leader_margin", fmt(margin), "score (0-1)", "S_first - S_second among feasible options", {"first": names[lead], "second": names[feasible[1]]}, basis, ["nexus-method"])
                )
        out["verification"].append(check("feasible_alternative_exists", "passed", f"{len(feasible)} option(s) satisfy every hard constraint."))
    else:
        out["verification"].append(check("feasible_alternative_exists", "qualified", "No option satisfies every hard constraint."))
        out["next_steps"].append(step("clarification_question", "No option satisfies every hard constraint. Which constraint is negotiable, or which new option should be added?"))
    if illustrative_w:
        out["limitations"].append("Weights are explicitly illustrative. The ranking reflects those example priorities, not yours; replace them before deciding.")
        out["verification"].append(check("weights_basis", "qualified", "Weights are illustrative, not user priorities."))
    else:
        out["verification"].append(check("weights_basis", "passed", "Weights were supplied by the user."))
    if subjective:
        rubric = inputs.get("scoring_rubric") or any(c.get("rubric") for c in crits)
        out["limitations"].append(
            "Scores are judgements, not measurements"
            + ("; a scoring rubric was supplied." if rubric else " and no scoring rubric was supplied, so the numbers carry no more precision than the judgements behind them.")
        )
        out["verification"].append(check("score_basis", "qualified", "Scores are subjective ratings" + (" with a rubric." if rubric else " without a rubric.")))
    else:
        out["verification"].append(check("score_basis", "passed", "Scores are declared as measured values."))
    if any("scale" not in c for c in crits):
        out["limitations"].append("Criteria without a declared scale are min-max normalised across the options, so adding or removing an option can change the ranking (rank reversal).")
    evidence = inputs.get("evidence")
    if evidence is not None:
        gaps = [f"{a['id']}.{c['id']}" for a in alts for c in crits if not (isinstance(evidence.get(a["id"]), dict) and evidence[a["id"]].get(c["id"]))]
        if gaps:
            out["findings"].append(finding("missing", f"No supporting evidence recorded for {len(gaps)} score(s), e.g. {', '.join(gaps[:6])}.", ["task-input"]))
    for scen in inputs.get("weight_scenarios", []):
        ws, _ = weights_of(crits, {**{c["id"]: c.get("weight", 0) for c in crits}, **scen["weights"]})
        t2 = scores_of(norm, ws)
        f2 = [a for a in ranking(t2, order) if status[a]["state"] != "eliminated"]
        if f2:
            changed = meta["leader"] is not None and f2[0] != meta["leader"]
            out["findings"].append(
                finding(
                    "calculated",
                    f"Priority set '{scen['name']}': best feasible option is {names[f2[0]]} ({fmt(t2[f2[0]], 4)})" + (" — the recommendation changes under these priorities." if changed else " — same as the base priorities."),
                    ["task-input", "nexus-method"],
                )
            )
    out["meta"] = meta
    return out


# --------------------------------------------------------------------------- weight sensitivity


def weight_sensitivity(inputs: dict, only: list[str] | None = None) -> dict:
    crits = inputs["criteria"]
    names = {a["id"]: a["name"] for a in inputs["alternatives"]}
    cnames = {c["id"]: c["name"] for c in crits}
    norm, _ = normalise(inputs)
    w, _ = weights_of(crits)
    status = apply_constraints(inputs["alternatives"], inputs.get("constraints", []), inputs["scores"])
    order = [a["id"] for a in inputs["alternatives"]]
    allowed = [a for a in order if status[a]["state"] != "eliminated"]
    out = bundle()
    if len(allowed) < 2:
        out["findings"].append(finding("analysis", "Weight sensitivity needs at least two feasible options.", ["nexus-method"]))
        out["meta"] = {"robust": None, "intervals": {}}
        return out
    base = scores_of(norm, w)
    lead = ranking(base, allowed)[0]
    intervals: dict[str, dict] = {}
    nearest: tuple[Fraction, str] | None = None
    for k in only or list(w):
        if k not in w:
            raise TaskError("invalid_inputs", f"Unknown criterion for sensitivity: {k}.")
        wk = w[k]
        if wk == 1:
            out["limitations"].append(f"{cnames[k]} carries all the weight; proportional rescaling of the others is undefined, so it was skipped.")
            continue
        rest = {a: sum((w[j] * norm[a][j] for j in w if j != k), Fraction(0)) for a in allowed}

        def score(a: str, t: Fraction, k: str = k, wk: Fraction = wk, rest: dict = rest) -> Fraction:
            return t * norm[a][k] + (1 - t) / (1 - wk) * rest[a]

        lo, hi = Fraction(0), Fraction(1)
        for b in allowed:
            if b == lead:
                continue
            A = norm[lead][k] - norm[b][k]
            B = (rest[lead] - rest[b]) / (1 - wk)
            if A == B:
                continue
            t = B / (B - A)
            if 0 <= t <= 1:
                if t > wk:
                    hi = min(hi, t)
                elif t < wk:
                    lo = max(lo, t)
        after_hi = after_lo = None
        if hi < 1:
            probe = hi + (1 - hi) / 10**6
            after_hi = max(allowed, key=lambda a: (score(a, probe), -allowed.index(a)))
        if lo > 0:
            probe = lo - lo / 10**6
            after_lo = max(allowed, key=lambda a: (score(a, probe), -allowed.index(a)))
        intervals[k] = {"current": wk, "low": lo, "high": hi, "above": after_hi, "below": after_lo}
        for edge, who in ((hi, after_hi), (lo, after_lo)):
            if who is not None and who != lead:
                d = abs(edge - wk)
                if nearest is None or d < nearest[0]:
                    nearest = (d, k)
        parts = []
        if after_lo is not None and after_lo != lead:
            parts.append(f"below {pct(lo)} {names[after_lo]} leads")
        if after_hi is not None and after_hi != lead:
            parts.append(f"above {pct(hi)} {names[after_hi]} leads")
        text = (
            f"Weight of '{cnames[k]}' (now {pct(wk)}): {names[lead]} stays first between {pct(lo)} and {pct(hi)}; " + "; ".join(parts) + "."
            if parts
            else f"Weight of '{cnames[k]}' (now {pct(wk)}): {names[lead]} stays first at any weight from 0% to 100%."
        )
        out["findings"].append(finding("calculated", text, ["task-input", "nexus-method"]))
        out["calculations"].append(
            calc(
                f"weight_breakpoints:{k}",
                f"{fmt(lo)}..{fmt(hi)}",
                "weight share interval keeping the current leader",
                "w_k = t, w_j = w_j*(1-t)/(1-w_k); breakpoint t* = B/(B-A) per rival",
                {"current": fmt(wk), "leader": names[lead], "above": names.get(after_hi or "", None), "below": names.get(after_lo or "", None)},
                "hypothetical" if inputs.get("weights_basis") == "illustrative" else "user_supplied",
                ["nexus-method"],
            )
        )
    robust = nearest is None or nearest[0] > FRAGILE_MARGIN
    if nearest is None:
        out["findings"].append(finding("analysis", f"{names[lead]} remains first under every single-criterion weight change tested: the ranking is robust to priorities.", ["nexus-method"]))
    else:
        out["findings"].append(
            finding(
                "analysis",
                f"Most sensitive criterion: '{cnames[nearest[1]]}' — a change of {pct(nearest[0])} in its weight changes the recommendation."
                + (" The result is fragile: confirm this priority before deciding." if not robust else " The result is reasonably robust (threshold 10 percentage points)."),
                ["nexus-method"],
            )
        )
    out["verification"].append(check("weight_robustness", "passed" if robust else "qualified", "No breakpoint within 10 points of the current weights." if robust else f"Breakpoint within {pct(nearest[0])} on '{cnames[nearest[1]]}'."))
    out["meta"] = {"robust": robust, "leader": lead, "nearest": nearest, "intervals": intervals}
    return out


# --------------------------------------------------------------------------- Pareto


def pareto(inputs: dict) -> dict:
    alts, crits = inputs["alternatives"], inputs["criteria"]
    names = {a["id"]: a["name"] for a in alts}
    _, raw = normalise(inputs)
    sign = {c["id"]: (-1 if c.get("direction", "benefit") == "cost" else 1) for c in crits}
    dominated: dict[str, str] = {}
    for a in alts:
        for b in alts:
            if a is b:
                continue
            ge = all(sign[c] * raw[b["id"]][c] >= sign[c] * raw[a["id"]][c] for c in sign)
            gt = any(sign[c] * raw[b["id"]][c] > sign[c] * raw[a["id"]][c] for c in sign)
            if ge and gt:
                dominated[a["id"]] = b["id"]
                break
    front = [a["id"] for a in alts if a["id"] not in dominated]
    out = bundle()
    out["findings"].append(finding("calculated", f"Pareto-efficient options (not beaten on every criterion by another): {', '.join(names[a] for a in front)}.", ["task-input", "nexus-method"]))
    for a, b in dominated.items():
        out["findings"].append(finding("analysis", f"{names[a]} is dominated by {names[b]}: no worse on any criterion and better on at least one. It can be dropped whatever the weights.", ["task-input", "nexus-method"]))
    out["calculations"].append(
        calc("pareto_front_size", str(len(front)), "count", "a dominates b iff a >= b on all criteria (direction-adjusted) and > on one", {"front": [names[a] for a in front], "dominated": {names[a]: names[b] for a, b in dominated.items()}}, "user_supplied", ["task-input", "nexus-method"])
    )
    if len(front) > 1:
        out["findings"].append(finding("analysis", "Choosing among the efficient options is a trade-off that depends on your priorities, not on the data alone.", ["nexus-method"]))
    out["meta"] = {"front": front, "dominated": dominated}
    return out


# --------------------------------------------------------------------------- pairwise (AHP)


def pairwise(inputs: dict) -> dict:
    items = inputs["items"]
    if len(set(items)) != len(items):
        raise TaskError("invalid_inputs", "Pairwise items must be unique.")
    n = len(items)
    idx = {k: i for i, k in enumerate(items)}
    m = [[Fraction(1)] * n for _ in range(n)]
    seen: set[frozenset] = set()
    for c in inputs["comparisons"]:
        if c["a"] not in idx or c["b"] not in idx or c["a"] == c["b"]:
            raise TaskError("invalid_inputs", f"Comparison {c['a']} vs {c['b']} refers to unknown or identical items.")
        pair = frozenset((c["a"], c["b"]))
        if pair in seen:
            raise TaskError("invalid_inputs", f"The pair {c['a']}/{c['b']} is compared more than once.")
        seen.add(pair)
        v = num(c["value"], "comparison value")
        if not Fraction(1, 9) <= v <= 9:
            raise TaskError("invalid_inputs", "Pairwise values must lie on Saaty's 1/9..9 scale.")
        i, j = idx[c["a"]], idx[c["b"]]
        m[i][j], m[j][i] = v, 1 / v
    missing = [f"{items[i]}/{items[j]}" for i in range(n) for j in range(i + 1, n) if frozenset((items[i], items[j])) not in seen]
    if missing:
        raise TaskError("missing_inputs", f"Every pair must be compared once. Missing: {', '.join(missing[:10])}.")
    gm = [math.prod(float(x) for x in row) ** (1 / n) for row in m]
    total = sum(gm)
    w = [g / total for g in gm]
    lam = sum(sum(float(m[i][j]) * w[j] for j in range(n)) / w[i] for i in range(n)) / n
    ci = (lam - n) / (n - 1) if n > 1 else 0.0
    cr = ci / RI[n] if RI.get(n) else 0.0
    out = bundle()
    basis = "hypothetical" if inputs.get("judgement_basis") == "illustrative" else "user_supplied"
    for k, wk in zip(items, w, strict=True):
        out["calculations"].append(calc(f"pairwise_weight:{k}", f"{wk:.4f}", "share", "row geometric mean of the comparison matrix, normalised", {"row": [fmt(x, 4) for x in m[idx[k]]]}, basis, ["task-input", "nexus-method"]))
    out["calculations"].append(calc("consistency_ratio", f"{cr:.4f}", "ratio", "CR = ((lambda_max - n)/(n - 1)) / RI_n (Saaty)", {"lambda_max": f"{lam:.4f}", "n": n, "RI": RI.get(n, 0)}, basis, ["nexus-method"]))
    order = sorted(zip(items, w, strict=True), key=lambda t: -t[1])
    out["findings"].append(finding("calculated", "Derived priority weights: " + ", ".join(f"{k} {v * 100:.1f}%" for k, v in order) + ".", ["task-input", "nexus-method"]))
    if n >= 3 and cr > 0.10:
        out["findings"].append(finding("issue", f"The pairwise judgements are inconsistent (CR {cr:.2f} > 0.10): some preferences contradict each other (e.g. A>B, B>C but C>A). Revisit them before using these weights.", ["nexus-method"]))
        out["verification"].append(check("pairwise_consistency", "failed", f"CR {cr:.3f} exceeds 0.10."))
    else:
        out["verification"].append(check("pairwise_consistency", "passed", f"CR {cr:.3f} is within 0.10." if n >= 3 else "Two items are always consistent."))
    out["meta"] = {"weights": dict(zip(items, w, strict=True)), "cr": cr}
    return out
