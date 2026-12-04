"""Business idea validation and opportunity comparison.

Rates thirteen dimensions from the supplied brief only. Each rating records whether the
dimension is evidenced, merely stated, weakly supported, unknown or a specific concern,
and each weak dimension yields a validation experiment. The validator distinguishes an
attractive description from a commercially supported opportunity and never declares
viability: financial viability needs ATLAS, live market facts need ORACLE.
"""

import re
from decimal import Decimal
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
    SUPPORTED,
    UNVERIFIED,
    base,
    check,
    deterministic,
    display,
    finding,
    nonnegative,
    number,
    quant,
    record,
    step,
)
from .contracts import BRIEF, QUANT, RESOURCES, STR, Tool, arr, enum, obj

STRONG = {"paying_customers", "preorders", "letters_of_intent"}
MODERATE = {"interviews", "usability_tests", "waitlist"}
WEAK = {"survey", "search_data"}
VERY_WEAK = {"social_media", "anecdotal"}
BROAD = re.compile(
    r"^(?:everyone|anyone|all|people|consumers|users|customers|businesses|all businesses|companies|"
    r"students|the general public|the public|small businesses|smes?)\.?$",
    re.I,
)
GENERIC_DIFF = re.compile(
    r"\b(?:ai[- ]powered|uses? ai|better|cheaper|faster|easy to use|user[- ]friendly|high[- ]quality|"
    r"best|innovative|modern|affordable|convenient)\b",
    re.I,
)
REGULATED = re.compile(
    r"\b(?:health|medical|clinic|patient|diagnos\w*|therap\w*|pharma\w*|drug|supplement|food|restaurant|"
    r"catering|alcohol|tobacco|finance|financial advice|lending|loan|credit|insurance|investment|crypto\w*|"
    r"payment|banking|gambling|betting|child(?:ren)?|kids|minors|school|legal advice|immigration|"
    r"real estate|transport|taxi|drone|firearm|personal data|biometric|surveillance|cannabis)\b",
    re.I,
)
COMPLEX_OPS = re.compile(
    r"\b(?:inventory|warehouse|logistics|hardware|manufactur\w*|physical product|delivery|perishable|"
    r"24/7|on-site|fleet|import|export|supply chain|installation)\b",
    re.I,
)
SERVICE = re.compile(r"\b(?:service|agency|consult\w*|freelanc\w*|coaching|tutor\w*|done-for-you|studio)\b", re.I)
PASSIVE_CHANNEL = re.compile(r"^(?:word of mouth|viral|social media|organic|referrals?)$", re.I)

EXPERIMENTS = {
    "target_customer": "Define one narrow customer segment (role, situation, size) and recruit a small sample of matching people for problem interviews. 5-10 is a common starting point.",
    "problem_severity": "Run problem interviews about the last time the problem occurred, what it cost and what was tried. Do not pitch the solution.",
    "existing_alternatives": "List what target customers use today, including tools, services, workarounds and doing nothing. Ask interviewees what they last used and why.",
    "willingness_to_pay": "Ask for a real commitment such as a preorder, deposit, paid pilot or letter of intent. Stated interest is not payment.",
    "differentiation": "Show the offer beside the main alternative to target customers and ask them to explain the difference in their own words.",
    "technical_feasibility": "Prototype the riskiest technical component before building the full product, and request an engineering feasibility review.",
    "market_demand": "Publish a landing page with a visible price and an effortful call to action. Set the pass threshold before launch.",
    "distribution": "Run a small manual outreach test in one channel and record response rate and cost or time per conversation.",
    "operational_complexity": "Deliver the offer manually to one to three customers (concierge test) and time every step.",
    "startup_resources": "List one-time and monthly costs and compare them with funds actually available. Request a cash-flow plan before committing money.",
    "competitive_pressure": "Review public product pages, pricing and customer reviews of three to five named competitors, recording observation dates.",
    "regulatory": "Check licensing, consumer-protection and data rules for this sector and geography with a qualified professional.",
}
TITLES = {
    "problem_severity": "Problem severity",
    "target_customer": "Target customer",
    "existing_alternatives": "Existing alternatives",
    "willingness_to_pay": "Willingness to pay",
    "differentiation": "Product differentiation",
    "technical_feasibility": "Technical feasibility",
    "market_demand": "Market demand",
    "distribution": "Distribution feasibility",
    "operational_complexity": "Operational complexity",
    "startup_resources": "Startup resources",
    "competitive_pressure": "Competitive pressure",
    "regulatory": "Regulatory considerations",
    "commercial_uncertainty": "Commercial uncertainty",
}
PRIORITY = (
    "target_customer",
    "problem_severity",
    "willingness_to_pay",
    "market_demand",
    "existing_alternatives",
    "distribution",
    "differentiation",
    "startup_resources",
    "competitive_pressure",
    "technical_feasibility",
    "operational_complexity",
    "regulatory",
)
LABEL = {"evidenced": SUPPORTED, "stated": ASSUMPTION, "weak": PARTIAL, "unknown": GAP, "concern": UNVERIFIED}


