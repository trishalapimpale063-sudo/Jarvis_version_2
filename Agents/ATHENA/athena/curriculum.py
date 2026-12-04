"""Versioned records with provenance. Caller-provided mappings retain their origin."""

import json
from importlib.resources import files
from functools import lru_cache

from .output import answer, source


@lru_cache(maxsize=1)
def builtin():
    return json.loads(files("athena").joinpath("curriculum.json").read_text("utf8"))


def lookup(curriculum, year, topic, extra=()):
    matches = []
    sources = {}
    terms = set(topic.casefold().replace("-", " ").split())
    for record in [*builtin(), *extra]:
        if record["curriculum"].casefold() != curriculum.casefold() or record["year"] != year:
            continue
        text = " ".join([record["topic"], record["subject"], record.get("subtopic", "")]).lower()
        if not all(term in text for term in terms):
            continue
        item = dict(record)
        matches.append(item)
        ident = item["source_id"]
        sources[ident] = source(
            ident,
            item["source_name"],
            item["kind"],
            item.get("url"),
            item.get("publication_date"),
            limitation=item.get("license", "Source rights remain with the publisher."),
        )
        if len(matches) >= 30:
            break
    return answer(
        f"{len(matches)} sourced curriculum entries.",
        data={"entries": matches, "curriculum": curriculum, "year": year},
        sources=list(sources.values()),
        limitations=[]
        if matches
        else ["Supply a dated authorized curriculum record for this topic and year."],
    )


def imported(blob):
    if len(blob) > 300_000:
        raise ValueError("Curriculum index exceeds 300 KB.")
    rows = json.loads(blob)
    if not isinstance(rows, list) or len(rows) > 300:
        raise ValueError("Supply at most 300 curriculum metadata rows.")
    out = []
    for i, row in enumerate(rows):
        if not isinstance(row, dict) or type(row.get("year")) is not int:
            raise ValueError("A curriculum row needs its year.")
        keys = ("curriculum", "subject", "topic", "source_name", "edition", "locator")
        if any(not isinstance(row.get(k), str) or not 0 < len(row[k]) <= 240 for k in keys):
            raise ValueError("A curriculum row is missing its bibliographic fields.")
        clean = {k: row[k] for k in keys}
        for k in (
            "publication_date",
            "chapter",
            "unit",
            "subtopic",
            "learning_objective",
            "difficulty",
            "license",
            "url",
        ):
            if row.get(k) is not None:
                if not isinstance(row[k], str) or len(row[k]) > 500:
                    raise ValueError("Invalid curriculum metadata.")
                if k == "url" and not row[k].startswith("https://"):
                    raise ValueError("Use an HTTPS source locator.")
                clean[k] = row[k]
        for k in ("prerequisites", "formulas", "question_categories"):
            if k in row:
                if (
                    not isinstance(row[k], list)
                    or len(row[k]) > 20
                    or not all(isinstance(s, str) and len(s) < 200 for s in row[k])
                ):
                    raise ValueError("Invalid topic mapping.")
                clean[k] = row[k]
        clean.update(year=row["year"], kind="user_supplied_mapping", source_id=f"import-{i}")
        out.append(clean)
    return out
