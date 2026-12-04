"""Logical analysis of arguments.

An argument is represented as premises, evidence, inferences and a conclusion. Each check
fires only on a concrete, stated pattern and explains why it matters; NEXUS does not label
a disagreement a fallacy. "Unsupported" (no evidence shown) is kept distinct from
"contradicted" (evidence or another premise says otherwise). Free text without structure
gets a lighter lexical scan whose results are marked as potential issues.
"""

import re

from ..contracts import ID, NOTE, PATTERN, STR, TEXT, arr, bundle, check, enum, finding, obj
from ..schemas import TaskError
from ..text import CERTAINTY, clip, content, jaccard, negation_conflict

PREMISE = obj({"id": ID, "text": NOTE, "evidence_ids": arr(ID, 10, 0), "subject": STR, "attribute": STR, "value": {"type": ["number", "string", "boolean"]}}, ["id", "text"])
EVIDENCE = obj(
    {
        "id": ID,
        "text": NOTE,
        "kind": enum("measurement", "document", "experiment", "observational", "correlation", "anecdote", "opinion", "model_output"),
        "sample_size": {"type": "integer", "minimum": 0},
        "sampling": enum("random", "convenience", "self_selected", "survivors", "unknown"),
        "stance": enum("supports", "contradicts", "neutral"),
        "supports": arr(ID, 20, 0),
    },
    ["id", "text"],
)
INFERENCE = obj({"from": arr(ID, 10, 1), "to": STR, "type": enum("deduction", "causal", "generalization", "analogy", "prediction"), "similarities": arr(NOTE, 10, 0)}, ["from", "to", "type"])
INPUT = obj(
    {
        "conclusion": NOTE,
        "premises": arr(PREMISE, 30, 0),
        "evidence": arr(EVIDENCE, 40, 0),
        "inferences": arr(INFERENCE, 30, 0),
        "definitions": {"type": "object", "maxProperties": 20, "additionalProperties": arr(NOTE, 5, 1)},
        "alternatives_considered": arr(NOTE, 10, 0),
        "success_criteria_history": arr(obj({"when": STR, "criterion": NOTE, "after_results": {"type": "boolean"}}, ["criterion"]), 10, 0),
        "sought_disconfirming_evidence": {"type": "boolean"},
        "text": TEXT,
    },
    [],
)
MIN_SAMPLE = 30
DILEMMA = re.compile(r"\beither\b[^.?!]{1,120}\bor\b|\bonly (?:two|2) (?:options|choices|ways|paths)\b|\bno (?:other )?(?:choice|option|alternative) (?:but|than)\b|\bthe only way\b", re.I)
POST_HOC = re.compile(r"\b(?:after|since|ever since)\b[^.?!]{3,100}\b(?:so|therefore|which means|that's why|proves?|caused|because of)\b|\b(?:rose|fell|increased|decreased|improved|dropped|doubled)\b[^.?!]{0,60}\b(?:because|thanks to|due to)\b", re.I)
SURVIVOR = re.compile(r"\b(?:successful|top|famous|winning|rich)\s+(?:companies|founders|startups|people|investors|apps)\s+(?:all|always|never|usually)\b", re.I)
APPEAL = re.compile(r"\b(?:\w+ )?(?:said|says|told (?:me|us)|claims?|claimed|according to|promised)\b[^.?!]{3,140}\b(?:so|therefore|which means|that means)\b", re.I)
OVERGENERAL = re.compile(r"\b(?:everyone|everybody|nobody|all (?:customers|users|people|companies)|always|never)\b", re.I)
WEAK_KINDS = {"anecdote", "opinion", "model_output"}
CAUSAL_OK = {"experiment"}

