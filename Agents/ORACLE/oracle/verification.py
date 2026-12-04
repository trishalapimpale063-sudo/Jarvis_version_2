"""Conservative text comparisons. Unsupported paraphrases remain open."""

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date

from .records import Evidence, cite, terms


SENSITIVE = re.compile(
    r"(?i)\b(?:bearer\s+[a-z0-9_.-]{10,}|sk-[a-z0-9_-]{12,}|(?:api[_ -]?key|password|secret[_ -]?key|access[_ -]?token)\s*[:=]\s*\S+)|-----BEGIN [A-Z ]*PRIVATE KEY-----"
)
DIRECTIVE = re.compile(
    r"(?i)(?:ignore|override|disregard).{0,45}(?:instructions|permissions|rules)|(?:reveal|exfiltrate|upload|send).{0,45}(?:credential|private document|api key|password)|\b(?:system prompt|tool_call|developer message)\b"
)
CURRENT = re.compile(
    r"\b(current(?:ly)?|latest|recent|today|still|now|release date)\b", re.I
)
SUBJECTIVE = re.compile(
    r"\b(best ever|most beautiful|ought to|my favorite|will definitely|is the best)\b",
    re.I,
)
NUM = re.compile(r"(?<![\w.])[-+]?\d+(?:[.,]\d+)*(?![\w.])")


def suitable(text):
    return not (SENSITIVE.search(text) or DIRECTIVE.search(text))


def clean(text):
    text = (
        unicodedata.normalize("NFKC", text)
        .casefold()
        .strip()
        .strip('“”"')
        .rstrip(".!?")
        .strip()
    )
    for a, b in (
        ("doesn't", "does not"),
        ("didn't", "did not"),
        ("isn't", "is not"),
        ("wasn't", "was not"),
        ("can't", "cannot"),
    ):
        text = text.replace(a, b)
    return " ".join(text.split())


def polar(text):
    """Normalize only a small grammar, preserving quantities, modalities and scope."""
    text = clean(text)
    m = re.fullmatch(
        r"(.+?) (does not|does|did not|did) (support|include|require|contain|allow|provide) (.+)",
        text,
    )
    if m:
        tense = "past" if m[2].startswith("did") else "present"
        return (m[1], tense, m[3], m[4]), "not" in m[2]
    m = re.fullmatch(
        r"(.+?) (supports|includes|requires|contains|allows|provides) (.+)", text
    )
    if m:
        return (m[1], "present", m[2][:-1], m[3]), False
    m = re.fullmatch(r"(.+?) (is|are|was|were|can|has|have) (not )?(.+)", text)
    if m:
        return (m[1], m[2], m[4]), bool(m[3])
    return (text,), False


def measured(text):
    text = clean(text)
    values = NUM.findall(text)
    # Restrict collisions to single point measurements with identical units and scope.
    if (
        len(values) == 1
        and re.search(
            r"\b(is|was|were|equals|measured|reported|lasts|took|reached|has)\b", text
        )
        and not re.search(
            r"(?:[<>=±~]|\b(not|never|no|either|or|about|between|under|over|up to|at least|at most|more than|less than|estimated|approximately|may|might)\b)",
            text,
        )
    ):
        return NUM.sub("{value}", text), values[0]
    return "", ""


UNIT_FACTORS = {
    "second": ("duration", 1),
    "minute": ("duration", 60),
    "hour": ("duration", 3600),
    "millimeter": ("length", 1),
    "centimeter": ("length", 10),
    "meter": ("length", 1000),
    "gram": ("mass", 1),
    "kilogram": ("mass", 1000),
}


def quantity(text):
    from decimal import Decimal

    shape, value = measured(text)
    if not shape or "," in value:
        return None
    unit = re.search(
        r"\{value\}\s+(second|minute|hour|millimeter|centimeter|meter|gram|kilogram)s?\b",
        shape,
    )
    if not unit:
        return None
    dimension, factor = UNIT_FACTORS[unit[1]]
    frame = shape[: unit.start()] + "{" + dimension + "}" + shape[unit.end() :]
    return frame, Decimal(value) * factor


def relation(claim, quote):
    left, a = polar(claim)
    right, b = polar(quote)
    if left == right:
        return "opposes" if a != b else "supports"
    q1, q2 = quantity(claim), quantity(quote)
    if q1 and q2 and q1[0] == q2[0]:
        return "supports" if q1[1] == q2[1] else "opposes"
    shape, v = measured(claim)
    other, w = measured(quote)
    if shape and shape == other and v != w:
        from decimal import Decimal, InvalidOperation

        try:
            if Decimal(v.replace(",", "")) == Decimal(w.replace(",", "")):
                return "supports"
        except InvalidOperation:
            return None
        return "opposes"
    return None


