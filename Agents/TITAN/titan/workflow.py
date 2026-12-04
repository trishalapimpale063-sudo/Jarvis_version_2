"""Translate a delegated business objective into bounded analytical steps.

Classification uses a concept lexicon (stems, synonyms and phrasings), not just the
manifest's routing keywords, so "would people pay for a dog-walking app?" reaches idea
validation without the word "business". An optional model classification is used only
when the lexicon finds nothing and the task permits a model call.
"""

import re
from dataclasses import dataclass, field
from decimal import Decimal

from .schemas import TaskError, TaskRequest
from .tools.contracts import BRIEF, arr, check_schema, enum, obj

CONTEXT_KEYS = {"steps", "use_model", "brief", "evidence", "depth", "template_id", "preference_id", "memory_ids", "task_type", "report"}
CONSTRAINTS = {"offline", "no_model", "no_files", "no_research", "no_delegation"}
CATEGORIES = (
    "definition",
    "idea_validation",
    "opportunity_discovery",
    "market_research",
    "market_sizing",
    "competitor_analysis",
    "customer_analysis",
    "business_model",
    "product_strategy",
    "pricing",
    "marketing_growth",
    "metrics",
    "strategy",
    "roadmap",
)
LEXICON: dict[str, list[tuple[str, int]]] = {
    "idea_validation": [
        (r"\b(?:viab\w*|feasib\w*|validat\w*|worth (?:it|pursuing|doing|starting))\b", 3),
        (r"\b(?:business|startup|start-up|side hustle|side project|venture|company) idea\b", 3),
        (r"\b(?:should i|should we|could i|can i) (?:start|launch|open|build|sell|create)\b", 3),
        (r"\bwould (?:people|anyone|customers|businesses|users) (?:pay|buy|use|want)\b", 3),
        (r"\b(?:could|can|will) (?:this|it|that) (?:become|be) a (?:real |viable |profitable )?(?:business|company|startup)\b", 3),
        (r"\b(?:evaluate|assess|review|analy[sz]e|critique) (?:my|this|our|the|an?) (?:\w+ ){0,3}(?:idea|concept|plan|startup|business)\b", 3),
        (r"\bmake money (?:from|with|by)\b", 2),
    ],
    "opportunity_discovery": [
        (r"\b(?:business )?opportunit(?:y|ies)\b", 2),
        (r"\b(?:what|which) (?:business|businesses|startup|side hustle)s? (?:should|could|can) i\b", 3),
        (r"\b(?:underserved|unmet need|gap in the market|niche|white space|pain points? (?:in|for))\b", 2),
        (r"\b(?:compare|choose between|which of these) (?:\w+ ){0,3}(?:ideas|opportunities|businesses)\b", 3),
    ],
    "market_research": [
        (r"\b(?:market research|market analysis|industry analysis|industry trends?|market trends?|demand for)\b", 3),
        (r"\b(?:research|analy[sz]e|study|explore|investigate|assess|understand)\s+(?:the\s+|this\s+|my\s+)?(?:\w+\s+){0,2}(?:market|industry|sector|demand)\b", 3),
        (r"\b(?:market for|is there (?:a )?(?:demand|market)|how much demand|who (?:buys|would buy))\b", 2),
        (r"\b(?:industry|sector|market)\b", 1),
        (r"\b(?:trend|trends|growing|declining|maturity|entry barriers?|barriers to entry)\b", 1),
    ],
    "market_sizing": [
        (r"\b(?:tam|sam|som|market size|market sizing|size of the market|addressable market|how big is the market)\b", 4),
        (r"\b(?:top[- ]down|bottom[- ]up) (?:estimate|estimation|sizing)\b", 3),
    ],
    "competitor_analysis": [
        (r"\b(?:competitors?|competition|competitive landscape|rivals?|incumbents?)\b", 3),
        (r"\b(?:alternatives to|who else (?:sells|offers|does)|compared? (?:with|to) \w+|versus|vs\.?)\b", 1),
    ],
    "customer_analysis": [
        (r"\b(?:customer segments?|segmentation|target (?:customer|audience|market)|ideal customer|icp|buyer personas?|personas?)\b", 3),
        (r"\b(?:jobs?[- ]to[- ]be[- ]done|jtbd|pain points?|customer journey|customer discovery|customer interviews?|who would buy)\b", 3),
        (r"\b(?:customers?|users?|buyers?|clients?)\b", 1),
    ],
    "business_model": [
        (r"\b(?:business model|revenue model|monetis\w*|monetiz\w*|business model canvas|lean canvas)\b", 4),
        (r"\bhow (?:do|does|would|will|can|could|should) (?:[\w-]+\s){1,4}(?:make money|earn money|generate revenue|monetis\w*|monetiz\w*)\b", 4),
        (r"\b(?:subscription|freemium|marketplace|licensing|saas|commission|retainer)\b", 1),
    ],
    "product_strategy": [
        (r"\b(?:which|what) features?\b|\bfeatures? (?:should|to) (?:i|we) build\b|\bbuild first\b", 4),
        (r"\b(?:mvp|minimum viable product|product roadmap|backlog|prioriti[sz]\w*|rice|moscow|product[- ]market fit|positioning)\b", 3),
        (r"\b(?:feature|features|product)\b", 1),
    ],
    "pricing": [
        (r"\b(?:pricing|price point|how much (?:should|to|can) (?:i|we) charge|willingness to pay|price (?:it|my|our|this)|discount\w*|tiers?)\b", 4),
        (r"\b(?:price|prices|charge)\b", 2),
    ],
    "marketing_growth": [
        (r"\b(?:marketing|go[- ]to[- ]market|gtm|growth strategy|customer acquisition|acquire (?:customers|users)|seo|content strategy|referral|launch plan|funnel|campaign|advertising|brand positioning)\b", 3),
        (r"\b(?:get (?:my|our) first (?:\d+\s)?(?:customers|users|clients|sales)|find (?:more )?customers|get (?:more )?customers|promote|grow (?:my|our))\b", 3),
        (r"\b(?:retention|churn|conversion)\b", 1),
        (r"\b(?:ads|adverts?|instagram|facebook|linkedin|google ads|influencers?|newsletter|social media)\b", 2),
    ],
    "metrics": [
        (r"\b(?:conversion rate|cac|customer acquisition cost|ltv|clv|lifetime value|churn rate|retention rate|roas|return on ad spend|gross margin|contribution margin|break[- ]even|market share|growth rate|cagr)\b", 3),
    ],
    "strategy": [
        (r"\b(?:swot|pestle|pest analysis|five forces|porter|ansoff|vrio|value chain|scenario planning|opportunity cost|decision matrix)\b", 4),
        (r"\b(?:strategy|strategic|expand|expansion|diversif\w*|enter (?:a |the )?(?:new )?market|choose between|trade-?off|options)\b", 2),
    ],
    "roadmap": [
        (r"\b(?:roadmap|execution plan|action plan|milestones?|phases?|step[- ]by[- ]step|next steps|how (?:do|should) i (?:start|begin|get started))\b", 3),
        (r"\b(?:plan|planning)\b", 1),
    ],
    "definition": [
        (r"\b(?:what (?:is|are|does)|define|definition of|explain|meaning of|difference between|how (?:do|does|is) .{1,40} (?:calculated|work|measured))\b", 2),
    ],
}
COMPILED = {k: [(re.compile(p, re.I), w) for p, w in v] for k, v in LEXICON.items()}
BUSINESS_TERMS = re.compile(
    r"\b(?:business|startup|company|venture|market|customer|client|product|service|revenue|sell|sales|brand|"
    r"pricing|profit|competitor|entrepreneur\w*|commercial|shop|store|agency|freelanc\w*|consult\w*)\b",
    re.I,
)
FRAMEWORK_RULES = [
    (r"\b(?:new market|enter|expan\w*|diversif\w*|growth options?|grow into)\b", "ansoff", "Classifies growth options by product and market novelty."),
    (r"\b(?:industry|competition|competitive|attractive(?:ness)?|rivals?|profitab\w*)\b", "five_forces", "Tests whether industry structure supports profits."),
    (r"\b(?:regulat\w*|politic\w*|economy|macro|law|environmental|social trends?)\b", "pestle", "Scans external factors the business cannot control."),
    (r"\b(?:advantage|capabilit\w*|resources?|moat|defensib\w*|unique)\b", "vrio", "Tests whether resources can sustain an advantage."),
    (r"\b(?:cost structure|operations|efficien\w*|activities)\b", "value_chain", "Locates where cost and value are created."),
    (r"\b(?:choose|choice|decide|decision|which option|options|versus|vs)\b", "decision_matrix", "Makes criteria and weights explicit for a choice."),
    (r"\b(?:uncertain\w*|future|long[- ]term|scenarios?|disrupt\w*)\b", "scenario_planning", "Tests a plan against several plausible futures."),
    (r"\b(?:instead|forgo|alternative use|time (?:on|for)|job or)\b", "opportunity_cost", "Shows what is given up by each choice."),
]
GROWTH = re.compile(r"\bgrowth rate from (-?\d[\d,]*(?:\.\d+)?) to (-?\d[\d,]*(?:\.\d+)?)\b", re.I)
NUMBER = re.compile(r"(?:\b([A-Z]{3})\s*|([$₹€£])\s?)?(-?\d[\d,]*(?:\.\d+)?)\s?(%)?")
SYMBOLS = {"$": "USD", "₹": "INR", "€": "EUR", "£": "GBP"}
SCALE = re.compile(r"\s*(k|thousand|lakhs?|lacs?|crores?|cr|million|mn|billion|bn)\b", re.I)
MULTIPLIERS = {
    "k": Decimal(1000), "thousand": Decimal(1000), "lakh": Decimal(10**5), "lac": Decimal(10**5),
    "crore": Decimal(10**7), "cr": Decimal(10**7), "million": Decimal(10**6), "mn": Decimal(10**6),
    "billion": Decimal(10**9), "bn": Decimal(10**9),
}
METRICS = {
    "conversion rate": ("marketing_metric_calculator", "conversion_rate", {"conversions": ("pre", r"conversions?|sign-?ups?|purchases|orders|sales"), "visitors": ("pre", r"visitors?|visits|leads|sessions|users")}),
    "customer acquisition cost": ("marketing_metric_calculator", "cac", {"acquisition_spend": ("post", r"spend|spent|marketing budget|marketing spend|ad spend|cost"), "new_customers": ("pre", r"(?:new )?customers|clients|users")}),
    "cac": ("marketing_metric_calculator", "cac", {"acquisition_spend": ("post", r"spend|spent|marketing budget|marketing spend|ad spend|cost"), "new_customers": ("pre", r"(?:new )?customers|clients|users")}),
    "churn rate": ("marketing_metric_calculator", "churn_rate", {"customers_lost": ("pre", r"(?:customers |subscribers )?(?:lost|cancell?ed|churned|left)"), "customers_start": ("pre", r"(?:customers|subscribers)(?: at (?:the )?start)?|starting customers")}),
    "roas": ("marketing_metric_calculator", "roas", {"attributed_revenue": ("post", r"revenue|sales"), "ad_spend": ("post", r"ad spend|ads spend|advertising spend|spend|spent")}),
    "gross margin": ("business_calculator", "gross_margin", {"revenue": ("post", r"revenue|sales"), "cogs": ("post", r"cogs|cost of goods(?: sold)?|cost of sales|direct costs?")}),
    "contribution margin": ("business_calculator", "contribution_margin", {"price": ("post", r"price|selling price"), "variable_cost": ("post", r"variable costs?|unit costs?|cost per unit")}),
    "break-even": ("business_calculator", "break_even", {"price": ("post", r"price|selling price"), "variable_cost": ("post", r"variable costs?|unit costs?|cost per unit"), "fixed_cost": ("post", r"fixed costs?|overheads?")}),
    "market share": ("business_calculator", "market_share", {"company_value": ("post", r"(?:our |company |my )?(?:sales|revenue|company)"), "market_value": ("post", r"market(?: size| total| value)?|industry (?:sales|revenue)")}),
}
MODEL_CATEGORIES = obj({"categories": arr(enum(*CATEGORIES, "out_of_scope"), 3, 1)})