SIGNIFICANCE = {
    "contradiction": "Both statements cannot be true; any conclusion resting on them is unreliable until the conflict is resolved.",
    "circular_reasoning": "The conclusion is assumed rather than shown, so the argument adds no evidence for it.",
    "unsupported_conclusion": "The conclusion may still be right, but nothing presented shows it; treat it as a hypothesis.",
    "unsupported_premise": "The conclusion is only as strong as its weakest premise.",
    "hasty_generalization": "A small or unrepresentative sample can easily differ from the wider population.",
    "correlation_causation": "Acting on a cause that is not real wastes the intervention; a hidden third factor may drive both.",
    "false_dilemma": "Unlisted options may dominate both of the ones considered.",
    "invalid_analogy": "Conclusions transfer only if the cases are alike in the respects that matter.",
    "inconsistent_definitions": "The argument may equivocate: a claim true under one meaning is used under the other.",
    "irrelevant_evidence": "Evidence not connected to any premise does not support the conclusion, however persuasive it sounds.",
    "unjustified_certainty": "Certainty language hides real uncertainty and discourages validation.",
    "selection_bias": "The evidence comes from a non-representative group, so its pattern may not hold generally.",
    "confirmation_bias": "Only supporting evidence was considered; disconfirming evidence may exist.",
    "moving_goalposts": "Changing the success criterion after seeing results makes any outcome look like success.",
    "overgeneralization": "Absolute words ('always', 'everyone') are rarely literally true and are easy to refute.",
    "unsupported_inference": "Acting on a relayed claim without its evidence imports the source's errors and incentives into the decision.",
}


def _issue(kind: str, detail: str, severity: str, ids: list[str] | None = None) -> dict:
    return {"type": kind, "detail": detail, "severity": severity, "ids": ids or []}


