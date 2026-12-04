"""Evidence identities and bounded lexical retrieval."""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field, asdict
from datetime import date, datetime, timezone
from urllib.parse import urlsplit, urlunsplit


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def iso(value):
    try:
        return date.fromisoformat(str(value)[:10]).isoformat()
    except ValueError:
        return None


def canonical(uri):
    if (
        not isinstance(uri, str)
        or not 0 < len(uri) <= 2048
        or any(ord(c) <= 32 for c in uri)
    ):
        raise ValueError("Invalid source identifier.")
    parts = urlsplit(uri)
    if (
        parts.scheme == "doc"
        and parts.netloc == "approved"
        and parts.path
        and not parts.query
    ):
        return urlunsplit(("doc", "approved", parts.path, "", ""))
    if (
        parts.scheme not in ("http", "https")
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or "\\" in uri
    ):
        raise ValueError("Expected a public HTTP(S) source.")
    host = parts.hostname.encode("idna").decode().lower().rstrip(".")
    host = f"[{host}]" if ":" in host else host
    if parts.port and parts.port != (443 if parts.scheme == "https" else 80):
        host += f":{parts.port}"
    return urlunsplit((parts.scheme, host, parts.path or "/", parts.query, ""))


STOP = set(
    "a an and are as at be by can compare compare the these those did do does for from how in into is it of on or research study studies that their this to was were what when which who why with would papers documents please verify evidence about whether report findings".split()
)


def terms(text):
    return [
        w for w in re.findall(r"[\w]+(?:[-.][\w]+)*", text.casefold()) if w not in STOP
    ]


def index_terms(text):
    """Add shared English inflections for retrieval while preserving verbatim evidence."""
    for word in terms(text):
        yield word
        if len(word) > 5 and word.endswith("ing"):
            yield word[:-3]
        elif word.endswith(("xes", "ches", "shes", "sses")):
            yield word[:-2]


@dataclass(frozen=True)
class Passage:
    location: str
    text: str


@dataclass
class Source:
    uri: str
    title: str
    passages: list[Passage]
    provider: str
    access: str = "full_text"
    organization: str = ""
    category: str = "supplied_document"
    published: str | None = None
    event: str | None = None
    effective: str | None = None
    retrieved: str = field(default_factory=now)
    language: str = ""
    origin: str = ""
    metadata: dict = field(default_factory=dict)

    def __post_init__(self):
        self.uri = canonical(self.uri)
        if self.access not in {"full_text", "abstract", "snippet", "metadata"}:
            raise ValueError("Unknown access level.")
        if any(
            not isinstance(v, str) or len(v) > 240
            for v in (
                self.category,
                self.provider,
                self.organization,
                self.origin,
                self.language,
            )
        ):
            raise ValueError("Invalid source identity or category.")
        if (
            not isinstance(self.metadata, dict)
            or len(json.dumps(self.metadata, allow_nan=False)) > 60000
        ):
            raise ValueError("Invalid source metadata.")
        issues = self.metadata.get("issues", [])
        if not isinstance(issues, list) or any(
            not isinstance(v, str) or len(v) > 300 for v in issues
        ):
            raise ValueError("Invalid source limitations.")
        if not isinstance(self.passages, list) or any(
            not isinstance(p, Passage)
            or not isinstance(p.text, str)
            or not isinstance(p.location, str)
            or len(p.location) > 1600
            for p in self.passages
        ):
            raise ValueError("Invalid source passages.")
        if not self.title or not isinstance(self.title, str) or len(self.title) > 2048:
            raise ValueError("Invalid source title.")
        if (
            len(self.passages) > 2048
            or sum(len(p.text) for p in self.passages) > 1_000_000
        ):
            raise ValueError("Source exceeds the passage budget.")
        self.published, self.event, self.effective = map(
            iso, (self.published, self.event, self.effective)
        )

    @property
    def id(self):
        return "s-" + digest(self.uri)[:20]

    @property
    def content_hash(self):
        return digest(
            " ".join(" ".join(p.text.casefold().split()) for p in self.passages)
        )

    def export(self):
        return {"id": self.id, **asdict(self)}


@dataclass(frozen=True)
class Evidence:
    source_id: str
    location: str
    text: str

    @property
    def id(self):
        return "e-" + digest("\n".join((self.source_id, self.location, self.text)))[:20]


def sentences(text):
    for line in text.splitlines():
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(])", line.strip()):
            if s and len(s) <= 1600:
                yield s


class Index:
    """Task-local inverted index. Adding a new version replaces prior passages."""

    def __init__(self):
        self.sources = {}
        self.rows = {}
        self.postings = {}
        self.hashes = {}

    def add(self, source):
        prior = self.sources.get(source.id)
        fingerprint = source.content_hash
        if source.passages and self.hashes.get(fingerprint) not in (None, source.id):
            return False
        if prior:
            priority = {"metadata": 0, "snippet": 1, "abstract": 2, "full_text": 3}
            if priority[source.access] < priority[prior.access] or (
                priority[source.access] == priority[prior.access] and prior == source
            ):
                return False
            self.hashes.pop(prior.content_hash, None)
            for key in [k for k in self.rows if self.rows[k][0].source_id == source.id]:
                _, counts = self.rows.pop(key)
                for token in counts:
                    self.postings[token].discard(key)
        self.sources[source.id] = source
        if source.passages:
            self.hashes[fingerprint] = source.id
        for p in source.passages:
            for s in sentences(p.text):
                row = Evidence(source.id, p.location, s)
                key = row.id
                counts = Counter(index_terms(s))
                self.rows[key] = row, counts
                for word in counts:
                    self.postings.setdefault(word, set()).add(key)
        return True

    def search(self, query, limit=12):
        scores = Counter()
        for token in set(index_terms(query)):
            hits = self.postings.get(token, ())
            weight = math.log(1 + (len(self.rows) + 1) / (len(hits) + 1))
            for key in hits:
                scores[key] += weight * min(self.rows[key][1][token], 2)
        ordered = sorted(scores, key=lambda k: (-scores[k], k))
        return [self.rows[k][0] for k in ordered[:limit]]


def cite(index, row):
    audited = index.rows.get(row.id)
    return bool(audited and audited[0] == row and row.source_id in index.sources)
