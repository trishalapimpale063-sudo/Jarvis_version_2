import json
import subprocess
import sys
import unittest
from pathlib import Path


class CliTests(unittest.TestCase):
    def run_cli(self, *args, data=None):
        return subprocess.run(
            [sys.executable, "-m", "atlas", *args],
            input=data,
            capture_output=True,
            text=True,
            timeout=15,
        )

    def test_health_and_example(self):
        self.assertTrue(json.loads(self.run_cli("--health").stdout)["healthy"])
        example = Path(__file__).resolve().parents[1] / "examples" / "startup.json"
        r = json.loads(self.run_cli("--request", "-", data=example.read_text()).stdout)
        self.assertEqual((r["status"], r["usage"]["model_calls"]), ("completed", 0))
        self.assertIn("shortfall", r["risks"][0])

    def test_cli_mock_and_interactive(self):
        result = self.run_cli("--mock", "--use-model", "--json", "--query", "Explain inflation")
        self.assertEqual(json.loads(result.stdout)["usage"]["model_calls"], 1)
        self.assertIn(
            "Revenue measures",
            self.run_cli("--interactive", data="Explain revenue\\nquit\\n".replace("\\n", "\n")).stdout,
        )
