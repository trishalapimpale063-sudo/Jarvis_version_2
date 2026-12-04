"""Reproduce the 15 acceptance scenarios and the complete regression suite."""

import json
import sys
import time
import unittest
from pathlib import Path

from chronos.evaluation import evaluate
from chronos.planning import RECIPES, propose

ROOT = Path(__file__).resolve().parents[1]


class Results(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.passed = []

    def addSuccess(self, test):
        self.passed.append(test.id())
        super().addSuccess(test)


def main():
    started = time.perf_counter()
    acceptance = evaluate()
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), top_level_dir=str(ROOT))
    results = unittest.TextTestRunner(verbosity=1, resultclass=Results).run(suite)
    protocol = [name for name in results.passed if name.startswith("tests.test_protocol.")]
    acceptance["scenarios"].append(
        {
            "scenario": "15_shared_protocol",
            "status": "VERIFIED" if len(protocol) == 2 else "BLOCKED" if results.skipped else "FAILED",
            "observed": protocol,
        }
    )
    plans = [propose("Evaluate the selected planning template", "quality", n) for n in RECIPES]
    tasks = [t for w in plans for t in w.tasks]
    complete = sum(bool(t.output and t.criteria and t.specialist and t.minutes > 0) for t in tasks)
    acceptance.update(
        python=sys.version.split()[0],
        tests_run=results.testsRun,
        tests_passed=len(results.passed),
        skipped=[(t.id(), why) for t, why in results.skipped],
        failures=[t.id() for t, _ in results.failures + results.errors],
        total_wall_seconds=round(time.perf_counter() - started, 4),
        structure_metrics={
            "template_count": len(plans),
            "valid_workflows": sum(len(w.order()) == len(w.tasks) for w in plans),
            "planned_tasks": len(tasks),
            "tasks_with_owner_estimate_output_criteria": complete,
        },
        baseline={"status": "BLOCKED", "reason": "No authorized live model baseline was configured."},
    )
    acceptance["status"] = (
        "FAILED"
        if not results.wasSuccessful() or acceptance["status"] == "FAILED"
        else "PARTIAL"
        if results.skipped
        else "VERIFIED"
    )
    print(json.dumps(acceptance, indent=2))
    return int(acceptance["status"] == "FAILED")


if __name__ == "__main__":
    raise SystemExit(main())
