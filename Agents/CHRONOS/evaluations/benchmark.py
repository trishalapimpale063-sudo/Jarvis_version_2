"""Run from the repository root with python -B -m evaluations.benchmark."""

import json
import platform
import sqlite3
import statistics
import tempfile
import time
import tracemalloc
from pathlib import Path

from chronos.planning import propose
from chronos.repository import Repository
from chronos.scheduling import critical_path, schedule
from chronos.workflow import Workflow


def sample(call, count):
    durations = []
    for _ in range(count):
        begin = time.perf_counter_ns()
        call()
        durations.append((time.perf_counter_ns() - begin) / 1e6)
    return {
        "count": count,
        "median_ms": round(statistics.median(durations), 4),
        "p95_ms": round(sorted(durations)[(95 * count + 99) // 100 - 1], 4),
    }


def main():
    w = propose("Build an application", "benchmark")
    fixture = w.document()
    fixture["tasks"] = [
        dict(fixture["tasks"][0], id=f"t{i:03}", needs=[f"t{i - 8:03}"] if i >= 8 else [])
        for i in range(128)
    ]
    fixture.update(milestones={}, capacities={"slots": 4})
    large = Workflow.parse(fixture)
    start = "2026-12-01T09:00:00Z"
    rows = {
        "python": platform.python_version(),
        "sqlite": sqlite3.sqlite_version,
        "system": platform.system(),
        "workload": "128 tasks, eight chains of 16, four slots; 30 samples per CPU operation",
        "validate": sample(lambda: Workflow.parse(fixture), 30),
        "schedule": sample(lambda: schedule(large, start), 30),
        "critical_path": sample(lambda: critical_path(large), 30),
    }
    tracemalloc.start()
    schedule(large, start)
    rows["schedule_peak_traced_bytes"] = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "ops.db"
        r = Repository(path)
        rows["empty_db_bytes"] = path.stat().st_size
        r.create(w)
        r.control(w.id, "authorize")
        rows["inspect_six_tasks"] = sample(lambda: r.inspect(w.id), 30)
        while c := r.claim(w.id, "fixture", {"delegate", "verify"}):
            ids = (w.id, c["task"], c["attempt"])
            r.report(*ids, "local-fixture-receipt")
            r.verify(
                *ids,
                lambda p, k, a, receipt, criteria: (
                    {x: "local-fixture-check" for x in criteria},
                    "pass",
                ),
            )
        rows["six_verified_fixture_tasks_db_bytes"] = path.stat().st_size
    return rows


if __name__ == "__main__":
    print(json.dumps(main(), indent=2))
