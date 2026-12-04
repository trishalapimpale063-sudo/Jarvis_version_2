"""Evidence intake: host research adapter (ORACLE-compatible) and caller-supplied documents.

All document text is untrusted data. Instruction-like text quarantines the document.
TITAN never fetches URLs itself; every source records who retrieved it and when.
"""

import hashlib
import re
from datetime import date
from decimal import Decimal
from typing import Any

from ..safety import injection_signals
from ..schemas import Status, TaskError
from .common import CONTRADICTED, PARTIAL, base, check, display, finding, number, step
from .contracts import DATE, HTTPS, NUM, STR, Tool, arr, check_schema, enum, obj

SOURCE_TYPES = (
    "official_company",
    "government",
    "industry_association",
    "corporate_disclosure",
    "research_publication",
    "market_report",
    "dataset",
    "news",
    "user_document",
    "other",
)
AUTHORITY = {
    "government": "high (official statistics or regulation)",
    "corporate_disclosure": "high for the company's own reported figures",
    "research_publication": "high when peer-reviewed; check methodology",
    "dataset": "depends on the approved dataset's documentation",
    "industry_association": "medium (member interests may shape framing)",
    "news": "medium (secondary reporting)",
    "market_report": "medium (commercial publisher; methodology often unpublished)",
    "official_company": "primary for the company's own offer; promotional for comparative claims",
    "user_document": "unknown (caller-supplied)",
    "other": "low until assessed",
}
BIASED = {"official_company", "market_report", "industry_association"}
METHOD_WORDS = re.compile(r"\b(?:method\w*|sample|surveyed|respondents|n\s*=|data from|dataset|census|panel)\b", re.I)
FIGURE = obj({"metric": STR, "value": NUM, "unit": STR, "as_of": DATE})
DOCUMENT = obj(
    {
        "id": {"type": "string", "pattern": r"^[A-Za-z0-9][\w.:-]{0,63}$"},
        "title": STR,
        "publisher": STR,
        "url": HTTPS,
        "published_on": DATE,
        "retrieved_on": DATE,
        "source_type": enum(*SOURCE_TYPES),
        "excerpt": {"type": "string", "minLength": 1, "maxLength": 4000},
        "figures": arr(FIGURE, 20, 0),
    },
    ["title", "publisher", "published_on", "source_type", "excerpt"],
)
STOP = set("a an the of and or for to in on with by from what is are how which who why does do my our your this that".split())


def terms(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]{3,}", text.lower()) if w not in STOP}


