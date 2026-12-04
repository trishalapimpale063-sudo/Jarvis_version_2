"""Multi-agent disagreement analysis (cross-agent report comparator).

Finds the exact points where specialists disagree (opposite recommendations on a shared
topic, opposite factual claims, or different quantities for the same thing), compares the
evidence behind each side, identifies differing objectives and incompatible assumptions,
classifies whether the conflict can be resolved and how, and keeps unresolved conflicts
visible. It never counts votes: agreement among sources that share no independent
evidence (or share an underlying model) is not verification.
"""

import re
from itertools import combinations

from ..collaboration import owner_of
from ..contracts import ID, NOTE, STR, arr, bundle, check, enum, finding, obj, step
from ..schemas import TaskError
from ..text import STOP, clip, content, jaccard, negation_conflict, overlap, polarity, quantity_conflict, stance
from .reports import Report, foreign_sources, grade, label_of, normalise, strip_label

POSITION = obj({"agent_id": STR, "topic": STR, "stance": enum("support", "oppose", "conditional"), "claim": NOTE, "evidence": arr(NOTE, 10, 0), "objective": NOTE}, ["agent_id", "topic", "stance", "claim"])
OPINION = obj({"source": STR, "model": STR, "text": NOTE, "evidence": arr(NOTE, 10, 0)}, ["source", "text"])
EVIDENCE = obj({"id": ID, "text": NOTE, "kind": STR, "supports": arr(STR, 20, 0), "contradicts": arr(STR, 20, 0)}, ["id", "text"])
INPUT = obj(
    {"reports": arr({"type": "object"}, 12, 0), "positions": arr(POSITION, 40, 0), "opinions": arr(OPINION, 20, 0), "evidence": arr(EVIDENCE, 40, 0), "models": {"type": "object", "maxProperties": 12, "additionalProperties": STR}},
    [],
)
GENERIC = {"product", "plan", "project", "option", "approach", "result", "analysis", "recommend", "recommendation", "should", "would", "will", "week", "month", "year", "time", "first", "next", "also", "need", "make"}
STANCE_WORDS = re.compile(r"^(?:launch|proceed|ship|release|invest|expand|adopt|hire|approve|pursue|start|enter|build|migrat|rewrit|commit|accelerat|delay|postpon|defer|paus|halt|stop|avoid|abandon|reject|wait|reconsider|exceed|insufficient|cannot|unable|prematur)", re.I)
GRADE_ORDER = {"documented": 2, "derived": 1, "unsupported": 0}


def topic_terms(text: str) -> set[str]:
    return {w for w in content(text) if w not in GENERIC and w not in STOP and len(w) > 3}


def _claims(reports: list[Report]) -> list[dict]:
    out = []
    for r in reports:
        if r.error:
            continue
        for i, f in enumerate(r.result["findings"]):
            text = strip_label(f["text"])
            out.append({"agent": r.agent, "report": r, "index": i, "text": text, "label": label_of(f["text"]), "grade": grade(r, f)[0], "stance": stance(text), "terms": topic_terms(text)})
    return out


def find_conflicts(reports: list[Report]) -> list[dict]:
    claims = _claims(reports)
    conflicts: list[dict] = []
    seen: set[tuple] = set()
    for a, b in combinations(claims, 2):
        if a["agent"] == b["agent"] and a["report"] is b["report"]:
            continue
        shared = a["terms"] & b["terms"]
        topical = {w for w in shared if not STANCE_WORDS.match(w) or w.startswith("launch")}
        kind = detail = None
        q = quantity_conflict(a["text"], b["text"])
        if q and shared:
            kind, detail = "quantity", f"{q[0]} vs {q[1]}"
        elif a["stance"] and b["stance"] and a["stance"] != b["stance"] and topical:
            kind = "recommendation"
            detail = f"{'proceed' if a['stance'] > 0 else 'hold/constrain'} vs {'proceed' if b['stance'] > 0 else 'hold/constrain'}"
        elif negation_conflict(a["text"], b["text"], 0.5):
            kind, detail = "factual", "opposite claims about the same subject"
        if not kind:
            continue
        key = (a["report"].index, a["index"], b["report"].index, b["index"])
        if key in seen:
            continue
        seen.add(key)
        conflicts.append({"kind": kind, "detail": detail, "topic": sorted(shared)[:5], "sides": [a, b]})
    return conflicts


