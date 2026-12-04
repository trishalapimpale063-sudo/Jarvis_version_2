"""Lightweight quantitative knowledge base: original QUANTUM summaries with bibliographic sources.

Retrieval is lexical (term and title overlap); 27 notes need no embedding model. Summaries
are written for QUANTUM and do not reproduce source text. For current research, JARVIS
should ask ORACLE.
"""

import json
import re
from functools import lru_cache
from importlib.resources import files

LICENSE = "Original QUANTUM summary; no source text reproduced. Consult the cited work for the full treatment."
STOP = {"the", "a", "an", "of", "and", "or", "to", "in", "is", "for", "on", "with", "what", "how", "does", "do", "my", "this", "that", "are", "be", "it", "by", "should", "i", "we"}
TOOL_NOTES = {
    "descriptive_statistics": ["eda"],
    "correlation_calculator": ["causation"],
    "hypothesis_test": ["p-values", "effect-sizes", "multiple-comparisons"],
    "statistical_test_selector": ["p-values", "power"],
    "regression_analyzer": ["regression-diagnostics", "causation"],
    "data_quality_auditor": ["robust-outliers"],
    "feature_analyzer": ["leakage", "permutation-importance"],
    "model_trainer": ["cross-validation", "one-se-rule", "leakage", "scikit-learn"],
    "model_evaluator": ["imbalanced-metrics", "calibration", "cross-validation"],
    "forecasting_analyzer": ["forecast-evaluation"],
    "anomaly_detector": ["robust-outliers", "isolation-forest"],
    "clustering_analyzer": ["eda"],
    "experiment_designer": ["ab-testing", "power", "causation"],
    "ai_benchmark_runner": ["llm-evaluation", "comparing-classifiers", "wilson"],
    "specialist_evaluation_runner": ["llm-evaluation"],
    "multi_agent_experiment_analyzer": ["comparing-classifiers", "ab-testing"],
    "drift_detector": ["drift"],
    "model_registry": ["model-cards", "ml-debt"],
}


@lru_cache(maxsize=1)
def notes() -> tuple[dict, ...]:
    return tuple(json.loads(files("quantum").joinpath("knowledge/notes.json").read_text(encoding="utf8")))


def _terms(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z][a-z0-9/-]+", text.lower()) if w not in STOP}


def by_id(ids: list[str]) -> list[dict]:
    table = {n["id"]: n for n in notes()}
    return [table[i] for i in dict.fromkeys(ids) if i in table]


def retrieve(query: str, limit: int = 4) -> list[dict]:
    q = query.lower()
    words = _terms(q)
    scored = []
    for n in notes():
        phrase = sum(3 for t in n["terms"] if t.lower() in q)
        overlap = len(words & _terms(" ".join(n["terms"]) + " " + n["title"]))
        if phrase + overlap >= 2:
            scored.append((phrase + overlap, n["id"], n))
    scored.sort(key=lambda s: (-s[0], s[1]))
    return [n for _, _, n in scored[:limit]]


def source(n: dict) -> dict:
    s = n["source"]
    return {"id": f"kb-{n['id']}", "name": f"{s['author']} ({s['year']}). {s['title']}. {s['publisher']}.", "date": str(s["year"]), "url": s.get("url"),
            "kind": "curated_reference", "limitation": f"{LICENSE} Applies when: {n['applies_when']}"}
