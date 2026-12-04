"""Product prioritization (RICE, ICE, MoSCoW, impact-effort) and positioning checks.

Scores are computed only from caller-supplied estimates. TITAN never fills in reach,
impact, confidence or effort; illustrative inputs are labelled as such.
"""

import re
from decimal import Decimal

from ..schemas import TaskError
from .common import (
    ASSUMPTION,
    CALCULATED,
    GAP,
    INPUT,
    METHOD,
    RECOMMENDATION,
    base,
    check,
    deterministic,
    display,
    finding,
    number,
    positive,
    record,
    rounded,
)
from .contracts import NOTE, NUM, Tool, arr, enum, obj, variant

NAME = {"type": "string", "minLength": 1, "maxLength": 80}
ESTIMATE = enum("measured", "team_estimate", "illustrative")
GENERIC = re.compile(
    r"\b(?:ai[- ]powered|easy to use|user[- ]friendly|best|better|cheaper|high[- ]quality|innovative|"
    r"cutting[- ]edge|seamless|revolutionary|all[- ]in[- ]one|fast(?:er)?)\b",
    re.I,
)


def unique(items: list[dict]) -> None:
    names = [i["name"] for i in items]
    if len(set(names)) != len(names):
        raise TaskError("duplicate_names", "Give each feature a distinct name.")


def ranking(out: dict, scores: list[tuple[Decimal, str]], method: str, basis: str) -> None:
    ordered = sorted(scores, key=lambda s: (-s[0], s[1]))
    text = "; ".join(f"{i + 1}. {name} ({rounded(score)})" for i, (score, name) in enumerate(ordered))
    out["findings"].append(finding(f"{method} ranking: {text}.", CALCULATED if basis != "hypothetical" else ASSUMPTION))
    if len(ordered) > 1 and ordered[0][0] and (ordered[0][0] - ordered[1][0]) / ordered[0][0] < Decimal("0.1"):
        out["verification"].append(check("close_ranking", "qualified", f"The top two {method} scores are within 10%. Small estimate changes could swap them."))


def rice(a: dict, out: dict) -> None:
    unique(a["features"])
    scores, any_illustrative = [], False
    for f in a["features"]:
        reach = number(f["reach"])
        if reach < 0:
            raise TaskError("negative_input", "Reach must be nonnegative.")
        confidence = number(f["confidence_pct"])
        if not 0 <= confidence <= 100:
            raise TaskError("percent_range", "Confidence must be between 0 and 100.")
        effort = positive(f["effort"], "Effort")
        basis = "hypothetical" if f["estimate_basis"] == "illustrative" else "user_supplied"
        any_illustrative |= basis == "hypothetical"
        score = record(out, f, f["name"] + " / rice", reach * number(f["impact"]) * confidence / 100 / effort, f"{a['reach_unit']} x impact per {a['effort_unit']}", "reach * impact * confidence_pct / 100 / effort", basis)
        scores.append((score, f["name"]))
        if f["estimate_basis"] == "team_estimate" and confidence > 80:
            out["verification"].append(check("confidence_without_data", "qualified", f"{f['name']} claims {display(confidence)}% confidence on team estimates. RICE guidance reserves high confidence for data-backed estimates."))
    ranking(out, scores, "RICE", "hypothetical" if any_illustrative else "user_supplied")
    if any_illustrative:
        out["assumptions"].append("Some RICE inputs are illustrative. The ranking demonstrates the method and is not a recommendation.")


def ice(a: dict, out: dict) -> None:
    unique(a["features"])
    scores = []
    for f in a["features"]:
        score = record(out, f, f["name"] + " / ice", Decimal(f["impact"] * f["confidence"] * f["ease"]), "points (1-1000)", "impact * confidence * ease", "user_supplied")
        scores.append((score, f["name"]))
    ranking(out, scores, "ICE", "user_supplied")
    out["assumptions"].append("ICE scores are subjective 1-10 judgements. Use them for quick triage, not for final investment decisions.")


def moscow(a: dict, out: dict) -> None:
    unique(a["items"])
    by_cat: dict[str, list[dict]] = {}
    for item in a["items"]:
        by_cat.setdefault(item["category"], []).append(item)
    for cat in ("must", "should", "could", "wont"):
        names = ", ".join(i["name"] for i in by_cat.get(cat, [])) or "none"
        out["findings"].append(finding(f"{cat.title()}-have: {names}.", CALCULATED))
    if all("effort" in i for i in a["items"]):
        total = sum((positive(i["effort"], "Effort") for i in a["items"] if i["category"] != "wont"), Decimal(0))
        must = sum((number(i["effort"]) for i in by_cat.get("must", [])), Decimal(0))
        share = record(out, a, "must_have_effort_share", must / total * 100 if total else Decimal(0), "%", "must effort / planned effort * 100", "user_supplied")
        out["verification"].append(
            check(
                "must_have_share",
                "passed" if share <= 60 else "qualified",
                f"Must-haves take {rounded(share)}% of planned effort"
                + (". Within the DSDM guideline of about 60%." if share <= 60 else ", above the DSDM guideline of about 60%. Cut or split must-haves to protect the release."),
            )
        )
    else:
        out["limitations"].append("Effort was not supplied for every item, so the must-have effort share was not checked.")
    untested = [i["name"] for i in by_cat.get("must", []) if not i.get("tests_hypothesis")]
    if untested:
        out["findings"].append(finding(f"Must-haves not linked to a customer problem or hypothesis: {', '.join(untested)}. Confirm each is needed for the first release.", GAP))