@dataclass
class Plan:
    categories: list[str]
    steps: list[tuple[str, dict]] = field(default_factory=list)
    auto: list[tuple[str, dict]] = field(default_factory=list)
    frameworks: list[tuple[str, str]] = field(default_factory=list)
    brief: dict = field(default_factory=dict)
    evidence: list[dict] = field(default_factory=list)
    use_model: bool = False
    depth: str = "standard"
    research_query: str | None = None
    report: bool = False
    notes: list[str] = field(default_factory=list)


def classify(text: str) -> list[str]:
    scores = {}
    for cat, patterns in COMPILED.items():
        score = sum(w for p, w in patterns if p.search(text))
        if score >= 2:
            scores[cat] = score
    ranked = sorted(scores, key=lambda c: (-scores[c], CATEGORIES.index(c)))
    if "definition" in ranked and len(ranked) > 1 and scores["definition"] <= 2 and ranked[0] != "definition":
        # "What is the market size of X" is sizing, not a definition, unless only a concept is asked.
        if not re.search(r"^\s*(?:what (?:is|are)|define|explain|meaning of)\s+(?:an?\s+|the\s+)?[\w\s/-]{1,40}\??\s*$", text, re.I):
            ranked.remove("definition")
    return ranked[:4]


def select_frameworks(text: str, categories: list[str]) -> list[tuple[str, str]]:
    if "strategy" not in categories and "market_research" not in categories:
        return []
    picked = [(name, why) for pattern, name, why in FRAMEWORK_RULES if re.search(pattern, text, re.I)]
    seen, out = set(), []
    for name, why in picked:
        if name not in seen:
            seen.add(name)
            out.append((name, why))
    if not out and "strategy" in categories:
        out.append(("swot", "General position review; use only with specific, evidenced entries."))
    return out[:3]


