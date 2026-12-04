"""Business Model Canvas / Lean Canvas review and constraint-based model comparison."""

import re
from typing import Any

from ..schemas import TaskError
from .common import ASSUMPTION, GAP, INPUT, METHOD, RECOMMENDATION, UNVERIFIED, base, check, finding, step
from .contracts import NOTE, RESOURCES, Tool, arr, enum, obj, variant

BMC = (
    "customer_segments",
    "value_propositions",
    "channels",
    "customer_relationships",
    "revenue_streams",
    "key_resources",
    "key_activities",
    "key_partnerships",
    "cost_structure",
)
LEAN = (
    "problem",
    "customer_segments",
    "unique_value_proposition",
    "solution",
    "channels",
    "revenue_streams",
    "cost_structure",
    "key_metrics",
    "unfair_advantage",
)
WEAK_ADVANTAGE = re.compile(r"\b(?:first[- ]mover|passion|hard work|dedication|ai|better product|quality|team|vision)\b", re.I)
GENERIC_VALUE = re.compile(r"^(?:(?:better|cheaper|faster|easier|ai[- ]powered|innovative|high[- ]quality)[ ,and]*)+$", re.I)
DEV_SKILL = re.compile(r"\b(?:software|develop\w*|programm\w*|engineer\w*|coding|python|javascript|web dev\w*|full[- ]stack)\b", re.I)

MODELS = {
    "service": {
        "label": "Service (per project or retainer)",
        "cash": "Paid per engagement; deposits can fund early work.",
        "build": "Low build cost; revenue starts with the first client.",
        "risk": "Revenue is capped by delivery hours; growth needs hiring or productisation.",
        "metrics": "utilisation, effective hourly rate, repeat clients, pipeline",
    },
    "subscription": {
        "label": "Subscription",
        "cash": "Recurring revenue, smaller per period.",
        "build": "Needs a continuously delivered benefit.",
        "risk": "Retention decides viability; churn erases acquisition spend.",
        "metrics": "monthly churn, net revenue retention, CAC payback",
    },
    "saas": {
        "label": "Software-as-a-Service",
        "cash": "Recurring but slow to start; build costs come first.",
        "build": "High: software must be built, hosted, secured and supported.",
        "risk": "Long time to revenue; crowded categories; support load.",
        "metrics": "activation, churn, CAC, LTV, gross margin",
    },
    "marketplace": {
        "label": "Marketplace",
        "cash": "Commission on transactions; needs volume.",
        "build": "Medium to high: matching, payments, trust and safety.",
        "risk": "Cold start: neither side gets value until the other side is present.",
        "metrics": "liquidity (share of listings that transact), take rate, repeat rate on both sides",
    },
    "transaction": {
        "label": "Transaction / product sales",
        "cash": "Paid per sale; may require inventory or working capital.",
        "build": "Depends on the product.",
        "risk": "Needs repeat purchases or continuous acquisition.",
        "metrics": "conversion, average order value, repeat purchase rate, contribution margin",
    },
    "licensing": {
        "label": "Licensing",
        "cash": "Upfront or royalty payments, often after long negotiations.",
        "build": "Requires protectable intellectual property.",
        "risk": "Long sales cycles; enforcement cost.",
        "metrics": "licensees, royalty base, renewal rate",
    },
    "freemium": {
        "label": "Freemium",
        "cash": "Most users never pay; revenue comes from a small converting share.",
        "build": "Needs low marginal cost per free user and a clear upgrade reason.",
        "risk": "Free users consume support and hosting; conversion is often low.",
        "metrics": "free-to-paid conversion, cost per free user, upgrade triggers",
    },
}


