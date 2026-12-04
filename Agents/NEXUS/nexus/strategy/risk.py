"""Risk register, pre-mortem and post-mortem.

Risk priority uses a qualitative likelihood x impact lookup table (an ordinal category,
not a probability). Expected loss is computed only when the caller supplies a
probability with its basis and a monetary impact. Pre-mortem failure modes are derived
from gaps in the plan and labelled hypothetical; post-mortems separate documented causes
from candidate causes and avoid blame without evidence.
"""

import re
from fractions import Fraction

from ..contracts import CCY, ID, LEVEL, NOTE, NUM, PATTERN, PROB_BASIS, STR, arr, bundle, calc, check, enum, finding, obj, step
from ..numeric import fmt, num, probability
from ..patterns import HIDDEN_RE
from ..schemas import TaskError
from ..text import clip

CATEGORIES = ("technical", "operational", "financial", "strategic", "resource", "reliability", "dependency", "privacy_security", "schedule", "opportunity_cost")
LIKELIHOOD = ("rare", "unlikely", "possible", "likely", "almost_certain")
IMPACT = ("low", "medium", "high", "critical")
MATRIX = {
    "rare": ("low", "low", "medium", "high"),
    "unlikely": ("low", "medium", "medium", "high"),
    "possible": ("low", "medium", "high", "critical"),
    "likely": ("medium", "high", "high", "critical"),
    "almost_certain": ("medium", "high", "critical", "critical"),
}
RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3, "unrated": 4}
OWNER = {"privacy_security": "sentinel", "financial": "atlas", "schedule": "chronos", "resource": "chronos", "technical": "forge", "reliability": "forge", "strategic": "titan"}
RISK = obj(
    {
        "id": ID,
        "description": NOTE,
        "category": enum(*CATEGORIES),
        "cause": NOTE,
        "impact": NOTE,
        "impact_level": LEVEL,
        "likelihood": enum(*LIKELIHOOD, "unknown"),
        "probability": NUM,
        "impact_cost": NUM,
        "currency": CCY,
        "evidence": NOTE,
        "mitigation": NOTE,
        "early_warning": arr(NOTE, 5, 0),
        "residual": LEVEL,
        "owner": STR,
    },
    ["id", "description"],
)
REGISTER_INPUT = obj({"risks": arr(RISK, 50, 1), "probability_basis": PROB_BASIS, "currency": CCY}, ["risks"])
PREMORTEM_INPUT = obj(
    {
        "project": NOTE,
        "objective": NOTE,
        "plan": arr(NOTE, 30, 0),
        "assumptions": arr(NOTE, 20, 0),
        "dependencies": arr(obj({"name": STR, "owner": STR, "fallback": NOTE}, ["name"]), 20, 0),
        "resources": obj({"hours_available": NUM, "hours_estimated": NUM, "budget": NUM, "cost_estimated": NUM, "people": {"type": "integer", "minimum": 1, "maximum": 10000}}, []),
        "acceptance_criteria": arr(NOTE, 20, 0),
        "timeline_weeks": NUM,
        "buffer_weeks": NUM,
        "components": {"type": "integer", "minimum": 0, "maximum": 1000},
        "validation_checkpoints": arr(NOTE, 20, 0),
    },
    ["project"],
)
POSTMORTEM_INPUT = obj(
    {
        "project": NOTE,
        "expected": {"type": "object", "maxProperties": 20, "additionalProperties": NUM},
        "actual": {"type": "object", "maxProperties": 20, "additionalProperties": NUM},
        "units": {"type": "object", "maxProperties": 20, "additionalProperties": STR},
        "events": arr(obj({"date": STR, "event": NOTE, "evidence": NOTE}, ["event"]), 50, 0),
        "causes": arr(obj({"cause": NOTE, "type": enum("root", "contributing"), "evidence": NOTE}, ["cause", "type"]), 20, 0),
        "lessons": arr(NOTE, 20, 0),
        "corrective_actions": arr(obj({"action": NOTE, "owner": STR, "due": STR}, ["action"]), 20, 0),
    },
    ["project"],
)
BLAME = re.compile(r"\b(?:fault|blame[ds]?|incompetent|lazy|stupid|careless|useless)\b|\b\w+'s (?:fault|mistake|screw-?up)\b", re.I)