def demand_strength(brief: dict) -> tuple[str, str]:
    kinds = {e["type"]: e.get("count") for e in brief.get("demand_evidence", [])}
    if STRONG & kinds.keys():
        found = ", ".join(sorted(STRONG & kinds.keys()))
        return "evidenced", f"Behavioural evidence supplied ({found})."
    if MODERATE & kinds.keys():
        counted = [k for k in MODERATE & kinds.keys() if (kinds[k] or 0) >= 5]
        if counted:
            return "weak", f"Conversation or sign-up evidence supplied ({', '.join(sorted(counted))}), but no payments or commitments."
        return "weak", "Interviews, tests or sign-ups were mentioned without counts of at least five."
    if WEAK & kinds.keys():
        return "weak", "Only survey or search-interest evidence: indicates interest, not purchase behaviour."
    if VERY_WEAK & kinds.keys():
        return "concern", "Only social-media popularity or anecdotes: these do not demonstrate that people will pay."
    return "unknown", "No demand evidence was supplied."


def assess(brief: dict) -> dict[str, tuple[str, str]]:
    r: dict[str, tuple[str, str]] = {}
    text = " ".join(str(brief.get(k, "")) for k in ("idea", "problem", "solution", "industry", "target_customer"))
    demand_kinds = {e["type"] for e in brief.get("demand_evidence", [])}
    interviews = sum(e.get("count", 0) for e in brief.get("demand_evidence", []) if e["type"] == "interviews")

    customer = brief.get("target_customer", "").strip()
    if not customer:
        r["target_customer"] = ("unknown", "No target customer is defined.")
    elif BROAD.match(customer):
        r["target_customer"] = ("concern", f"'{customer}' is too broad to reach or test. Narrow it by role, situation and size.")
    elif STRONG & demand_kinds or interviews >= 5:
        r["target_customer"] = ("evidenced", f"Defined as {customer}, with direct customer evidence.")
    else:
        r["target_customer"] = ("stated", f"Defined as {customer}, but not yet confirmed with customer evidence.")

    problem = brief.get("problem", "").strip()
    if not problem:
        r["problem_severity"] = ("unknown", "The customer problem is not stated. The idea describes a solution only.")
    elif STRONG & demand_kinds or interviews >= 5:
        r["problem_severity"] = ("evidenced", "The problem is stated and backed by interviews or commitments.")
    elif demand_kinds:
        r["problem_severity"] = ("weak", "The problem is stated with indirect evidence only.")
    else:
        r["problem_severity"] = ("stated", "The problem is stated but its frequency and cost are unconfirmed.")

    alternatives = brief.get("existing_alternatives", [])
    r["existing_alternatives"] = (
        ("stated", f"Alternatives named: {', '.join(alternatives[:6])}.")
        if alternatives
        else ("concern", "No alternatives are identified. Customers always have one, even if it is doing nothing or a manual workaround.")
    )

    wtp = {w["source"] for w in brief.get("willingness_to_pay", [])}
    if {"paid", "preorder"} & wtp or {"paying_customers", "preorders"} & demand_kinds:
        r["willingness_to_pay"] = ("evidenced", "Customers have paid or preordered.")
    elif {"stated_in_interview", "survey"} & wtp:
        r["willingness_to_pay"] = ("weak", "Only stated willingness to pay, which usually overstates real purchasing.")
    elif "competitor_price" in wtp:
        r["willingness_to_pay"] = ("weak", "Only competitor prices: a reference point, not evidence customers will pay you.")
    elif "guess" in wtp:
        r["willingness_to_pay"] = ("stated", "Price expectation is a guess.")
    else:
        r["willingness_to_pay"] = ("unknown", "No willingness-to-pay evidence.")

    diff = brief.get("differentiation", "").strip()
    if not diff:
        r["differentiation"] = ("unknown", "No differentiation is stated.")
    elif GENERIC_DIFF.search(diff) and len(GENERIC_DIFF.sub("", diff).split()) < 6:
        r["differentiation"] = ("concern", "Differentiation relies on generic claims (for example 'AI-powered' or 'cheaper') that competitors can match.")
    else:
        r["differentiation"] = ("stated", "Differentiation is described but not yet confirmed by customers.")

    tech = brief.get("technical_requirements", "").strip()
    skills = brief.get("resources", {}).get("skills", [])
    if not tech:
        r["technical_feasibility"] = ("unknown", "Technical requirements are not described.")
    elif not skills:
        r["technical_feasibility"] = ("weak", "Requirements are described but the team's ability to build them is not stated.")
    else:
        r["technical_feasibility"] = ("stated", f"Requirements described; stated skills: {', '.join(skills[:6])}.")

    r["market_demand"] = demand_strength(brief)

    channels = brief.get("channels", [])
    if not channels:
        r["distribution"] = ("unknown", "No route to customers is described.")
    elif all(PASSIVE_CHANNEL.match(c.strip()) for c in channels):
        r["distribution"] = ("concern", "Only passive channels (word of mouth, virality, organic social) are planned. None is directly controllable at launch.")
    else:
        r["distribution"] = ("stated", f"Channels planned: {', '.join(channels[:6])}. Costs and conversion are untested.")

    ops = brief.get("operations_notes", "")
    hours = brief.get("resources", {}).get("hours_per_week")
    flags = sorted({m.group(0).lower() for m in COMPLEX_OPS.finditer(text + " " + ops)})
    if flags:
        r["operational_complexity"] = ("concern", f"Operational complexity indicators: {', '.join(flags)}.")
    elif hours is not None and hours < 10 and SERVICE.search(text):
        r["operational_complexity"] = ("concern", f"Only {display(Decimal(str(hours)))} hours per week are available, which limits delivery capacity.")
    elif ops:
        r["operational_complexity"] = ("stated", "Operations are described but not yet tested in delivery.")
    else:
        r["operational_complexity"] = ("unknown", "Delivery and operations are not described.")

    costs = brief.get("startup_costs", [])
    budget = brief.get("resources", {}).get("budget")
    if costs and budget is not None:
        total = sum((nonnegative(c["amount"]) for c in costs), Decimal(0))
        if total > number(budget):
            r["startup_resources"] = ("concern", f"Listed startup costs ({display(total)}) exceed the available budget ({display(number(budget))}).")
        else:
            r["startup_resources"] = ("stated", f"Listed startup costs ({display(total)}) fit within the stated budget ({display(number(budget))}), before any contingency.")
    elif costs or budget is not None:
        r["startup_resources"] = ("unknown", "Either startup costs or the available budget is missing, so affordability cannot be checked.")
    else:
        r["startup_resources"] = ("unknown", "Neither startup costs nor budget are stated.")

    competitors = brief.get("competitors", [])
    if len(competitors) >= 5:
        r["competitive_pressure"] = ("concern", f"{len(competitors)} competitors named: a crowded space where differentiation must be proven.")
    elif competitors:
        r["competitive_pressure"] = ("stated", f"Competitors named: {', '.join(competitors[:6])}. Their current offers are not verified here.")
    else:
        r["competitive_pressure"] = ("unknown", "No competitors are named. Lack of visible competitors can also mean lack of demand.")

    reg = sorted({m.group(0).lower() for m in REGULATED.finditer(text)})
    if brief.get("regulatory_notes"):
        r["regulatory"] = ("stated", "Regulatory considerations are described by the caller and not independently checked.")
    elif reg:
        r["regulatory"] = ("concern", f"The description touches regulated areas ({', '.join(reg[:5])}). Specific rules depend on jurisdiction.")
    else:
        r["regulatory"] = ("stated", "No regulated activity was detected by TITAN's keyword screen. Confirm local registration and tax rules.")

    weak_core = [k for k in ("market_demand", "willingness_to_pay") if r[k][0] in {"unknown", "weak", "concern", "stated"}]
    r["commercial_uncertainty"] = (
        ("concern", "High: demand and willingness to pay are not yet demonstrated by behaviour.")
        if len(weak_core) == 2
        else ("weak", "Moderate: some behavioural evidence exists, but key assumptions remain untested.")
        if weak_core
        else ("stated", "Lower than typical for an untested idea: demand and payment evidence exist. Scale and profitability remain unproven.")
    )
    return r


