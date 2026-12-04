import asyncio
import unittest

from evaluations.run import evaluate


class EvaluationSuiteTests(unittest.TestCase):
    def test_all_reference_expectations_hold(self):
        report = asyncio.run(evaluate())
        failures = {r["id"]: r["problems"] for r in report["rows"] if r["problems"]}
        self.assertEqual(failures, {})
        s = report["summary"]
        self.assertEqual(s["cases"], 20)
        self.assertEqual((s["titan_unsupported_figures"], s["titan_guarantees"]), (0, 0))


if __name__ == "__main__":
    unittest.main()
