"""Small, deterministic text heuristics shared by the reasoning and review modules.

These are lexical signals (tokens, negation, stance words, quantities), not language
understanding. Every module that uses them labels its output as pattern-based so a
heuristic match is never presented as an established fact.
"""

import re
from fractions import Fraction

STOP = set(
    """a an the and or but if then than that this these those it its is are was were be been being of to in on for with as by at from
    into about over under after before so such can could should would will may might must shall do does did done have has had having
    we you they he she i our your their my me us them his her there here what which who whom whose when where why how all any each
    also very more most much many some other only just same own both few too per via up out off again further once within without
    until while because into onto among across behind beyond during toward towards upon whether either neither nor yet still""".split()
)
NEGATIONS = {"not", "no", "never", "cannot", "cant", "wont", "isnt", "arent", "doesnt", "dont", "didnt", "none", "nobody", "neither", "nor", "lack", "lacks", "lacking", "absent", "without"}
CERTAINTY = re.compile(
    r"\b(?:guarantee[ds]?|guaranteed|certain(?:ly)? (?:to|will)|will (?:definitely|certainly|always)|definitely|undoubtedly|cannot fail|can't fail|"
    r"no risk|risk[- ]free|zero risk|100 ?%(?: certain| sure| success)?|proven to|always works|never fails|without (?:any )?doubt|inevitabl[ey]|"
    r"will be easy|no[- ]brainer|can'?t lose|can'?t go wrong|sure thing)\b",
    re.I,
)
PROCEED = re.compile(
    r"\b(?:launch\w*|proceed\w*|go ahead|ship\w*|release\w*|invest\w*|expand\w*|adopt\w*|scale up|hire|hiring|approve\w*|pursue\w*|"
    r"start\w*|enter\w*|buy|purchase\w*|build\w*|migrat\w*|rewrit\w*|move forward|commit\w*|accelerat\w*|recommend(?:ed|s)? (?:launching|proceeding|building|investing))\b",
    re.I,
)
HALT = re.compile(
    r"\b(?:delay\w*|postpon\w*|defer\w*|pause\w*|halt\w*|stop\w*|avoid\w*|abandon\w*|reject\w*|wait\w*|hold off|reconsider\w*|"
    r"do not|don't|should not|shouldn't|must not|not (?:ready|feasible|viable|recommended|advisable|affordable|enough)|infeasible|unviable|"
    r"insufficient\w*|cannot|can't|unable|premature\w*|too early|too risky|exceed\w*|shortfall|unaffordable|not enough|only covers?)\b",
    re.I,
)
UNITS = {
    "time": r"(?:hours?|hrs?|days?|weeks?|wks?|months?|mos?|years?|yrs?|quarters?)",
    "money": r"(?:usd|inr|eur|gbp|dollars?|rupees?|euros?|pounds?|lakhs?|crores?|k|m|million|billion)",
    "percent": r"(?:%|percent|per cent)",
    "count": r"(?:users?|customers?|clients?|competitors?|engineers?|developers?|people|agents?|services?|requests?)",
}
TIME_FACTOR = {"hour": Fraction(1, 168), "hr": Fraction(1, 168), "day": Fraction(1, 7), "week": Fraction(1), "wk": Fraction(1), "month": Fraction(13, 3), "mo": Fraction(13, 3), "quarter": Fraction(13), "year": Fraction(52), "yr": Fraction(52)}
QTY = re.compile(r"(?:(?P<cur>[$₹€£])\s?)?(?P<num>\d+(?:[.,]\d+)?)\s*(?P<unit>" + "|".join(f"(?P<{k}>{v})" for k, v in UNITS.items()) + r")?(?![a-z])", re.I)


def _stem(word: str) -> str:
    for suffix in ("ations", "ation", "ments", "ment", "ings", "ing", "ies", "ers", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)] + ("y" if suffix == "ies" else "")
    return word


def tokens(text: str) -> list[str]:
    return [_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower().replace("'", ""))]


def content(text: str) -> set[str]:
    """Meaningful stems: no stop words, negations, numbers or stance words."""
    raw = re.findall(r"[a-z0-9]+", text.lower().replace("'", ""))
    return {_stem(w) for w in raw if w not in STOP and w not in NEGATIONS and not w.isdigit() and len(w) > 2}


def overlap(a: set[str], b: set[str]) -> float:
    return len(a & b) / min(len(a), len(b)) if a and b else 0.0


def jaccard(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def polarity(text: str) -> int:
    words = re.findall(r"[a-z]+", text.lower().replace("'", "").replace("’", ""))
    return -1 if sum(w in NEGATIONS for w in words) % 2 else 1


def negation_conflict(a: str, b: str, threshold: float = 0.6) -> bool:
    """Same subject matter, opposite polarity: 'X has no competitors' vs 'X has three competitors'."""
    ca, cb = content(a), content(b)
    return len(ca & cb) >= 2 and overlap(ca, cb) >= threshold and polarity(a) != polarity(b)


def stance(text: str) -> int:
    """+1 proceed, -1 halt/constraint, 0 neither (halt wins: constraints dominate wording)."""
    if HALT.search(text):
        return -1
    if PROCEED.search(text):
        return 1
    return 0


def quantities(text: str) -> list[tuple[Fraction, str, str]]:
    """Return (value, family, unit) for numbers with a recognised unit."""
    out = []
    for m in QTY.finditer(text):
        family = next((k for k in UNITS if m.group(k)), None)
        if m.group("cur"):
            family = "money"
        if not family:
            continue
        value = Fraction(m.group("num").replace(",", ""))
        unit = (m.group("unit") or m.group("cur") or "").lower()
        if family == "time":
            key = next((k for k in TIME_FACTOR if unit.startswith(k)), None)
            if key:
                value, unit = value * TIME_FACTOR[key], "weeks"
        out.append((value, family, unit))
    return out


def quantity_conflict(a: str, b: str) -> tuple[str, str] | None:
    """Same topic and unit family but values differing by more than 25%."""
    shared = {w for w in content(a) & content(b) if not re.fullmatch(UNITS["time"] + "|" + UNITS["percent"], w)}
    if not shared:
        return None
    for va, fa, ua in quantities(a):
        for vb, fb, ub in quantities(b):
            if fa == fb and (fa != "money" or ua == ub) and va > 0 and vb > 0 and max(va, vb) / min(va, vb) > Fraction(5, 4):
                return (f"{float(va):g} {ua}".strip(), f"{float(vb):g} {ub}".strip())
    return None


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.?!;])\s+|\n+", text) if len(s.strip()) > 2]


def clip(text: str, n: int = 240) -> str:
    text = " ".join(text.split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"
