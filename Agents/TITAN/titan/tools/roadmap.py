"""Phased execution roadmaps bounded by the founder's time, budget and evidence.

Effort ranges are indicative planning assumptions (labelled as such) converted to
calendar weeks from the stated weekly hours. Scaling is gated on behavioural evidence.
Detailed scheduling belongs to CHRONOS.
"""

from decimal import ROUND_CEILING, Decimal
from typing import Any

from .common import (
    ASSUMPTION,
    GAP,
    INPUT,
    METHOD,
    RECOMMENDATION,
    UNVERIFIED,
    base,
    check,
    display,
    finding,
    number,
    record,
    step,
)
from .contracts import DEMAND, NOTE, RESOURCES, Tool, arr, enum, obj

STAGES = ("idea", "validation", "prototype", "mvp", "launched", "scaling")
START = {"idea": 1, "validation": 2, "prototype": 3, "mvp": 4, "launched": 5, "scaling": 6}
PHASES = [
    {
        "name": "Problem discovery",
        "objective": "Confirm that a specific customer has a frequent, costly problem.",
        "deliverables": "Interview notes, problem statement, list of current alternatives.",
        "metric": "Share of interviewees describing a recent, costly occurrence (threshold set in advance).",
        "checkpoint": "Can you name the customer, the problem and what they use today, from interview evidence?",
        "stop": "Interviewees rarely experience the problem or are satisfied with current alternatives.",
        "alternative": "Interview a different segment or reframe the problem before building anything.",
        "effort": (15, 30),
        "spend": "None required.",
    },
    {
        "name": "Customer validation",
        "objective": "Test willingness to pay and reachability before building.",
        "deliverables": "Offer description with price, landing page or outreach script, commitment log.",
        "metric": "Commitments (preorders, deposits, pilots, letters of intent) against a threshold set in advance.",
        "checkpoint": "Have target customers committed time or money, not just compliments?",
        "stop": "No commitments after reaching the planned number of qualified prospects.",
        "alternative": "Change the offer, price or segment; or run a concierge (manual) version.",
        "effort": (20, 40),
        "spend": "Optional small paid-traffic test; free outreach works when the budget is zero.",
    },
    {
        "name": "Prototype",
        "objective": "Test whether the proposed solution does the customer's job.",
        "deliverables": "Clickable mock-up, manual service run or technical spike of the riskiest part.",
        "metric": "Users complete the core task; they name what they would stop using.",
        "checkpoint": "Does the prototype solve the validated problem better than the current alternative?",
        "stop": "Users cannot complete the job or see no advantage over current alternatives.",
        "alternative": "Simplify to a manual or no-code solution; revisit the technical approach with FORGE.",
        "effort": (20, 60),
        "spend": "Free tiers of design or no-code tools are usually enough.",
    },
    {
        "name": "Minimum viable product",
        "objective": "Deliver the smallest product that early customers will pay for.",
        "deliverables": "Working MVP limited to must-have features, onboarding, support channel.",
        "metric": "Paying early customers retained after first use (threshold set in advance).",
        "checkpoint": "Are early customers paying and returning without heavy persuasion?",
        "stop": "Customers who committed do not use or pay for the MVP.",
        "alternative": "Return to prototype or validation with what was learned.",
        "effort": (60, 200),
        "spend": "Hosting, domain and tools: list each cost and compare with the budget first.",
    },
    {
        "name": "Controlled launch",
        "objective": "Acquire a limited number of customers through one or two channels and measure.",
        "deliverables": "Launch plan, channel experiments, honest marketing material, feedback loop.",
        "metric": "Conversion and acquisition cost per channel; early retention.",
        "checkpoint": "Is there at least one channel with measurable, repeatable acquisition?",
        "stop": "Acquisition costs exceed what customers are worth, with no improving trend.",
        "alternative": "Narrow the segment, change the channel, or adjust pricing.",
        "effort": (30, 80),
        "spend": "Any advertising spend needs explicit authorisation through JARVIS; organic channels need time instead.",
    },
    {
        "name": "Evaluation and improvement",
        "objective": "Decide whether to persevere, change direction or stop, based on the evidence gathered.",
        "deliverables": "Metrics review, customer feedback summary, updated assumptions list.",
        "metric": "Retention, unit economics and customer feedback compared with earlier thresholds.",
        "checkpoint": "Do the numbers and customer evidence support further investment?",
        "stop": "Key metrics remain below thresholds after reasonable iterations.",
        "alternative": "Pivot the segment, problem or model; or end the project and keep the learning.",
        "effort": (10, 20),
        "spend": "None required.",
    },
    {
        "name": "Scaling",
        "objective": "Grow channels and operations only where evidence shows repeatable, profitable acquisition.",
        "deliverables": "Scaling plan, hiring or automation plan, financial plan reviewed by ATLAS.",
        "metric": "Contribution margin after acquisition cost, retention by cohort, operational capacity.",
        "checkpoint": "Is acquisition repeatable and is each customer profitable after acquisition costs?",
        "stop": "Growth increases losses or service quality falls.",
        "alternative": "Stay small and profitable; improve retention before adding acquisition.",
        "effort": None,
        "spend": "Requires a separate financial plan and explicit authorisation.",
    },
]
STRONG = {"paying_customers", "preorders", "letters_of_intent"}


