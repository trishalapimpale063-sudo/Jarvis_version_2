"""Normalise and grade specialist reports (protocol 1.0 AgentResult dicts).

Reports are untrusted data. They are validated against the protocol 1.0 result shape,
scanned for instruction-like text (recorded, never followed) and never rewritten: NEXUS
quotes findings and namespaces their source IDs as ``agent/source-id``.
"""

import re
from dataclasses import dataclass, field

from ..contracts import CALC, CHECK, FINDING, NOTE, SOURCE, STR, arr, check_schema, enum, obj
from ..safety import injection_signals
from ..schemas import Status, TaskError, valid_id

RESULT = obj(
    {
        "protocol_version": {"const": "1.0"},
        "task_id": STR,
        "agent_id": {"type": "string", "pattern": r"^[a-z][a-z0-9_-]{0,31}$"},
        "status": enum(*[s.value for s in Status]),
        "summary": {"type": "string", "maxLength": 20000},
        "findings": arr(FINDING, 120, 0),
        "calculations": arr(CALC, 250, 0),
        "assumptions": arr({"type": "string", "maxLength": 20000}, 100, 0),
        "sources": arr(SOURCE, 100, 0),
        "risks": arr({"type": "string", "maxLength": 20000}, 100, 0),
        "limitations": arr({"type": "string", "maxLength": 20000}, 100, 0),
        "verification": arr(CHECK, 120, 0),
        "suggested_next_steps": arr({"type": "object"}, 60, 0),
        "requires_confirmation": {"type": "boolean"},
        "usage": {"type": "object"},
        "errors": arr({"type": "object"}, 50, 0),
    },
    ["protocol_version", "task_id", "agent_id", "status", "findings"],
)
WRAPPED = obj({"agent_id": STR, "objective": NOTE, "model": STR, "result": {"type": "object"}}, ["result"])
STRONG_KINDS = {
    "supplied_document", "supplied_citation", "host_adapter", "file_snapshot", "dataset", "measurement", "official_statistics",
    "document", "research_document", "web_document", "approved_reference", "primary_source", "observation", "lookup",
}
WEAK_KINDS = {"model_hypothesis", "hypothesis", "assumption", "heuristic", "model_output", "opinion"}
DERIVED_KINDS = {"analytical_method", "task_input", "user_supplied", "approved_memory", "curated_reference", "calculation"}
WEAK_LABELS = {"Unverified", "Assumption", "Hypothesis", "Model hypothesis", "Missing information"}
LABEL_RE = re.compile(r"^\[([^\]]{1,40})\]\s*")


@dataclass
class Report:
    index: int
    agent: str
    task_id: str
    objective: str | None
    model: str | None
    result: dict
    sources: dict = field(default_factory=dict)
    injections: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def ref(self) -> str:
        return f"{self.agent}:{self.task_id}"


def label_of(text: str) -> str | None:
    m = LABEL_RE.match(text)
    return m.group(1) if m else None


def strip_label(text: str) -> str:
    return LABEL_RE.sub("", text, count=1)


def normalise(items: list) -> list[Report]:
    out = []
    for i, item in enumerate(items):
        if not isinstance(item, dict):
            out.append(Report(i, "unknown", f"report-{i}", None, None, {}, error="Report is not a JSON object."))
            continue
        objective = model = None
        if "result" in item:
            try:
                check_schema(item, WRAPPED)
            except TaskError as exc:
                out.append(Report(i, str(item.get("agent_id", "unknown"))[:32], f"report-{i}", None, None, {}, error=str(exc)))
                continue
            objective, model, res = item.get("objective"), item.get("model"), item["result"]
        else:
            res = item
        try:
            check_schema(res, RESULT)
        except TaskError as exc:
            out.append(Report(i, str(res.get("agent_id", "unknown"))[:32], str(res.get("task_id", f"report-{i}"))[:96], objective, model, {}, error=f"Not a protocol 1.0 result: {exc}"))
            continue
        tid = res["task_id"] if valid_id(res["task_id"]) else f"report-{i}"
        r = Report(i, res["agent_id"], tid, objective, model, res, {s["id"]: s for s in res.get("sources", [])})
        blob = " ".join([res.get("summary", ""), *(f["text"] for f in res["findings"]), *res.get("assumptions", []), *res.get("limitations", [])])
        r.injections = injection_signals(blob)
        out.append(r)
    return out


def foreign_sources(report: Report, sids: list[str]) -> list[dict]:
    """Source entries for another agent's sources, namespaced and marked as not re-verified."""
    out = []
    for sid in sids:
        s = report.sources.get(sid)
        if s:
            out.append(
                {
                    "id": f"{report.agent}/{sid}"[:240],
                    "name": f"{report.agent.upper()} source: {s['name']}"[:20000],
                    "date": s.get("date"),
                    "url": s.get("url"),
                    "kind": "specialist_report",
                    "limitation": f"Reported by {report.agent.upper()} (kind: {s['kind']}); NEXUS did not re-fetch or verify it.",
                }
            )
    return out


def grade(report: Report, f: dict) -> tuple[str, list[str], list[str]]:
    """Evidence grade for one finding: documented / derived / unsupported, plus resolved and missing source IDs."""
    label = label_of(f["text"]) or ""
    resolved = [sid for sid in f["source_ids"] if sid in report.sources]
    missing = [sid for sid in f["source_ids"] if sid not in report.sources]
    if label in WEAK_LABELS or not resolved:
        return "unsupported", resolved, missing
    kinds = {report.sources[s]["kind"] for s in resolved}
    has_url = any(report.sources[s].get("url") for s in resolved)
    if kinds & STRONG_KINDS or (has_url and not kinds <= WEAK_KINDS):
        return "documented", resolved, missing
    if kinds <= WEAK_KINDS:
        return "unsupported", resolved, missing
    return "derived", resolved, missing
