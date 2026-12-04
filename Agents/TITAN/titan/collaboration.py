"""Specialist delegation recommendations.

TITAN recommends; JARVIS approves, launches and merges. Suggestions use ATLAS's exact
shape {"type": "delegation_suggestion", "agent_id", "objective"} and are capped so one
task never fans out to many agents.
"""

import re

from .schemas import AgentResult

MAX_DELEGATIONS = 4
SPECIALISTS = {
    "atlas": (
        "Financial intelligence",
        r"\b(?:cash[- ]?flow|financial (?:projection|model|plan|forecast)|forecast(?:ing)? (?:revenue|profit|sales)|funding|loan|investors?|"
        r"valuation|profit(?:ability)?|p&l|accounting|tax(?:es)?|runway|burn rate|unit economics|break[- ]even|budget)\b",
        "Analyse the financial feasibility (costs, cash flow, break-even and funding needs) of: {topic}",
    ),
    "oracle": (
        "Deep research",
        r"\b(?:current|latest|recent|trends?|statistics|market (?:size|data|report)|industry (?:data|report)|competitors?|competition|"
        r"who else|benchmarks?|survey data|evidence on)\b",
        "Research and verify current public evidence (market data, competitors, sources with dates) for: {topic}",
    ),
    "forge": (
        "Software engineering",
        r"\b(?:build|develop(?:ment)?|code|coding|app|software|platform|technical|architecture|api|implement\w*|tech stack|"
        r"integration|prototype|ai assistant|chatbot|automation|bug|debug\w*|python|javascript|compile\w*|deploy\w*)\b",
        "Assess technical feasibility, architecture and build effort for: {topic}",
    ),
    "nexus": (
        "Strategic reasoning",
        r"\b(?:quit (?:my|our) job|life savings|my savings|irreversible|bet the company|second opinion|critique|devil'?s advocate|"
        r"major decision|all[- ]in)\b",
        "Independently challenge the reasoning and assumptions behind: {topic}",
    ),
    "quantum": (
        "Data science",
        r"\b(?:dataset|csv|spreadsheet data|statistic(?:al|s) (?:model|test|analysis)|regression|significance|cohort analysis|"
        r"survey (?:results|responses) analysis|a/b test results|data analysis)\b",
        "Analyse the supplied data statistically for: {topic}",
    ),
    "muse": (
        "Creative intelligence",
        r"\b(?:brand(?:ing)?|logo|naming|business name|tagline|visual identity|design|pitch deck design|slides?|presentation)\b",
        "Develop branding and presentation material (truthful claims only) for: {topic}",
    ),
    "sentinel": (
        "Defensive security",
        r"\b(?:privacy|personal data|customer data|data protection|gdpr|dpdp|security|cyber|payments? (?:data|security)|biometric)\b",
        "Review privacy, data-protection and security requirements for: {topic}",
    ),
    "chronos": (
        "Operations intelligence",
        r"\b(?:schedule|scheduling|calendar|deadlines?|timeline|weekly plan|project plan|reminders?)\b",
        "Turn the plan into a dated schedule with dependencies for: {topic}",
    ),
    "athena": (
        "Academic intelligence",
        r"\b(?:academic|research paper|literature review|thesis|course ?work|exam|study plan|learn (?:the )?basics)\b",
        "Prepare learning material or academic literature for: {topic}",
    ),
}
PATTERNS = {k: re.compile(v[1], re.I) for k, v in SPECIALISTS.items()}


def route_hint(text: str) -> list[str]:
    """Specialists whose domain the text mentions, in registry order."""
    return [k for k, p in PATTERNS.items() if p.search(text)]


def recommend(text: str, topic: str, result: AgentResult, signals: set[str], constraints: list[str]) -> list[dict]:
    """Combine text triggers with analysis signals; dedupe against existing suggestions."""
    if "no_delegation" in constraints:
        result.suggested_next_steps = [s for s in result.suggested_next_steps if s["type"] != "delegation_suggestion"]
        return []
    topic = re.sub(r"\s+", " ", topic.strip())[:200]
    wanted = list(dict.fromkeys([*signals, *route_hint(text)]))
    existing = {s["agent_id"] for s in result.suggested_next_steps if s["type"] == "delegation_suggestion"}
    out = []
    for agent in wanted:
        if agent in existing or agent == "titan" or agent not in SPECIALISTS:
            continue
        if len(existing) + len(out) >= MAX_DELEGATIONS:
            break
        out.append({"type": "delegation_suggestion", "agent_id": agent, "objective": SPECIALISTS[agent][2].format(topic=topic)})
    return out


def signals_from(result: AgentResult) -> set[str]:
    """Analysis outcomes that call for another specialist."""
    text = " ".join(f["text"] for f in result.findings)
    found = set()
    if re.search(r"Technical feasibility — (?:unknown|weak|concern)", text):
        found.add("forge")
    if re.search(r"Startup resources — (?:unknown|concern)", text) or any(c["name"].endswith("/ revenue") for c in result.calculations):
        found.add("atlas")
    if re.search(r"Competitive pressure — unknown|Market demand — unknown", text) or any(v["check"] == "missing_citation" for v in result.verification):
        found.add("oracle")
    if re.search(r"personal data|biometric", text, re.I):
        found.add("sentinel")
    return found