def money(token: tuple[str | None, str | None]) -> str | None:
    code, symbol = token
    return code.upper() if code else SYMBOLS.get(symbol or "")


def labelled_metric(text: str) -> tuple[str, dict] | None:
    lower = text.lower()
    if m := GROWTH.search(text):
        return "business_calculator", {"operation": "growth_rate", "old": m[1].replace(",", ""), "new": m[2].replace(",", "")}
    metric = next((k for k in METRICS if re.search(r"\b" + re.escape(k).replace("\\-", "[- ]") + r"\b", lower)), None)
    if metric is None or not re.search(r"\d", text):
        return None
    tool, op, fields = METRICS[metric]
    numbers = [(m.start(), m.end(), m) for m in NUMBER.finditer(text) if not re.fullmatch(r"[A-Z]{3}", m.group(0).strip())]
    used: set[int] = set()
    args: dict = {"operation": op}
    currencies = set()
    for key, (side, label) in fields.items():
        best = None
        for start, end, m in numbers:
            if start in used:
                continue
            scale = SCALE.match(text, end)
            after = scale.end() if scale else end
            window = text[after : after + 30] if side == "pre" else text[max(0, start - 40) : start]
            hit = re.match(r"\s*(?:" + label + r")\b", window, re.I) if side == "pre" else re.search(r"(?:" + label + r")\s*(?:of|was|is|=|:|at|were)?\s*$", window, re.I)
            if hit:
                best = (start, m, scale)
                break
        if best is None:
            continue
        used.add(best[0])
        m, scale = best[1], best[2]
        value = Decimal(m.group(3).replace(",", ""))
        if scale:
            value *= MULTIPLIERS[scale.group(1).lower().rstrip("s")]
        ccy = money((m.group(1), m.group(2)))
        if ccy:
            currencies.add(ccy)
        if key in {"conversions", "visitors", "new_customers", "customers_lost", "customers_start"}:
            if value != value.to_integral_value():
                raise TaskError("invalid_inputs", f"{key.replace('_', ' ')} must be a whole number.")
            args[key] = int(value)
        else:
            args[key] = format(value.normalize(), "f")
    missing = [k for k in fields if k not in args]
    if missing:
        raise TaskError("missing_inputs", f"To calculate {metric}, state: {', '.join(m.replace('_', ' ') for m in missing)} (for example '{fields[missing[0]][1].split('|')[0]} 1200').")
    if op in {"cac", "roas", "gross_margin", "contribution_margin", "break_even"}:
        if len(currencies) != 1:
            raise TaskError("currency", "State one three-letter currency (for example INR 5000) for the monetary amounts.")
        args["currency"] = currencies.pop()
    if op == "churn_rate":
        args["period"] = "month" if re.search(r"\bmonth", lower) else "year" if re.search(r"\b(?:year|annual)", lower) else "month"
    if op == "market_share":
        args["unit"] = "same currency and period as supplied"
    return tool, args


