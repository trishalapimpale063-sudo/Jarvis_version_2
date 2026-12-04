"""Customer intelligence: segments, ICP, Jobs-to-be-Done, journeys and discovery plans.

Personas and segments are hypotheses unless the caller supplies evidence. TITAN never
writes interview results, testimonials or survey responses.
"""

from typing import Any

from ..schemas import TaskError
from .common import (
    ASSUMPTION,
    GAP,
    INPUT,
    METHOD,
    PARTIAL,
    RECOMMENDATION,
    SUPPORTED,
    UNVERIFIED,
    base,
    check,
    finding,
    quant,
    record,
    step,
)
from .contracts import NOTE, QUANT, STR, Tool, arr, enum, obj, variant

NAME = {"type": "string", "minLength": 1, "maxLength": 80}
EVIDENCE = enum("interviews", "survey", "observed_behaviour", "support_tickets", "usage_data", "assumed")
SEGMENT = obj(
    {
        "name": NAME,
        "description": NOTE,
        "pains": arr(obj({"text": NOTE, "evidence": EVIDENCE, "count": {"type": "integer", "minimum": 1}}, ["text", "evidence"]), 15, 0),
        "jobs": arr(obj({"situation": NOTE, "motivation": NOTE, "outcome": NOTE}), 10, 0),
        "current_alternatives": arr(STR, 15, 0),
        "buying_criteria": arr(STR, 15, 0),
        "objections": arr(STR, 15, 0),
        "decision_maker": STR,
        "reachability": enum("high", "medium", "low", "unknown"),
        "size": QUANT,
    },
    ["name", "description"],
)
METHODS = {
    "interviews": (
        "Voluntary problem interviews",
        "Learn how the problem occurs today and what it costs. Ask about the last specific occurrence, what was tried and what it cost. Do not pitch.",
        "Interviewees describe recent, specific, costly episodes and current workarounds.",
    ),
    "survey": (
        "Survey (after interviews)",
        "Quantify how common the interview findings are. Use neutral questions, a clear purpose statement and optional participation.",
        "A predefined share of qualified respondents report the problem and an active workaround.",
    ),
    "landing_page": (
        "Landing-page test",
        "Measure intent with a truthful page that states the offer and price. Do not describe features that do not exist as available.",
        "Visitors from the target segment complete an effortful action at or above a threshold set beforehand.",
    ),
    "prototype": (
        "Prototype feedback",
        "Show a clickable or manual prototype and observe whether it solves the job. Ask what users would replace with it.",
        "Users complete the core job and name what they would stop using.",
    ),
    "demo": (
        "Product demonstration",
        "Demonstrate to qualified prospects and ask for a concrete next step (pilot, deposit, introduction).",
        "Prospects accept a next step that costs them time or money.",
    ),
    "usability_test": (
        "Usability test",
        "Watch target users attempt key tasks without help. Record where they fail or hesitate.",
        "Most participants complete key tasks without assistance; failures are recorded by step.",
    ),
}
QUESTIONS = [
    "Tell me about the last time this happened. What did you do?",
    "What did it cost you in time, money or missed opportunity?",
    "What have you tried to solve it? Why did you stop or keep using it?",
    "Who else is involved in deciding how to handle it?",
    "If this problem disappeared tomorrow, what would change for you?",
]


def strength(seg: dict) -> tuple[int, int]:
    evidenced = [p for p in seg.get("pains", []) if p["evidence"] != "assumed"]
    return len(evidenced), sum(p.get("count", 1) for p in evidenced)