def analyze_argument(inputs: dict) -> dict:
    premises = inputs.get("premises", [])
    evidence = {e["id"]: e for e in inputs.get("evidence", [])}
    conclusion = inputs.get("conclusion", "")
    text = inputs.get("text", "")
    if not conclusion and not premises and not text:
        raise TaskError("missing_inputs", "Supply an argument (conclusion and premises) or the text to analyse.")
    pids = [p["id"] for p in premises]
    if len(set(pids)) != len(pids):
        raise TaskError("invalid_inputs", "Premise IDs must be unique.")
    issues: list[dict] = []
    by_id = {p["id"]: p for p in premises}

    def ev_for(pid: str) -> list[dict]:
        p = by_id.get(pid)
        found = [evidence[e] for e in (p or {}).get("evidence_ids", []) if e in evidence]
        return found + [e for e in evidence.values() if pid in e.get("supports", []) and e not in found]

    unsupported = [p["id"] for p in premises if not ev_for(p["id"])]
    # 1. Contradictions between premises (structured values, then negation pairs).
    for i, a in enumerate(premises):
        for b in premises[i + 1 :]:
            if a.get("subject") and a.get("subject") == b.get("subject") and a.get("attribute") == b.get("attribute") and "value" in a and "value" in b and a["value"] != b["value"]:
                issues.append(_issue("contradiction", f"Premises {a['id']} and {b['id']} give different values for {a['subject']} {a.get('attribute', '')}: {a['value']} vs {b['value']}.", "high", [a["id"], b["id"]]))
            elif negation_conflict(a["text"], b["text"]):
                issues.append(_issue("contradiction", f"Premises {a['id']} and {b['id']} appear to assert opposite things: '{clip(a['text'], 90)}' vs '{clip(b['text'], 90)}'.", "high", [a["id"], b["id"]]))
    for p in premises:
        if conclusion and negation_conflict(p["text"], conclusion):
            issues.append(_issue("contradiction", f"Premise {p['id']} appears to contradict the conclusion: '{clip(p['text'], 90)}'.", "high", [p["id"]]))
    # 2. Circular reasoning.
    cc = content(conclusion)
    for p in premises:
        pc = content(p["text"])
        if len(cc) >= 3 and len(pc) >= 3 and jaccard(cc, pc) >= 0.8:
            issues.append(_issue("circular_reasoning", f"Premise {p['id']} restates the conclusion ('{clip(p['text'], 90)}').", "high", [p["id"]]))
    graph: dict[str, set[str]] = {}
    for inf in inputs.get("inferences", []):
        for f in inf["from"]:
            graph.setdefault(f, set()).add(inf["to"])

    def reach(node: str, seen: set[str]) -> bool:
        for nxt in graph.get(node, ()):
            if nxt in seen:
                return True
            if reach(nxt, seen | {nxt}):
                return True
        return False

    for start in list(graph):
        if reach(start, {start}):
            issues.append(_issue("circular_reasoning", f"The inference chain starting at {start} leads back to itself.", "high", [start]))
            break
    # 3. Support.
    if conclusion and (not premises or len(unsupported) == len(premises)) and not any(e.get("stance") == "supports" for e in evidence.values()):
        issues.append(_issue("unsupported_conclusion", f"The conclusion '{clip(conclusion, 120)}' has no premise backed by evidence.", "medium"))
    elif unsupported:
        issues.append(_issue("unsupported_premise", f"Premise(s) without evidence: {', '.join(unsupported)}.", "medium", unsupported))
    # 4. Inference-specific checks.
    for inf in inputs.get("inferences", []):
        src = [e for f in inf["from"] for e in ([evidence[f]] if f in evidence else ev_for(f))]
        if inf["type"] == "generalization":
            small = [e for e in src if e.get("sample_size") is not None and e["sample_size"] < MIN_SAMPLE]
            anecdotal = [e for e in src if e.get("kind") in WEAK_KINDS]
            if small or anecdotal or not src:
                why = ", ".join([f"{e['id']} has n={e['sample_size']}" for e in small] + [f"{e['id']} is {e['kind']}" for e in anecdotal]) or "no evidence"
                issues.append(_issue("hasty_generalization", f"Generalisation to '{clip(inf['to'], 80)}' rests on {why} (below n={MIN_SAMPLE} or anecdotal).", "medium", inf["from"]))
        elif inf["type"] == "causal":
            kinds = {e.get("kind") for e in src}
            if not kinds & CAUSAL_OK:
                issues.append(
                    _issue("correlation_causation", f"Causal claim '{clip(inf['to'], 80)}' is supported only by {', '.join(sorted(k for k in kinds if k)) or 'no'} evidence; no experiment or control rules out other causes.", "medium", inf["from"])
                )
        elif inf["type"] == "analogy":
            sims = inf.get("similarities", [])
            if len(sims) < 2:
                issues.append(_issue("invalid_analogy", f"The analogy behind '{clip(inf['to'], 80)}' lists {len(sims)} relevant similarit{'y' if len(sims) == 1 else 'ies'}; state why the cases match in the respects that matter.", "medium" if not sims else "low", inf["from"]))
    # 5. Definitions, relevance, bias, goalposts.
    for term, defs in inputs.get("definitions", {}).items():
        distinct = {" ".join(sorted(content(d))) for d in defs}
        if len(distinct) > 1:
            issues.append(_issue("inconsistent_definitions", f"'{term}' is defined in {len(distinct)} different ways: " + " | ".join(clip(d, 60) for d in defs), "medium"))
    linked = {e for p in premises for e in p.get("evidence_ids", [])}
    for e in evidence.values():
        if e["id"] not in linked and not set(e.get("supports", [])) & set(pids) and e.get("stance") != "contradicts":
            issues.append(_issue("irrelevant_evidence", f"Evidence {e['id']} ('{clip(e['text'], 80)}') is not connected to any premise.", "low", [e["id"]]))
    for e in evidence.values():
        if e.get("sampling") in {"convenience", "self_selected", "survivors"}:
            issues.append(_issue("selection_bias", f"Evidence {e['id']} comes from a {e['sampling'].replace('_', '-')} sample.", "medium", [e["id"]]))
    stances = [e.get("stance") for e in evidence.values() if e.get("stance")]
    if len(stances) >= 2 and all(s == "supports" for s in stances) and inputs.get("sought_disconfirming_evidence") is not True:
        issues.append(_issue("confirmation_bias", "All evidence supports the conclusion and no search for disconfirming evidence is recorded.", "low"))
    hist = inputs.get("success_criteria_history", [])
    if hist and any(h.get("after_results") and h["criterion"].strip().lower() != hist[0]["criterion"].strip().lower() for h in hist[1:]):
        issues.append(_issue("moving_goalposts", f"The success criterion changed after results were seen (from '{clip(hist[0]['criterion'], 60)}').", "high"))
    against = [e for e in evidence.values() if e.get("stance") == "contradicts"]
    scan = " ".join(filter(None, [conclusion, text]))
    if CERTAINTY.search(scan) and (unsupported or against or not premises):
        issues.append(_issue("unjustified_certainty", f"Certainty language ('{CERTAINTY.search(scan).group(0)}') is used although the support is incomplete or contested.", "medium"))
    # 6. Lexical scan of free text (potential issues only).
    if text:
        if DILEMMA.search(text) and len(inputs.get("alternatives_considered", [])) <= 2:
            issues.append(_issue("false_dilemma", f"The text frames the choice as two options ('{clip(DILEMMA.search(text).group(0), 70)}'); other options are not shown to be excluded.", "potential"))
        if POST_HOC.search(text):
            issues.append(_issue("correlation_causation", f"Sequence-implies-cause wording ('{clip(POST_HOC.search(text).group(0), 80)}'); timing alone does not establish cause.", "potential"))
        if APPEAL.search(text):
            issues.append(_issue("unsupported_inference", f"A conclusion is drawn from what someone said ('{clip(APPEAL.search(text).group(0), 90)}'); the statement is a claim to verify, not evidence, and the conclusion may not follow from it even if true.", "potential"))
        if SURVIVOR.search(text):
            issues.append(_issue("selection_bias", f"Generalising from successful cases only ('{clip(SURVIVOR.search(text).group(0), 70)}') ignores failures that did the same.", "potential"))
        elif OVERGENERAL.search(text) and not premises:
            issues.append(_issue("overgeneralization", f"Absolute wording ('{OVERGENERAL.search(text).group(0)}') is rarely literally true.", "potential"))
    seen: set[tuple] = set()
    unique = []
    for i in issues:
        k = (i["type"], i["detail"])
        if k not in seen:
            seen.add(k)
            unique.append(i)
    return {"issues": unique, "unsupported": unsupported, "against": [e["id"] for e in against]}