def build(a: dict, ctx: Any, prior: Any) -> dict:
    out = base(INPUT, METHOD)
    res = a.get("resources", {})
    hours = res.get("hours_per_week")
    stage = a.get("stage", "idea")
    first = START[stage]
    evidence = {e["type"] for e in a.get("evidence_to_date", [])}
    include_scaling = a.get("include_scaling", False) or stage == "scaling"
    last = 7 if include_scaling else 6
    total_low = total_high = Decimal(0)
    out["findings"].append(finding(f"Roadmap for: {a['objective']} Starting at phase {first} ({PHASES[first - 1]['name']}) based on the stated stage '{stage}'.", RECOMMENDATION, ["task-input", "titan-method"]))
    if first > 1 and not evidence:
        out["verification"].append(check("stage_evidence", "qualified", f"The stated stage '{stage}' skips earlier phases, but no evidence from them was supplied. Confirm earlier checkpoints were met."))
    for n in range(first, last + 1):
        p = PHASES[n - 1]
        if n == 7 and not STRONG & evidence:
            out["findings"].append(finding("PHASE 7 Scaling is gated: no behavioural evidence (payments, preorders, letters of intent) has been supplied. Do not scale yet.", UNVERIFIED))
            continue
        timing = ""
        if p["effort"]:
            lo, hi = (Decimal(x) for x in p["effort"])
            total_low += lo
            total_high += hi
            if hours:
                w_lo = (lo / number(hours)).to_integral_value(rounding=ROUND_CEILING)
                w_hi = (hi / number(hours)).to_integral_value(rounding=ROUND_CEILING)
                timing = f" Indicative effort {p['effort'][0]}-{p['effort'][1]} hours ≈ {display(w_lo)}-{display(w_hi)} weeks at {display(number(hours))} h/week."
            else:
                timing = f" Indicative effort {p['effort'][0]}-{p['effort'][1]} hours."
        deps = f"Depends on phase {n - 1} checkpoint." if n > first else "Starting phase."
        out["findings"].append(
            finding(
                f"PHASE {n}: {p['name']}. Objective: {p['objective']} Deliverables: {p['deliverables']} Success metric: {p['metric']} "
                f"Validation checkpoint: {p['checkpoint']} {deps} Spend: {p['spend']}{timing} Stop or reconsider if: {p['stop']} Alternative: {p['alternative']}",
                RECOMMENDATION,
                ["titan-method"],
            )
        )
    for i, assumption in enumerate(a.get("riskiest_assumptions", []), 1):
        out["findings"].append(finding(f"Riskiest assumption {i}: {assumption} — test it in the earliest phase that can falsify it.", ASSUMPTION))
    if not a.get("riskiest_assumptions"):
        out["findings"].append(finding("No riskiest assumptions were listed. Name them so each phase tests a specific belief.", GAP))
    out["assumptions"].append("Effort ranges are TITAN planning assumptions for a solo founder, not measured durations. Replace them with your own estimates.")
    if hours:
        weeks_hi = (total_high / number(hours)).to_integral_value(rounding=ROUND_CEILING)
        record(out, {"hours_per_week": hours, "effort_high": display(total_high)}, "indicative_weeks_upper", weeks_hi, "weeks", "ceil(sum(phase effort upper bound) / hours_per_week)", "hypothetical")
        if "months" in res:
            available = Decimal(res["months"]) * Decimal("4.345")
            if weeks_hi > available:
                out["verification"].append(check("timeline_fit", "qualified", f"The upper effort estimate needs about {display(weeks_hi)} weeks, more than the {res['months']} months available. Narrow scope or extend the timeline."))
            else:
                out["verification"].append(check("timeline_fit", "passed", "The upper effort estimate fits within the available months."))
    else:
        out["findings"].append(finding("Weekly available hours were not stated, so calendar timing was not estimated.", GAP))
    if "budget" in res and number(res["budget"]) == 0:
        out["findings"].append(finding("With no budget, use interviews, free outreach, manual delivery and free tool tiers. Avoid any phase step that requires paid advertising.", RECOMMENDATION, ["titan-method"]))
    out["findings"].append(
        finding(
            "Real-world commitments (registering a business, signing contracts, taking payments, buying advertising) need the founder's explicit authorisation, and a parent or guardian where the founder is below the age of legal capacity. TITAN only plans; JARVIS's permission system governs execution.",
            RECOMMENDATION,
            ["titan-method"],
        )
    )
    out["next_steps"].append(step("delegation_suggestion", "Turn the roadmap phases into a dated schedule with task dependencies and reminders.", "chronos"))
    if first <= 4:
        out["next_steps"].append(step("delegation_suggestion", "Prepare a startup cost and cash-flow plan for phases up to the MVP.", "atlas"))
    out["limitations"].append("The roadmap is a planning template adapted to the inputs; it does not guarantee outcomes or timing.")
    return out


TOOL = Tool(
    "roadmap_generator",
    "Phased execution roadmap (discovery to scaling) with milestones, checkpoints, stop criteria and resource-bounded timing.",
    obj(
        {
            "objective": NOTE,
            "stage": enum(*STAGES),
            "resources": RESOURCES,
            "riskiest_assumptions": arr(NOTE, 10, 0),
            "evidence_to_date": arr(DEMAND, 20, 0),
            "include_scaling": {"type": "boolean"},
        },
        ["objective"],
    ),
    build,
    category="planning",
)
