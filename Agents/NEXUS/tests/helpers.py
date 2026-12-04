"""Shared helpers: protocol requests, trusted hosts and direct tool runs."""

import asyncio
import json
from pathlib import Path

from nexus import execute_task
from nexus.contracts import BUNDLE, check_schema
from nexus.registry import REGISTRY
from nexus.schemas import ExecutionContext

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"


def example(name: str) -> dict:
    return json.loads((EXAMPLES / name).read_text(encoding="utf8"))


def request(query: str = "Compare the options", context: dict | None = None, **fields) -> dict:
    r = {
        "protocol_version": "1.0",
        "task_id": "test-1",
        "agent_id": "nexus",
        "query": query,
        "objective": fields.pop("objective", query),
        "context": context or {},
        "constraints": [],
        "allowed_tools": sorted(REGISTRY),
        "deadline_seconds": 30,
        "max_model_calls": 5,
        "max_output_tokens": 4000,
    }
    r.update(fields)
    return r


def host(**fields) -> ExecutionContext:
    return ExecutionContext(**{"allowed_tools": frozenset(REGISTRY), **fields})


def run(req: dict, ctx: ExecutionContext | None = None, gateway=None):
    return asyncio.run(execute_task(req, ctx or host(), gateway))


def tool(name: str, inputs: dict) -> dict:
    spec = REGISTRY[name]
    check_schema(inputs, spec.inputs)
    out = spec.run(inputs)
    meta = out.pop("meta", None)
    check_schema(out, BUNDLE, output=True)
    out["meta"] = meta
    return out


def texts(out) -> str:
    items = out["findings"] if isinstance(out, dict) else out.findings
    return "\n".join(f["text"] for f in items)


def calc_value(out, name: str) -> str:
    items = out["calculations"] if isinstance(out, dict) else out.calculations
    return next(c["value"] for c in items if c["name"] == name)
