"""Lightweight strategic knowledge base: original NEXUS summaries of decision-science,
systems-thinking, logic and risk concepts, each with its bibliographic source.

Retrieval is lexical (term and title overlap); no embedding model or database is needed
for 27 notes. Summaries are written for NEXUS and do not reproduce source text.
"""

import json
from functools import lru_cache
from importlib.resources import files

from ..text import content

LICENSE = "Original NEXUS summary; no source text reproduced. Consult the cited work for the full treatment."
TOOL_NOTES = {
    "weighted_decision_matrix": ["weighted-sum", "satisficing"],
    "constraint_filter": ["satisficing"],
    "pairwise_comparison": ["ahp"],
    "pareto_analysis": ["pareto"],
    "scenario_comparator": ["minimax-regret", "scenario-planning"],
    "regret_matrix": ["minimax-regret"],
    "sensitivity_analyzer": ["sensitivity", "value-of-information"],
    "expected_value_calculator": ["decision-trees"],
    "decision_tree_builder": ["decision-trees"],
    "cost_benefit_calculator": ["sunk-cost"],
    "dependency_graph_builder": ["systems-primer", "leverage-points"],
    "risk_register_builder": ["risk-matrices"],
    "premortem_analyzer": ["premortem", "five-whys"],
    "assumption_tracker": ["confirmation-bias", "value-of-information"],
    "argument_analyzer": ["informal-logic", "causation"],
    "first_principles_analyzer": ["five-whys", "value-of-information"],
    "problem_decomposer": ["issue-trees"],
    "consequence_analyzer": ["systems-primer"],
    "resource_allocation_analyzer": ["sunk-cost", "satisficing"],
    "reversibility_assessor": ["reversibility"],
    "roadmap_generator": ["planning-fallacy"],
    "experiment_designer": ["falsifiability", "controlled-experiments"],
    "specialist_report_reviewer": ["independence", "informal-logic"],
    "cross_agent_report_comparator": ["independence"],
    "devils_advocate": ["confirmation-bias", "premortem"],
}


@lru_cache(maxsize=1)
def notes() -> tuple[dict, ...]:
    return tuple(json.loads(files("nexus").joinpath("knowledge/notes.json").read_text(encoding="utf8")))


def by_id(ids: list[str]) -> list[dict]:
    table = {n["id"]: n for n in notes()}
    return [table[i] for i in dict.fromkeys(ids) if i in table]


def retrieve(query: str, limit: int = 3) -> list[dict]:
    q = content(query)
    scored = []
    for n in notes():
        terms = content(" ".join(n["terms"]) + " " + n["title"])
        score = len(q & terms)
        if score >= 2:
            scored.append((score, n["id"], n))
    return [n for _, _, n in sorted(scored, key=lambda t: (-t[0], t[1]))[:limit]]


def source(n: dict) -> dict:
    s = n["source"]
    return {
        "id": f"kb-{n['id']}",
        "name": f"{s['author']} ({s['year']}). {s['title']}. {s['publisher']}.",
        "date": str(s["year"]),
        "url": s.get("url"),
        "kind": "curated_reference",
        "limitation": f"{LICENSE} Applies when: {n['applies_when']}",
    }