def segments(a: dict, out: dict) -> None:
    segs = a["segments"]
    if len({s["name"] for s in segs}) != len(segs):
        raise TaskError("duplicate_names", "Give each segment a distinct name.")
    for s in segs:
        n, weight = strength(s)
        label = SUPPORTED if n and weight >= 5 else PARTIAL if n else ASSUMPTION
        kind = "evidence-based profile" if label != ASSUMPTION else "hypothesis (no supporting evidence supplied)"
        out["findings"].append(finding(f"Segment '{s['name']}' — {kind}: {s['description']}", label))
        for p in s.get("pains", []):
            ev = "assumed" if p["evidence"] == "assumed" else f"{p['evidence'].replace('_', ' ')}, n={p.get('count', 'not stated')}"
            out["findings"].append(finding(f"{s['name']} pain: {p['text']} ({ev}).", ASSUMPTION if p["evidence"] == "assumed" else PARTIAL))
        for j in s.get("jobs", []):
            out["findings"].append(finding(f"{s['name']} job: When {j['situation']}, they want to {j['motivation']}, so they can {j['outcome']}.", ASSUMPTION))
        journey = [
            ("Awareness", "where they look for solutions: " + ("unknown" if s.get("reachability", "unknown") == "unknown" else f"reachability {s['reachability']}")),
            ("Consideration", "criteria: " + (", ".join(s.get("buying_criteria", [])) or "not supplied")),
            ("Purchase", "decision maker: " + s.get("decision_maker", "not supplied")),
            ("Switching", "current alternatives: " + (", ".join(s.get("current_alternatives", [])) or "not supplied")),
            ("Adoption barriers", "objections: " + (", ".join(s.get("objections", [])) or "not supplied")),
        ]
        gaps = [stage for stage, text in journey if "not supplied" in text or "unknown" in text]
        out["findings"].append(finding(f"{s['name']} journey — " + "; ".join(f"{k}: {v}" for k, v in journey) + ".", ASSUMPTION))
        if gaps:
            out["findings"].append(finding(f"{s['name']}: journey stages without information — {', '.join(gaps)}.", GAP))
        if "size" in s:
            value, basis, refs = quant(out, s["size"], f"{s['name']} size")
            record(out, {"segment": s["name"]}, s["name"] + " / size", value, "customers", "supplied", basis, refs)
    ranked = sorted(segs, key=lambda s: (-strength(s)[0], -strength(s)[1], ["high", "medium", "low", "unknown"].index(s.get("reachability", "unknown")), s["name"]))
    top = ranked[0]
    if strength(top)[0] == 0:
        out["findings"].insert(0, finding("No segment has evidenced pains yet. Any ideal customer profile is a hypothesis; start with discovery interviews.", UNVERIFIED, ["task-input", "titan-method"]))
        out["next_steps"].append(step("validation_experiment", "Interview people in each candidate segment about recent occurrences of the problem before choosing an ideal customer profile."))
    else:
        tie = len(ranked) > 1 and strength(ranked[1]) == strength(top)
        out["findings"].insert(
            0,
            finding(
                f"Draft ideal customer profile: '{top['name']}' has the most evidenced pains"
                + (" (tied with another segment; reachability decided the order)" if tie else "")
                + ". Confirm with purchase behaviour before committing.",
                PARTIAL,
                ["task-input", "titan-method"],
            ),
        )
    if len(segs) > 4:
        out["verification"].append(check("focus", "qualified", f"{len(segs)} segments supplied. Early-stage ventures usually test one or two first."))


def discovery(a: dict, out: dict) -> None:
    chosen = a.get("methods") or ["interviews", "survey", "landing_page", "prototype"]
    out["findings"].append(finding(f"Discovery plan for {', '.join(a['segments'])}, testing: " + "; ".join(a["hypotheses"]) + ".", RECOMMENDATION, ["titan-method"]))
    for i, key in enumerate(chosen, 1):
        title, purpose, signal = METHODS[key]
        out["findings"].append(finding(f"Step {i} — {title}: {purpose} Success signal: {signal}", RECOMMENDATION, ["titan-method"]))
        out["next_steps"].append(step("validation_experiment", f"{title}: {purpose}"))
    out["findings"].append(finding("Interview prompts: " + " | ".join(QUESTIONS), RECOMMENDATION, ["titan-method", "kb-interviews"]))
    out["findings"].append(
        finding(
            "Participation must be voluntary and informed. Collect only the data needed, store it securely, and never present invented responses or testimonials as real.",
            RECOMMENDATION,
            ["titan-method"],
        )
    )
    out["assumptions"].append("Pass thresholds are set by the founder before each test. TITAN does not supply benchmark rates.")
    out["sources"].append(
        {
            "id": "kb-interviews",
            "name": "Rob Fitzpatrick · The Mom Test (book)",
            "date": "2013",
            "url": None,
            "kind": "curated_reference",
            "limitation": "Original TITAN summary of a public reference. Publication date shown.",
        }
    )


def run(a: dict, ctx: Any, prior: Any) -> dict:
    out = base(INPUT, METHOD)
    (segments if a["operation"] == "segment" else discovery)(a, out)
    return out


SCHEMA = {
    "oneOf": [
        variant("segment", {"segments": arr(SEGMENT, 8)}),
        variant(
            "discovery_plan",
            {"segments": arr(NAME, 5), "hypotheses": arr(NOTE, 10)},
            {"methods": arr(enum(*METHODS), 6)},
        ),
    ]
}

TOOL = Tool(
    "customer_segmentation_assistant",
    "Segment customers, draft an evidence-ranked ICP, express Jobs-to-be-Done and journeys, and plan voluntary discovery research.",
    SCHEMA,
    run,
    category="analysis",
)