def priority(r: dict) -> str:
    lik, imp = r.get("likelihood", "unknown"), r.get("impact_level")
    if imp is None:
        return "unrated"
    if lik == "unknown":
        return "high" if imp == "critical" else "unrated"
    return MATRIX[lik][IMPACT.index(imp)]


def register(inputs: dict) -> dict:
    risks = inputs["risks"]
    if len({r["id"] for r in risks}) != len(risks):
        raise TaskError("invalid_inputs", "Risk IDs must be unique.")
    out = bundle()
    ccy = inputs.get("currency")
    total_el = Fraction(0)
    any_el = False
    rows = sorted(risks, key=lambda r: (RANK[priority(r)], risks.index(r)))
    gaps = 0
    owners: dict[str, list[str]] = {}
    for r in rows:
        p = priority(r)
        text = f"{p.upper()} — {clip(r['description'], 200)}"
        if r.get("cause"):
            text += f" Trigger: {clip(r['cause'], 120)}."
        if r.get("impact"):
            text += f" Impact: {clip(r['impact'], 120)}."
        text += f" Likelihood: {r.get('likelihood', 'not stated').replace('_', ' ')}; impact level: {r.get('impact_level', 'not stated')}."
        text += f" Evidence: {clip(r['evidence'], 120)}." if r.get("evidence") else " No evidence cited for the likelihood."
        if r.get("mitigation"):
            text += f" Mitigation: {clip(r['mitigation'], 160)}."
        if r.get("early_warning"):
            text += " Early warning: " + "; ".join(clip(w, 80) for w in r["early_warning"]) + "."
        if r.get("residual"):
            text += f" Residual after mitigation: {r['residual']}."
        out["findings"].append(finding("analysis", text, ["task-input", "nexus-method"]))
        out["risks"].append(f"[{p}] {clip(r['description'], 300)}")
        if p in {"critical", "high"}:
            missing = [x for x in ("mitigation", "early_warning") if not r.get(x)]
            if missing:
                gaps += 1
                out["findings"].append(finding("missing", f"{r['id']} is {p} priority but has no {' or '.join(m.replace('_', '-') for m in missing)}.", ["task-input"]))
        if p == "unrated":
            out["findings"].append(finding("missing", f"{r['id']} cannot be prioritised: state its impact level and likelihood (or 'unknown').", ["task-input"]))
        if "probability" in r or "impact_cost" in r:
            if not ("probability" in r and "impact_cost" in r):
                raise TaskError("missing_inputs", f"{r['id']}: expected loss needs both probability and impact_cost.")
            if "probability_basis" not in inputs:
                raise TaskError("missing_inputs", "State probability_basis when risks carry probabilities.")
            if ccy and r.get("currency", ccy) != ccy:
                raise TaskError("unit_mismatch", f"{r['id']} is in {r['currency']} but the register uses {ccy}.")
            pr, cost = probability(r["probability"], f"{r['id']}.probability"), num(r["impact_cost"], f"{r['id']}.impact_cost")
            el = pr * cost
            total_el += el
            any_el = True
            out["calculations"].append(
                calc(f"expected_loss:{r['id']}", fmt(el, 2), r.get("currency", ccy or "currency units"), "expected loss = probability x impact cost", {"probability": fmt(pr), "impact_cost": fmt(cost, 2)}, "user_supplied" if inputs["probability_basis"] == "user_supplied" else "hypothetical", ["task-input", "nexus-method"])
            )
        owner = OWNER.get(r.get("category", ""))
        if owner:
            owners.setdefault(owner, []).append(r["id"])
    if any_el:
        out["calculations"].append(calc("expected_loss_total", fmt(total_el, 2), ccy or "currency units", "sum of expected losses (assumes the risks are independent and additive)", {}, "user_supplied" if inputs.get("probability_basis") == "user_supplied" else "hypothetical", ["nexus-method"]))
        if inputs.get("probability_basis") != "user_supplied":
            out["limitations"].append("Risk probabilities are estimates; expected losses are planning aids, not forecasts.")
    out["limitations"].append("Priority is a qualitative likelihood x impact category (a lookup table), not a calculated probability. Risk matrices can rank risks with very different expected losses equally.")
    for agent, ids in owners.items():
        if agent == "sentinel":
            out["next_steps"].append(step("delegation_suggestion", f"Defensive security and privacy review of risks {', '.join(ids)}.", "sentinel"))
        elif agent == "atlas":
            out["next_steps"].append(step("delegation_suggestion", f"Quantify the financial exposure of risks {', '.join(ids)}.", "atlas"))
    out["verification"].append(check("risk_register_complete", "qualified" if gaps else "passed", f"{gaps} high-priority risk(s) lack mitigation or early-warning indicators." if gaps else "Every high-priority risk has mitigation and early-warning indicators."))
    out["meta"] = {"priorities": {r["id"]: priority(r) for r in risks}}
    return out


