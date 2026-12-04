"""Devil's advocate: constructive adversarial review of a proposal.

Identifies the strongest supporting argument and the weakest material assumption, raises
only counterarguments grounded in the supplied evidence, unvalidated assumptions or
patterns present in the proposal text, and gives a defensibility verdict. A well-supported
proposal is acknowledged as such; objections are not manufactured.
"""

import re

from ..contracts import ID, LEVEL, NOTE, PATTERN, arr, bundle, check, enum, finding, obj, step
from ..patterns import HIDDEN_RE
from ..text import clip

INPUT = obj(
    {
        "proposal": NOTE,
        "arguments": arr(obj({"text": NOTE, "evidence_ids": arr(ID, 10, 0)}, ["text"]), 20, 0),
        "assumptions": arr(obj({"statement": NOTE, "impact_if_wrong": LEVEL, "evidence": NOTE}, ["statement"]), 20, 0),
        "evidence": arr(obj({"id": ID, "text": NOTE, "stance": enum("supports", "contradicts", "neutral"), "quality": enum("strong", "moderate", "weak")}, ["id", "text", "stance"]), 40, 0),
        "alternatives": arr(NOTE, 10, 0),
    },
    ["proposal"],
)
WEIGHT = {"strong": 3, "moderate": 2, "weak": 1}
CAUSAL = re.compile(r"\b(?:because|caused|led to|resulted in|due to|thanks to|drives?|will (?:increase|reduce|improve))\b", re.I)


def challenge(inputs: dict) -> dict:
    proposal = inputs["proposal"]
    ev = {e["id"]: e for e in inputs.get("evidence", [])}
    args = inputs.get("arguments", [])
    assumptions = inputs.get("assumptions", [])
    out = bundle([*bundle()["sources"], PATTERN])
    supports = [e for e in ev.values() if e["stance"] == "supports"]
    against = [e for e in ev.values() if e["stance"] == "contradicts"]

    def strength(items: list[dict]) -> int:
        return sum(WEIGHT[e.get("quality", "weak")] for e in items)

    scored = [(strength([ev[i] for i in a.get("evidence_ids", []) if i in ev and ev[i]["stance"] == "supports"]), n, a) for n, a in enumerate(args)]
    best = max(scored, key=lambda t: (t[0], -t[1]), default=None)
    if best and best[0] > 0:
        out["findings"].append(finding("analysis", f"Strongest supporting argument: '{clip(best[2]['text'], 200)}' (evidence weight {best[0]}).", ["task-input", "nexus-method"]))
    elif args:
        out["findings"].append(finding("unverified", "None of the supporting arguments is linked to evidence; the case for the proposal currently rests on reasoning alone.", ["task-input"]))
    material = [a for a in assumptions if a.get("impact_if_wrong") in {"high", "critical"}]
    weakest = next((a for a in material if not a.get("evidence")), None) or next((a for a in assumptions if not a.get("evidence")), None)
    if weakest:
        out["findings"].append(finding("assumption", f"Weakest material assumption: '{clip(weakest['statement'], 200)}' (impact if wrong: {weakest.get('impact_if_wrong', 'not stated')}; no evidence given).", ["task-input", "nexus-method"]))
    counters: list[str] = []
    for e in against:
        counters.append(f"Evidence {e['id']} ({e.get('quality', 'unrated')}) points the other way: '{clip(e['text'], 160)}'.")
    for a in material:
        if not a.get("evidence"):
            counters.append(f"If '{clip(a['statement'], 140)}' is false, the proposal loses a {a['impact_if_wrong']}-impact premise.")
    stated = " ".join(a["statement"] for a in assumptions)
    for cat, rx, statement, how in HIDDEN_RE:
        if rx.search(proposal) and not rx.search(stated) and cat not in {"legal"}:
            counters.append(f"(pattern-based) The proposal implicitly assumes: {statement} Check: {how}")
    if CAUSAL.search(proposal):
        counters.append("(pattern-based) The proposal relies on a causal claim; rule out coincidence of timing, a third factor driving both, and reverse causation.")
    for c in counters[:8]:
        out["findings"].append(finding("hypothesis" if c.startswith("(pattern") else "analysis", f"Counterargument: {c.removeprefix('(pattern-based) ')}", ["task-input", "nexus-patterns" if c.startswith("(pattern") else "nexus-method"]))
    s_strong = sum(1 for e in supports if e.get("quality") == "strong")
    a_strong = sum(1 for e in against if e.get("quality") == "strong")
    a_mod = sum(1 for e in against if e.get("quality") == "moderate")
    unevidenced_material = [a for a in material if not a.get("evidence")]
    out["findings"].append(
        finding("calculated", f"Evidence balance: {len(supports)} supporting (weight {strength(supports)}), {len(against)} contradicting (weight {strength(against)}).", ["task-input", "nexus-method"])
    )
    if not ev and not args:
        verdict = "insufficient_evidence"
        text = "There is not enough evidence to judge the proposal either way. Gather the evidence for its weakest assumption first."
    elif a_strong and a_strong >= s_strong:
        verdict = "not_currently_defensible"
        text = "Not currently defensible: strong evidence contradicts the proposal at least as much as strong evidence supports it."
    elif s_strong and not a_strong and not a_mod and not unevidenced_material:
        verdict = "defensible"
        text = "Defensible: the proposal is well supported on the evidence given and no material objection was found. The remaining risk is evidence that has not been gathered yet."
    elif supports:
        verdict = "defensible_with_conditions"
        conds = [f"'{clip(a['statement'], 80)}' is validated" for a in unevidenced_material[:3]] + [f"evidence {e['id']} is addressed" for e in against[:2]]
        text = "Defensible with conditions: it holds if " + ("; ".join(conds) if conds else "the supporting evidence is confirmed") + "."
    else:
        verdict = "insufficient_evidence"
        text = "Not yet defensible on evidence: nothing supplied supports it directly."
    out["findings"].append(finding("recommendation" if verdict != "defensible" else "supported", text, ["task-input", "nexus-method"]))
    failure = [f"'{clip(a['statement'], 100)}' proves false" for a in material] + [f"evidence {e['id']} holds up" for e in against if e.get("quality") in {"strong", "moderate"}]
    if failure:
        out["findings"].append(finding("analysis", "The proposal fails if: " + "; ".join(failure[:5]) + ".", ["task-input", "nexus-method"]))
    if inputs.get("alternatives"):
        out["findings"].append(finding("analysis", "Alternatives to compare before committing: " + "; ".join(clip(a, 80) for a in inputs["alternatives"]) + ".", ["task-input"]))
    if weakest and verdict != "defensible":
        out["next_steps"].append(step("validation_experiment", f"Validate the weakest material assumption first: '{clip(weakest['statement'], 160)}'."))
    out["verification"].append(check("proposal_defensibility", {"defensible": "passed", "defensible_with_conditions": "qualified", "insufficient_evidence": "qualified", "not_currently_defensible": "failed"}[verdict], verdict.replace("_", " ")))
    out["limitations"].append("Counterarguments are limited to the supplied evidence, unvalidated assumptions and recognised patterns; NEXUS did not search for new evidence (ORACLE can).")
    out["meta"] = {"verdict": verdict, "counters": len(counters)}
    return out
