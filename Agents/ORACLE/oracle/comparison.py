"""Criteria and entity coverage derived from the actual passages."""

import re

from .records import terms
from .verification import topic_rows


FACETS = {
    "capabilities": {
        "supports",
        "includes",
        "provides",
        "capability",
        "feature",
        "features",
        "available",
    },
    "performance": {
        "latency",
        "throughput",
        "benchmark",
        "speed",
        "time",
        "times",
        "runtime",
        "duration",
    },
    "cost": {"cost", "price", "pricing", "paid", "free", "fee"},
    "limitations": {
        "limited",
        "limitations",
        "lacked",
        "small",
        "bias",
        "requires",
        "restricted",
        "only",
    },
    "methodology": {
        "randomized",
        "randomised",
        "observational",
        "trial",
        "cohort",
        "controls",
        "participants",
    },
    "availability": {"released", "available", "preview", "announced", "availability"},
}


def entities(question, supplied):
    if supplied:
        return supplied
    m = re.search(
        r"\bcompare\s+(.+?)\s+(?:and|with|to)\s+(.+)|^(.+?)\s+(?:versus|vs\.?)\s+(.+)",
        question,
        re.I,
    )
    if not m:
        return []
    left, right = (m[1], m[2]) if m[1] else (m[3], m[4])
    right = re.split(r"\s+(?:on|by|in terms of|for)\s+", right, maxsplit=1, flags=re.I)[
        0
    ]
    return [left.strip(" .?")[:100], right.strip(" .?")[:100]]


def compare(index, question, criteria, subjects, today, add):
    rows = []
    for criterion in criteria:
        vocabulary = set(terms(criterion))
        vocabulary.update(FACETS.get(criterion.casefold(), ()))
        query = " ".join([question, criterion, *sorted(vocabulary)])
        pool = topic_rows(index, query, 50, today)
        cells = []
        for subject in subjects or [""]:
            evidence = []
            for row in pool:
                source = index.sources[row.source_id]
                if subject and not re.search(
                    r"(?<!\w)" + re.escape(subject) + r"(?!\w)",
                    source.title + " " + row.text,
                    re.I,
                ):
                    continue
                if vocabulary.intersection(terms(row.text)):
                    evidence.append(add(index, row))
                if len(evidence) >= 4:
                    break
            cells.append(
                {
                    "subject": subject or "examined documents",
                    "evidence_ids": evidence,
                    "coverage": "reported" if evidence else "missing",
                }
            )
        rows.append(
            {
                "criterion": criterion,
                "subjects": cells,
                "evidence_ids": list(
                    dict.fromkeys(e for c in cells for e in c["evidence_ids"])
                ),
            }
        )
    return rows


def branch_coverage(branch, root, evidence):
    terms_root = set(terms(root))
    words = set(terms(branch))
    focus = (
        words - terms_root if branch.startswith(root) and words - terms_root else words
    )
    expanded = focus.copy()
    for word in focus:
        expanded.update(FACETS.get(word, ()))
    ids = [
        e["id"] for e in evidence.values() if expanded.intersection(terms(e["text"]))
    ]
    return {
        "question": branch,
        "relevant_evidence": ids[:8],
        "coverage": "candidate passages" if ids else "unresolved",
    }


def corroborated(evidence, sources):
    from .verification import polar

    groups = {}
    for row in evidence.values():
        groups.setdefault(polar(row["text"]), []).append(row)
    for items in groups.values():
        origins = {sources[e["source_id"]].origin for e in items} - {""}
        if len(origins) > 1:
            yield {
                "text": "[Independently corroborated source claim] " + items[0]["text"],
                "source_ids": list(dict.fromkeys(i["source_id"] for i in items))[:24],
            }