def premortem(inputs: dict) -> dict:
    out = bundle([*bundle()["sources"], PATTERN])
    modes: list[tuple[str, str, str]] = []  # (severity, failure mode, prevention)
    if not inputs.get("objective"):
        modes.append(("high", "The goal was never stated precisely, so effort drifted.", "Write the objective as one measurable sentence."))
    if not inputs.get("acceptance_criteria"):
        modes.append(("high", "There were no acceptance criteria, so nobody could tell whether the project succeeded.", "Define measurable acceptance criteria before work starts."))
    for a in inputs.get("assumptions", [])[:5]:
        modes.append(("high", f"The assumption '{clip(a, 120)}' turned out to be false.", "Validate it with the cheapest available test in the first iteration."))
    for d in inputs.get("dependencies", []):
        missing = [x for x in ("owner", "fallback") if not d.get(x)]
        if missing:
            modes.append(("medium", f"Dependency '{d['name']}' was late or failed and had no {' or '.join(missing)}.", f"Assign an owner and a fallback for {d['name']}."))
    res = inputs.get("resources", {})
    for need, have, what, unit in (("hours_estimated", "hours_available", "time", "h"), ("cost_estimated", "budget", "money", "")):
        if need in res and have in res:
            n, h = num(res[need], need), num(res[have], have)
            if h <= 0:
                raise TaskError("invalid_denominator", f"{have} must be positive.")
            ratio = n / h
            out["calculations"].append(calc(f"{what}_coverage", fmt(ratio, 3), "ratio", f"{need} / {have}", {need: fmt(n), have: fmt(h)}, "user_supplied", ["task-input", "nexus-method"]))
            if ratio > 1:
                modes.append(("critical", f"The plan needed {fmt(n)}{unit} of {what} but only {fmt(h)}{unit} were available ({fmt(ratio * 100, 0)}%).", f"Cut scope or secure more {what} before starting."))
    if res.get("people") == 1:
        modes.append(("medium", "The only person doing the work became unavailable.", "Document decisions and keep the work resumable by someone else."))
    if inputs.get("components", 0) >= 5:
        modes.append(("medium", f"Integration of {inputs['components']} components took far longer than building them.", "Integrate early with a thin end-to-end slice and contract tests."))
    if "timeline_weeks" in inputs and not num(inputs.get("buffer_weeks", 0), "buffer_weeks"):
        modes.append(("medium", "The schedule had no buffer and slipped (planning fallacy).", "Add an explicit buffer based on comparable past work."))
    if not inputs.get("validation_checkpoints"):
        modes.append(("medium", "Problems were discovered only at the end because there were no intermediate checkpoints.", "Add validation checkpoints with go/stop criteria."))
    plan_text = " ".join([inputs["project"], *inputs.get("plan", [])])
    for cat, rx, statement, how in HIDDEN_RE:
        if rx.search(plan_text) and cat in {"schedule", "technical", "cost", "demand", "scale"}:
            modes.append(("medium", f"An implicit expectation failed: {statement}", how))
    modes.sort(key=lambda m: RANK[m[0]])
    for sev, mode, fix in modes:
        out["findings"].append(finding("hypothesis", f"Plausible failure ({sev}): {mode} Prevention: {fix}", ["task-input", "nexus-patterns"]))
        if sev in {"critical", "high"}:
            out["risks"].append(f"{mode} (pre-mortem, hypothetical)")
    if not modes:
        out["findings"].append(finding("analysis", "The plan as supplied has no obvious structural gaps. A pre-mortem with the people doing the work will surface domain-specific failure modes NEXUS cannot see.", ["nexus-method"]))
    out["limitations"].append("Pre-mortem failure modes are imagined to prevent them; they are not predictions or records of actual failures.")
    out["verification"].append(check("plan_gaps", "qualified" if modes else "passed", f"{len(modes)} plausible failure mode(s) derived from plan gaps."))
    out["meta"] = {"modes": modes}
    return out


