import unittest

from chronos.scheduling import critical_path, next_occurrence, schedule
from chronos.workflow import Workflow

START = "2026-12-01T09:00:00+00:00"


def task(k, minutes=5, needs=(), **kwargs):
    return {
        "id": k,
        "title": k,
        "specialist": "forge",
        "output": "approved artifact",
        "criteria": ["reviewed"],
        "minutes": minutes,
        "needs": list(needs),
    } | kwargs


def workflow(tasks, **kw):
    return Workflow.parse(
        {"id": "project", "objective": "Deliver a tested artifact", "tasks": tasks} | kw
    )


class SchedulingTests(unittest.TestCase):
    def test_edges(self):
        for ts in (
            [task("a", needs=["b"])],
            [task("a"), task("a")],
            [task("a", needs=["b"]), task("b", needs=["a"])],
        ):
            with self.assertRaises(ValueError):
                workflow(ts)
        with self.assertRaises(ValueError):
            workflow([task("a"), task("b")], entry_tasks=["a"])

    def test_cpm_and_resource_serialization(self):
        w = workflow([task("a", 4), task("b", 3), task("c", 2, ["a", "b"])], capacities={"slots": 2})
        c = critical_path(w)
        self.assertEqual(c["duration"], 6)
        self.assertEqual(c["tasks"]["b"]["slack"], 1)
        s = schedule(w, START)
        self.assertEqual(s["tasks"]["a"]["start"], s["tasks"]["b"]["start"])
        self.assertEqual(s["finish"], "2026-12-01T09:06:00+00:00")
        w.capacities = {"slots": 1}
        self.assertEqual(schedule(w, START)["finish"], "2026-12-01T09:09:00+00:00")

    def test_priority_budget_and_windows(self):
        w = workflow(
            [task("a", costs={"calls": 1}), task("b", priority=5, costs={"calls": 1})],
            budgets={"calls": 1},
        )
        s = schedule(w, START)
        self.assertEqual(set(s["tasks"]), {"b"})
        self.assertIn("budget", s["unscheduled"]["a"])
        w.windows = [[START, "2026-12-01T09:04:00+00:00"]]
        self.assertFalse(schedule(w, START)["tasks"])

    def test_conditional_schedule(self):
        w = workflow([task("a"), task("b", when={"task": "a", "equals": "yes"})])
        self.assertIn("b", schedule(w, START)["unscheduled"])
        self.assertIn("b", schedule(w, START, {"a": "yes"})["tasks"])

    def test_bookings_cut_capacity_windows_and_can_consume_all_time(self):
        end = "2026-12-01T10:00:00Z"
        w = workflow([task("a", 20), task("b", 11, ["a"])], windows=[[START, end]])
        busy = [
            {"start": "2026-12-01T09:20:00Z", "finish": "2026-12-01T09:30:00Z"},
            {"start": "2026-12-01T14:25:00+05:30", "finish": "2026-12-01T09:22:00Z"},
        ]
        s = schedule(w, START, busy=busy)
        self.assertEqual(s["tasks"]["a"]["start"], "2026-12-01T09:30:00+00:00")
        self.assertIn("b", s["unscheduled"])
        blocked = schedule(w, START, busy=[{"start": START, "finish": end}])
        self.assertEqual(set(blocked["unscheduled"]), {"a", "b"})
        self.assertFalse(blocked["tasks"])
        self.assertFalse(schedule(w, START, available_windows=[])["tasks"])
        overlay = [["2026-12-01T09:47:00Z", "2026-12-01T11:00:00Z"]]
        self.assertFalse(schedule(w, START, available_windows=overlay)["tasks"])

    def test_timezone_dst(self):
        self.assertEqual(
            next_occurrence(
                "2026-03-07T02:30:00-05:00", "America/New_York", "daily", "2026-03-07T08:00:00Z"
            ),
            "2026-03-09T06:30:00+00:00",
        )
        self.assertEqual(
            next_occurrence(
                "2026-12-01T14:30:00+05:30", "Asia/Kolkata", "once", "2026-11-30T00:00:00Z"
            ),
            START,
        )
