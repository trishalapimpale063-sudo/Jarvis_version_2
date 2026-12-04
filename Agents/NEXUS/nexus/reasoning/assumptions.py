"""Assumption auditor.

Classifies each assumption by its evidence (verified fact, user constraint, evidence-
supported estimate, plausible hypothesis, unverified, contradicted), finds high-impact,
fragile and interdependent assumptions, detects common hidden assumptions in plan text
(pattern-based, labelled as such) and proposes a validation method for each critical one.
A claim labelled "verified" without evidence is downgraded, not accepted.
"""

import re

from ..contracts import ID, LEVEL, NOTE, PATTERN, STR, TEXT, UNCERTAINTY, arr, bundle, check, enum, finding, obj, step
from ..patterns import HIDDEN_RE, VALIDATION, categorize
from ..schemas import TaskError
from ..text import clip

CLASSES = ("verified_fact", "user_constraint", "evidence_estimate", "plausible_hypothesis", "unverified", "contradicted")
EVIDENCE_KINDS = ("measurement", "document", "experiment", "expert", "anecdote", "opinion", "model_output", "user_statement")
STRONG = {"measurement", "document", "experiment"}
ASSUMPTION = obj(
    {
        "id": ID,
        "statement": NOTE,
        "classification": enum(*CLASSES),
        "category": STR,
        "evidence": arr(NOTE, 10, 0),
        "evidence_ids": arr(ID, 10, 0),
        "impact_if_wrong": LEVEL,
        "uncertainty": UNCERTAINTY,
        "depends_on": arr(ID, 10, 0),
        "validation": NOTE,
    },
    ["id", "statement"],
)
EVIDENCE = obj(
    {"id": ID, "text": NOTE, "kind": enum(*EVIDENCE_KINDS), "supports": arr(ID, 20, 0), "contradicts": arr(ID, 20, 0), "date": STR, "source": STR},
    ["id", "text"],
)
INPUT = obj({"assumptions": arr(ASSUMPTION, 40, 0), "evidence": arr(EVIDENCE, 60, 0), "text": TEXT, "conclusion": NOTE}, [])
DESCRIBED = re.compile(r"\b(?:measured|benchmark\w*|logs?|survey(?:ed)? of \d+|\d+ (?:interviews|customers|respondents)|invoice|quote[ds]?|contract|paid|pre-?orders?|receipts?|dataset|data from|report(?:ed)? by)\b", re.I)
WEAK = {"plausible_hypothesis", "unverified", "contradicted"}