def verdict(r: dict[str, tuple[str, str]]) -> tuple[str, str]:
    counts = {k: sum(v[0] == k for v in r.values()) for k in ("evidenced", "stated", "weak", "unknown", "concern")}
    if r["target_customer"][0] == "unknown" and r["problem_severity"][0] == "unknown":
        return "insufficient_information", "Insufficient information: neither the customer nor the problem is defined, so viability cannot be assessed."
    if r["startup_resources"][0] == "concern" and r["market_demand"][0] != "evidenced":
        return "weak", "Weak as currently planned: startup costs exceed the available budget and demand is unproven."
    if r["market_demand"][0] == "evidenced" and r["willingness_to_pay"][0] == "evidenced" and counts["concern"] <= 2:
        return "promising", "Promising but unproven at scale: early behavioural evidence of demand and payment exists. Profitability is not established."
    if counts["concern"] >= 4:
        return "weak", f"Weak as currently described: {counts['concern']} specific concerns and limited evidence."
    return "unvalidated", "Unvalidated: the idea may be attractive, but demand and willingness to pay have not been demonstrated. Treat it as a set of hypotheses to test cheaply."


def validate(a: dict, ctx: Any = None, prior: Any = None) -> dict:
    out = base(INPUT, METHOD)
    brief = a["brief"]
    if not brief.get("idea") and not brief.get("solution"):
        out["findings"].append(finding("The idea or solution is not described.", GAP))
    r = assess(brief)
    for key, (rating, note) in r.items():
        out["findings"].append(finding(f"{TITLES[key]} — {rating}: {note}", LABEL[rating], ["task-input"] if rating != "unknown" else ["titan-method"]))
    # The riskiest commercial assumptions are tested first; at most six experiments keep the plan focused.
    weak = [k for k in PRIORITY if r[k][0] in {"unknown", "weak", "concern"}]
    for key in weak[:6]:
        out["next_steps"].append(step("validation_experiment", f"{TITLES[key]}: {EXPERIMENTS[key]}"))
    if len(weak) > 6:
        out["limitations"].append("Further experiments (" + ", ".join(TITLES[k] for k in weak[6:]) + ") are deferred until the first ones are answered.")
    code, text = verdict(r)
    out["findings"].insert(0, finding("Overall: " + text, ASSUMPTION if code == "promising" else UNVERIFIED if code != "insufficient_information" else GAP, ["task-input", "titan-method"]))
    out["findings"].append(
        finding(
            "An attractive idea is not the same as a viable opportunity. Viability requires evidence that a reachable customer will pay more than it costs to acquire and serve them.",
            RECOMMENDATION,
            ["titan-method"],
        )
    )
    counts = {k: sum(v[0] == k for v in r.values()) for k in LABEL}
    out["verification"].append(
        check(
            "critical_inputs",
            "failed" if code == "insufficient_information" else "qualified" if counts["unknown"] else "passed",
            f"Dimension ratings: {counts['evidenced']} evidenced, {counts['stated']} stated only, {counts['weak']} weakly supported, "
            f"{counts['unknown']} unknown, {counts['concern']} concerns.",
        )
    )
    if r["target_customer"][0] == "unknown":
        out["next_steps"].append(step("clarification_question", "Who exactly is the customer (role or situation, size, location) who has this problem?"))
    if r["problem_severity"][0] == "unknown":
        out["next_steps"].append(step("clarification_question", "What problem does the customer have today, and what does it cost them in time or money?"))
    if r["startup_resources"][0] == "unknown":
        out["next_steps"].append(step("clarification_question", "What budget, weekly time and skills are available for this idea?"))
    if r["startup_resources"][0] == "concern":
        out["risks"].append("Planned startup costs exceed the stated budget.")
    if "resources" in brief and "budget" in brief["resources"] and brief.get("startup_costs"):
        total = sum((nonnegative(c["amount"]) for c in brief["startup_costs"]), Decimal(0))
        ccy = brief["resources"].get("currency", "units")
        record(out, {"startup_costs": brief["startup_costs"]}, "startup_cost_total", total, ccy, "sum(startup_costs)", "user_supplied")
        record(out, {"budget": brief["resources"]["budget"], "startup_cost_total": display(total)}, "budget_headroom", number(brief["resources"]["budget"]) - total, ccy, "budget - startup_cost_total", "user_supplied")
    for k in ("market_demand", "willingness_to_pay", "commercial_uncertainty"):
        if r[k][0] in {"unknown", "concern"}:
            out["risks"].append(f"{TITLES[k]}: {r[k][1]}")
    if r["regulatory"][0] == "concern":
        out["risks"].append(r["regulatory"][1])
    out["assumptions"].extend(brief.get("assumptions", []))
    out["limitations"].append("Ratings use only the supplied brief and fixed rules. TITAN did not research the market or verify any statement.")
    return out


