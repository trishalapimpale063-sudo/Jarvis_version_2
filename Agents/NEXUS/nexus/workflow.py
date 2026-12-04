"""Mode selection and planning.

Routing is semantic in the lexical sense: each mode has concept patterns (synonyms,
phrasings, stems) and structured context keys outrank wording. When nothing matches and a
model is authorised, one cheap classification call may decide; otherwise the task is
returned as out of scope with a routing hint. Only the analyses a task needs are planned:
NEXUS does not run every framework on every query.
"""

import re
from dataclasses import dataclass, field

from .patterns import CONSEQUENCE_RE, FACTORS_RE, HIDDEN_RE, SOLUTION_FRAME
from .reasoning.logic import APPEAL, DILEMMA, POST_HOC, SURVIVOR
from .schemas import TaskError, TaskRequest
from .text import CERTAINTY

ARGUMENT_CUES = (POST_HOC, DILEMMA, SURVIVOR, APPEAL, CERTAINTY)

MODES = ("quick", "standard", "deep", "review", "devils_advocate", "scenarios", "first_principles", "resources")
ALIASES = {"decision": "standard", "strategy": "standard", "first-principles": "first_principles", "devils-advocate": "devils_advocate", "scenario": "scenarios", "resource": "resources", "allocation": "resources"}
CUES = {
    "review": [r"\breview\w*\b[^.?!]{0,60}\b(?:reports?|findings?|recommendations?|analys[ie]s|outputs?|conclusions?)\b", r"\bverify (?:the |their |this |its )?(?:reasoning|conclusions?|analysis|claims?)\b", r"\bcross[- ]check\w*\b", r"\b(?:specialists?|agents?)'? (?:reports?|findings|outputs?|recommendations?)\b", r"\bconflicting (?:reports|recommendations|advice)\b"],
    "devils_advocate": [r"devil'?s advocate", r"\bchallenge (?:my|this|the|our)\b", r"\bpoke holes\b", r"\bcritique\b", r"\bargue against\b", r"\bwhat could go wrong\b", r"\bstress[- ]test (?:my|this|the|our) (?:idea|plan|proposal|strategy)\b", r"\bsecond opinion\b"],
    "scenarios": [r"\bscenarios?\b", r"\bwhat if\b", r"\bbest[- ]case\b", r"\bworst[- ]case\b", r"\bfuture conditions\b", r"\bif (?:the )?(?:market|demand|prices?|costs?) (?:drops?|falls?|rises?|changes?)\b"],
    "first_principles": [r"first[- ]principles?", r"\bwhy (?:is|does|do|are)\b[^.?!]{0,60}\b(?:slow|fail\w*|expensive|crash\w*|break\w*)\b", r"\broot cause\b", r"\bfundamental(?:ly|s)?\b", r"\bfrom scratch\b"],
    "resources": [r"\ballocat\w+\b", r"\bopportunity cost\b", r"\bwhere should (?:i|we) (?:spend|invest|put)\b", r"\b(?:spend|invest)\w* (?:my |our |the )?(?:money|time|hours|budget)\b", r"\blimited (?:budget|time|resources)\b", r"\bprioriti[sz]\w*\b[^.?!]{0,40}\b(?:time|money|budget|resources)\b"],
    "standard": [r"\bcompare\b", r"\bvs\.?\b|\bversus\b", r"\boptions?\b", r"\balternatives?\b", r"\bchoos\w+\b|\bchoice\b", r"\bshould (?:i|we)\b", r"\bdecid\w+\b|\bdecision\b", r"\bevaluat\w+\b", r"\bstrateg\w+\b", r"\btrade-?offs?\b", r"\brisks?\b", r"\bplan\w*\b", r"\bfeasib\w+\b", r"\bassumptions?\b", r"\bimprov\w+\b", r"\bbest (?:way|approach|option)\b"],
}
CUES_RE = {m: [re.compile(p, re.I) for p in ps] for m, ps in CUES.items()}
PRECEDENCE = ["review", "devils_advocate", "first_principles", "scenarios", "resources", "standard"]
DEEP = re.compile(r"\b(?:deep(?:ly)?|thorough\w*|comprehensive\w*|in[- ]depth|multidisciplinary|irreversible|life savings|quit(?:ting)? (?:my|our) jobs?|bet the company|all[- ]in)\b", re.I)
DECOMPOSE = re.compile(r"\bhow (?:can|do|should|would) (?:i|we) (?:build|start|create|grow|launch|scale|improve|turn)\b|\b(?:plan|strategy|roadmap) (?:for|to)\b|\bbreak (?:it|this) down\b|\bwhere do i start\b", re.I)
LOGIC = re.compile(r"\b(?:therefore|thus|proves?|so it must|everyone|always|never|either\b[^.?!]{1,80}\bor|because|caused|led to|resulted in|ever since|thanks to)\b", re.I)
EXPERIMENT = re.compile(r"\b(?:test whether|validate|experiment|hypothes[ie]s|prove that|find out (?:if|whether)|does [^.?!]{3,60} (?:improve|increase|reduce))\b", re.I)
OPTIONS = re.compile(
    r"(?:\b(?:between|on|choose|pick|use|should (?:i|we)(?: \w+)?|whether to)\s+|\b(?:better|best)\b[^:?.!\n]{0,60}:\s*)(?P<list>[^.?!\n]{3,300}?(?:,\s*|\s+)or\s+[^.?!\n]{2,120})[.?!]?",
    re.I,
)

