import asyncio
import unittest

from evaluations.cases import CASES
from evaluations.run import run


class EvaluationSuiteTests(unittest.TestCase):
    def test_suite_passes_and_is_deterministic(self):
        out = asyncio.run(run(None, None, False))
        s = out["summary"]
        failed = [(r["id"], [c for c in r["checks"] if not c["ok"]]) for r in out["cases"] if not r["passed"]]
        self.assertEqual(failed, [])
        self.assertEqual(s["cases"], len(CASES))
        self.assertEqual(s["deterministic_repeat_identical"], f"{len(CASES)}/{len(CASES)}")
        self.assertEqual(s["integrity_totals"], {"unresolved_source_refs": 0, "model_only_factual_findings": 0, "certainty_language_in_own_text": 0, "model_derived_calculations": 0})
        self.assertEqual(out["baseline"]["status"], "BLOCKED")


if __name__ == "__main__":
    unittest.main()