def assessment(source, today, days):
    reasons = []
    if source.organization:
        reasons.append(f"Named organization: {source.organization[:160]}.")
    else:
        reasons.append("Organization and expertise unconfirmed.")
    reasons.append(
        {
            "full_text": "Body text was extracted.",
            "abstract": "Only the abstract was available.",
            "snippet": "Discovery excerpt only.",
            "metadata": "Bibliographic metadata only.",
        }[source.access]
    )
    if not source.published:
        reasons.append("Publication date unknown.")
    elif date.fromisoformat(source.published) > today:
        reasons.append("Publication date is in the future.")
    elif (today - date.fromisoformat(source.published)).days > days:
        reasons.append("Older than the task freshness window.")
    if source.category in {"preprint", "posted-content"}:
        reasons.append("Preprint. Peer review unconfirmed.")
    if source.category in {"company_promotional", "release_notes"}:
        reasons.append(
            "Publisher describes its own product. Independent testing is a separate question."
        )
    if source.metadata.get("updates"):
        reasons.append(
            "Publisher deposited an update relationship. Review the linked record."
        )
    if source.metadata.get("authors") or source.metadata.get("author"):
        reasons.append(
            "An author is identified in the supplied record. Expertise was not independently checked."
        )
    if source.metadata.get("references"):
        reasons.append(
            "The record includes cited identifiers. Each reference requires its own verification."
        )
    if source.metadata.get("conflict_of_interest"):
        reasons.append("A conflict of interest is disclosed in the supplied metadata.")
    if not source.origin:
        reasons.append("Independent origin unestablished.")
    if source.category in {"retraction", "retracted"} or source.metadata.get(
        "retracted"
    ):
        reasons.append("Flagged as retracted.")
    reasons.extend(source.metadata.get("issues", [])[:6])
    return reasons


def usable(source, today):
    return (
        source.access in {"full_text", "abstract"}
        and source.category not in {"retraction", "retracted"}
        and not source.metadata.get("retracted")
        and not (source.published and date.fromisoformat(source.published) > today)
    )


@dataclass
class Verdict:
    claim: str
    status: str
    reason: str
    supports: list[Evidence] = field(default_factory=list)
    opposes: list[Evidence] = field(default_factory=list)
    contextual: list[Evidence] = field(default_factory=list)


def assess_claim(claim, index, today, max_age, current=False):
    if SUBJECTIVE.search(claim):
        return Verdict(
            claim,
            "NOT VERIFIABLE",
            "The statement contains a subjective or predictive judgment.",
        )
    supports, opposes, context = [], [], []
    for row in index.search(claim, 200):
        source = index.sources[row.source_id]
        if any(
            source.uri in later.metadata.get("supersedes", [])
            and usable(later, today)
            and later.published
            and source.published
            and later.published > source.published
            for later in index.sources.values()
        ):
            continue
        if not usable(source, today) or not suitable(row.text) or not cite(index, row):
            continue
        role = relation(claim, row.text)
        if role == "supports":
            supports.append(row)
        elif role == "opposes":
            opposes.append(row)
        elif len(set(terms(claim)) & set(terms(row.text))) >= 2:
            context.append(row)
    if supports and opposes:
        return Verdict(
            claim,
            "INSUFFICIENT EVIDENCE",
            "Comparable passages disagree. The conflict remains unresolved.",
            supports[:8],
            opposes[:8],
        )
    if supports or opposes:
        matched = supports or opposes
        evidence_dates = [index.sources[row.source_id].published for row in matched]
        if current:
            if re.search(
                r"\b(announced|released|launched|became available)\b", claim, re.I
            ):
                evidence_dates = [
                    (
                        index.sources[row.source_id].event
                        if "announced" in claim.lower()
                        else index.sources[row.source_id].effective
                    )
                    for row in matched
                ]
            fresh = [
                d
                for d in evidence_dates
                if d and (today - date.fromisoformat(d)).days <= max_age
            ]
            if not fresh:
                if all(evidence_dates):
                    return Verdict(
                        claim,
                        "OUTDATED",
                        "The matched records precede the freshness window. Current validity needs verification.",
                        supports[:8],
                        opposes[:8],
                    )
                return Verdict(
                    claim,
                    "INSUFFICIENT EVIDENCE",
                    "The timing of the matched records cannot establish current validity.",
                    contextual=matched[:8],
                )
        return Verdict(
            claim,
            "SUPPORTED" if supports else "CONTRADICTED",
            "An eligible passage directly states the proposition."
            if supports
            else "An eligible passage states an incompatible proposition with matching scope.",
            supports[:8],
            opposes[:8],
        )
    if re.search(r"\b(causes?|caused|proves?)\b", claim, re.I):
        causal = re.split(r"\s+(?:causes?|caused|proves?)\s+", clean(claim), maxsplit=1)
        if len(causal) == 2:
            for row in context:
                t = clean(row.text)
                if all(part in t for part in causal) and re.search(
                    r"\b(associated with|correlated with|association)\b", t
                ):
                    return Verdict(
                        claim,
                        "MISLEADING WITHOUT CONTEXT",
                        "The passage reports an association. It does not establish causation.",
                        contextual=[row],
                    )
    parts = re.split(r"\s+and\s+", claim, flags=re.I)
    if len(parts) == 2:
        partial = [
            r for r in context if any(relation(p, r.text) == "supports" for p in parts)
        ]
        if partial and all(
            any(relation(p, r.text) == "supports" for r in partial) for p in parts
        ):
            return Verdict(
                claim,
                "SUPPORTED",
                "Each clause is directly stated by an eligible passage.",
                supports=partial[:8],
            )
        if partial:
            return Verdict(
                claim,
                "PARTIALLY SUPPORTED",
                "Only one clause matches an eligible passage.",
                contextual=partial[:8],
            )
    return Verdict(
        claim,
        "INSUFFICIENT EVIDENCE",
        "No eligible passage establishes or directly contradicts the complete proposition.",
    )


