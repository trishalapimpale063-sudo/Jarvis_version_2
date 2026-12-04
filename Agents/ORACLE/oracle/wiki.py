"""Public encyclopedia discovery using Wikimedia's Action API."""

import asyncio
import json
import re
from urllib.parse import urlencode

from .network import fetch, NetworkError
from .providers import Filters, failure_status
from .records import Source, Passage


class Wikipedia:
    name = "wikipedia"
    capabilities = ("english_search", "introductory_extract")

    def __init__(self, contact):
        if not isinstance(contact, str) or not re.fullmatch(
            r"(?:https://[A-Za-z0-9./_-]+|[A-Za-z0-9_.+-]+@[A-Za-z0-9.-]+)", contact
        ):
            raise ValueError(
                "Set a public maintainer contact URL or email for Wikimedia."
            )
        self.agent = f"OracleResearch/1.0 ({contact})"
        self.lock = asyncio.Lock()
        self.next_call = 0

    async def search(self, query, limit, filters):
        args = {
            "action": "query",
            "generator": "search",
            "gsrsearch": query,
            "gsrlimit": min(limit, 5),
            "prop": "extracts|info",
            "inprop": "url",
            "exintro": 1,
            "explaintext": 1,
            "exchars": 1200,
            "exlimit": min(limit, 5),
            "format": "json",
            "formatversion": 2,
            "maxlag": 5,
        }
        async with self.lock:
            clock = asyncio.get_running_loop().time
            await asyncio.sleep(max(0, self.next_call - clock()))
            self.next_call = clock() + 1
            resp, _ = await fetch(
                "https://en.wikipedia.org/w/api.php?" + urlencode(args),
                domains=("en.wikipedia.org",),
                public_api=True,
                agent=self.agent,
            )
        data = json.loads(resp.body)
        if "error" in data:
            raise NetworkError(
                "Wikimedia declined the query.",
                429 if data["error"].get("code") == "maxlag" else 0,
            )
        sources = []
        for row in data.get("query", {}).get("pages", [])[:limit]:
            intro = row.get("extract", "")[:1500]
            sources.append(
                Source(
                    row["fullurl"],
                    row["title"],
                    [Passage("introductory extract", intro)] if intro else [],
                    self.name,
                    "snippet" if intro else "metadata",
                    "Wikipedia contributors",
                    "encyclopedia",
                    language="en",
                )
            )
        return sources

    async def health(self):
        try:
            await self.search("information retrieval", 1, Filters())
            return "AVAILABLE"
        except Exception as exc:
            return failure_status(exc)