def _side(c: dict) -> str:
    return f"{c['agent'].upper()} ('{clip(c['text'], 140)}'; evidence: {c['grade']})"


def compare(inputs: dict) -> dict:
    reports = normalise(inputs.get("reports", []))
    positions = inputs.get("positions", [])
    opinions = inputs.get("opinions", [])
    if len(reports) + len(positions) + len(opinions) < 2:
        raise TaskError("missing_inputs", "Disagreement analysis needs at least two reports, positions or opinions.")
    out = bundle()
    for r in reports:
        if r.error:
            out["findings"].append(finding("missing", f"Report {r.index + 1} ({r.agent}) could not be compared: {r.error}", ["task-input"]))
    conflicts = find_conflicts([r for r in reports if not r.error])
    models = dict(inputs.get("models", {}))
    for r in reports:
        if r.model:
            models.setdefault(r.agent, r.model)
    # Structured positions from JARVIS: exact topic match, opposite stances.
    by_topic: dict[str, list[dict]] = {}
    for p in positions:
        by_topic.setdefault(p["topic"].strip().lower(), []).append(p)
    structured = []
    for topic, ps in by_topic.items():
        sup = [p for p in ps if p["stance"] == "support"]
        opp = [p for p in ps if p["stance"] == "oppose"]
        if sup and opp:
            structured.append((topic, sup, opp))
    resolved_n = 0
    for c in conflicts:
        a, b = c["sides"]
        ra, rb = a["report"], b["report"]
        parts = [f"Disagreement ({c['kind']}, topic: {', '.join(c['topic']) or 'shared subject'}): {_side(a)} vs {_side(b)} — {c['detail']}."]
        if ra.objective and rb.objective and jaccard(content(ra.objective), content(rb.objective)) < 0.5:
            parts.append(f"The agents were optimising different objectives ({a['agent'].upper()}: '{clip(ra.objective, 80)}'; {b['agent'].upper()}: '{clip(rb.objective, 80)}'), which explains part of the conflict.")
            objective_gap = True
        else:
            objective_gap = False
        bad_assumptions = [(x, y) for x in ra.result.get("assumptions", []) for y in rb.result.get("assumptions", []) if negation_conflict(x, y, 0.5) or quantity_conflict(x, y)]
        if bad_assumptions:
            x, y = bad_assumptions[0]
            parts.append(f"Incompatible assumptions: '{clip(x, 90)}' vs '{clip(y, 90)}'.")
        ga, gb = GRADE_ORDER[a["grade"]], GRADE_ORDER[b["grade"]]
        owner = owner_of(a["text"] + " " + b["text"]) or "oracle"
        if c["kind"] == "quantity":
            resolution = f"Resolvable by measurement or an estimate from comparable past work; ask {owner.upper()} to establish the figure with its basis."
            target = (owner, f"Resolve the disputed figure ({c['detail']}) on '{', '.join(c['topic'])}' with a stated basis and sources.")
        elif ga != gb:
            strong, weak = (a, b) if ga > gb else (b, a)
            resolution = f"The evidence currently favours {strong['agent'].upper()} ({strong['grade']} vs {weak['grade']}). {weak['agent'].upper()}'s position needs evidence before it can outweigh it."
            target = ("oracle", f"Find evidence for or against: '{clip(weak['text'], 200)}'")
            resolved_n += 1
        elif objective_gap and ga == gb == 2:
            resolution = "Both sides are documented but serve different objectives: this is a value trade-off the user must prioritise, not a factual question."
            target = None
        elif ga == gb == 0:
            resolution = "Neither side cites evidence. The conflict cannot be resolved by argument; obtain evidence before deciding."
            target = ("oracle", f"Gather evidence on '{', '.join(c['topic'])}': {clip(a['text'], 120)} / {clip(b['text'], 120)}")
        else:
            resolution = "Both sides have comparable support; a targeted check of the specific disputed claim is needed."
            target = (owner, f"Verify the disputed claim on '{', '.join(c['topic'])}': {clip(a['text'], 120)} vs {clip(b['text'], 120)}")
        parts.append(resolution)
        sa = grade(ra, ra.result["findings"][a["index"]])[1][:6]
        sb = grade(rb, rb.result["findings"][b["index"]])[1][:6]
        out["sources"].extend(s for s in foreign_sources(ra, sa) + foreign_sources(rb, sb) if s["id"] not in {x["id"] for x in out["sources"]})
        out["findings"].append(finding("conflict", " ".join(parts), [f"{a['agent']}/{s}" for s in sa] + [f"{b['agent']}/{s}" for s in sb] + ["nexus-method"]))
        if target:
            out["next_steps"].append(step("delegation_suggestion", target[1], target[0]))
        out["verification"].append(check(f"conflict:{a['agent']}#{a['index'] + 1}~{b['agent']}#{b['index'] + 1}", "failed", f"{c['kind']} conflict: {c['detail']}"))
    for topic, sup, opp in structured:
        def ev(ps: list[dict]) -> int:
            return sum(len(p.get("evidence", [])) for p in ps)

        text = f"Disagreement on '{topic}': support from {', '.join(p['agent_id'].upper() for p in sup)} (evidence items: {ev(sup)}) vs opposition from {', '.join(p['agent_id'].upper() for p in opp)} (evidence items: {ev(opp)})."
        if len(sup) != len(opp):
            text += f" The {max(len(sup), len(opp))}-to-{min(len(sup), len(opp))} split is not evidence; compare the evidence behind each side."
        if ev(sup) == ev(opp) == 0:
            text += " Neither side cites evidence."
        out["findings"].append(finding("conflict", text, ["task-input", "nexus-method"]))
        out["verification"].append(check(f"conflict:{topic[:60]}", "failed", "Structured positions disagree."))
    # Agreement is not verification.
    stmts = [(o["source"], o.get("model"), o["text"], bool(o.get("evidence"))) for o in opinions]
    stmts += [(c["agent"], models.get(c["agent"]), c["text"], c["grade"] != "unsupported") for c in _claims([r for r in reports if not r.error]) if c["label"] not in {"Recommendation"}]
    groups: list[list[tuple]] = []
    for s in stmts:
        for g in groups:
            if jaccard(content(s[2]), content(g[0][2])) >= 0.5 and overlap(content(s[2]), content(g[0][2])) >= 0.6 and polarity(s[2]) == polarity(g[0][2]) and s[0] not in {x[0] for x in g}:
                g.append(s)
                break
        else:
            groups.append([s])
    echo = 0
    for g in groups:
        if len(g) < 2:
            continue
        backed = [x for x in g if x[3]]
        same_model = {x[1] for x in g if x[1]}
        if not backed:
            echo += 1
            text = f"{len(g)} sources ({', '.join(x[0] for x in g)}) agree that '{clip(g[0][2], 160)}', but none cites independent evidence. Agreement is not verification; the claim remains unsupported."
            if len(same_model) == 1 and all(x[1] for x in g):
                text += f" They share the same underlying model ({next(iter(same_model))}), so their errors are likely correlated."
            out["findings"].append(finding("unverified", text, ["task-input", "nexus-method"]))
        elif len(same_model) == 1 and all(x[1] for x in g) and len(backed) < len(g):
            out["findings"].append(finding("partial", f"Agreement on '{clip(g[0][2], 160)}' comes from sources sharing one model ({next(iter(same_model))}); only {len(backed)} cite evidence. Count it once.", ["task-input", "nexus-method"]))
    if echo:
        out["verification"].append(check("agreement_independence", "failed", f"{echo} claim(s) supported only by agreement among sources without independent evidence."))
    total = len(conflicts) + len(structured)
    unresolved = total - resolved_n
    if total:
        out["limitations"].append(f"{unresolved} of {total} disagreement(s) remain unresolved on the evidence supplied; they are reported, not settled, and the final decision rests with the user.")
        if any(GRADE_ORDER[c["sides"][0]["grade"]] + GRADE_ORDER[c["sides"][1]["grade"]] >= 1 for c in conflicts) and any(c["kind"] == "recommendation" for c in conflicts):
            out["findings"].append(
                finding(
                    "recommendation",
                    "Until the conflicts are resolved, prefer a staged, reversible step that satisfies every constraint raised (for example a limited pilot or validation milestone within the stated budget and timeline) over an irreversible full commitment.",
                    ["nexus-method"],
                )
            )
    else:
        out["findings"].append(finding("analysis", "No direct disagreement was detected between the reports (lexical comparison; implicit conflicts may remain).", ["nexus-method"]))
    out["verification"].append(check("comparison_method", "qualified", "Conflicts were detected from wording, stance and quantities; subtle or implicit disagreements may be missed."))
    out["meta"] = {"conflicts": conflicts, "structured": structured, "echo": echo, "reports": reports}
    return out
