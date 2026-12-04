"""Small curated index, loaded on first educational request. No user query cache."""

import json
import re
from functools import lru_cache
from importlib.resources import files


@lru_cache(maxsize=1)
def index():
    return json.loads(files(__package__).joinpath("notes.json").read_text(encoding="utf8"))


def retrieve(query, limit=3):
    words = " " + re.sub(r"[^a-z0-9]+", " ", query.lower()).strip() + " "
    ranked = []
    for note in index():
        score = 0
        for term in note["terms"]:
            phrase = term.replace("-", " ")
            if " " + phrase + " " in words:
                score += len(phrase.split()) ** 2
        if score:
            ranked.append((score, note))
    ranked.sort(key=lambda pair: -pair[0])
    return [note for _, note in ranked[:limit]]


def evidence(notes):
    findings, sources = [], []
    for n in notes:
        ref = "kb-" + n["id"]
        findings.append({"text": n["text"], "source_ids": [ref]})
        sources.append(
            {
                "id": ref,
                "name": n["source"],
                "url": n["url"],
                "date": n["published"] or n["reviewed"],
                "kind": "curated_reference",
                "limitation": "Conceptual reference. "
                + (
                    "Publication date shown."
                    if n["published"]
                    else "Date shown is the editorial review date."
                ),
            }
        )
    return {
        "findings": findings,
        "sources": sources,
        "verification": [
            {
                "check": "curated_reference",
                "status": "passed",
                "detail": "Each finding is linked to a reviewed educational note.",
            }
        ],
    }


def covers_question(question, notes):
    """Check that a definition request contains only covered topics and generic framing."""
    words = " " + re.sub(r"[^a-z0-9]+", " ", question.lower()).strip() + " "
    terms = sorted({t.replace("-", " ") for n in notes for t in n["terms"]}, key=len, reverse=True)
    for term in terms:
        words = words.replace(" " + term + " ", " ")
    framing = set(
        (
            "a an the of and or between from to for what which how why when does do is are "
            "explain define definitions definition describe meaning means tell me please teach "
            "about difference differences differ compare contrast versus vs in simple terms can i you we "
            "business company financial accounting finance economics basic basics example "
            "with it its work works calculated calculate net gross at look understand"
        ).split()
    )
    return not (set(words.split()) - framing)
