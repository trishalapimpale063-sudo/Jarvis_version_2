"""Reproduce controlled evaluation and paired index timings. Writes JSON to stdout."""

import asyncio
import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from forge.evaluation import FILES, evaluate_suite
from forge.index import _cache, _lock, inventory
from forge.workspace import Workspace


def benchmark(parent=None):
    with tempfile.TemporaryDirectory(dir=parent) as td:
        root = Path(td)
        for name, src in FILES.items():
            path = root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(src.encode())
        cold, warm = [], []
        for _ in range(9):
            with _lock:
                _cache.clear()
            for results in (cold, warm):
                ws = Workspace(root)
                start = time.perf_counter_ns()
                index, hits = inventory(ws)
                ms = (time.perf_counter_ns() - start) / 1e6
                results.append(
                    {"ms": ms, "hits": hits, "source_files": len(index), "bytes_read": ws.bytes_read}
                )
        return {
            "cold": cold,
            "warm": warm,
            "cold_median_ms": statistics.median(x["ms"] for x in cold),
            "warm_median_ms": statistics.median(x["ms"] for x in warm),
            "method": "Nine paired index calls on identical fixture bytes in one process. Clear parsed summaries before each pair; OS disk caches are uncontrolled.",
        }


if __name__ == "__main__":
    result = asyncio.run(evaluate_suite())
    result["paired_index"] = benchmark()
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(int(result["failed"] > 0))