def canvas(a: dict, out: dict) -> None:
    blocks = LEAN if a["kind"] == "lean_canvas" else BMC
    unknown = set(a["blocks"]) - set(blocks)
    if unknown:
        raise TaskError("canvas_blocks", f"Unknown blocks for {a['kind']}: {', '.join(sorted(unknown))}.")
    filled = {k: v for k, v in a["blocks"].items() if v}
    for k in blocks:
        if k in filled:
            out["findings"].append(finding(f"{k.replace('_', ' ').title()}: {'; '.join(filled[k])}", ASSUMPTION))
    missing = [k for k in blocks if k not in filled]
    if missing:
        out["findings"].append(finding("Empty blocks: " + ", ".join(m.replace("_", " ") for m in missing) + ".", GAP))
    text = {k: " ".join(v).lower() for k, v in filled.items()}
    revenue = text.get("revenue_streams", "")
    if "subscription" in revenue and "customer_relationships" in text and not re.search(r"ongoing|community|account|success|support|self-service|automated", text["customer_relationships"]):
        out["verification"].append(check("canvas_consistency", "qualified", "Subscription revenue needs an ongoing relationship (support, success, self-service); the relationship block does not describe one."))
    if revenue and re.fullmatch(r"\W*free\W*", revenue):
        out["verification"].append(check("canvas_consistency", "failed", "Revenue streams list only 'free'. There is no stated way to earn money."))
    if "key_resources" in text and re.search(r"\b(?:staff|employees|team|developers|engineers)\b", text["key_resources"]) and "cost_structure" not in text:
        out["verification"].append(check("canvas_consistency", "qualified", "Key resources include people but the cost structure is empty."))
    for k in ("value_propositions", "unique_value_proposition"):
        if k in filled and all(GENERIC_VALUE.match(v.strip()) for v in filled[k]):
            out["verification"].append(check("generic_value", "qualified", "The value proposition uses only generic comparatives. State the specific outcome for the specific customer."))
    if "unfair_advantage" in filled and all(WEAK_ADVANTAGE.search(v) for v in filled["unfair_advantage"]):
        out["verification"].append(check("unfair_advantage", "qualified", "The stated unfair advantage (for example first-mover, passion or 'AI') is easy to copy. Many early ventures honestly have none yet."))
    out["next_steps"].append(step("validation_experiment", "Rank the canvas blocks by risk and test the riskiest assumption first, usually customer problem or willingness to pay."))


def compare(a: dict, out: dict) -> None:
    r = a.get("resources", {})
    skills = " ".join(r.get("skills", []))
    hours = r.get("hours_per_week")
    facts = a.get("facts", {})
    for key in a["candidates"]:
        m = MODELS[key]
        tensions, conflicts = [], []
        if key == "saas" and r.get("skills") is not None and not DEV_SKILL.search(skills):
            conflicts.append("no software-development skill is listed")
        if key in {"saas", "marketplace"} and hours is not None and hours < 10:
            tensions.append(f"{hours} hours per week makes a software build slow")
        if key == "service" and hours is not None and hours < 10:
            tensions.append(f"{hours} hours per week caps delivery capacity")
        if key == "marketplace":
            tensions.append("both buyers and sellers must be acquired before either side gets value")
        if key == "subscription" and facts.get("recurring_need") is False:
            conflicts.append("the customer need is not recurring")
        if key in {"subscription", "saas"} and "recurring_need" not in facts:
            tensions.append("whether the need recurs is unconfirmed")
        if key == "licensing" and not facts.get("protectable_ip"):
            conflicts.append("no protectable intellectual property is stated")
        if key == "freemium" and not facts.get("low_marginal_cost"):
            tensions.append("low cost per free user is not confirmed")
        if key == "transaction" and facts.get("inventory_required"):
            tensions.append("inventory ties up cash before sales")
        fit = "conflicts with stated constraints" if conflicts else "has tensions with stated constraints" if tensions else "no conflict found with the stated constraints"
        detail = "; ".join(conflicts + tensions)
        out["findings"].append(
            finding(
                f"{m['label']} — {fit}{': ' + detail if detail else ''}. Cash: {m['cash']} Build: {m['build']} Main risk: {m['risk']} Track: {m['metrics']}.",
                UNVERIFIED if conflicts else ASSUMPTION,
                ["task-input", "titan-method"],
            )
        )
    out["findings"].append(
        finding(
            "This comparison screens models against stated constraints. Use a weighted decision matrix for an explicit choice and ATLAS for revenue, margin and cash projections.",
            RECOMMENDATION,
            ["titan-method"],
        )
    )
    out["next_steps"].append(step("delegation_suggestion", "Project revenue, margin and cash timing for the shortlisted business models.", "atlas"))
    out["assumptions"].append("Fit screening uses the caller's stated resources and facts only.")


def run(a: dict, ctx: Any, prior: Any) -> dict:
    out = base(INPUT, METHOD)
    (canvas if a["operation"] == "canvas" else compare)(a, out)
    return out


SCHEMA = {
    "oneOf": [
        variant(
            "canvas",
            {
                "kind": enum("business_model_canvas", "lean_canvas"),
                "blocks": {"type": "object", "additionalProperties": arr(NOTE, 10, 0), "maxProperties": 9},
            },
        ),
        variant(
            "compare",
            {"candidates": arr(enum(*MODELS), 7)},
            {
                "resources": RESOURCES,
                "facts": obj(
                    {
                        "recurring_need": {"type": "boolean"},
                        "protectable_ip": {"type": "boolean"},
                        "low_marginal_cost": {"type": "boolean"},
                        "inventory_required": {"type": "boolean"},
                        "audience": enum("b2b", "b2c", "both"),
                    },
                    [],
                ),
            },
        ),
    ]
}

TOOL = Tool(
    "business_model_analyzer",
    "Review a Business Model or Lean Canvas for gaps and inconsistencies, and screen candidate revenue models against stated constraints.",
    SCHEMA,
    run,
    category="analysis",
)