CONTEXT_TOOLS = [
    ("decision", "weighted_decision_matrix"),
    ("constraint_check", "constraint_filter"),
    ("pairwise", "pairwise_comparison"),
    ("scenarios", "scenario_comparator"),
    ("sensitivity", "sensitivity_analyzer"),
    ("cost_benefit", "cost_benefit_calculator"),
    ("expected_value", "expected_value_calculator"),
    ("regret", "regret_matrix"),
    ("decision_tree", "decision_tree_builder"),
    ("system", "dependency_graph_builder"),
    ("risks", "risk_register_builder"),
    ("premortem", "premortem_analyzer"),
    ("postmortem", "premortem_analyzer"),
    ("assumptions", "assumption_tracker"),
    ("argument", "argument_analyzer"),
    ("problem", "first_principles_analyzer"),
    ("decompose", "problem_decomposer"),
    ("consequences", "consequence_analyzer"),
    ("allocation", "resource_allocation_analyzer"),
    ("reversibility", "reversibility_assessor"),
    ("roadmap", "roadmap_generator"),
    ("experiment", "experiment_designer"),
    ("reports", "specialist_report_reviewer"),
    ("proposal", "devils_advocate"),
]
KNOWN_KEYS = {k for k, _ in CONTEXT_TOOLS} | {"mode", "depth", "use_model", "steps", "memory_ids", "preference_id", "review_round", "new_evidence", "evidence", "positions", "opinions", "models", "desired_outcome"}
STRATEGIC = re.compile(
    r"\b(?:decid\w*|decision|strateg\w*|plan\w*|options?|choos\w*|choice|risk\w*|assum\w+|should|compare|problem|goal|improv\w*|trade-?off|priorit\w*|invest\w*|spend\w*|build|launch|"
    r"evaluat\w*|feasib\w*|approach|recommend\w*|worth|consider\w*|quit\w*|switch\w*|moving|migrat\w*|career|hire|hiring|whether|better|best|match|expand\w*|raise|raising|cut|"
    r"good idea|bad idea|makes? sense|wise|smart move|go for it|take (?:a|the) (?:loan|risk|offer|job))\b",
    re.I,
)


@dataclass
class Plan:
    mode: str | None
    depth: str
    reason: str
    steps: list[tuple[str, dict]] = field(default_factory=list)
    auto: list[tuple[str, dict]] = field(default_factory=list)
    use_model: bool = False
    extract: bool = False
    critique: bool = False
    free_text: bool = True
    options: list[str] = field(default_factory=list)
    ignored: list[str] = field(default_factory=list)


def options_from_text(text: str) -> list[str]:
    m = OPTIONS.search(text)
    if not m:
        return []
    parts = [p.strip(" ,;:'\"") for p in re.split(r",\s*(?:or\s+)?|\s+or\s+", m.group("list")) if p.strip(" ,;:'\"")]
    if parts:
        for sep in (" on ", " between ", " whether to "):
            if sep in f" {parts[0]} ":
                parts[0] = f" {parts[0]} ".split(sep)[-1].strip()
    return [p[:120] for p in parts if 1 <= len(p.split()) <= 14][:6] if 2 <= len(parts) <= 6 else []