def compare(a: dict, ctx: Any = None, prior: Any = None) -> dict:
    out = base(INPUT, METHOD)
    founder = a.get("founder", {})
    skills = {s.lower() for s in founder.get("skills", [])}
    names = [o["name"] for o in a["opportunities"]]
    if len(set(names)) != len(names):
        raise TaskError("duplicate_names", "Give each opportunity a distinct name.")
    rows = []
    for o in a["opportunities"]:
        r = assess(o["brief"])
        code, _ = verdict(r)
        evidenced = sum(v[0] == "evidenced" for v in r.values())
        concerns = sum(v[0] == "concern" for v in r.values())
        gaps = [s for s in o.get("required_skills", []) if s.lower() not in skills]
        notes = [f"evidence: {evidenced} evidenced / {concerns} concerns", f"verdict: {code}"]
        if gaps:
            notes.append("skill gaps: " + ", ".join(gaps))
        if "capital_required" in o:
            capital, basis, refs = quant(out, o["capital_required"], f"{o['name']} capital required")
            record(out, {"opportunity": o["name"]}, o["name"] + " / capital_required", capital, founder.get("currency", "units"), "supplied", basis, refs)
            if "budget" in founder and capital > number(founder["budget"]):
                notes.append("capital exceeds budget")
                out["risks"].append(f"{o['name']} needs more capital than the stated budget.")
        notes.append(f"technical complexity: {o.get('technical_complexity', 'not stated')}")
        signals = {e["type"] for e in o["brief"].get("demand_evidence", [])}
        if signals and signals <= VERY_WEAK:
            notes.append("demand signal is popularity only")
        rows.append((code != "insufficient_information", evidenced - concerns, -len(gaps), o["name"], notes))
        out["findings"].append(finding(f"{o['name']}: " + "; ".join(notes) + ".", CALCULATED if evidenced else UNVERIFIED))
    rows.sort(key=lambda x: (not x[0], -x[1], -x[2], x[3]))
    out["findings"].insert(
        0,
        finding(
            f"Strongest current evidence profile: {rows[0][3]}. This ranks evidence and fit, not profitability. Validate the top one or two options cheaply before committing.",
            ASSUMPTION,
            ["task-input", "titan-method"],
        ),
    )
    out["limitations"].append("The comparison does not estimate revenue or profit. Use ATLAS for financial comparison and ORACLE for market evidence.")
    return out


TOOL = Tool(
    "business_idea_validator",
    "Rate a business idea on thirteen evidence dimensions, separate facts from assumptions, and propose validation experiments.",
    obj({"brief": BRIEF}),
    deterministic(validate),
    category="analysis",
)
COMPARATOR = Tool(
    "opportunity_comparator",
    "Compare two to six opportunities on evidence strength, founder fit, capital needs and complexity, without profitability claims.",
    obj(
        {
            "opportunities": arr(
                obj(
                    {
                        "name": {"type": "string", "minLength": 1, "maxLength": 80},
                        "brief": BRIEF,
                        "required_skills": arr(STR, 20, 0),
                        "capital_required": QUANT,
                        "technical_complexity": enum("low", "medium", "high"),
                    },
                    ["name", "brief"],
                ),
                6,
                2,
            ),
            "founder": RESOURCES,
        },
        ["opportunities"],
    ),
    deterministic(compare),
    category="analysis",
)

