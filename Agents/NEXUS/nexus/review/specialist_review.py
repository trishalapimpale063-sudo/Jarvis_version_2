"""Independent review of specialist reports.

For each report: objective, findings, the evidence behind each finding, assumptions,
internal consistency, stated limitations, conflicts with other reports, conclusions outside
the reporting specialist's domain, and further verification. Each finding receives one
outcome; outcomes map to protocol verification statuses:

    SUPPORTED                          -> passed
    SUPPORTED_WITH_LIMITATIONS         -> qualified
    REQUIRES_ADDITIONAL_EVIDENCE       -> qualified
    OUTSIDE_REVIEW_SCOPE               -> qualified
    INTERNALLY_INCONSISTENT            -> failed
    CONFLICTS_WITH_OTHER_FINDINGS      -> failed
    CONTRADICTED_BY_AVAILABLE_EVIDENCE -> failed

NEXUS quotes findings verbatim (truncated with an ellipsis), never rewrites them, and does
not claim its judgement overrides a specialist's domain expertise.
"""

import re

from ..collaboration import DOMAINS, PATTERNS, owner_of
from ..contracts import bundle, check, finding, step
from ..safety import injection_signals
from ..schemas import TaskError
from ..text import CERTAINTY, clip, content, negation_conflict, overlap, quantity_conflict
from .consensus import INPUT, find_conflicts
from .reports import Report, foreign_sources, grade, label_of, normalise, strip_label

OUTCOME_STATUS = {
    "SUPPORTED": "passed",
    "SUPPORTED_WITH_LIMITATIONS": "qualified",
    "REQUIRES_ADDITIONAL_EVIDENCE": "qualified",
    "OUTSIDE_REVIEW_SCOPE": "qualified",
    "INTERNALLY_INCONSISTENT": "failed",
    "CONFLICTS_WITH_OTHER_FINDINGS": "failed",
    "CONTRADICTED_BY_AVAILABLE_EVIDENCE": "failed",
}
SEVERITY = ["CONTRADICTED_BY_AVAILABLE_EVIDENCE", "INTERNALLY_INCONSISTENT", "CONFLICTS_WITH_OTHER_FINDINGS", "REQUIRES_ADDITIONAL_EVIDENCE", "OUTSIDE_REVIEW_SCOPE", "SUPPORTED_WITH_LIMITATIONS", "SUPPORTED"]
SPECIALIST_SCOPE = re.compile(r"\b(?:legal(?:ly)?|lawful|unlawful|liabilit\w+|regulat\w+ (?:compliance|approval)|compliant with|medical|diagnos\w+|dosage|clinical|tax law)\b", re.I)
RECOMMENDS = re.compile(r"\b(?:recommend\w*|should|must|best option|go with)\b", re.I)
MAX_FINDING_ENTRIES = 60
BROAD = {"oracle", "nexus"}  # research and review legitimately span every domain


def _report_issues(r: Report) -> list[str]:
    res = r.result
    issues = []
    failed = [v for v in res.get("verification", []) if v["status"] == "failed"]
    if res["status"] == "completed" and failed:
        issues.append(f"status is 'completed' although {len(failed)} of its own verification check(s) failed ({', '.join(v['check'] for v in failed[:3])})")
    calcs: dict[str, set[str]] = {}
    for c in res.get("calculations", []):
        calcs.setdefault(c["name"], set()).add(c["value"])
    dup = [n for n, v in calcs.items() if len(v) > 1]
    if dup:
        issues.append(f"calculation(s) {', '.join(dup[:3])} appear with different values")
    m = CERTAINTY.search(res.get("summary", ""))
    if m and (res.get("limitations") or any(v["status"] != "passed" for v in res.get("verification", []))):
        issues.append(f"the summary uses certainty language ('{m.group(0)}') while the report lists limitations or qualified checks")
    return issues


