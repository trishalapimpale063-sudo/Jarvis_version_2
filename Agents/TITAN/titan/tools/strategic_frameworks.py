"""Strategic frameworks applied to caller-supplied entries, plus decision matrices and risk registers.

The frameworks organise and check evidence; they do not invent entries. Vague or
unsupported entries are flagged rather than silently accepted.
"""

import re
from decimal import Context, Decimal, localcontext
from typing import Any

from ..schemas import TaskError
from .common import (
    ASSUMPTION,
    CALCULATED,
    GAP,
    INPUT,
    METHOD,
    PARTIAL,
    RECOMMENDATION,
    base,
    check,
    display,
    finding,
    number,
    positive,
    quant,
    record,
    rounded,
)
from .contracts import HTTPS, NOTE, QUANT, STR, Tool, arr, enum, obj, variant

NAME = {"type": "string", "minLength": 1, "maxLength": 80}
ENTRY = obj({"text": NOTE, "evidence": NOTE, "source_url": HTTPS}, ["text"])
VAGUE = re.compile(
    r"^(?:good|strong|great|experienced|passionate) (?:team|brand|product|people)$|^(?:growing|big|large|huge) market$|"
    r"^(?:competition|competitors|the economy|economy|technology|regulation|lack of (?:funds|money|time)|marketing)$",
    re.I,
)
PESTLE = ("political", "economic", "social", "technological", "legal", "environmental")
FORCES = ("rivalry", "new_entrants", "substitutes", "buyer_power", "supplier_power")
LEVEL = enum("low", "medium", "high")


def entries(out: dict, title: str, items: list[dict]) -> None:
    for e in items:
        label = PARTIAL if e.get("evidence") or e.get("source_url") else ASSUMPTION
        suffix = f" Evidence: {e['evidence']}" if e.get("evidence") else ""
        out["findings"].append(finding(f"{title}: {e['text']}.{suffix}", label))
        if VAGUE.match(e["text"].strip().rstrip(".")) or len(e["text"].split()) < 3:
            out["verification"].append(check("vague_entry", "qualified", f"{title} entry '{e['text']}' is too general to act on. Make it specific to this business."))


def swot(a: dict, out: dict) -> None:
    for key in ("strengths", "weaknesses", "opportunities", "threats"):
        if not a.get(key):
            out["findings"].append(finding(f"No {key} supplied.", GAP))
        entries(out, key[:-1].title() if key != "opportunities" else "Opportunity", a.get(key, []))
    for e in a.get("opportunities", []) + a.get("threats", []):
        if re.match(r"^(?:our|we|my|i)\b", e["text"].strip(), re.I):
            out["verification"].append(check("swot_placement", "qualified", f"'{e['text']}' describes the business itself. External items belong in opportunities and threats; internal ones in strengths and weaknesses."))
    out["findings"].append(finding("Turn the SWOT into actions: which strengths address which opportunities, and which weaknesses expose the business to which threats.", RECOMMENDATION, ["titan-method"]))


def pestle(a: dict, out: dict) -> None:
    for k in PESTLE:
        items = a["factors"].get(k, [])
        if not items:
            out["findings"].append(finding(f"{k.title()} factors were not assessed (this does not mean there are none).", GAP))
        entries(out, k.title(), items)
    out["limitations"].append("Macro-environment factors change. Date-check each entry and use ORACLE for current regulatory or economic evidence.")


def five_forces(a: dict, out: dict) -> None:
    highs = []
    for k in FORCES:
        f = a["forces"].get(k)
        if not f:
            out["findings"].append(finding(f"{k.replace('_', ' ').title()} was not assessed.", GAP))
            continue
        label = PARTIAL if f.get("evidence") else ASSUMPTION
        out["findings"].append(finding(f"{k.replace('_', ' ').title()}: {f['rating']} â€” {f['rationale']}", label))
        if f["rating"] == "high":
            highs.append(k.replace("_", " "))
    assessed = sum(k in a["forces"] for k in FORCES)
    if assessed == len(FORCES):
        summary = (
            f"{len(highs)} of 5 forces rated high ({', '.join(highs)}): structural pressure on profitability is significant."
            if len(highs) >= 3
            else f"{len(highs)} of 5 forces rated high{(' (' + ', '.join(highs) + ')') if highs else ''}."
        )
        out["findings"].insert(0, finding(summary + " Ratings are the caller's judgement.", ASSUMPTION))


