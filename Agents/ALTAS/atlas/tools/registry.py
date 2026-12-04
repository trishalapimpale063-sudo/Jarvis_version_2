from ..schemas import TaskError
from . import documents, finance, research
from .contracts import Tool, obj
from .finance import finding


def report(args, ctx, prior):
    if not prior.sources or not (prior.findings or prior.calculations):
        raise TaskError("report_inputs", "Run at least one analytical step before generating a report.")
    lines = ["Financial analysis report"]
    for row in prior.findings:
        lines.append(row["text"] + " [" + ", ".join(row["source_ids"]) + "]")
    for row in prior.calculations:
        lines.append(f"{row['name']} = {row['value']} {row['unit']} ({row['basis']}, {row['formula']})")
    for label in ("assumptions", "risks", "limitations"):
        lines.extend(label.title() + ": " + note for note in getattr(prior, label))
    lines.extend("Verification: " + v["detail"] for v in prior.verification)
    lines.extend("Source: " + s["name"] + " [" + s["id"] + "]" for s in prior.sources)
    content = "\n".join(lines)
    if len(content) > 20000 or len(prior.sources) > 24:
        raise TaskError("report_size", "Split the analysis into smaller reports.")
    return {"findings": [finding(content, [s["id"] for s in prior.sources])]}


REGISTRY = {
    t.name: t
    for t in [
        *finance.TOOLS,
        *documents.TOOLS,
        *research.TOOLS,
        Tool(
            "report_generator",
            "Compose verified task artifacts into an in-memory report.",
            obj({}),
            report,
        ),
    ]
}
