"""Shared test helpers: protocol requests, trusted hosts, in-memory datasets and direct tool runs."""

import asyncio
import io
import json
import tempfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from quantum import execute_task
from quantum.contracts import BUNDLE, check_schema
from quantum.data import ingestion
from quantum.registry import REGISTRY
from quantum.schemas import ExecutionContext, ResourceBudget, TaskRequest
from quantum.state import TaskState

ROOT = Path(__file__).resolve().parents[1]
EXAMPLES = ROOT / "examples"
FAST = ResourceBudget(max_train_seconds=90, isolate_training=False)  # in-process for speed; isolation has its own tests
ALL_PERMS = frozenset({"file_read", "model_training", "model_use", "artifact_write", "benchmark_execute"})


def request(query: str = "Analyse the data", context: dict | None = None, **fields) -> dict:
    r = {"protocol_version": "1.0", "task_id": "test-1", "agent_id": "quantum", "query": query, "objective": fields.pop("objective", query), "context": context or {},
         "constraints": [], "allowed_tools": sorted(REGISTRY), "deadline_seconds": 120, "max_model_calls": 5, "max_output_tokens": 4000}
    r.update(fields)
    return r


def host(**fields) -> ExecutionContext:
    return ExecutionContext(**{"allowed_tools": frozenset(REGISTRY), "permissions": ALL_PERMS, "budget": FAST, "today": date(2026, 12, 1), **fields})


def run(req: dict, ctx: ExecutionContext | None = None, gateway=None):
    return asyncio.run(execute_task(req, ctx or host(), gateway))


def csv_bytes(df: pd.DataFrame) -> bytes:
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode()


def example(name: str) -> bytes:
    return (EXAMPLES / name).read_bytes()


def example_json(name: str):
    return json.loads((EXAMPLES / name).read_text(encoding="utf8"))


def dataset(df: pd.DataFrame, ref: str = "main", **options):
    return ingestion.load(ref, "test.csv", csv_bytes(df), options, ResourceBudget(), date(2026, 12, 1))


def state(datasets: dict | None = None, ctx: ExecutionContext | None = None, query: str = "test", **req_fields) -> TaskState:
    st = TaskState(TaskRequest.parse(request(query, **req_fields)), ctx or host())
    st.usage = {"model_calls": 0, "input_tokens": 0, "output_tokens": 0, "usage_reported_calls": 0, "tools": []}
    for ds in (datasets or {}).values():
        st.datasets[ds.ref] = ds
    return st


def tool(name: str, inputs: dict, st: TaskState) -> dict:
    spec = REGISTRY[name]
    check_schema(inputs, spec.inputs)
    out = spec.run(inputs, st)
    if asyncio.iscoroutine(out):
        out = asyncio.run(out)
    meta = out.pop("meta", None)
    check_schema(out, BUNDLE, output=True)
    out["meta"] = meta
    return out


def texts(out) -> str:
    items = out["findings"] if isinstance(out, dict) else out.findings
    return "\n".join(f["text"] for f in items)


def calc(out, name: str):
    items = out["calculations"] if isinstance(out, dict) else out.calculations
    return next(c for c in items if c["name"] == name)


def tempdir() -> Path:
    return Path(tempfile.mkdtemp(prefix="quantum-test-"))


def classification_frame(n: int = 400, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    x1, x2 = rng.normal(size=n), rng.normal(size=n)
    noise = rng.normal(size=n)
    logit = 2.0 * x1 - 1.5 * x2
    y = (logit + rng.normal(scale=0.7, size=n) > 0).astype(int)
    return pd.DataFrame({"x1": x1.round(5), "x2": x2.round(5), "noise": noise.round(5), "group": rng.choice(["a", "b", "c"], n), "y": y})