def score_modes(text: str) -> dict[str, int]:
    scores = {m: sum(1 for rx in rxs if rx.search(text)) for m, rxs in CUES_RE.items()}
    if SOLUTION_FRAME.search(text):
        scores["first_principles"] += 2
    return scores


def select_mode(req: TaskRequest) -> tuple[str | None, str]:
    ctx = req.context
    text = f"{req.objective}\n{req.query}"
    if "mode" in ctx:
        m = ALIASES.get(str(ctx["mode"]).lower(), str(ctx["mode"]).lower())
        if m not in MODES:
            raise TaskError("invalid_mode", f"Unknown mode '{ctx['mode']}'. Choose one of: {', '.join(MODES)}.")
        return m, "requested explicitly"
    if ctx.get("reports") or ctx.get("opinions") or ctx.get("positions"):
        return "review", "specialist reports or opinions supplied"
    if ctx.get("steps"):
        return ("deep" if DEEP.search(text) else "standard"), "explicit tool steps supplied"
    if ctx.get("proposal"):
        return "devils_advocate", "a proposal was supplied for challenge"
    if ctx.get("scenarios") or ctx.get("regret") or ctx.get("decision_tree") or ctx.get("expected_value"):
        return "scenarios", "scenario or uncertainty data supplied"
    if ctx.get("allocation"):
        return "resources", "allocation data supplied"
    if ctx.get("problem"):
        return "first_principles", "a problem statement was supplied for first-principles analysis"
    structured = [k for k, _ in CONTEXT_TOOLS if k in ctx]
    scores = score_modes(text)
    if structured:
        return ("deep" if DEEP.search(text) else "standard"), f"structured input: {', '.join(structured)}"
    best = max(PRECEDENCE, key=lambda m: (scores[m], -PRECEDENCE.index(m)))
    if scores[best] == 0:
        if DEEP.search(text):
            return "deep", "high-stakes or explicitly thorough request"
        if any(rx.search(text) for rx, *_ in FACTORS_RE):
            return "first_principles", "problem description matches a limiting-factor checklist"
        if len(options_from_text(text)) >= 2:
            return "standard", "the request names several options"
        if STRATEGIC.search(text):
            return "standard", "general strategic wording"
        if any(rx.search(text) for _, rx, _, _ in HIDDEN_RE) or any(rx.search(text) for rx, *_ in CONSEQUENCE_RE) or any(rx.search(text) for rx in ARGUMENT_CUES):
            return "standard", "the text contains a plan or claim the pattern library can check"
        return None, "no strategic cue"
    if best == "standard":
        if DEEP.search(text) or len(text) > 900:
            return "deep", "high stakes, explicit depth or long multi-part request"
        patterned = any(rx.search(text) for _, rx, _, _ in HIDDEN_RE) or any(rx.search(text) for rx, *_ in CONSEQUENCE_RE)
        if len(req.query) <= 160 and scores["standard"] <= 2 and len(options_from_text(text)) == 2 and not patterned:
            return "quick", "short either/or choice with no flagged assumptions"
    return best, f"wording matched {best.replace('_', ' ')} cues"


def _wrap(key: str, value: object) -> dict:
    if key == "risks" and isinstance(value, list):
        return {"risks": value}
    if key == "assumptions" and isinstance(value, list):
        return {"assumptions": value}
    if key == "premortem":
        return {"operation": "premortem", **value} if isinstance(value, dict) else {"operation": "premortem", "project": str(value)}
    if key == "postmortem":
        return {"operation": "postmortem", **value} if isinstance(value, dict) else {"operation": "postmortem", "project": str(value)}
    if key == "problem" and isinstance(value, str):
        return {"problem": value}
    if key == "decompose" and isinstance(value, str):
        return {"objective": value}
    if key == "consequences" and isinstance(value, str):
        return {"decision": value}
    if key == "proposal" and isinstance(value, str):
        return {"proposal": value}
    if key == "experiment" and isinstance(value, str):
        return {"unknown": value}
    if key == "argument" and isinstance(value, str):
        return {"text": value}
    if key == "reports":
        return {"reports": value}
    if not isinstance(value, dict):
        raise TaskError("context_fields", f"context.{key} must be an object.")
    return value


