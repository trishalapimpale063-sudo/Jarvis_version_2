"""Provider contracts. Search discovery alone cannot substantiate a factual verdict."""

import asyncio
import json
import re
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlencode, urlsplit

from .documents import PageParser
from .network import fetch, NetworkError
from .records import Source, Passage, iso, terms


@dataclass(frozen=True)
class Filters:
    domains: tuple = ()
    since: str | None = None
    until: str | None = None
    language: str = ""

    def admits(self, s):
        host = urlsplit(s.uri).hostname
        return (
            (
                not self.domains
                or any(host == d or host.endswith("." + d) for d in self.domains)
            )
            and (not self.since or bool(s.published and s.published >= self.since))
            and (not self.until or bool(s.published and s.published <= self.until))
            and (
                not self.language
                or s.language.lower().split("-")[0]
                == self.language.lower().split("-")[0]
            )
        )


class Provider(Protocol):
    name: str
    capabilities: tuple

    async def search(
        self, query: str, limit: int, filters: Filters
    ) -> list[Source]: ...
    async def health(self) -> str: ...


def failure_status(exc):
    code = getattr(exc, "status", None)
    return {
        401: "AUTHENTICATION_REQUIRED",
        403: "AUTHENTICATION_REQUIRED",
        429: "RATE_LIMITED",
    }.get(code, "UNAVAILABLE")


class Crossref:
    name = "crossref"
    capabilities = (
        "bibliographic_search",
        "publication_date",
        "abstract_when_deposited",
    )

    def __init__(self):
        self.lock = asyncio.Lock()
        self.next_call = 0.0

    async def search(self, query, limit, filters):
        params = {"query.bibliographic": query, "rows": min(10, limit)}
        restrictions = []
        for value, name in [
            (filters.since, "from-pub-date"),
            (filters.until, "until-pub-date"),
        ]:
            if value:
                restrictions.append(f"{name}:{value}")
        if restrictions:
            params["filter"] = ",".join(restrictions)
        async with self.lock:
            clock = asyncio.get_running_loop().time
            await asyncio.sleep(max(0, self.next_call - clock()))
            self.next_call = clock() + 1.1
            resp, suffix = await fetch(
                "https://api.crossref.org/works?" + urlencode(params),
                domains=("api.crossref.org",),
                public_api=True,
            )
            if suffix != ".json":
                raise NetworkError("Crossref did not return JSON.")
            rate = resp.headers.get("x-rate-limit-limit", "")
            interval = resp.headers.get("x-rate-limit-interval", "")
            if rate.isdecimal() and int(rate) > 0 and re.fullmatch(r"\d+s", interval):
                self.next_call = max(
                    self.next_call, clock() + int(interval[:-1]) / int(rate)
                )
        return self.normalize(json.loads(resp.body)["message"]["items"], limit)

    @classmethod
    def normalize(cls, items, limit):
        results = []
        for item in items[:limit]:
            doi = item.get("DOI", "")
            titles = item.get("title", [])
            if not re.fullmatch(r"10\.\d{4,9}/[^\s?#]+", doi) or not titles:
                continue
            abstract = item.get("abstract") or ""
            parser = PageParser()
            parser.feed(abstract)
            parser.close()
            parser.flush()
            abstract = " ".join(p.text for p in parser.rows)[:12000]
            ds = (item.get("published") or {}).get("date-parts", [[]])[0]
            date_value = "-".join(str(v).zfill(2) for v in ds)
            author = [
                f"{a.get('given', '')} {a.get('family', '')}".strip()
                for a in item.get("author", [])[:12]
            ]
            results.append(
                Source(
                    "https://doi.org/" + doi,
                    titles[0],
                    [Passage("deposited abstract", abstract)] if abstract else [],
                    cls.name,
                    "abstract" if abstract else "metadata",
                    item.get("publisher", ""),
                    item.get("type", "scholarly_record"),
                    iso(date_value),
                    language=item.get("language", ""),
                    metadata={
                        "doi": doi,
                        "authors": author,
                        "publication_date_as_deposited": date_value,
                        "updates": item.get("update-to", [])[:8],
                        "references": [
                            r["DOI"]
                            for r in item.get("reference", [])[:40]
                            if "DOI" in r
                        ],
                        "peer_review": "unverified",
                        "license": [v.get("URL") for v in item.get("license", [])[:4]],
                    },
                )
            )
        return results

    async def health(self):
        try:
            await self.search("information retrieval", 1, Filters())
            return "AVAILABLE"
        except Exception as exc:
            return failure_status(exc)


class LookupProvider:
    """Wrap a host-supplied read-only async lookup returning public discovery records."""

    name = "jarvis_lookup"
    capabilities = ("search",)

    def __init__(self, lookup):
        self.lookup = lookup

    async def search(self, query, limit, filters):
        rows = await self.lookup(query)
        sources = []
        for row in rows[:limit]:
            source = Source(
                row["url"],
                row["title"],
                [Passage("search snippet", row.get("snippet", "")[:1200])],
                self.name,
                "snippet",
                row.get("organization", ""),
                "discovery",
                row.get("published"),
                language=row.get("language", ""),
            )
            sources.append(source)
        return sources

    async def health(self):
        return "UNAVAILABLE"  # Arbitrary host callbacks do not expose a probe.


class MockProvider:
    name = "fixture"
    capabilities = ("fixture_search",)

    def __init__(self, sources=None):
        self.sources = sample_sources() if sources is None else sources

    async def search(self, query, limit, filters):
        keys = set(terms(query))

        def score(s):
            return len(
                keys.intersection(
                    terms(s.title + " " + " ".join(p.text for p in s.passages))
                )
            )

        return [
            s
            for s in sorted(self.sources, key=score, reverse=True)
            if score(s) and filters.admits(s)
        ][:limit]

    async def health(self):
        return "MOCK_ONLY"


def sample_sources():
    return [
        Source(
            "https://release.example/orchid",
            "Synthetic Orchid release bulletin",
            [
                Passage("Availability", "Orchid supports offline indexing."),
                Passage(
                    "Schedule",
                    "Orchid was announced on 2026-01-04. Orchid became available on 2026-02-10.",
                ),
            ],
            "fixture",
            organization="Fixture release team",
            category="release_notes",
            published="2026-02-12",
            event="2026-01-04",
            effective="2026-02-10",
            origin="fixture-release",
            language="en",
        ),
        Source(
            "https://lab.example/orchid",
            "Synthetic Orchid field trial",
            [
                Passage(
                    "Abstract",
                    "In an observational study of 42 participants, Orchid use was associated with shorter lookup times. The sample was small and lacked random assignment.",
                )
            ],
            "fixture",
            "abstract",
            "Fixture lab",
            "preprint",
            "2026-02-15",
            language="en",
            origin="fixture-lab",
        ),
    ]
