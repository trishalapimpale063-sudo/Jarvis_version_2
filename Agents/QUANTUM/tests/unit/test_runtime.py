import asyncio
import importlib.metadata
import importlib.util
import time
import unittest

from quantum.runtime import budgets, hardware
from quantum.runtime.sandbox import run_isolated, run_job
from quantum.schemas import ResourceBudget, TaskError

from ..helpers import state, tool

PROBE = "quantum.runtime.sandbox:probe_job"


class SandboxTests(unittest.TestCase):
    def test_runs_and_reports_resources(self):
        out = asyncio.run(run_isolated(PROBE, {"kind": "sleep", "seconds": 0.1}, ResourceBudget(max_train_seconds=30)))
        self.assertEqual(out["result"], {"slept": 0.1})
        self.assertEqual(out["resources"]["isolation"], "child_process")

    def test_time_limit_kills_child(self):
        t = time.monotonic()
        with self.assertRaises(TaskError) as cm:
            asyncio.run(run_isolated(PROBE, {"kind": "sleep", "seconds": 60}, ResourceBudget(max_train_seconds=2)))
        self.assertEqual(cm.exception.code, "resource_limit")
        self.assertLess(time.monotonic() - t, 10)

    @unittest.skipUnless(importlib.util.find_spec("psutil"), "the RAM limit is measured with psutil (the hardware "
                         "or test extra); without it only time, CPU threads and cancellation are enforced")
    def test_ram_limit_kills_child(self):
        with self.assertRaises(TaskError) as cm:
            asyncio.run(run_isolated(PROBE, {"kind": "allocate", "steps": 30, "step_mb": 40}, ResourceBudget(max_ram_mb=350, max_train_seconds=60)))
        self.assertEqual(cm.exception.code, "resource_limit")
        self.assertIn("resident memory", str(cm.exception))

    def test_cancellation_kills_child(self):
        async def go():
            cancel = asyncio.Event()
            task = asyncio.create_task(run_isolated(PROBE, {"kind": "sleep", "seconds": 60}, ResourceBudget(max_train_seconds=60), cancel))
            await asyncio.sleep(1.0)
            cancel.set()
            await task

        t = time.monotonic()
        with self.assertRaises(asyncio.CancelledError):
            asyncio.run(go())
        self.assertLess(time.monotonic() - t, 10)

    def test_errors_and_allowlist(self):
        with self.assertRaises(TaskError) as cm:
            asyncio.run(run_isolated(PROBE, {"kind": "fail"}, ResourceBudget()))
        self.assertIn("probe failure", str(cm.exception))
        with self.assertRaises(TaskError) as cm:
            asyncio.run(run_isolated("os:system", "echo pwned", ResourceBudget()))
        self.assertEqual(cm.exception.code, "forbidden_target")
        with self.assertRaises(TaskError):
            asyncio.run(run_job("builtins:eval", "1+1", ResourceBudget(isolate_training=False)))

    def test_in_process_time_limit(self):
        with self.assertRaises(TaskError) as cm:
            asyncio.run(run_job(PROBE, {"kind": "sleep", "seconds": 3}, ResourceBudget(isolate_training=False), seconds=0.5))
        self.assertEqual(cm.exception.code, "resource_limit")


class BudgetTests(unittest.TestCase):
    def test_violations(self):
        b = ResourceBudget()
        est = budgets.estimate_training(1000, 20, ["dummy", "logistic_regression"], 5)
        self.assertEqual(budgets.violations(b, rows=1000, columns=20, candidates=1, estimate=est), [])
        big = budgets.estimate_training(900_000, 400, ["svm", "random_forest"], 10, 100)
        v = budgets.violations(b, rows=900_000, columns=400, candidates=2, search_iterations=100, estimate=big)
        self.assertTrue(any("search" in x for x in v))
        self.assertTrue(any("RAM" in x or "training time" in x for x in v))
        self.assertTrue(budgets.violations(b, gpu=True))
        self.assertTrue(budgets.violations(b, disk_mb=999))

    def test_hardware_inspection(self):
        hw = hardware.inspect()
        self.assertGreaterEqual(hw["cpu_logical"], 1)
        self.assertIn("usable_for_training", hw["gpu"])
        self.assertEqual(hw["core_libraries"]["scikit-learn"], importlib.metadata.version("scikit-learn"))

    def test_resource_profiler_tool(self):
        out = tool("resource_profiler", {"estimate": {"rows": 5_000_000, "features": 50, "search_iterations": 500}}, state())
        self.assertTrue(out["meta"]["violations"])


if __name__ == "__main__":
    unittest.main()
