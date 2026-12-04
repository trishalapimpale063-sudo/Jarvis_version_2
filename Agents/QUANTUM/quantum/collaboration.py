"""Specialist delegation suggestions. QUANTUM recommends; JARVIS authorises and schedules.

Suggestions use the shared shape {"type": "delegation_suggestion", "agent_id", "objective"}
and are capped per task. QUANTUM never suggests itself, so one QUANTUM task cannot start a
recursive evaluation loop; evaluation requests nested deeper than one level are refused.
"""

import re

from .contracts import step

MAX_DELEGATIONS = 4
DOMAINS = {
    "atlas": ("financial interpretation of these quantitative results", r"\b(?:revenue|profit|cash ?flow|budget|price|pricing|cost|roi|npv|investment|valuation|financial|sales forecast|stock|market price|returns?)\b"),
    "titan": ("commercial interpretation of the customer, product or market patterns", r"\b(?:customers?|churn|market|segment\w*|product|conversion|retention|campaign|sales)\b"),
    "forge": ("software integration or engineering fixes for the issues found", r"\b(?:code|bug|api|latency|deploy\w*|pipeline|integration|refactor|software|engineering|regression test)\b"),
    "oracle": ("current research, documentation and source verification", r"\b(?:latest|state of the art|recent (?:paper|research)|literature|citation|documentation|current best practice|benchmark leaderboard)\b"),
    "nexus": ("independent critical review of the conclusions and decision implications", r"\b(?:decide|decision|strategy|should (?:we|i)|trade-?off|recommend\w*|conclusion)\b"),
    "athena": ("an educational explanation of the statistical concepts involved", r"\b(?:explain|teach|learn|understand|what is|intuition|tutorial|concept)\b"),
    "muse": ("visual communication and dashboard design", r"\b(?:dashboard|presentation|design|infographic|slides?|visual(?:ly)? appealing)\b"),
    "sentinel": ("a privacy and secure data-processing assessment", r"\b(?:personal data|pii|privacy|security|sensitive|gdpr|dpdp|anonymi[sz]\w+|pseudonym\w+|intrusion|attack)\b"),
    "chronos": ("scheduling and resource coordination for the proposed experiments", r"\b(?:schedule|timeline|recurring|every (?:day|week|month)|monitoring job|cron|calendar)\b"),
}
PATTERNS = {k: re.compile(v[1], re.I) for k, v in DOMAINS.items()}


def suggest(text: str, topic: str, present: set[str]) -> list[dict]:
    topic = " ".join(topic.split())[:200]
    # Two or more domain signals: one incidental word (e.g. "sales" in a statistics question) is not a reason to involve another agent.
    return [step("delegation_suggestion", f"{DOMAINS[a][0][0].upper()}{DOMAINS[a][0][1:]}: {topic}", a) for a, p in PATTERNS.items() if len(p.findall(text)) >= 2 and a not in present]


def cap(steps: list[dict], constraints: list[str]) -> list[dict]:
    if "no_delegation" in constraints:
        return [s for s in steps if s["type"] != "delegation_suggestion"]
    out, agents = [], []
    for s in steps:
        if s["type"] == "delegation_suggestion":
            if s["agent_id"] == "quantum" or s["agent_id"] in agents or len(agents) >= MAX_DELEGATIONS:
                continue
            agents.append(s["agent_id"])
        out.append(s)
    return out
