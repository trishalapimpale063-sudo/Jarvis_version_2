"""Measure import time, per-task latency and peak Python memory; write evaluations/performance.json.

    python -m evaluations.measure
"""

import asyncio
import json
import platform
import statistics
import subprocess
import sys
import time
import tracemalloc
from importlib.metadata import distributions
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evaluations.cases import MATRIX, REPORTS, SCENARIOS  # noqa: E402
from nexus import execute_task  # noqa: E402
from nexus.registry import REGISTRY  # noqa: E402
from nexus.schemas import ExecutionContext  # noqa: E402

ALLOC16 = {"allocation": {"currency": "USD", "budget": 5000, "hours_available": 200, "benefit_unit": "points", "options": [{"id": f"o{i}", "name": f"Option {i}", "cost": 300 + 37 * i, "hours": 10 + i, "benefit": 20 + (i * 7) % 13} for i in range(16)]}}
TORNADO8 = {"sensitivity": {"operation": "tornado", "variables": {f"v{i}": {"base": 10, "low": 5, "high": 15} for i in range(8)}, "alternatives": {"a": " + ".join(f"v{i}" for i in range(8)), "b": " + ".join(f"{i % 3 + 1} * v{i}" for i in range(8)) + " - 60"}}}
REVIEW12 = {"reports": (REPORTS["reports"] * 3)[:12]}
WORKLOADS = {
    "decision_matrix_with_sensitivity": ("Which setup?", MATRIX),
    "scenario_comparison": ("Compare across scenarios", SCENARIOS),
    "specialist_review_4_reports": ("Review the reports", REPORTS),
    "specialist_review_12_reports": ("Review the reports", REVIEW12),
    "free_text_first_principles": ("My JARVIS application occupies 5 GB. I think I need a more powerful computer.", {}),
    "allocation_16_options_65536_subsets": ("Allocate the budget", ALLOC16),
    "tornado_8_variables_256_corners": ("How sensitive is this?", TORNADO8),
}


def req(query: str, context: dict) -> dict:
    return {"protocol_version": "1.0", "task_id": "perf", "agent_id": "nexus", "query": query, "objective": query, "context": json.loads(json.dumps(context)), "allowed_tools": sorted(REGISTRY)}


async def timed(query: str, context: dict, runs: int) -> dict:
    host = ExecutionContext(allowed_tools=frozenset(REGISTRY))
    times, status = [], None
    for _ in range(runs):
        t = time.perf_counter()
        r = await execute_task(req(query, context), host)
        times.append((time.perf_counter() - t) * 1000)
        status = r.status
    tracemalloc.start()
    await execute_task(req(query, context), host)
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    times.sort()
    return {"status": str(status), "runs": runs, "median_ms": round(statistics.median(times), 2), "p95_ms": round(times[max(0, int(runs * 0.95) - 1)], 2), "max_ms": round(times[-1], 2), "peak_python_alloc_kib": round(peak / 1024, 1)}


def import_time(runs: int = 7) -> dict:
    def once(code: str) -> float:
        t = time.perf_counter()
        subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, check=True)
        return (time.perf_counter() - t) * 1000

    base = statistics.median(once("pass") for _ in range(runs))
    full = statistics.median(once("import nexus, nexus.__main__") for _ in range(runs))
    return {"interpreter_only_ms": round(base, 1), "with_nexus_import_ms": round(full, 1), "nexus_import_overhead_ms": round(full - base, 1), "runs": runs}


def main() -> int:
    out = {"python": sys.version.split()[0], "platform": platform.platform(), "processor": platform.processor(), "import": import_time(), "workloads": {}}
    for name, (q, ctx) in WORKLOADS.items():
        out["workloads"][name] = asyncio.run(timed(q, ctx, 5 if "16" in name or "256" in name else 20))
    src = [p for p in (ROOT / "nexus").rglob("*") if p.is_file() and "__pycache__" not in p.parts]
    out["package"] = {"files": len(src), "bytes": sum(p.stat().st_size for p in src)}
    out["installed_distributions"] = sorted(f"{d.metadata['Name']}=={d.version}" for d in distributions())
    (ROOT / "evaluations" / "performance.json").write_text(json.dumps(out, indent=2), encoding="utf8")
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
