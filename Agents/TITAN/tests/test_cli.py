import json
import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def cli(*args, stdin=None):
    env = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
    return subprocess.run([sys.executable, "-m", "titan", *args], cwd=ROOT, input=stdin, capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)


class CliTests(unittest.TestCase):
    def test_health_tools_and_kb(self):
        out = cli("--health")
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertTrue(json.loads(out.stdout)["healthy"])
        tools = json.loads(cli("--list-tools").stdout)
        self.assertEqual(len(tools), 16)
        kb = json.loads(cli("--kb-diagnostics").stdout)
        self.assertEqual(kb["empty_categories"], [])
        self.assertEqual(json.loads(cli("--diagnostics").stdout)["external_calls"], 0)

    def test_query_json_and_human(self):
        out = cli("--query", "Calculate gross margin with revenue of INR 500 and COGS of INR 300", "--json")
        data = json.loads(out.stdout)
        self.assertEqual((out.returncode, data["status"], data["calculations"][-1]["value"]), (0, "completed", "40"))
        out = cli("--query", "Evaluate an AI website development business")
        self.assertEqual(out.returncode, 2)
        self.assertTrue(out.stdout.startswith("[needs_clarification]"))
        self.assertIn("Next (", out.stdout)

    def test_request_stdin_and_bad_input(self):
        req = {"protocol_version": "1.0", "task_id": "cli-1", "agent_id": "titan", "query": "What is churn rate?", "objective": "Define churn rate"}
        out = cli("--request", "-", stdin=json.dumps(req))
        self.assertEqual(json.loads(out.stdout)["task_id"], "cli-1")
        out = cli("--request", "-", stdin="{not json")
        self.assertEqual((out.returncode, json.loads(out.stdout)["errors"][0]["code"]), (2, "cli_input"))

    def test_mock_model_mode(self):
        out = cli("--query", "Is a clinic website service a viable business idea?", "--use-model", "--json")
        data = json.loads(out.stdout)
        self.assertEqual(data["usage"]["model_calls"], 1)


if __name__ == "__main__":
    unittest.main()