def plan(req: TaskRequest) -> Plan:
    ctx = req.context
    extra = set(ctx) - CONTEXT_KEYS
    if extra:
        raise TaskError("context_fields", f"Unsupported context field(s): {', '.join(sorted(extra))}. Put host grants in ExecutionContext.")
    if set(req.constraints) - CONSTRAINTS:
        raise TaskError("constraint", "The caller must translate this constraint into a supported restriction: " + ", ".join(sorted(CONSTRAINTS)) + ".")
    if type(ctx.get("use_model", False)) is not bool or type(ctx.get("report", False)) is not bool:
        raise TaskError("context_fields", "use_model and report must be booleans.")
    if "brief" in ctx:
        check_schema(ctx["brief"], BRIEF)
    if "evidence" in ctx:
        check_schema(ctx["evidence"], arr({"type": "object"}, 20, 0))
    if "depth" in ctx and ctx["depth"] not in {"quick", "standard", "deep"}:
        raise TaskError("context_fields", "depth must be quick, standard or deep.")
    if "task_type" in ctx and ctx["task_type"] not in CATEGORIES:
        raise TaskError("context_fields", "task_type must be one of: " + ", ".join(CATEGORIES) + ".")
    text = f"{req.objective} {req.query}"
    cats = classify(text)
    if "task_type" in ctx:
        cats = [ctx["task_type"], *[c for c in cats if c != ctx["task_type"]]]
    p = Plan(categories=cats, brief=dict(ctx.get("brief", {})), evidence=list(ctx.get("evidence", [])), report=ctx.get("report", False))
    p.depth = ctx.get("depth", "quick" if cats == ["definition"] else "standard")
    p.use_model = ctx.get("use_model", False) and p.depth != "quick"
    if "steps" in ctx:
        steps = ctx["steps"]
        if not isinstance(steps, list) or not 1 <= len(steps) <= 12:
            raise TaskError("invalid_plan", "Provide between one and twelve analysis steps.")
        for item in steps:
            if not isinstance(item, dict) or set(item) != {"tool", "inputs"} or not isinstance(item["tool"], str) or not isinstance(item["inputs"], dict):
                raise TaskError("invalid_plan", "Each step needs a tool name and an inputs object.")
            p.steps.append((item["tool"], item["inputs"]))
    explicit = {t for t, _ in p.steps}
    if not p.steps:
        for phrase in dict.fromkeys((req.objective, req.query)):
            labelled = labelled_metric(phrase)
            if labelled:
                p.steps.append(labelled)
                break
    brief = p.brief
    if not brief.get("idea") and not brief.get("solution") and ({"idea_validation", "roadmap", "business_model"} & set(cats)):
        brief["idea"] = req.objective.strip()[:2000]
    # Typed steps mean the caller chose the tools; add brief-driven modules only when a brief came too.
    if not p.steps or (explicit and "brief" in ctx):
        if ("idea_validation" in cats or "opportunity_discovery" in cats and brief) and "business_idea_validator" not in explicit:
            p.auto.append(("business_idea_validator", {"brief": brief}))
        if "business_model" in cats and "business_model_analyzer" not in explicit:
            p.auto.append(("business_model_analyzer", {"operation": "compare", "candidates": ["service", "subscription", "saas", "marketplace", "transaction", "freemium"], **({"resources": brief["resources"]} if "resources" in brief else {})}))
        if "customer_analysis" in cats and "customer_segmentation_assistant" not in explicit and cats.index("customer_analysis") < 2:
            segment = brief.get("target_customer") or "candidate customer segments (not yet defined)"
            hypotheses = [f"{segment} experience: {brief['problem']}"] if brief.get("problem") else [f"{segment} have a costly, frequent problem this offer solves"]
            p.auto.append(("customer_segmentation_assistant", {"operation": "discovery_plan", "segments": [segment[:80]], "hypotheses": [h[:2000] for h in hypotheses]}))
        if "roadmap" in cats and "roadmap_generator" not in explicit and cats.index("roadmap") < 2:
            args = {"objective": (brief.get("idea") or req.objective)[:2000], "stage": brief.get("stage", "idea")}
            if "resources" in brief:
                args["resources"] = brief["resources"]
            if brief.get("assumptions"):
                args["riskiest_assumptions"] = brief["assumptions"][:10]
            if brief.get("demand_evidence"):
                args["evidence_to_date"] = brief["demand_evidence"]
            p.auto.append(("roadmap_generator", args))
    if {"market_research", "market_sizing", "competitor_analysis", "opportunity_discovery"} & set(cats) and "no_research" not in req.constraints and "offline" not in req.constraints:
        p.research_query = req.objective.strip()[:240]
    p.frameworks = select_frameworks(text, cats)
    if p.report or re.search(r"\b(?:report|write[- ]up|memo|summary document)\b", text, re.I):
        p.report = True
    return p
