import contextlib
import io
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from sentinel.__main__ import main

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "sentinel" / "samples"


def run(*args):
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        code = main(list(map(str, args)))
    return code, output.getvalue()


class CLITests(unittest.TestCase):
    def test_discovery_diagnostics_mock_and_missing_scope(self):
        for args in (
            ["--health"],
            ["--list-tools"],
            ["--diagnostics"],
            ["--mock", "--query", "Review credentials"],
        ):
            code, out = run(*args)
            self.assertEqual(code, 0, out)
            json.loads(out)
        code, out = run("--query", "Read private records somewhere else")
        self.assertNotEqual(code, 0)
        self.assertEqual(json.loads(out)["status"], "needs_clarification")

    def test_modes_and_policy_probe(self):
        for mode, filename in (
            ("dependencies", "dependencies/requirements.txt"),
            ("privacy", "privacy/data_flow.json"),
            ("threat-model", "model/architecture.json"),
            ("verify", "verification/after.json"),
        ):
            code, out = run("--mode", mode, "--input", SAMPLES / filename)
            self.assertEqual(code, 0, out)
        code, out = run(
            "--mode",
            "permissions",
            "--input",
            SAMPLES / "permissions/agent.json",
            "--tool-policy",
            SAMPLES / "permissions/approved_tools.json",
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            json.loads(out)["calculations"][0]["inputs"]["security_assessment"]["issues"][0]["rule"],
            "AGENT-EXCESS",
        )
        code, out = run(
            "--mode",
            "policy",
            "--input",
            SAMPLES / "policy/proposal.json",
            "--authority",
            SAMPLES / "policy/authority.json",
        )
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["requires_confirmation"])

    def test_report_exports_preserve_existing_file(self):
        (ROOT / ".work").mkdir(exist_ok=True)
        with TemporaryDirectory(dir=ROOT / ".work") as td:
            target, findings = Path(td) / "report.md", Path(td) / "findings.json"
            args = [
                "--mode",
                "audit",
                "--workspace",
                SAMPLES / "exposure",
                "--format",
                "markdown",
                "--output",
                target,
                "--finding-export",
                findings,
            ]
            code, out = run(*args)
            self.assertEqual(code, 0, out)
            self.assertTrue(target.read_text(encoding="utf-8").startswith("# SENTINEL"))
            self.assertEqual(len(json.loads(findings.read_text())), 1)
            target.write_text("preserve")
            self.assertNotEqual(run(*args)[0], 0)
            self.assertEqual(target.read_text(), "preserve")

    def test_filename_trace_without_exported_private_directory(self):
        code, out = run("--file-ref", "exposure/app.py")
        ref = json.loads(out)["reference"]
        code, out = run("--locate", ref, "--workspace", SAMPLES)
        self.assertEqual((code, json.loads(out)["relative_path"]), (0, "exposure/app.py"))

    def test_outside_workspace_rejected(self):
        code, out = run(
            "--mode",
            "audit",
            "--workspace",
            SAMPLES / "exposure",
            "--input",
            SAMPLES / "protected/settings.py",
        )
        self.assertNotEqual(code, 0)
        self.assertEqual(json.loads(out)["status"], "blocked")

    def test_verification_failing_exit(self):
        code, out = run("--mode", "verify", "--input", SAMPLES / "verification/before.json")
        self.assertNotEqual(code, 0)
        self.assertEqual(sum(c["status"] == "failed" for c in json.loads(out)["verification"]), 1)
