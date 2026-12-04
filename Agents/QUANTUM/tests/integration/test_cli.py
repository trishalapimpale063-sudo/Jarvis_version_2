import json
import os
import subprocess
import sys
import unittest

from ..helpers import EXAMPLES, ROOT, tempdir

ENV = {**os.environ, "PYTHONPATH": str(ROOT), "PYTHONIOENCODING": "utf-8"}


def cli(*args: str, stdin: str | None = None, timeout: int = 240) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "quantum", *args], capture_output=True, text=True, encoding="utf-8", env=ENV, input=stdin, timeout=timeout, cwd=str(tempdir()))


class CliTests(unittest.TestCase):
    def test_health_and_tools(self):
        r = cli("--health")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(json.loads(r.stdout)["healthy"])
        tools = json.loads(cli("--list-tools").stdout)
        self.assertEqual(len(tools), 33)
        described = json.loads(cli("--list-tools", "--json").stdout)
        self.assertTrue(all({"input_schema", "output_schema", "required_permissions", "methodology", "verification_method", "test_coverage"} <= set(t) for t in described))

    def test_hardware_and_diagnostics(self):
        hw = json.loads(cli("--hardware").stdout)
        self.assertIn("cpu_logical", hw["hardware"])
        self.assertEqual(json.loads(cli("--diagnostics", "mock").stdout)["provider"], "mock")
        r = cli("--diagnostics", "ollama", "--model", "none")
        self.assertIn(r.returncode, {0, 2})
        self.assertIn("reachable", json.loads(r.stdout))

    def test_explore_and_json(self):
        r = cli("--mode", "explore", "--dataset", str(EXAMPLES / "sales_synthetic.csv"), "--synthetic", "--json")
        self.assertEqual(r.returncode, 0, r.stderr)
        out = json.loads(r.stdout)
        self.assertEqual(out["status"], "completed")
        self.assertTrue(any(f["text"].startswith("[Synthetic data]") for f in out["findings"]))

    def test_train_requires_flag(self):
        args = ("--mode", "train", "--dataset", str(EXAMPLES / "churn_synthetic.csv"), "--target", "churned", "--json")
        out = json.loads(cli(*args).stdout)
        self.assertEqual(out["status"], "blocked")
        out = json.loads(cli(*args, "--allow-training").stdout)
        self.assertEqual(out["status"], "completed", out["errors"])

    def test_request_stdin_and_mock(self):
        req = {"protocol_version": "1.0", "task_id": "cli-req", "agent_id": "quantum", "query": "What is permutation importance?", "objective": "Explain permutation importance"}
        out = json.loads(cli("--request", "-", "--mock", stdin=json.dumps(req)).stdout)
        self.assertEqual(out["task_id"], "cli-req")
        self.assertIn(out["status"], {"completed", "partial"})
        out = json.loads(cli("--mock", "--query", "Test quantitative reasoning workflow", "--json").stdout)
        self.assertIn(out["status"], {"completed", "partial", "needs_clarification"})

    def test_evaluate_agent_and_benchmark(self):
        out = json.loads(cli("--mode", "evaluate-agent", "--input", str(EXAMPLES / "agent_results.json"), "--json").stdout)
        self.assertEqual(out["status"], "completed")
        out = json.loads(cli("--mode", "benchmark", "--suite", str(EXAMPLES / "benchmark_suite.json"), "--mock", "--allow-benchmark", "--json").stdout)
        self.assertEqual(out["status"], "completed")
        self.assertEqual(out["usage"]["model_calls"], 8)

    def test_registry_admin_commands(self):
        ws = tempdir()
        out = json.loads(cli("--mode", "train", "--dataset", str(EXAMPLES / "churn_synthetic.csv"), "--target", "churned", "--allow-training", "--allow-write", "--workspace", str(ws),
                             "--context", json.dumps({"register_as": "churn", "candidates": ["logistic_regression"]}), "--json").stdout)
        self.assertEqual(out["status"], "completed", out["errors"])
        models = json.loads(cli("--list-models", "--workspace", str(ws)).stdout)
        self.assertEqual(models[0]["status"], "candidate")
        approved = json.loads(cli("--approve-model", "churn:1", "--workspace", str(ws)).stdout)
        self.assertEqual(approved["status"], "approved")
        runs = json.loads(cli("--list-runs", "--workspace", str(ws)).stdout)
        self.assertEqual(len(runs), 1)


if __name__ == "__main__":
    unittest.main()
