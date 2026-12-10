"""Validated structured visual documents and local task data."""
from dataclasses import dataclass
import json
from math import isfinite
import re


@dataclass(frozen=True, slots=True)
class Visual:
    kind: str
    title: str
    labels: tuple[str, ...]
    links: tuple[tuple[int, int], ...] = ()
    values: tuple[float, ...] = ()
    explanation: str = ""

    @classmethod
    def parse(cls, raw):
        if not isinstance(raw, str) or len(raw) > 32_000:
            raise ValueError("Use a JSON document no larger than 32,000 characters.")
        raw = re.sub(r"\A```(?:json)?\s*|\s*```\Z", "", raw.strip(), flags=re.I)
        try:
            doc = json.loads(raw)
        except (ValueError, RecursionError) as exc:
            raise ValueError("The visual needs valid JSON.") from exc
        if not isinstance(doc, dict):
            raise ValueError("Use a JSON object.")
        keys = {"kind", "title", "labels", "links", "values", "explanation"}
        if set(doc) - keys:
            raise ValueError("Unsupported field in visual document.")
        kind, title, labels = doc.get("kind"), doc.get("title"), doc.get("labels")
        if kind not in ("flowchart", "map", "chart"):
            raise ValueError("Kind must be flowchart, map, or chart.")
        if not isinstance(title, str) or not title.strip() or len(title) > 100:
            raise ValueError("Give the visual a title of 1–100 characters.")
        limit = 16 if kind == "chart" else 24
        if (not isinstance(labels, list) or not 1 <= len(labels) <= limit or
                any(not isinstance(x, str) or not x.strip() or len(x) > 52 for x in labels)):
            raise ValueError(f"Use 1–{limit} labels, each at most 52 characters.")
        explanation = doc.get("explanation", "")
        if not isinstance(explanation, str) or len(explanation) > 1800:
            raise ValueError("Explanation must be text of at most 1,800 characters.")
        values, links = doc.get("values", []), doc.get("links", [])
        if kind == "chart":
            if (not isinstance(values, list) or len(values) != len(labels) or links or
                    any(type(x) not in (int, float) or not -1e12 <= x <= 1e12 or not isfinite(x) for x in values)):
                raise ValueError("Each label needs one finite number within ±1 trillion. Charts do not use links.")
        else:
            if values or not isinstance(links, list) or len(links) > 48:
                raise ValueError("Diagrams can have up to 48 links and no values.")
            for link in links:
                if (not isinstance(link, list) or len(link) != 2 or
                        any(type(i) is not int or not 0 <= i < len(labels) for i in link) or link[0] == link[1]):
                    raise ValueError("A link needs two different, valid zero-based label indices.")
            if len({tuple(pair) for pair in links}) != len(links):
                raise ValueError("Remove duplicate links.")
        return cls(kind, title.strip(), tuple(labels), tuple(map(tuple, links)), tuple(values), explanation)


_ARROW = re.compile(r"\s*(?:->|=>|→|⇒)\s*")
_ITEMS = re.compile(r"\n|;|,(?!\d{3}(?!\d))")            # a comma inside 1,200 does not split
_PAIR = re.compile(r"(?P<label>[^:=]+?)\s*[:=]\s*(?P<value>[-+]?\d[\d,]*(?:\.\d+)?)\s*%?")
_TITLE = re.compile(r"\s*title\s*[:=]\s*(?P<title>[^\n]+)\n?", re.I)
_CENTRE = re.compile(r"(?P<centre>[^:\n]+):(?P<rest>.+)", re.S)
LOCAL_HINT = ("Type steps such as 'Plan -> Build -> Ship', values such as 'Jan: 4, Feb: 7', "
              "a topic and its parts such as 'Jarvis: voice, memory, agents', or a list of steps.")


def _items(text):
    return [" ".join(part.split()) for part in _ITEMS.split(text) if part.strip()]


def _listed(text, items):
    """Items on separate lines or after semicolons, or short comma-separated ones: "Plan, Build, Ship" is a list,
    "Show the stages of a startup, from idea to IPO" is a sentence for the AI."""
    return "\n" in text or ";" in text or all(len(x.split()) <= 5 for x in items)


def from_text(text):
    """Turn short typed text into a visual document on this PC, without any model (9 Dec 2026).
    Arrows make a flowchart, 'label: number' pairs a chart, 'topic: a, b' a map, and a plain list a flow of steps.
    Raises ValueError with a hint when the text does not fit; the result passes Visual.parse."""
    text = (text or "").strip()
    title = None
    if match := _TITLE.match(text):
        title, text = match["title"].strip(), text[match.end():].strip()
    doc = None
    if _ARROW.search(text):
        labels, links = [], []
        for chain in _items(text):
            steps = _ARROW.split(chain)
            if any(not s.strip() for s in steps):
                raise ValueError("Each arrow needs a step on both sides. " + LOCAL_HINT)
            ids = []
            for step in steps:
                key = step.strip().casefold()
                found = next((i for i, x in enumerate(labels) if x.casefold() == key), None)
                if found is None:
                    labels.append(step.strip())
                    found = len(labels) - 1
                ids.append(found)
            links += [[a, b] for a, b in zip(ids, ids[1:]) if a != b and [a, b] not in links]
        doc = {"kind": "flowchart", "title": title or f"{labels[0]} to {labels[-1]}", "labels": labels, "links": links}
    elif (items := _items(text)) and all(_PAIR.fullmatch(x) for x in items):
        pairs = [_PAIR.fullmatch(x) for x in items]
        doc = {"kind": "chart", "title": title or "Values", "labels": [m["label"].strip() for m in pairs],
               "values": [float(m["value"].replace(",", "")) for m in pairs]}
    elif ((match := _CENTRE.fullmatch(text)) and len(parts := _items(match["rest"])) >= 1
          and _listed(match["rest"], parts)):
        centre = " ".join(match["centre"].split())
        doc = {"kind": "map", "title": title or centre, "labels": [centre, *parts],
               "links": [[0, i] for i in range(1, len(parts) + 1)]}
    elif len(items) >= 2 and _listed(text, items):
        doc = {"kind": "flowchart", "title": title or "Steps", "labels": items,
               "links": [[i, i + 1] for i in range(len(items) - 1)]}
    if doc is None:
        raise ValueError(LOCAL_HINT)
    doc["title"] = doc["title"][:100]
    doc["explanation"] = "Drawn on this PC from your text. No AI was used."
    Visual.parse(json.dumps(doc))
    return doc


EXAMPLE = {'kind': 'flowchart', 'title': 'From request to result',
           'labels': ['Request', 'Plan and permissions', 'Execute and verify', 'Result'],
           'links': [[0, 1], [1, 2], [2, 3]],
           'explanation': 'Jarvis checks permissions before a planned action reaches the tool runtime.'}
