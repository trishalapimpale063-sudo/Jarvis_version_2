import unittest

from atlas.schemas import TaskError, TaskRequest
from atlas.workflow import plan


def request(query):
    return TaskRequest("1.0", "task", "atlas", query, query)


class WorkflowTests(unittest.TestCase):
    def test_routes(self):
        self.assertEqual(
            plan(request("Compound interest on INR 1200 at 6% for 2 years compounded monthly"))[
                0
            ].inputs["periods_per_year"],
            12,
        )
        self.assertEqual(plan(request("What is today's CPI?"))[0].tool, "data_source_lookup")
        self.assertEqual(plan(request("Explain revenue")), [])
        with self.assertRaises(TaskError):
            plan(request("Calculate my break-even"))
        with self.assertRaises(TaskError):
            plan(request("Transfer money"))