def value_chain(a: dict, out: dict) -> None:
    total = Decimal(0)
    for act in a["activities"]:
        note = f" Differentiation: {act['differentiation']}" if act.get("differentiation") else ""
        out["findings"].append(finding(f"{act['type'].title()} activity â€” {act['name']}.{note}", ASSUMPTION))
        if "cost_share_pct" in act:
            total += number(act["cost_share_pct"])
    if total > 100:
        raise TaskError("cost_share", "Activity cost shares exceed 100%.")
    if total:
        record(out, a, "cost_share_covered", total, "%", "sum(cost_share_pct)", "user_supplied")
    if not any(act.get("differentiation") for act in a["activities"]):
        out["findings"].append(finding("No activity is described as a source of differentiation or cost advantage.", GAP))


def ansoff(a: dict, out: dict) -> None:
    quad = {
        ("existing", "existing"): ("Market penetration", "lowest"),
        ("new", "existing"): ("Product development", "moderate"),
        ("existing", "new"): ("Market development", "moderate"),
        ("new", "new"): ("Diversification", "highest"),
    }
    for o in a["options"]:
        name, risk = quad[(o["product"], o["market"])]
        out["findings"].append(finding(f"{o['name']}: {name} ({risk} relative risk in the Ansoff classification).", CALCULATED, ["task-input", "titan-method"]))


def vrio(a: dict, out: dict) -> None:
    for r in a["resources"]:
        if not r["valuable"]:
            result = "competitive disadvantage"
        elif not r["rare"]:
            result = "competitive parity"
        elif not r["costly_to_imitate"]:
            result = "temporary competitive advantage"
        elif not r["organized"]:
            result = "unused competitive advantage"
        else:
            result = "sustained competitive advantage"
        out["findings"].append(finding(f"{r['name']}: {result} (V={r['valuable']}, R={r['rare']}, I={r['costly_to_imitate']}, O={r['organized']}).", PARTIAL if r.get("evidence") else ASSUMPTION))


def scenario_planning(a: dict, out: dict) -> None:
    u1, u2 = a["uncertainties"]
    for s1 in ("low_state", "high_state"):
        for s2 in ("low_state", "high_state"):
            out["findings"].append(finding(f"Scenario ({a['horizon']}): {u1['name']} = {u1[s1]}; {u2['name']} = {u2[s2]}.", ASSUMPTION, ["task-input", "titan-method"]))
    for strat in a.get("strategies", []):
        out["findings"].append(finding(f"Stress-test '{strat}' in each of the four scenarios: what breaks, what still works, and which early signal would show the scenario arriving.", RECOMMENDATION, ["titan-method"]))
    out["limitations"].append("Scenarios are plausible futures for planning, not forecasts or probabilities.")


def opportunity_cost(a: dict, out: dict) -> None:
    values = {}
    for o in a["options"]:
        value, basis, refs = quant(out, o["value"], f"{o['name']} value")
        values[o["name"]] = value
        record(out, {"option": o["name"]}, o["name"] + " / value", value, a["unit"], "supplied", basis, refs)
    if a["chosen"] not in values:
        raise TaskError("chosen_option", "The chosen option must be one of the listed options.")
    others = {k: v for k, v in values.items() if k != a["chosen"]}
    best = max(others, key=lambda k: others[k])
    record(out, a, "opportunity_cost", others[best], a["unit"], "value of the best forgone option", "hypothetical")
    out["findings"].append(
        finding(
            f"Choosing {a['chosen']} forgoes {best} ({display(others[best])} {a['unit']}). "
            + ("The chosen option has the lower supplied value." if values[a["chosen"]] < others[best] else "The chosen option has the higher or equal supplied value."),
            CALCULATED,
        )
    )


