import ast
import dataclasses
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from chronos.integrations import native_steps
from chronos.planning import propose
from chronos.productivity import LocalCalendar, calendar_proposal
from chronos.schemas import ExecutionContext
from tests.test_agent import request
from tests.test_agent import run as agent_run

ROOT = Path(__file__).resolve().parents[1]


class Delivery(unittest.TestCase):
    def test_native_record_shape(self):
        src = (
            Path(os.environ.get("CHRONOS_REFERENCE_ROOT", ROOT.parent))
            / "Jarvis_Upgraded/core/task_engine.py"
        )
        if not src.is_file():
            self.skipTest("Desktop reference unavailable.")
        # Extract the actual constructor fields and literal defaults without importing the desktop runtime.
        node = next(
            n
            for n in ast.parse(src.read_text(encoding="utf8")).body
            if isinstance(n, ast.ClassDef) and n.name == "TaskStep"
        )
        fields = []
        for field in node.body:
            if isinstance(field, ast.AnnAssign):
                item = (field.target.id, ast.unparse(field.annotation))
                if field.value is None:
                    fields.append(item)
                elif ast.unparse(field.value) == "field(default_factory=dict)":
                    fields.append((*item, dataclasses.field(default_factory=dict)))
                else:
                    fields.append((*item, ast.literal_eval(field.value)))
        step_factory = dataclasses.make_dataclass("TaskStep", fields)
        w = propose("Build a software application", "demo")
        bindings = {
            t.id: {
                "tool": "fixture_review",
                "target": "fixture",
                "effect": "read",
                "arguments": {"task": t.id},
            }
            for t in w.tasks
        }
        steps = native_steps(w, bindings, step_factory)
        self.assertEqual([s.step_id for s in steps], list(range(1, 7)))
        self.assertTrue(all(p < s.step_id for s in steps for p in s.depends_on))
        self.assertTrue(all(s.retries == 0 for s in steps))

    def test_invalid_cycle_explained_and_calendar_adapter(self):
        w = propose("Build a software application", "demo").document()
        w["tasks"][0]["needs"] = ["test"]
        r = agent_run(request("workflow", workflow=w))
        self.assertIn("Circular dependencies", r.summary)
        p = LocalCalendar(
            {"cal": [{"start": "2026-12-01T09:00:00Z", "finish": "2026-12-01T10:00:00Z"}]}
        )
        proposal = calendar_proposal(
            p, "cal", "2026-12-01T09:30:00Z", "2026-12-01T09:45:00Z", approved_ids={"cal"}
        )
        self.assertEqual(len(proposal["conflicts"]), 1)

    def test_cli_entrypoints(self):
        def cli(*args):
            r = subprocess.run(
                [sys.executable, "-B", "-m", "chronos", *map(str, args)],
                capture_output=True,
                check=False,
                text=True,
                encoding="utf8",
                timeout=15,
            )
            self.assertEqual(r.returncode, 0, r.stderr or r.stdout[:400])
            return json.loads(r.stdout)

        f = ROOT / "examples/software.json"
        self.assertTrue(cli("--health")["planning_available"])
        self.assertTrue(cli("--list-tools"))
        self.assertEqual(cli("--diagnostics")["network_calls"], 0)
        self.assertEqual(cli("--manifest")["agent_id"], "chronos")
        self.assertEqual(cli("--mock", "--query", "Organize my study plan")["status"], "completed")
        self.assertEqual(
            cli("--mode", "project", "--input", ROOT / "examples/requirements.json")["status"],
            "completed",
        )
        for mode in ("schedule", "critical-path", "workflow", "simulate"):
            self.assertEqual(cli("--mode", mode, "--input", f)["status"], "completed")
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "state.db"
            self.assertEqual(cli("--db", db, "--mode", "create", "--input", f)["phase"], "PROPOSED")
            common = ["--db", db, "--workflow-id", "software-demo"]
            self.assertEqual(cli(*common, "--mode", "authorize")["phase"], "ACTIVE")
            self.assertEqual(cli(*common, "--mode", "status")["status"], "completed")
            self.assertEqual(cli(*common, "--mode", "recover")["phase"], "ACTIVE")
            self.assertIsInstance(cli(*common, "--mode", "checkpoint")["checkpoint"], int)
            source = Path(tmp) / "reminder.json"
            item = {
                "id": "r",
                "title": "Review notes",
                "scheduled": "2001-01-01T00:00:00Z",
                "timezone": "UTC",
            }
            source.write_text(json.dumps(item))
            self.assertEqual(cli(*common, "--mode", "reminder-save", "--input", source)["saved"], "r")
            source.write_text(json.dumps(item | {"title": "Review chapter two"}))
            self.assertEqual(cli(*common, "--mode", "reminder-edit", "--input", source)["saved"], "r")
            for action in ("pause", "resume"):
                cli(*common, "--mode", "reminder-control", "--reminder-id", "r", "--action", action)
            receipt = cli(*common, "--mode", "reminder-deliver")["delivery"]["receipt"]
            self.assertIsNone(cli(*common, "--mode", "reminder-deliver")["delivery"])
            message = cli(*common, "--mode", "reminder-inbox")["items"][0]
            self.assertEqual((message["receipt"], message["title"]), (receipt, "Review chapter two"))
        self.assertEqual(cli("--evaluate")["status"], "MOCK_TESTED")

    def test_calendar_scope_and_free_intervals(self):
        data = {
            "calendar_id": "club",
            "start": "2026-12-01T10:00:00Z",
            "finish": "2026-12-01T11:00:00Z",
        }
        events = [
            {"start": "2026-12-01T10:10:00Z", "finish": "2026-12-01T10:30:00Z", "title": "private"}
        ]
        reader = LocalCalendar({"club": events})
        req = request("availability", **data)
        ctx = ExecutionContext(
            frozenset({"availability"}),
            frozenset({"calendar_read"}),
            calendar_reader=reader,
            calendar_ids=frozenset({"club"}),
        )
        for denied in (
            dataclasses.replace(ctx, permissions=frozenset()),
            dataclasses.replace(ctx, calendar_ids=frozenset()),
        ):
            self.assertEqual(agent_run(req, denied).status, "blocked")
        result = agent_run(req, ctx)
        self.assertEqual(result.status, "completed", result.errors)
        payload = result.calculations[0]["inputs"]
        self.assertEqual(
            payload["available_windows"],
            [
                ["2026-12-01T10:00:00+00:00", "2026-12-01T10:10:00+00:00"],
                ["2026-12-01T10:30:00+00:00", "2026-12-01T11:00:00+00:00"],
            ],
        )
        self.assertNotIn("private", json.dumps(payload))
        with tempfile.TemporaryDirectory() as tmp:
            query, snapshot = (Path(tmp) / name for name in ("query.json", "calendar.json"))
            query.write_text(json.dumps(data))
            snapshot.write_text(json.dumps({"club": events}))
            out = subprocess.check_output(
                [
                    sys.executable,
                    "-B",
                    "-m",
                    "chronos",
                    "--mode",
                    "availability",
                    "--input",
                    str(query),
                    "--calendar-snapshot",
                    str(snapshot),
                ]
            )
            self.assertEqual(json.loads(out)["calculations"][0]["inputs"], payload)