def review(inputs: dict) -> dict:
    reports = normalise(inputs.get("reports", []))
    if not reports:
        raise TaskError("missing_inputs", "Supply at least one specialist report (protocol 1.0 result) to review.")
    out = bundle()
    conflicts = find_conflicts([r for r in reports if not r.error])
    conflicted: dict[tuple[int, int], list[str]] = {}
    for c in conflicts:
        a, b = c["sides"]
        conflicted.setdefault((a["report"].index, a["index"]), []).append(f"{b['agent'].upper()} finding {b['index'] + 1} ({c['detail']})")
        conflicted.setdefault((b["report"].index, b["index"]), []).append(f"{a['agent'].upper()} finding {a['index'] + 1} ({c['detail']})")
    supplied = inputs.get("evidence", [])
    entries = 0
    verdicts: dict[str, str] = {}
    totals: dict[str, int] = {k: 0 for k in OUTCOME_STATUS}
    for r in reports:
        if r.error:
            out["findings"].append(finding("missing", f"Report {r.index + 1} from {r.agent.upper()} was not reviewed: {r.error}", ["task-input"]))
            out["verification"].append(check(f"review:{r.agent}:report-{r.index + 1}", "qualified", "OUTSIDE_REVIEW_SCOPE: malformed report."))
            verdicts[r.ref] = "OUTSIDE_REVIEW_SCOPE"
            continue
        res = r.result
        findings = res["findings"]
        if r.injections:
            out["findings"].append(finding("issue", f"{r.agent.upper()}'s report contains instruction-like text ({'; '.join(repr(s) for s in r.injections[:2])}). It was treated as data and not followed; the affected findings deserve extra scrutiny.", ["task-input"]))
        report_issues = _report_issues(r)
        weak_n = 0
        outcomes: list[str] = []
        for i, f in enumerate(findings):
            text = strip_label(f["text"])
            g, resolved, missing = grade(r, f)
            label = label_of(f["text"]) or ""
            reasons: list[str] = []
            contra = [e for e in supplied if f"{r.agent}#{i + 1}" in e.get("contradicts", []) or negation_conflict(e["text"], text, 0.6) or quantity_conflict(e["text"], text)]
            internal = [j for j, other in enumerate(findings) if j != i and (negation_conflict(text, strip_label(other["text"])) or quantity_conflict(text, strip_label(other["text"])))]
            own_failed = [v for v in res.get("verification", []) if v["status"] == "failed" and overlap(content(v["detail"]), content(text)) >= 0.5]
            if label == "Contradicted" or contra or own_failed:
                outcome = "CONTRADICTED_BY_AVAILABLE_EVIDENCE"
                if contra:
                    reasons.append("contradicted by supplied evidence " + ", ".join(e["id"] for e in contra[:3]))
                if own_failed:
                    reasons.append(f"its own check '{own_failed[0]['check']}' failed")
                if label == "Contradicted":
                    reasons.append("the specialist itself labels it contradicted")
            elif internal:
                outcome = "INTERNALLY_INCONSISTENT"
                reasons.append("conflicts with finding(s) " + ", ".join(str(j + 1) for j in internal[:3]) + " of the same report")
            elif (r.index, i) in conflicted:
                outcome = "CONFLICTS_WITH_OTHER_FINDINGS"
                reasons.append("disagrees with " + "; ".join(conflicted[(r.index, i)][:2]))
            elif injection_signals(text):
                outcome = "REQUIRES_ADDITIONAL_EVIDENCE"
                reasons.append("contains instruction-like text, which is not evidence and was not followed")
            elif SPECIALIST_SCOPE.search(text):
                outcome = "OUTSIDE_REVIEW_SCOPE"
                reasons.append("legal, regulatory or medical correctness needs a qualified professional; NEXUS checked only its provenance")
            elif g == "unsupported":
                outcome = "REQUIRES_ADDITIONAL_EVIDENCE"
                reasons.append("labelled " + label if label in {"Unverified", "Assumption", "Hypothesis", "Model hypothesis", "Missing information"} else "no resolvable non-hypothetical source")
                if missing:
                    reasons.append(f"cites source ID(s) absent from the report: {', '.join(missing[:3])}")
            else:
                outcome = "SUPPORTED" if g == "documented" and label not in {"Partially supported"} else "SUPPORTED_WITH_LIMITATIONS"
                if g == "derived":
                    reasons.append("derived from task input or calculation, not independent evidence")
                if label == "Partially supported":
                    reasons.append("the specialist labels it partially supported")
                if missing:
                    outcome = "SUPPORTED_WITH_LIMITATIONS"
                    reasons.append(f"cites missing source ID(s): {', '.join(missing[:3])}")
                cert = CERTAINTY.search(text)
                if cert and (res.get("limitations") or g != "documented"):
                    outcome = "SUPPORTED_WITH_LIMITATIONS"
                    reasons.append(f"certainty language ('{cert.group(0)}') exceeds the evidence")
            owner = owner_of(text, exclude=r.agent)
            own_domain = None if r.agent in BROAD else PATTERNS.get(r.agent)
            if owner and own_domain and not own_domain.search(text) and outcome in {"SUPPORTED", "SUPPORTED_WITH_LIMITATIONS", "REQUIRES_ADDITIONAL_EVIDENCE"}:
                reasons.append(f"this conclusion lies in {owner.upper()}'s domain ({DOMAINS[owner][0]}), outside {r.agent.upper()}'s")
                outcome = "REQUIRES_ADDITIONAL_EVIDENCE"
                out["next_steps"].append(step("delegation_suggestion", f"Verify {r.agent.upper()}'s claim: '{clip(text, 200)}'", owner))
            if RECOMMENDS.search(text) and g == "unsupported" and outcome == "REQUIRES_ADDITIONAL_EVIDENCE":
                reasons.append("a recommendation that outruns its evidence")
            if g == "unsupported":
                weak_n += 1
            outcomes.append(outcome)
            totals[outcome] += 1
            if outcome != "SUPPORTED" and entries < MAX_FINDING_ENTRIES:
                entries += 1
                sids = [f"{r.agent}/{s}" for s in resolved[:6]]
                out["sources"].extend(foreign_sources(r, resolved[:6]))
                out["findings"].append(finding("review", f"{outcome} — {r.agent.upper()} finding {i + 1}: «{clip(text, 300)}». Reason: {'; '.join(reasons) or 'see review method'}.", sids + ["nexus-method"]))
                out["verification"].append(check(f"review:{r.agent}#{i + 1}", OUTCOME_STATUS[outcome], f"{outcome}: {'; '.join(reasons)[:500]}"))
        if weak_n and not res.get("limitations"):
            report_issues.append(f"{weak_n} finding(s) lack evidence but the report states no limitations")
        verdict = min(outcomes, key=SEVERITY.index) if outcomes else "REQUIRES_ADDITIONAL_EVIDENCE"
        if report_issues:
            verdict = "INTERNALLY_INCONSISTENT" if SEVERITY.index("INTERNALLY_INCONSISTENT") < SEVERITY.index(verdict) else verdict
        verdicts[r.ref] = verdict
        counts = {k: outcomes.count(k) for k in SEVERITY if outcomes.count(k)}
        head = f"{r.agent.upper()} report ({r.task_id}){' — objective: ' + clip(r.objective, 120) if r.objective else ''}: overall {verdict}. {len(findings)} finding(s): " + ", ".join(f"{v} {k.lower().replace('_', ' ')}" for k, v in counts.items()) + "."
        if report_issues:
            head += " Report-level issues: " + "; ".join(report_issues) + "."
        if res.get("assumptions"):
            head += f" It rests on {len(res['assumptions'])} stated assumption(s), e.g. '{clip(res['assumptions'][0], 100)}'."
        head += f" Stated limitations: {len(res.get('limitations', []))}."
        out["findings"].insert(0, finding("review", head, ["task-input", "nexus-method"]))
        out["verification"].append(check(f"review:{r.agent}:overall", OUTCOME_STATUS[verdict], f"{verdict}" + (f"; {'; '.join(report_issues)}" if report_issues else "")))
        if verdict in {"REQUIRES_ADDITIONAL_EVIDENCE", "CONTRADICTED_BY_AVAILABLE_EVIDENCE"} and r.agent != "oracle":
            out["next_steps"].append(step("delegation_suggestion", f"Find independent evidence for the unsupported findings in {r.agent.upper()}'s report on: {clip(r.objective or res.get('summary', '') or r.task_id, 200)}", "oracle"))
        if verdict == "INTERNALLY_INCONSISTENT":
            out["next_steps"].append(step("delegation_suggestion", f"Re-check the internally inconsistent results of task {r.task_id}: {'; '.join(report_issues)[:300] or 'conflicting findings'}", r.agent if r.agent in DOMAINS else "oracle"))
    if entries >= MAX_FINDING_ENTRIES:
        out["limitations"].append(f"Only the first {MAX_FINDING_ENTRIES} non-supported findings are itemised; totals cover all findings.")
    out["findings"].append(finding("analysis", "Review totals: " + ", ".join(f"{v} {k}" for k, v in totals.items() if v) + ". Outcomes assess evidence and consistency, not domain correctness; the specialists remain the domain experts and the decision remains the user's.", ["nexus-method"]))
    out["limitations"].append("NEXUS reviewed the reports as supplied; it did not re-run the specialists' tools or re-fetch their sources.")
    out["meta"] = {"verdicts": verdicts, "totals": totals, "conflicts": conflicts}
    return out


__all__ = ["INPUT", "review"]