def plan(req: TaskRequest) -> Plan:
    mode, reason = select_mode(req)
    ctx = req.context
    text = f"{req.objective}\n{req.query}"
    depth = ctx.get("depth") or ("quick" if mode == "quick" else "deep" if mode == "deep" else "standard")
    if depth not in {"quick", "standard", "deep"}:
        raise TaskError("context_fields", "context.depth must be quick, standard or deep.")
    p = Plan(mode, depth, reason, ignored=sorted(k for k in ctx if k not in KNOWN_KEYS))
    p.use_model = ctx.get("use_model") is True
    if "steps" in ctx:
        steps = ctx["steps"]
        if not isinstance(steps, list) or len(steps) > 12 or not all(isinstance(s, dict) and set(s) == {"tool", "inputs"} and isinstance(s["inputs"], dict) for s in steps):
            raise TaskError("context_fields", "context.steps must be a list of at most 12 {tool, inputs} objects.")
        p.steps = [(s["tool"], s["inputs"]) for s in steps]
    if mode is None:
        return p
    for key, tool in CONTEXT_TOOLS:
        if key in ctx:
            inputs = _wrap(key, ctx[key])
            if key == "reports":
                inputs = {"reports": inputs["reports"], **({"evidence": ctx["evidence"]} if isinstance(ctx.get("evidence"), list) else {})}
            p.auto.append((tool, inputs))
            if key == "decision" and depth != "quick" and isinstance(ctx[key], dict):
                matrix = {k: v for k, v in ctx[key].items() if k != "weight_scenarios"}
                p.auto.append(("sensitivity_analyzer", {"operation": "weights", **matrix}))
                if depth == "deep":
                    p.auto.append(("pareto_analysis", ctx[key]))
    if (ctx.get("opinions") or ctx.get("positions") or (isinstance(ctx.get("reports"), list) and len(ctx["reports"]) >= 2)):
        p.auto.append(("cross_agent_report_comparator", {k: ctx[k] for k in ("reports", "positions", "opinions", "models") if k in ctx}))
    p.free_text = not any(k in ctx for k, _ in CONTEXT_TOOLS) and not p.steps and not (ctx.get("opinions") or ctx.get("positions"))
    p.options = options_from_text(text)
    if p.free_text:
        if mode == "review":
            raise TaskError("missing_inputs", "Review mode needs the specialist reports in context.reports (protocol 1.0 results), or opinions/positions to compare.")
        if mode == "devils_advocate":
            p.auto.append(("devils_advocate", {"proposal": req.query[:2000]}))
        solution = SOLUTION_FRAME.search(text)
        domain = any(rx.search(text) for rx, *_ in FACTORS_RE)
        if mode in {"first_principles", "resources"} or solution or (domain and mode != "quick"):
            fp = {"problem": req.query[:2000]}
            if isinstance(ctx.get("desired_outcome"), str):
                fp["desired_outcome"] = ctx["desired_outcome"][:2000]
            p.auto.append(("first_principles_analyzer", fp))
        if any(rx.search(text) for _, rx, _, _ in HIDDEN_RE):
            p.auto.append(("assumption_tracker", {"text": text[:20000]}))
        if mode != "quick" and any(rx.search(text) for rx, *_ in CONSEQUENCE_RE):
            p.auto.append(("consequence_analyzer", {"decision": req.query[:2000]}))
        if depth == "deep" or (mode != "quick" and (LOGIC.search(text) or any(rx.search(text) for rx in ARGUMENT_CUES))):
            p.auto.append(("argument_analyzer", {"text": text[:20000]}))
        if (depth == "deep" or DECOMPOSE.search(text)) and mode != "quick":
            p.auto.append(("problem_decomposer", {"objective": req.objective[:2000]}))
        if EXPERIMENT.search(text) and mode != "quick":
            p.auto.append(("experiment_designer", {"unknown": req.query[:2000]}))
        if not p.auto and mode in {"standard", "deep", "scenarios", "resources"}:
            # Nothing specific matched: give a structured decision approach instead of an empty answer.
            p.auto.append(("problem_decomposer", {"objective": req.objective[:2000]}))
        p.extract = p.use_model and depth != "quick"
    p.critique = p.use_model and depth == "deep"
    seen: set[tuple[str, str]] = set()
    unique = []
    for name, inputs in p.auto:
        key = (name, repr(sorted(inputs.items()))[:2000])
        if key not in seen:
            seen.add(key)
            unique.append((name, inputs))
    p.auto = unique
    return p
