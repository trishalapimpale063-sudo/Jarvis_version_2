"""Record repeatable evaluation and bounded index measurements in this project's reports."""

import asyncio
import json
import platform
import statistics
import sys
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from oracle.evaluation import evaluate
from oracle.records import Index, Source, Passage, now
from challenge import evaluate_challenge


def measure_index():
    sources = [
        Source(
            f"doc://approved/fixture-{d}.txt",
            f"Fixture {d}",
            [
                Passage(
                    f"line {i}",
                    f"Station {d} reported reading {i} for sample marker{i}.",
                )
                for i in range(100)
            ],
            "local",
        )
        for d in range(12)
    ]
    tracemalloc.start()
    t = time.perf_counter()
    idx = Index()
    for s in sources:
        idx.add(s)
    build_ms = (time.perf_counter() - t) * 1000
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    runs = []
    for i in range(100):
        t = time.perf_counter_ns()
        found = idx.search(f"marker{i}", 6)
        runs.append((time.perf_counter_ns() - t) / 1e6)
        if len(found) != 6:
            raise ValueError("Unexpected retrieval count.")
    return {
        "sources": len(sources),
        "passages": len(idx.rows),
        "queries": len(runs),
        "indexed_characters": sum(len(p.text) for s in sources for p in s.passages),
        "index_build_ms_with_tracing": round(build_ms, 3),
        "peak_traced_python_bytes_during_build": peak,
        "median_query_ms": round(statistics.median(runs), 4),
        "max_query_ms": round(max(runs), 4),
    }


async def main():
    result = {
        "recorded_utc": now(),
        "python": platform.python_version(),
        "platform": platform.system(),
        "reference_suite": await evaluate(),
        "challenge": await evaluate_challenge(),
        "index": measure_index(),
    }
    folder = ROOT / "reports"
    folder.mkdir(exist_ok=True)
    target = folder / "measurements.json"
    tmp = target.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf8"
    )
    tmp.replace(target)
    print(
        json.dumps(
            {
                "reference_passes": result["reference_suite"]["passed"],
                "challenge_correct": result["challenge"]["correct"],
                "metrics": result["reference_suite"]["metrics"],
                "index": result["index"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    asyncio.run(main())
