import asyncio
from datetime import date
from typing import Any

from titan import execute_task
from titan.schemas import ExecutionContext
from titan.tools.registry import REGISTRY

ALL = frozenset(REGISTRY)
TODAY = date(2026, 11, 29)


def request(query: str, **kw: Any) -> dict:
    base = {
        "protocol_version": "1.0",
        "task_id": kw.pop("task_id", "test-1"),
        "agent_id": "titan",
        "query": query,
        "objective": kw.pop("objective", query),
        "allowed_tools": kw.pop("allowed_tools", sorted(ALL)),
    }
    base.update(kw)
    return base


def context(**kw: Any) -> ExecutionContext:
    kw.setdefault("allowed_tools", ALL)
    kw.setdefault("today", TODAY)
    return ExecutionContext(**kw)


def run(req: dict, ctx: ExecutionContext | None = None, gateway: Any = None) -> Any:
    return asyncio.run(execute_task(req, ctx or context(), gateway))


def tool(name: str, inputs: dict, ctx: ExecutionContext | None = None) -> dict:
    out = REGISTRY[name].run(inputs, ctx or context(), None)
    if asyncio.iscoroutine(out):
        out = asyncio.run(out)
    return out


def calc(out: dict, name: str) -> str:
    return next(c["value"] for c in out["calculations"] if c["name"] == name)


def texts(out: Any) -> str:
    rows = out["findings"] if isinstance(out, dict) else out.findings
    return "\n".join(f["text"] for f in rows)


def checks(out: Any, status: str | None = None) -> list[str]:
    rows = out["verification"] if isinstance(out, dict) else out.verification
    return [v["check"] for v in rows if status is None or v["status"] == status]


BRIEF = {
    "idea": "Done-for-you website builds for independent physiotherapy clinics, delivered in one week",
    "problem": "Clinic owners lose bookings because their sites are outdated and lack online booking",
    "target_customer": "Independent physiotherapy clinics with 1-5 practitioners in Pune",
    "solution": "Template-based sites with integrated booking, built with AI-assisted tooling",
    "existing_alternatives": ["DIY website builders", "Freelance developers", "Local agencies"],
    "differentiation": "Clinic-specific templates with booking and reminder setup included, live in seven days",
    "channels": ["Direct outreach to clinics", "Referrals from physiotherapy associations"],
    "business_type": "b2b",
    "stage": "validation",
    "resources": {"budget": "50000", "currency": "INR", "hours_per_week": 15, "months": 6, "skills": ["web development", "sales"]},
    "demand_evidence": [
        {"type": "interviews", "count": 12, "description": "12 clinic owners interviewed about bookings"},
        {"type": "preorders", "count": 3, "description": "3 clinics paid a deposit"},
    ],
    "willingness_to_pay": [{"amount": "25000", "currency": "INR", "period": "one_time", "source": "preorder", "count": 3}],
    "startup_costs": [{"name": "Templates and tools", "amount": "15000"}, {"name": "Hosting for pilots", "amount": "5000"}],
    "technical_requirements": "Static site templates, booking integration, hosting",
    "operations_notes": "Founder builds each site; booking setup is scripted",
    "competitors": ["Agency A", "Freelancer marketplace B"],
}
