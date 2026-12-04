"""Specialist delegation suggestions and domain routing hints.

NEXUS recommends; JARVIS authorises, schedules and merges. Suggestions use ATLAS's exact
shape {"type": "delegation_suggestion", "agent_id", "objective"} and are capped per task,
so one NEXUS task never fans out into many agents or recursive conversations.
"""

import re

from .contracts import step

MAX_DELEGATIONS = 4
DOMAINS = {
    "atlas": (
        "financial calculations and feasibility",
        r"\b(?:cash[- ]?flow|runway|burn rate|budget|funding|loan|investors?|valuation|profit\w*|revenue|unit economics|break[- ]even|"
        r"financial|costs? of capital|tax(?:es)?|roi|npv|irr|pricing model|margin|lakh|crore|inr|usd|\$\d)",
    ),
    "titan": (
        "commercial strategy and customer analysis",
        r"\b(?:customers?|market|competitors?|competition|go-to-market|pricing|positioning|segment\w*|demand|business model|launch\w*|sales|marketing|mvp)\b",
    ),
    "forge": (
        "engineering feasibility and architecture review",
        r"\b(?:architecture|code|codebase|api|backend|frontend|database|microservices?|deploy\w*|latency|scal\w+|refactor\w*|technical|engineering|"
        r"implementation|build time|framework|python|kubernetes|server|bug|performance)\b",
    ),
    "oracle": (
        "current evidence, research and fact verification",
        r"\b(?:latest|current|recent|trend\w*|statistics|study|studies|research|evidence|data shows|report(?:ed)? that|survey data|benchmark\w*|sources?)\b",
    ),
    "athena": ("educational and conceptual expertise", r"\b(?:learn\w*|study plan|course|exam|curriculum|explain the concept|academic|thesis|literature)\b"),
    "quantum": (
        "statistical modelling and quantitative validation",
        r"\b(?:statistic\w*|regression|significan\w+|confidence interval|sample size|a/b test|cohort|correlation|forecast\w*|probabilit\w+|optimi[sz]ation model|dataset)\b",
    ),
    "muse": ("design evaluation and creative alternatives", r"\b(?:design|branding|logo|ux|ui|visual|naming|creative|presentation|copywriting)\b"),
    "sentinel": (
        "defensive security, privacy and permission assessment",
        r"\b(?:security|privacy|personal data|permissions?|credentials?|encryption|gdpr|dpdp|vulnerab\w+|attack|threat|authentication|access control)\b",
    ),
    "chronos": ("scheduling, coordination and execution roadmaps", r"\b(?:schedule|scheduling|calendar|deadlines?|timeline|milestones?|sprint|weekly plan|project plan|coordination)\b"),
}
PATTERNS = {k: re.compile(v[1], re.I) for k, v in DOMAINS.items()}


def route_hint(text: str) -> list[str]:
    """Specialists whose domain the text mentions, in registry order."""
    return [k for k, p in PATTERNS.items() if p.search(text)]


def owner_of(text: str, exclude: str | None = None) -> str | None:
    """The specialist whose domain vocabulary appears most often in the text."""
    counts = {k: len(p.findall(text)) for k, p in PATTERNS.items() if k != exclude}
    best = max(counts, key=lambda k: counts[k], default=None)
    return best if best and counts[best] else None


def cap(steps: list[dict], constraints: list[str]) -> list[dict]:
    """Drop delegations when forbidden; otherwise keep at most MAX_DELEGATIONS distinct agents."""
    if "no_delegation" in constraints:
        return [s for s in steps if s["type"] != "delegation_suggestion"]
    out, agents = [], []
    for s in steps:
        if s["type"] == "delegation_suggestion":
            if s["agent_id"] == "nexus" or s["agent_id"] in agents or len(agents) >= MAX_DELEGATIONS:
                continue
            agents.append(s["agent_id"])
        out.append(s)
    return out


def suggest(text: str, topic: str, present: set[str]) -> list[dict]:
    """Text-triggered suggestions for specialists not already suggested."""
    topic = " ".join(topic.split())[:200]
    return [step("delegation_suggestion", f"Provide {DOMAINS[a][0]} for: {topic}", a) for a in route_hint(text) if a not in present and a != "nexus"]