def postmortem(inputs: dict) -> dict:
    out = bundle()
    exp, act, units = inputs.get("expected", {}), inputs.get("actual", {}), inputs.get("units", {})
    for k in exp:
        if k in act:
            e, a = num(exp[k], f"expected.{k}"), num(act[k], f"actual.{k}")
            u = units.get(k, "units")
            detail = {"expected": fmt(e), "actual": fmt(a)}
            if e != 0:
                detail["percent"] = fmt((a - e) / abs(e) * 100, 1)
            out["calculations"].append(calc(f"variance:{k}", fmt(a - e), u, "actual - expected (percent = variance / |expected| x 100)", detail, "actual", ["task-input", "nexus-method"]))
            out["findings"].append(finding("calculated", f"{k}: expected {fmt(e)}, actual {fmt(a)} {u}" + (f" ({detail['percent']}%)." if "percent" in detail else "."), ["task-input", "nexus-method"]))
    one_sided = sorted(set(exp) ^ set(act))
    if one_sided:
        out["findings"].append(finding("missing", f"Expected and actual values are not both recorded for: {', '.join(one_sided)}.", ["task-input"]))
    undocumented = [e for e in inputs.get("events", []) if not e.get("evidence")]
    if inputs.get("events"):
        out["findings"].append(finding("analysis", f"Timeline: {len(inputs['events'])} event(s), {len(undocumented)} without supporting evidence (logs, messages, records).", ["task-input"]))
    for c in inputs.get("causes", []):
        if c.get("evidence"):
            out["findings"].append(finding("partial", f"{'Root' if c['type'] == 'root' else 'Contributing'} cause (documented): {clip(c['cause'], 200)} Evidence: {clip(c['evidence'], 120)}.", ["task-input"]))
        else:
            out["findings"].append(finding("unverified", f"Candidate {'root' if c['type'] == 'root' else 'contributing'} cause (not established): {clip(c['cause'], 200)} No evidence was supplied.", ["task-input"]))
    if not inputs.get("causes"):
        out["findings"].append(finding("missing", "No causes were recorded, so no root cause can be established. Gather logs and timeline evidence first.", ["task-input"]))
    blob = " ".join([*(c["cause"] for c in inputs.get("causes", [])), *(e["event"] for e in inputs.get("events", [])), *inputs.get("lessons", [])])
    if BLAME.search(blob):
        out["findings"].append(finding("issue", "Blame language appears in the record. Describe the conditions and decisions that made the failure possible; blaming a person without evidence hides the systemic causes and discourages honest reporting.", ["nexus-method"]))
    for lesson in inputs.get("lessons", []):
        out["findings"].append(finding("analysis", f"Lesson: {clip(lesson, 200)}", ["task-input"]))
    ownerless = [a["action"] for a in inputs.get("corrective_actions", []) if not a.get("owner")]
    for a in inputs.get("corrective_actions", []):
        out["findings"].append(finding("recommendation", f"Corrective action: {clip(a['action'], 200)}" + (f" (owner {a['owner']}" + (f", due {a['due']})" if a.get("due") else ")") if a.get("owner") else " (no owner)") + ".", ["task-input"]))
    if ownerless:
        out["findings"].append(finding("missing", f"{len(ownerless)} corrective action(s) have no owner and are likely to be dropped.", ["task-input"]))
    established = sum(1 for c in inputs.get("causes", []) if c["type"] == "root" and c.get("evidence"))
    out["verification"].append(check("root_cause_evidence", "passed" if established else "qualified", f"{established} documented root cause(s)." if established else "No root cause is supported by evidence."))
    out["limitations"].append("NEXUS analysed only the record supplied; it did not inspect logs or interview anyone, and it does not add events that were not recorded.")
    out["meta"] = {"established_roots": established}
    return out


def premortem_or_postmortem(inputs: dict) -> dict:
    return postmortem(inputs) if inputs["operation"] == "postmortem" else premortem(inputs)