def argument_analyzer(inputs: dict) -> dict:
    res = analyze_argument(inputs)
    out = bundle([*bundle()["sources"], PATTERN])
    for i in res["issues"]:
        prefix = "Potential " if i["severity"] == "potential" else ""
        label = "contradicted" if i["type"] == "contradiction" else "issue"
        out["findings"].append(
            finding(label, f"{prefix}{i['type'].replace('_', ' ')}: {i['detail']} Why it matters: {SIGNIFICANCE[i['type']]}", ["task-input", "nexus-method" if i["severity"] != "potential" else "nexus-patterns"])
        )
    if not res["issues"]:
        out["findings"].append(finding("analysis", "No structural reasoning weakness was detected in the supplied argument. This checks structure and stated evidence, not whether the premises are true.", ["nexus-method"]))
    flawed = [i for i in res["issues"] if i["type"] in {"contradiction", "circular_reasoning", "moving_goalposts"} and i["severity"] != "potential"]
    weak = [i for i in res["issues"] if i not in flawed]
    status = "failed" if flawed else ("qualified" if weak else "passed")
    out["verification"].append(check("logical_consistency", status, f"{len(flawed)} structural flaw(s), {len(weak)} weakness(es) or potential issue(s)."))
    if res["unsupported"] and inputs.get("conclusion"):
        out["limitations"].append("An unsupported conclusion is not shown to be false; it needs evidence before it is relied on.")
    out["meta"] = res
    return out
