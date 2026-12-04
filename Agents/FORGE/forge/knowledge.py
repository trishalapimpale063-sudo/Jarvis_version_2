import json
import re
from importlib.resources import files

SPECIALISTS = {
    "sentinel": ("authentication", "authorization", "privacy", "credentials", "security"),
    "quantum": ("statistical", "machine learning", "dataset", "accuracy"),
    "oracle": ("current documentation", "latest", "research", "compare versions"),
    "nexus": ("architecture tradeoff", "architecture decision", "alternatives"),
    "muse": ("design system", "user experience", "visual design"),
    "titan": ("prioritization", "business requirement", "product strategy"),
    "atlas": ("financial feasibility", "infrastructure cost", "budget estimate"),
    "chronos": ("milestone", "schedule", "project management"),
    "athena": ("study plan", "teach me"),
}


def delegate(query):
    return [
        {
            "type": "delegation_suggestion",
            "agent_id": k,
            "objective": f"Review the {next(t for t in ts if t in query.lower())} aspect of the engineering request.",
        }
        for k, ts in SPECIALISTS.items()
        if any(t in query.lower() for t in ts)
    ]


def retrieve(query):
    terms = set(re.findall(r"[a-z]{3,}", query.lower()))
    refs = json.loads(files("forge").joinpath("knowledge.json").read_text(encoding="utf8"))
    ranked = sorted(((len(terms.intersection(r["tags"])), r) for r in refs), key=lambda x: -x[0])
    return [r for score, r in ranked if score][:3]