def decision_matrix(a: dict, out: dict) -> None:
    crits = [c["name"] for c in a["criteria"]]
    if len(set(crits)) != len(crits) or len({o["name"] for o in a["options"]}) != len(a["options"]):
        raise TaskError("duplicate_names", "Criteria and options need distinct names.")
    weights = {c["name"]: positive(c["weight"], "Criterion weight") for c in a["criteria"]}
    total_w = sum(weights.values(), Decimal(0))
    lo, hi = a["scale"]
    totals, equal = {}, {}
    for o in a["options"]:
        missing = set(crits) - set(o["scores"])
        if missing or set(o["scores"]) - set(crits):
            raise TaskError("scores", f"{o['name']} needs exactly one score per criterion.")
        for s in o["scores"].values():
            if not lo <= s <= hi:
                raise TaskError("score_range", f"Scores must be between {lo} and {hi}.")
        totals[o["name"]] = sum((weights[c] / total_w * number(o["scores"][c]) for c in crits), Decimal(0))
        equal[o["name"]] = sum((number(o["scores"][c]) for c in crits), Decimal(0)) / len(crits)
        record(out, {"option": o["name"], "scores": o["scores"], "weights": {k: display(v) for k, v in weights.items()}}, o["name"] + " / weighted_score", totals[o["name"]], f"points ({lo}-{hi})", "sum(weight / total_weight * score)", a.get("basis", "user_supplied"))
    ranked = sorted(totals, key=lambda k: (-totals[k], k))
    out["findings"].append(finding("Weighted ranking: " + "; ".join(f"{i + 1}. {n} ({rounded(totals[n])})" for i, n in enumerate(ranked)) + ".", CALCULATED))
    if len(ranked) > 1:
        margin = totals[ranked[0]] - totals[ranked[1]]
        if margin < (hi - lo) * Decimal("0.05"):
            out["verification"].append(check("decision_margin", "qualified", f"{ranked[0]} leads {ranked[1]} by {rounded(margin)} points, within 5% of the scale. Treat them as tied; seek more evidence."))
        eq_winner = max(equal, key=lambda k: (equal[k], k))
        if eq_winner != ranked[0]:
            out["verification"].append(check("weight_sensitivity", "qualified", f"With equal weights {eq_winner} would win. The result depends on the chosen weights."))
        heaviest = max(weights, key=lambda k: weights[k])
        reduced = {o["name"]: sum((weights[c] * number(o["scores"][c]) for c in crits if c != heaviest), Decimal(0)) for o in a["options"]}
        if len(crits) > 1 and max(reduced, key=lambda k: (reduced[k], k)) != ranked[0]:
            out["verification"].append(check("criterion_sensitivity", "qualified", f"Removing the heaviest criterion ({heaviest}) changes the winner."))
    out["assumptions"].append("Weights and scores are judgements supplied by the caller.")


def risk_register(a: dict, out: dict) -> None:
    rows = []
    for r in a["risks"]:
        score = r["likelihood"] * r["impact"]
        band = "severe" if score >= 17 else "high" if score >= 10 else "moderate" if score >= 5 else "low"
        rows.append((score, r["name"], band, r))
        record(out, r, r["name"] + " / risk_score", Decimal(score), "points (1-25)", "likelihood * impact", "user_supplied")
        if band in {"high", "severe"} and not r.get("mitigation"):
            out["verification"].append(check("mitigation", "qualified", f"{r['name']} is {band} but has no mitigation."))
    rows.sort(key=lambda x: (-x[0], x[1]))
    for score, name, band, r in rows:
        mitigation = f" Mitigation: {r['mitigation']}" if r.get("mitigation") else ""
        out["findings"].append(finding(f"{name} ({r['category']}): {band}, score {score}.{mitigation}", PARTIAL if r.get("evidence") else ASSUMPTION))
        if band in {"high", "severe"}:
            out["risks"].append(f"{name}: {band} risk (likelihood {r['likelihood']}, impact {r['impact']}).")
    out["assumptions"].append("Bands: 1-4 low, 5-9 moderate, 10-16 high, 17-25 severe (TITAN convention). Likelihood and impact are caller judgements on 1-5 scales.")