def impact_effort(a: dict, out: dict) -> None:
    unique(a["items"])
    mid = a.get("midpoint", 3)
    quadrants: dict[str, list[str]] = {"quick wins": [], "major projects": [], "fill-ins": [], "low-value effort": []}
    for item in a["items"]:
        high_impact, high_effort = item["impact"] > mid, item["effort"] > mid
        key = ("major projects" if high_effort else "quick wins") if high_impact else ("low-value effort" if high_effort else "fill-ins")
        quadrants[key].append(item["name"])
    for key, names in quadrants.items():
        out["findings"].append(finding(f"{key.title()}: {', '.join(names) or 'none'}.", CALCULATED))
    out["assumptions"].append(f"Impact and effort are caller judgements on a 1-5 scale. Values above {mid} count as high.")


def positioning(a: dict, out: dict) -> None:
    statement = (
        f"For {a['target_customer']} who {a['need']}, {a['product']} is a {a['category']} that {a['benefit']}. "
        f"Unlike {a['alternative']}, it {a['differentiator']}."
    )
    out["findings"].append(finding("Positioning draft: " + statement, ASSUMPTION))
    generic = sorted({m.group(0).lower() for k in ("benefit", "differentiator") for m in GENERIC.finditer(a[k])})
    if generic:
        out["verification"].append(check("generic_positioning", "qualified", f"Generic terms ({', '.join(generic)}) are easy for competitors to claim. State the specific outcome and how it is achieved."))
    if not a.get("proof"):
        out["findings"].append(finding("No proof point supports the differentiator. Add evidence (customer results, a demo, a measurable benchmark) before using it publicly.", GAP))
    out["findings"].append(finding("Test the statement with target customers: they should recognise the need and be able to repeat the difference in their own words.", RECOMMENDATION, ["titan-method"]))


OPS = {"rice": rice, "ice": ice, "moscow": moscow, "impact_effort": impact_effort, "positioning": positioning}


def run(a: dict) -> dict:
    out = base(INPUT, METHOD)
    OPS[a["operation"]](a, out)
    if a["operation"] != "positioning":
        out["limitations"].append("Scores rank by the supplied estimates only. They do not measure demand; validate top items with users. Technical effort estimates can be reviewed with FORGE.")
    return out


SCALE = {"type": "integer", "minimum": 1, "maximum": 10}
FIVE = {"type": "integer", "minimum": 1, "maximum": 5}
SCHEMA = {
    "oneOf": [
        variant(
            "rice",
            {
                "reach_unit": NAME,
                "effort_unit": enum("person-weeks", "person-months", "hours", "story points"),
                "features": arr(
                    obj(
                        {
                            "name": NAME,
                            "reach": NUM,
                            "impact": {"enum": [0.25, 0.5, 1, 2, 3]},
                            "confidence_pct": NUM,
                            "effort": NUM,
                            "estimate_basis": ESTIMATE,
                        }
                    ),
                    40,
                ),
            },
        ),
        variant("ice", {"features": arr(obj({"name": NAME, "impact": SCALE, "confidence": SCALE, "ease": SCALE}), 40)}),
        variant(
            "moscow",
            {
                "items": arr(
                    obj(
                        {"name": NAME, "category": enum("must", "should", "could", "wont"), "effort": NUM, "tests_hypothesis": NOTE},
                        ["name", "category"],
                    ),
                    60,
                )
            },
        ),
        variant("impact_effort", {"items": arr(obj({"name": NAME, "impact": FIVE, "effort": FIVE}), 60)}, {"midpoint": {"type": "number", "minimum": 1, "maximum": 5}}),
        variant(
            "positioning",
            {k: NOTE for k in ("target_customer", "need", "product", "category", "benefit", "alternative", "differentiator")},
            {"proof": NOTE},
        ),
    ]
}

TOOL = Tool(
    "product_prioritization_calculator",
    "RICE, ICE, MoSCoW and impact-effort prioritization plus positioning-statement checks, from caller estimates only.",
    SCHEMA,
    deterministic(run),
    category="calculation",
)