def audit(inputs: dict) -> dict:
    items = inputs.get("assumptions", [])
    text = " ".join(filter(None, [inputs.get("text"), inputs.get("conclusion")]))
    if not items and not text:
        raise TaskError("missing_inputs", "Supply assumptions or the plan/conclusion text to audit.")
    ids = [a["id"] for a in items]
    if len(set(ids)) != len(ids):
        raise TaskError("invalid_inputs", "Assumption IDs must be unique.")
    evidence = {e["id"]: e for e in inputs.get("evidence", [])}
    out = bundle([*bundle()["sources"], PATTERN])
    classes: dict[str, str] = {}
    notes: dict[str, list[str]] = {}
    for a in items:
        declared = a.get("classification")
        support = [evidence[e] for e in a.get("evidence_ids", []) if e in evidence]
        support += [e for e in evidence.values() if a["id"] in e.get("supports", [])]
        against = [e for e in evidence.values() if a["id"] in e.get("contradicts", [])]
        unknown_refs = [e for e in a.get("evidence_ids", []) if e not in evidence]
        strong = any(e.get("kind") in STRONG for e in support) or any(DESCRIBED.search(t) for t in a.get("evidence", []))
        some = bool(support or a.get("evidence"))
        n: list[str] = []
        if unknown_refs:
            n.append(f"references missing evidence {', '.join(unknown_refs)}")
        if against and (any(e.get("kind") in STRONG for e in against) or not strong):
            cls = "contradicted"
            n.append("contradicted by " + "; ".join(clip(e["text"], 120) for e in against[:3]))
        elif declared == "user_constraint":
            cls = "user_constraint"
        elif declared == "verified_fact":
            cls = "verified_fact" if strong else "unverified"
            if not strong:
                n.append("declared verified but no measurement, document or experiment was supplied, so it was downgraded")
        elif strong:
            cls = "evidence_estimate"
            if against:
                n.append("disputed by weaker evidence")
        elif some:
            cls = "plausible_hypothesis"
        elif declared == "plausible_hypothesis":
            cls = "plausible_hypothesis"
        else:
            cls = "unverified"
            if declared == "evidence_estimate":
                n.append("declared evidence-based but no evidence was supplied")
        classes[a["id"]] = cls
        notes[a["id"]] = n
    graph = {a["id"]: [d for d in a.get("depends_on", [])] for a in items}
    for aid, deps in graph.items():
        missing = [d for d in deps if d not in graph]
        if missing:
            raise TaskError("invalid_inputs", f"Assumption {aid} depends on unknown assumption(s): {', '.join(missing)}.")

    memo: dict[str, set[str]] = {}

    def ancestors(aid: str, path: tuple[str, ...] = ()) -> set[str]:
        if aid in path:
            raise TaskError("cycle", f"Assumptions depend on each other in a cycle through {aid}.")
        if aid not in memo:
            out_set: set[str] = set()
            for d in graph[aid]:
                out_set |= {d} | ancestors(d, (*path, aid))
            memo[aid] = out_set
        return memo[aid]

    inherited = {aid: sorted(x for x in ancestors(aid) if classes[x] in WEAK) for aid in graph}
    fragile, critical, contradicted_high = [], [], []
    by_id = {a["id"]: a for a in items}
    for a in items:
        aid, cls = a["id"], classes[a["id"]]
        impact = a.get("impact_if_wrong")
        high = impact in {"high", "critical"}
        weak = cls in WEAK or a.get("uncertainty") == "high" or bool(inherited[aid])
        if high and weak:
            fragile.append(aid)
        if high or cls == "contradicted":
            critical.append(aid)
        if high and cls == "contradicted":
            contradicted_high.append(aid)
        tag = cls.replace("_", " ")
        out["assumptions"].append(f"{a['statement']} ({tag}{', impact if wrong: ' + impact if impact else ''})")
    label = {"verified_fact": "supported", "evidence_estimate": "partial", "user_constraint": "assumption", "plausible_hypothesis": "assumption", "unverified": "unverified", "contradicted": "contradicted"}
    for aid in sorted(critical, key=lambda x: (x not in fragile, ids.index(x))):
        a, cls = by_id[aid], classes[aid]
        category = a.get("category") or categorize(a["statement"])
        how = a.get("validation") or VALIDATION.get(category, VALIDATION["general"])
        ev = "; ".join([clip(t, 100) for t in a.get("evidence", [])] + [clip(e["text"], 100) for e in evidence.values() if aid in e.get("supports", [])]) or "none supplied"
        parts = [
            f"Assumption '{clip(a['statement'], 200)}' is {cls.replace('_', ' ')}.",
            f"Evidence: {ev}.",
            f"Uncertainty: {a.get('uncertainty', 'not stated')}. Impact if wrong: {a.get('impact_if_wrong', 'not stated')}.",
        ]
        if inherited[aid]:
            parts.append(f"It rests on weaker assumption(s) {', '.join(inherited[aid])}, so it is no stronger than they are.")
        if notes[aid]:
            parts.append("Note: " + "; ".join(notes[aid]) + ".")
        if aid in fragile or cls == "contradicted":
            parts.append(f"Validate by: {how}")
        out["findings"].append(finding(label[cls], " ".join(parts), ["task-input", "nexus-method"]))
    for aid in fragile[:3]:
        a = by_id[aid]
        category = a.get("category") or categorize(a["statement"])
        out["next_steps"].append(step("validation_experiment", f"Test '{clip(a['statement'], 160)}': {a.get('validation') or VALIDATION.get(category, VALIDATION['general'])}"))
    covered = {a.get("category") or categorize(a["statement"]) for a in items}
    hidden = []
    if text:
        for cat, rx, statement, how in HIDDEN_RE:
            m = rx.search(text)
            if m and cat not in covered and cat not in {h[0] for h in hidden}:
                hidden.append((cat, statement, how, m.group(0)))
    for _cat, statement, how, quote in hidden:
        out["findings"].append(finding("hypothesis", f"Hidden assumption (pattern '{clip(quote, 60)}'): {statement} It is not stated or evidenced in the input. Validate by: {how}", ["task-input", "nexus-patterns"]))
        out["assumptions"].append(f"{statement} (implicit, unverified)")
    if hidden and len(fragile) < 3:
        cat, statement, how, _ = hidden[0]
        out["next_steps"].append(step("validation_experiment", f"Test the implicit assumption '{statement}': {how}"))
    weak_count = sum(1 for c in classes.values() if c in WEAK)
    status = "failed" if contradicted_high else ("qualified" if fragile or hidden or weak_count else "passed")
    detail = (
        f"High-impact assumption(s) contradicted by evidence: {', '.join(contradicted_high)}."
        if contradicted_high
        else f"{len(fragile)} fragile, {weak_count} weakly supported, {len(hidden)} hidden assumption(s)."
    )
    out["verification"].append(check("assumption_evidence", status, detail))
    if items and not any("impact_if_wrong" in a for a in items):
        out["limitations"].append("No impact ratings were given, so NEXUS could not rank which assumptions matter most.")
    out["meta"] = {"classes": classes, "fragile": fragile, "hidden": [h[:3] for h in hidden], "contradicted": [a for a, c in classes.items() if c == "contradicted"]}
    return out