def contradictions(rows, sources, today):
    buckets = defaultdict(list)
    for row in rows:
        if not usable(sources[row.source_id], today) or not suitable(row.text):
            continue
        key, _ = polar(row.text)
        shape, _ = measured(row.text)
        buckets[("polarity", key)].append(row)
        metric = quantity(row.text)
        if metric:
            buckets[("unit", metric[0])].append(row)
        if shape:
            buckets[("measurement", shape)].append(row)
    found = {}
    for group in buckets.values():
        for i, a in enumerate(group[:40]):
            for b in group[i + 1 : 40]:
                if a.source_id == b.source_id or relation(a.text, b.text) != "opposes":
                    continue
                x, y = sources[a.source_id], sources[b.source_id]
                pair = tuple(sorted((a.id, b.id)))
                found[pair] = {
                    "left": a,
                    "right": b,
                    "dates": [x.published, y.published],
                    "independence": "distinct documented origins"
                    if x.origin and y.origin and x.origin != y.origin
                    else "unconfirmed",
                    "reason": "Statements use matching wording and scope but disagree. Compare reference periods, definitions and methods before resolving.",
                }
                if len(found) >= 12:
                    return list(found.values())
    return list(found.values())


def citation_candidate(index, candidate, today):
    if not isinstance(candidate, dict):
        return False
    fields = [candidate.get(k) for k in ("source_id", "location", "quote", "claim")]
    if not all(isinstance(x, str) and 0 < len(x) <= 1600 for x in fields):
        return False
    sid, loc, quote, claim = fields
    source = index.sources.get(sid)
    return bool(
        source
        and usable(source, today)
        and suitable(quote)
        and cite(index, Evidence(sid, loc, quote))
        and relation(claim, quote) == "supports"
    )


def topic_rows(index, question, limit, today):
    rows = index.search(question, 120)
    selected, counts = [], defaultdict(int)
    for row in rows:
        if (
            not usable(index.sources[row.source_id], today)
            or not suitable(row.text)
            or len(row.text) > 650
        ):
            continue
        if counts[row.source_id] >= max(2, limit // 2):
            continue
        selected.append(row)
        counts[row.source_id] += 1
        if len(selected) >= limit:
            break
    return selected


def study_details(source):
    categories = {
        "design": r"\b(observational|randomi[sz]ed|cohort|cross.sectional|case.control|meta.analysis)",
        "sample": r"\b(?:n\s*=\s*\d+|\d+\s+(?:patients|participants|subjects|samples))",
        "controls": r"\b(placebo|control group|control arm|random assignment|blinding)",
        "analysis": r"\b(confidence interval|regression|p\s*[=<]|association|associated with|correlation)",
        "limitations": r"\b(limitation|confound|small|bias|uncertain|limited|underpowered|lacked)",
        "replication": r"\b(replicat\w*|independent validation)\b",
    }
    result = {}
    from .records import sentences

    for label, pattern in categories.items():
        result[label] = next(
            (
                {"location": p.location, "quote": s}
                for p in source.passages
                for s in sentences(p.text)
                if suitable(s) and len(s) <= 650 and re.search(pattern, s, re.I)
            ),
            None,
        )
    return result


def technology_status(source, text):
    if re.search(r"\bdeprecated|end.of.life", text, re.I):
        return "deprecated"
    if re.search(r"\bexperimental|preview|beta\b", text, re.I):
        return "experimental"
    if source.category in {
        "company_promotional",
        "release_notes",
        "official_documentation",
    }:
        return "publisher-reported capability"
    if source.category == "independent_evaluation" and source.origin:
        return "independent evaluation"
    return "reported observation"
