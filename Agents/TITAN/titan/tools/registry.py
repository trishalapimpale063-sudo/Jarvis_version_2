"""Typed tool registry. No tool executes shell commands or model-generated code."""

from typing import Any

from ..schemas import TaskError
from . import (
    business_math,
    business_models,
    competitor_analysis,
    customer_analysis,
    data_analysis,
    idea_validation,
    market_sizing,
    marketing_metrics,
    pricing,
    product_strategy,
    research,
    roadmap,
    strategic_frameworks,
)
from .common import LABELS, base, finding
from .contracts import Tool, obj


def report(args: dict, ctx: Any, prior: Any) -> dict:
    """Compose already-verified artifacts of this task into one Markdown report."""
    if not prior.findings and not prior.calculations:
        raise TaskError("report_inputs", "Run at least one analytical step before generating a report.")
    lines = ["# TITAN business analysis report", ""]
    for label in LABELS:
        rows = [f for f in prior.findings if f["text"].startswith(f"[{label}]")]
        if rows:
            lines += [f"## {label}", *(f"- {r['text'][len(label) + 3:]} [{', '.join(r['source_ids'])}]" for r in rows), ""]
    if prior.calculations:
        lines += ["## Calculations", "| Name | Value | Unit | Basis | Formula |", "|---|---|---|---|---|"]
        lines += [f"| {c['name']} | {c['value']} | {c['unit']} | {c['basis']} | {c['formula']} |" for c in prior.calculations]
        lines.append("")
    for title in ("assumptions", "risks", "limitations"):
        items = getattr(prior, title)
        if items:
            lines += [f"## {title.title()}", *(f"- {x}" for x in items), ""]
    if prior.verification:
        lines += ["## Verification", *(f"- {v['status']}: {v['check']} — {v['detail']}" for v in prior.verification), ""]
    if prior.suggested_next_steps:
        lines += ["## Suggested next steps"]
        lines += [f"- {s.get('agent_id', s['type']).upper() if 'agent_id' in s else s['type'].replace('_', ' ')}: {s['objective']}" for s in prior.suggested_next_steps]
        lines.append("")
    lines += ["## Sources", *(f"- [{s['id']}] {s['name']}" + (f" ({s['date']})" if s["date"] else "") + (f" {s['url']}" if s["url"] else "") for s in prior.sources)]
    content = "\n".join(lines)
    if len(content) > 20000:
        raise TaskError("report_size", "The report exceeds 20,000 characters. Split the analysis into smaller tasks.")
    out = base()
    out["sources"] = []
    out["findings"].append(finding(content.replace("# TITAN", "TITAN", 1), "Calculated", [s["id"] for s in prior.sources][:24] or ["task-input"]))
    if not prior.sources:
        out["sources"] = base()["sources"]
    return out


REPORT = Tool(
    "business_report_generator",
    "Compose this task's verified findings, calculations, assumptions, risks, sources and next steps into a Markdown report.",
    obj({}),
    report,
    category="report",
)

REGISTRY: dict[str, Tool] = {
    t.name: t
    for t in [
        idea_validation.TOOL,
        idea_validation.COMPARATOR,
        market_sizing.TOOL,
        competitor_analysis.TOOL,
        customer_analysis.TOOL,
        business_models.TOOL,
        product_strategy.TOOL,
        pricing.TOOL,
        marketing_metrics.TOOL,
        business_math.TOOL,
        strategic_frameworks.TOOL,
        strategic_frameworks.RISK_TOOL,
        research.TOOL,
        data_analysis.TOOL,
        roadmap.TOOL,
        REPORT,
    ]
}
