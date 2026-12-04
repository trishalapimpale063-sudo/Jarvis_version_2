"""Research branches are questions to investigate. They are never evidence."""

import re
from dataclasses import dataclass

from .records import terms


@dataclass(frozen=True)
class Depth:
    branches: int
    searches: int
    documents: int
    excerpts: int


MODES = {
    "quick": Depth(1, 1, 3, 4),
    "standard": Depth(3, 4, 8, 10),
    "deep": Depth(7, 10, 16, 20),
    "verify": Depth(3, 5, 10, 12),
    "academic": Depth(4, 6, 12, 16),
    "documents": Depth(5, 0, 16, 16),
}


def classify(question):
    q = question.casefold()
    if re.match(
        r"^(does|did) .+? (support|include|require|contain|allow|provide)\b", q
    ):
        return "verify"
    if re.search(
        r"\b(verify|fact.check|is it true|is the claim|supports the claim)\b", q
    ):
        return "verify"
    if re.search(
        r"\b(literature review|abstracts?|studies|systematic review|clinical trials?)\b",
        q,
    ):
        return "academic"
    if re.search(
        r"\b(compare|versus|vs\.?|trade.?offs?|differences?|feasib\w*|investigate)\b", q
    ):
        return "standard"
    return "quick"


def specialty(question, mode):
    q = question.casefold()
    if mode == "academic" or re.search(
        r"\b(study|abstract|experimental|research design)\b", q
    ):
        return "academic"
    if re.search(
        r"\b(software|release|model|framework|api|availability|version|hardware|developer)\b",
        q,
    ):
        return "technology"
    if re.search(r"\b(market|business|competitor|product|customer|commercial)\b", q):
        return "business"
    return "general"


def plan(objective, mode, criteria=()):
    scope = specialty(objective, mode)
    pieces = [
        p.strip(" ?")
        for p in re.split(
            r"[?;\n]+|\band (?:also )?(?=how |why |what |when |whether )", objective
        )
        if p.strip(" ?")
    ]
    root = pieces[0]
    queries = pieces[:]
    comparing = bool(
        re.search(r"\b(compare|versus|vs|difference|trade.off)", objective, re.I)
    )
    if comparing:
        entities = re.split(
            r"\s+(?:and|versus|vs\.?|with|to)\s+",
            re.sub(r"^compare\s+", "", root, flags=re.I),
            maxsplit=1,
            flags=re.I,
        )
        if len(entities) == 2:
            queries.extend(entities)
    facets = {
        "academic": [
            "study design controls and sample size",
            "results and limitations",
            "replication and correction",
        ],
        "technology": [
            "official specifications and release notes",
            "availability and deprecations",
            "independent measurements",
        ],
        "business": [
            "competitors and customer needs",
            "pricing and business models",
            "technical feasibility",
            "privacy and regulatory requirements",
            "market evidence",
        ],
        "general": [
            "original evidence and definitions",
            "independent findings and limitations",
        ],
    }[scope]
    if mode == "verify":
        facets = ["primary evidence", "corrections and contrary evidence"]
    if len(terms(objective)) >= 2:
        queries.extend(f"{root} {facet}" for facet in [*criteria, *facets])
    return list(dict.fromkeys(q[:512] for q in queries))[: MODES[mode].branches]
