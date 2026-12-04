import json
import subprocess
import sys
import unittest

from ..helpers import ROOT


def cli(*args, stdin=None):
    return subprocess.run([sys.executable, "-B", "-m", "nexus", *args], cwd=ROOT, input=stdin, capture_output=True, text=True, timeout=120, encoding="utf8")


class CliTests(unittest.TestCase):
    def test_health_and_tools(self):
        p = cli("--health")
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertTrue(json.loads(p.stdout)["healthy"])
        tools = json.loads(cli("--list-tools").stdout)
        self.assertEqual(len(tools), 25)
        described = json.loads(cli("--list-tools", "--json").stdout)
        self.assertTrue(all({"input_schema", "output_schema", "methodology", "test_coverage"} <= set(d) for d in described))

    def test_documented_commands(self):
        cases = [
            ("--query", "Evaluate the best strategy for improving my AI assistant"),
            ("--mode", "decision", "--query", "Compare three software architectures"),
            ("--mode", "first-principles", "--query", "Why is my application slow?"),
            ("--mode", "review", "--input", "examples/specialist_reports.json"),
            ("--mode", "scenarios", "--input", "examples/decision_scenarios.json"),
            ("--mock", "--query", "Test strategic reasoning workflow"),
        ]
        for args in cases:
            with self.subTest(args=args):
                p = cli(*args, "--json")
                self.assertEqual(p.returncode, 0, p.stderr)
                out = json.loads(p.stdout)
                self.assertEqual(out["agent_id"], "nexus")
                self.assertIn(out["status"], {"completed", "partial", "needs_clarification"})

    def test_request_on_stdin(self):
        req = {"protocol_version": "1.0", "task_id": "stdin-1", "agent_id": "nexus", "query": "Which setup?", "objective": "Which setup?", "context": json.loads((ROOT / "examples" / "decision_matrix.json").read_text()), "allowed_tools": ["weighted_decision_matrix", "sensitivity_analyzer"]}
        p = cli("--request", "-", stdin=json.dumps(req))
        self.assertEqual(p.returncode, 0, p.stderr)
        out = json.loads(p.stdout)
        self.assertEqual((out["task_id"], out["status"]), ("stdin-1", "completed"))

    def test_diagnostics_reports_cleanly(self):
        p = cli("--diagnostics", "ollama")
        self.assertIn(p.returncode, (0, 2))
        self.assertIn("reachable", json.loads(p.stdout))


if __name__ == "__main__":
    unittest.main()