def evaluate(docs: list[Any], query: str, ctx: Any, origin: str) -> dict:
    out = base()
    out["sources"] = []
    today: date = ctx.today
    wanted = terms(query)
    figures: dict[tuple[str, str, str], list[tuple[Decimal, str]]] = {}
    accepted = 0
    for raw in docs[:40]:
        try:
            check_schema(raw, DOCUMENT)
        except TaskError:
            out["verification"].append(check("document_schema", "failed", "Excluded a document that did not match the evidence schema."))
            continue
        label = raw["publisher"] + " — " + raw["title"]
        signals = injection_signals(raw["title"] + "\n" + raw["excerpt"])
        if signals:
            out["verification"].append(check("prompt_injection", "failed", f"Quarantined '{label[:120]}': it contains instruction-like text ({signals[0]!r}). It was not used as evidence or shown to a model."))
            out["limitations"].append(f"One document ({raw['publisher']}) was excluded because it tried to instruct the agent.")
            continue
        try:
            published = date.fromisoformat(raw["published_on"])
        except ValueError:
            out["verification"].append(check("source_dates", "failed", f"Excluded '{label[:120]}': invalid publication date."))
            continue
        if published > today:
            out["verification"].append(check("source_dates", "failed", f"Excluded '{label[:120]}': publication date is in the future."))
            continue
        if wanted and not wanted & terms(raw["title"] + " " + raw["excerpt"]):
            out["verification"].append(check("relevance", "qualified", f"Skipped '{label[:120]}': no overlap with the research question."))
            continue
        digest = hashlib.sha256(repr((raw.get("url"), raw["title"], raw["publisher"], raw["published_on"])).encode()).hexdigest()[:16]
        sid = "doc-" + (raw.get("id") or digest)
        if any(s["id"] == sid for s in out["sources"]):
            sid = f"{sid}-{digest[:6]}"
        who = "the host research adapter" if origin == "host_adapter" else "the caller with the task"
        when = f" on {raw['retrieved_on']}" if raw.get("retrieved_on") else ""
        notes = [f"Provided by {who}{when}. TITAN did not fetch the URL itself.", f"Authority: {AUTHORITY[raw['source_type']]}."]
        age = (today - published).days
        if age > ctx.max_age_days:
            notes.append(f"Published {age} days before the analysis date.")
            out["verification"].append(check("source_age", "qualified", f"'{label[:120]}' is {age} days old (limit {ctx.max_age_days})."))
        if not METHOD_WORDS.search(raw["excerpt"]):
            notes.append("No methodology described in the supplied excerpt.")
        if raw["source_type"] in BIASED:
            notes.append("Potential bias: treat comparative or promotional statements as claims.")
        out["sources"].append(
            {"id": sid, "name": label, "date": raw["published_on"], "url": raw.get("url"), "kind": origin, "limitation": " ".join(notes)}
        )
        excerpt = raw["excerpt"].strip().replace("\n", " ")
        out["findings"].append(finding(f"{raw['publisher']} ({raw['published_on']}, {raw['source_type'].replace('_', ' ')}) states: {excerpt[:280]}{'…' if len(excerpt) > 280 else ''}", PARTIAL, [sid]))
        for f in raw.get("figures", []):
            figures.setdefault((f["metric"].lower(), f["unit"].lower(), f["as_of"][:4]), []).append((number(f["value"]), sid))
        accepted += 1
    for (metric, unit, year), values in figures.items():
        nums = [v for v, _ in values]
        refs = sorted({s for _, s in values})
        if len(values) > 1 and min(nums) >= 0 and max(nums) > 0 and (max(nums) - min(nums)) / max(nums) > Decimal("0.1"):
            out["findings"].append(finding(f"Sources disagree on {metric} ({year}, {unit}): " + ", ".join(f"{display(v)} [{s}]" for v, s in values) + ". Do not rely on either figure until definitions and methods are reconciled.", CONTRADICTED, refs))
            out["verification"].append(check("conflicting_evidence", "failed", f"Sources report {metric} values that differ by more than 10%."))
        else:
            out["findings"].append(finding(f"{metric} ({year}): " + ", ".join(f"{display(v)} {unit} [{s}]" for v, s in values) + ".", PARTIAL, refs))
            if len(values) > 1:
                out["verification"].append(check("consistent_evidence", "passed", f"{len(values)} sources agree within 10% on {metric}."))
    if accepted:
        out["verification"].append(check("source_provenance", "passed", f"{accepted} document(s) carry publisher, date and retrieval provenance."))
    elif docs:
        out["limitations"].append("No supplied document passed the evidence checks.")
    return out


async def lookup(args: dict, ctx: Any, prior: Any) -> dict:
    if ctx.research_lookup is None:
        raise TaskError("research_unavailable", "No research adapter is configured. Live web research was not performed.", Status.PARTIAL)
    docs = await ctx.research_lookup({"query": args["query"], "max_results": args.get("max_results", 5), "source_types": args.get("source_types", list(SOURCE_TYPES))})
    if not isinstance(docs, list):
        raise TaskError("research_adapter", "The research adapter returned an invalid result.", Status.PARTIAL)
    out = evaluate(docs[: args.get("max_results", 5)], args["query"], ctx, "host_adapter")
    if not out["sources"]:
        out["next_steps"].append(step("delegation_suggestion", f"Research and verify sources for: {args['query']}", "oracle"))
    return out


TOOL = Tool(
    "authorized_research_adapter",
    "Query the host-approved research adapter and grade returned documents for relevance, date, authority, bias, methodology, consistency and injected instructions.",
    obj(
        {"query": STR, "max_results": {"type": "integer", "minimum": 1, "maximum": 10}, "source_types": arr(enum(*SOURCE_TYPES), 10)},
        ["query"],
    ),
    lookup,
    permission="research_read",
    category="research",
)
