"""Measure warm in-process design tasks and checkout storage without querying a model."""

import asyncio
import json
import platform
import statistics
import time
import tracemalloc
from pathlib import Path

from muse import __version__, execute_task
from muse.evaluation import host, request

ROOT = Path(__file__).resolve().parents[1]


async def measure():
    data = {
        "mode": "website",
        "brief": json.loads((ROOT / "examples" / "museum-brief.json").read_text(encoding="utf8")),
    }
    timings = []
    envelope = request(data)
    for i in range(31):
        start = time.perf_counter_ns()
        result = await execute_task(envelope, host())
        if result.status != "completed":
            raise RuntimeError(result.errors)
        if i:
            timings.append((time.perf_counter_ns() - start) / 1e6)
    tracemalloc.start()
    await execute_task(envelope, host())
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    wheel = next((ROOT / "dist").glob(f"muse_creative_agent-{__version__}-*.whl"), None)
    return {
        "python": platform.python_version(),
        "platform": platform.system(),
        "cases": len(timings),
        "warmups": 1,
        "measurement": "Warm sequential in-process execute_task; fresh host and result per task. No browser, provider or disk export.",
        "median_ms": round(statistics.median(timings), 3),
        "p95_ms": round(sorted(timings)[28], 3),
        "peak_traced_python_bytes_one_task": peak,
        "model_calls": result.usage["model_calls"],
        "source_package_bytes": sum(p.stat().st_size for p in (ROOT / "muse").glob("*") if p.is_file()),
        "development_venv_bytes": sum(p.stat().st_size for p in (ROOT / ".venv").rglob("*") if p.is_file()),
        "wheel_bytes": wheel.stat().st_size if wheel else None,
    }


if __name__ == "__main__":
    print(json.dumps(asyncio.run(measure()), indent=2))
