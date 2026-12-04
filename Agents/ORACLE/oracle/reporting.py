"""Export a source-linked research package while preserving the closed wire envelope."""

import csv
import io
import json
import re
from dataclasses import asdict, dataclass, field

from .records import cite
from .schemas import AgentResult
from .verification import suitable


@dataclass
class Report:
    result: AgentResult
    question: str = ""
    mode: str = ""
    methodology: list = field(default_factory=list)
    branches: list = field(default_factory=list)
    catalog: dict = field(default_factory=dict)
    evidence: dict = field(default_factory=dict)
    claims: list = field(default_factory=list)
    conflicts: list = field(default_factory=list)
    comparison: list = field(default_factory=list)
    studies: dict = field(default_factory=dict)
    technology: list = field(default_factory=list)
    graph: dict = field(default_factory=lambda: {"nodes": [], "edges": []})
    diagnostics: dict = field(default_factory=dict)

    def add_evidence(self, index, row):
        if not cite(index, row) or not suitable(row.text):
            raise ValueError("Citation failed source and passage validation.")
        self.evidence[row.id] = {"id": row.id, **asdict(row)}
        return row.id

    def graph_data(self):
        nodes, edges = {}, set()

        def node(kind, key, label):
            nodes[key] = {"id": key, "type": kind, "label": label}
            return key

        def link(a, rel, b):
            edges.add((a, rel, b))

        root = node("question", "question", self.question)
        for sid, s in self.catalog.items():
            node("source", sid, s["title"])
        for eid, e in self.evidence.items():
            node("passage", eid, e["text"])
            link(eid, "extracted_from", e["source_id"])
        for i, c in enumerate(self.claims):
            cid = node("claim", f"claim-{i}", c["claim"])
            link(root, "investigates", cid)
            outcome = node("conclusion", f"verdict-{i}", c["status"])
            link(outcome, "assesses", cid)
            for key in ("supports", "opposes", "contextual"):
                for eid in c[key]:
                    link(eid, key, cid)
        for i, c in enumerate(self.conflicts):
            link(c["left"], "conflicts_with", c["right"])
        for i, f in enumerate(self.result.findings):
            fid = node("finding", f"finding-{i}", f["text"])
            link(root, "reports", fid)
            for sid in f["source_ids"]:
                link(fid, "cites", sid)
        for i, a in enumerate(self.result.assumptions):
            link(root, "assumes", node("assumption", f"assumption-{i}", a))
        return {
            "nodes": list(nodes.values()),
            "edges": [{"from": a, "relation": r, "to": b} for a, r, b in sorted(edges)],
        }

    def export(self):
        return {**asdict(self), "result": self.result.to_dict()}

    def render(self, kind="markdown"):
        if kind == "json":
            return json.dumps(
                self.export(), ensure_ascii=False, indent=2, allow_nan=False
            )
        if kind == "wire":
            return json.dumps(
                self.result.to_dict(), ensure_ascii=False, indent=2, allow_nan=False
            )
        if kind == "text":
            lines = [self.result.summary]
            lines.extend(
                f["text"] + " " + " ".join(f["source_ids"])
                for f in self.result.findings
            )
            lines.extend(self.result.limitations)
            return "\n".join(lines)
        if kind == "csv":
            output = io.StringIO(newline="")
            w = csv.writer(output)
            w.writerow(
                [
                    "evidence_id",
                    "source_id",
                    "location",
                    "excerpt",
                    "access",
                    "retrieved",
                ]
            )
            for e in self.evidence.values():
                s = self.catalog[e["source_id"]]
                values = [
                    e["id"],
                    e["source_id"],
                    e["location"],
                    e["text"],
                    s["access"],
                    s["retrieved"],
                ]
                w.writerow(
                    [
                        "'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v
                        for v in values
                    ]
                )
            return output.getvalue()

        def literal(v):
            # Escape external text before inserting it into Markdown.
            return re.sub(
                r"([\\\[\]()!<>*_#|~\x60])", r"\\\1", " ".join(str(v).split())
            )

        parts = [
            "# " + literal(self.question or "Research result"),
            "",
            literal(self.result.summary),
        ]

        def section(name, rows):
            if rows:
                parts.extend(["", "## " + name, "", *["- " + literal(r) for r in rows]])

        section("Method", self.methodology)
        section(
            "Findings",
            [
                f["text"] + " " + " ".join("[" + s + "]" for s in f["source_ids"])
                for f in self.result.findings
            ],
        )
        section(
            "Evidence",
            [
                f"{e['text']} [{e['source_id']}, {e['location']}]"
                for e in self.evidence.values()
            ],
        )
        section(
            "Comparison",
            [
                f"{row['criterion']} / {cell['subject']} — "
                + (", ".join(cell["evidence_ids"]) or "missing evidence")
                for row in self.comparison
                for cell in row["subjects"]
            ],
        )
        section(
            "Study methods and limitations",
            [
                f"{self.catalog[sid]['title']} — {field}: {entry['quote']} [{sid}, {entry['location']}]"
                for sid, details in self.studies.items()
                for field, entry in details.items()
                if entry
            ],
        )
        section(
            "Unresolved research questions",
            [b["question"] for b in self.branches if not b["relevant_evidence"]],
        )
        section(
            "Verification",
            [
                c["detail"]
                for c in self.result.verification
                if c["check"] == "candidate_citation"
            ],
        )
        section("Limitations", self.result.limitations)
        section(
            "Next steps", [r["objective"] for r in self.result.suggested_next_steps]
        )
        section(
            "Sources",
            [
                f"{s['id']} — {s['title']}. {s['uri']} ({s['access']}, retrieved {s['retrieved']})"
                for s in self.catalog.values()
            ],
        )
        return "\n".join(parts) + "\n"


def source_record(source, reasons):
    return {
        "id": source.id,
        "uri": source.uri,
        "title": source.title,
        "organization": source.organization,
        "category": source.category,
        "published": source.published,
        "event": source.event,
        "effective": source.effective,
        "retrieved": source.retrieved,
        "access": source.access,
        "provider": source.provider,
        "origin": source.origin,
        "assessment": reasons,
        "metadata": source.metadata,
    }


def wire_source(s):
    return {
        "id": s["id"],
        "name": s["title"],
        "date": s["published"],
        "url": None if s["uri"].startswith("doc:") else s["uri"],
        "kind": s["category"] or "unclassified",
        "limitation": " ".join(s["assessment"]) or "Source assessment unavailable.",
    }
