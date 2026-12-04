"""Curated business reference notes with phrase-match retrieval.

Loaded lazily on first use and cached for the process. Holds only original public
summaries with attribution, never user data. A vector index is unnecessary at this
size; see reports/ARCHITECTURE.md for the upgrade path.
"""

import json
import re
from functools import lru_cache
from importlib.resources import files

CATEGORIES = (
    "Entrepreneurship",
    "Business fundamentals",
    "Marketing",
    "Product management",
    "Market research",
    "Competitive strategy",
    "Customer discovery",
    "Pricing",
    "Operations",
    "Startup methodology",
    "Business analytics",
    "Ethical business practices",
)
REQUIRED = {"id", "category", "terms", "text", "source", "url", "published", "reviewed"}


@lru_cache(maxsize=1)
def index() -> tuple[dict, ...]:
    notes = json.loads(files(__package__).joinpath("notes.json").read_text(encoding="utf8"))
    for note in notes:
        if set(note) != REQUIRED or note["category"] not in CATEGORIES:
            raise ValueError(f"Malformed knowledge note {note.get('id')}.")
    return tuple(notes)


def normalise(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9/]+", " ", text.lower().replace("-", " ")).strip() + " "


def retrieve(query: str, limit: int = 3, categories: tuple[str, ...] = ()) -> list[dict]:
    words = normalise(query)
    ranked = []
    for note in index():
        if categories and note["category"] not in categories:
            continue
        score = 0
        for term in note["terms"]:
            phrase = normalise(term).strip()
            if f" {phrase} " in words or f" {phrase}s " in words:
                score += len(phrase.split()) ** 2
        if score:
            ranked.append((score, note["id"], note))
    ranked.sort(key=lambda row: (-row[0], row[1]))
    return [note for _, _, note in ranked[:limit]]


def source(note: dict) -> dict:
    return {
        "id": "kb-" + note["id"],
        "name": note["source"],
        "url": note["url"],
        "date": note["published"] or note["reviewed"],
        "kind": "curated_reference",
        "limitation": "Original TITAN summary of a public reference. "
        + ("Publication date shown." if note["published"] else "Date shown is the editorial review date.")
        + " Links were recorded from author knowledge and not re-fetched at runtime.",
    }


def evidence(notes: list[dict]) -> dict:
    return {
        "findings": [
            {"text": f"[Supported] {n['text']}", "source_ids": ["kb-" + n["id"]]} for n in notes
        ],
        "sources": [source(n) for n in notes],
        "verification": [
            {
                "check": "curated_reference",
                "status": "passed",
                "detail": "Each reference finding is linked to a reviewed knowledge note with attribution.",
            }
        ]
        if notes
        else [],
    }


def diagnostics() -> dict:
    notes = index()
    by_category = {c: sum(n["category"] == c for n in notes) for c in CATEGORIES}
    return {
        "notes": len(notes),
        "categories": by_category,
        "empty_categories": [c for c, n in by_category.items() if not n],
        "with_url": sum(bool(n["url"]) for n in notes),
        "with_publication_date": sum(bool(n["published"]) for n in notes),
    }