OPS = {
    "swot": swot,
    "pestle": pestle,
    "five_forces": five_forces,
    "value_chain": value_chain,
    "ansoff": ansoff,
    "vrio": vrio,
    "scenario_planning": scenario_planning,
    "opportunity_cost": opportunity_cost,
    "decision_matrix": decision_matrix,
}


def run(a: dict, ctx: Any, prior: Any) -> dict:
    with localcontext(Context(prec=60)):
        out = base(INPUT, METHOD)
        OPS[a["operation"]](a, out)
        return out


def run_risks(a: dict, ctx: Any, prior: Any) -> dict:
    out = base(INPUT, METHOD)
    risk_register(a, out)
    return out


ITEMS = arr(ENTRY, 15, 0)
FORCE = obj({"rating": LEVEL, "rationale": NOTE, "evidence": NOTE}, ["rating", "rationale"])
BOOL = {"type": "boolean"}
SCHEMA = {
    "oneOf": [
        variant("swot", {}, {k: ITEMS for k in ("strengths", "weaknesses", "opportunities", "threats")}),
        variant("pestle", {"factors": obj({k: ITEMS for k in PESTLE}, [])}),
        variant("five_forces", {"forces": obj({k: FORCE for k in FORCES}, [])}),
        variant(
            "value_chain",
            {"activities": arr(obj({"name": NAME, "type": enum("primary", "support"), "cost_share_pct": {"type": "number", "minimum": 0, "maximum": 100}, "differentiation": NOTE}, ["name", "type"]), 20)},
        ),
        variant("ansoff", {"options": arr(obj({"name": NAME, "product": enum("existing", "new"), "market": enum("existing", "new")}), 10)}),
        variant(
            "vrio",
            {"resources": arr(obj({"name": NAME, "valuable": BOOL, "rare": BOOL, "costly_to_imitate": BOOL, "organized": BOOL, "evidence": NOTE}, ["name", "valuable", "rare", "costly_to_imitate", "organized"]), 15)},
        ),
        variant(
            "scenario_planning",
            {"horizon": STR, "uncertainties": arr(obj({"name": NAME, "low_state": NOTE, "high_state": NOTE}), 2, 2)},
            {"strategies": arr(NOTE, 6)},
        ),
        variant("opportunity_cost", {"unit": STR, "chosen": NAME, "options": arr(obj({"name": NAME, "value": QUANT, "resource_use": NOTE}, ["name", "value"]), 8, 2)}),
        variant(
            "decision_matrix",
            {
                "scale": {"type": "array", "items": {"type": "integer", "minimum": 0, "maximum": 100}, "minItems": 2, "maxItems": 2},
                "criteria": arr(obj({"name": NAME, "weight": {"type": "number", "exclusiveMinimum": 0, "maximum": 1000}}), 12),
                "options": arr(obj({"name": NAME, "scores": {"type": "object", "additionalProperties": {"type": "number"}, "maxProperties": 12}}), 10, 2),
            },
            {"basis": enum("user_supplied", "hypothetical")},
        ),
    ]
}
RISKS = obj(
    {
        "risks": arr(
            obj(
                {
                    "name": NAME,
                    "category": enum("market", "customer", "competition", "product", "technical", "operational", "financial", "legal", "regulatory", "people", "reputational"),
                    "likelihood": {"type": "integer", "minimum": 1, "maximum": 5},
                    "impact": {"type": "integer", "minimum": 1, "maximum": 5},
                    "mitigation": NOTE,
                    "owner": STR,
                    "evidence": NOTE,
                },
                ["name", "category", "likelihood", "impact"],
            ),
            40,
        )
    }
)

TOOL = Tool(
    "strategic_framework_generator",
    "SWOT, PESTLE, Five Forces, value chain, Ansoff, VRIO, scenario planning, opportunity cost and weighted decision matrices from supplied entries.",
    SCHEMA,
    run,
    category="analysis",
)
RISK_TOOL = Tool(
    "business_risk_evaluator",
    "Score, band and rank business risks from caller-supplied likelihood and impact, and flag unmitigated high risks.",
    RISKS,
    run_risks,
    category="analysis",
)
