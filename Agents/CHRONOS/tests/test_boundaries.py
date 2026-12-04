import asyncio
import concurrent.futures
import dataclasses
import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import closing
from datetime import timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from random import Random

from chronos.consult import MockGateway
from chronos.gateway import OpenAICompatibleGateway
from chronos.operations import (
    dispatch_authorized,
    recurring_projects,
    risk_register,
    study_blocks,
)
from chronos.planning import propose
from chronos.productivity import (
    Reminder,
    reminder_control,
    reminders,
    save_reminder,
)
from chronos.repository import Repository
from chronos.scheduling import schedule
from chronos.schemas import ExecutionContext
from chronos.verification import ArtifactCheck, SnapshotVerifier
from chronos.workflow import fingerprint, stamp
from tests.test_agent import request, run
from tests.test_scheduling import START, task, workflow


class Boundaries(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "ops.sqlite"
        self.now = stamp(START).timestamp()
        self.r = Repository(self.path, lambda: self.now)

    def test_hard_exit_and_reopen(self):
        w = workflow([task("a"), task("b", needs=["a"])])
        self.r.create(w)
        self.r.control(w.id, "authorize")
        code = """import os,sys
from chronos.repository import Repository
r=Repository(sys.argv[1],lambda:float(sys.argv[2]))
assert r.claim('project','fixture',{'delegate'})
with r.tx() as db:
    db.execute("UPDATE task SET state='SUCCEEDED'")
    os._exit(31)
"""
        child = subprocess.run(
            [sys.executable, "-B", "-c", code, str(self.path), str(self.now)], timeout=15, check=False
        )
        self.assertEqual(child.returncode, 31)
        self.now += 601
        self.assertEqual(self.r.recover(w.id)["tasks"]["a"]["state"], "RECOVERY_REQUIRED")
        self.assertIsNone(self.r.claim(w.id, "host", {"delegate"}))

    def test_trusted_action_binding(self):
        args = {"recipient_ref": "fixture-only", "draft_ref": "draft-v1"}
        w = workflow(
            [
                task(
                    "send",
                    operation="external_action",
                    action={"tool": "send", "target": "inbox", "arguments_sha256": fingerprint(args)},
                )
            ]
        )
        self.r.create(w)
        self.r.control(w.id, "authorize")
        self.r.approve(
            w.id, "send", self.r.approval_digest(w, w.by_id["send"]), "approval-record", self.now + 10
        )
        c = self.r.claim(w.id, "host", {"external_action"})
        kw = {
            "tool": "send",
            "target": "inbox",
            "arguments": args,
            "allowed_tools": {"send"},
            "permissions": {"external_action"},
        }
        ids = (self.r, w.id, "send", c["attempt"])
        self.assertEqual(dispatch_authorized(*ids, **kw)["idempotency_key"], c["idempotency_key"])
        for bad in (
            {"arguments": args | {"draft_ref": "changed"}},
            {"target": "other"},
            {"allowed_tools": set()},
            {"permissions": set()},
        ):
            with self.assertRaises(ValueError):
                dispatch_authorized(*ids, **(kw | bad))
        self.now += 11
        with self.assertRaises(ValueError):
            dispatch_authorized(*ids, **kw)

    def test_artifact_verification(self):
        w = workflow([task("a")])
        self.r.create(w)
        self.r.control(w.id, "authorize")
        c = self.r.claim(w.id, "host", {"delegate"})
        ids = (w.id, "a", c["attempt"])
        self.r.report(*ids, "receipt")
        blob = b'{"passed":true}'
        check = ArtifactCheck("tests.json", hashlib.sha256(blob).hexdigest(), "passed", True)
        for body in (b'{"passed":false}', None):
            with self.assertRaises(ValueError):
                self.r.verify(
                    *ids, SnapshotVerifier(*ids, "receipt", {"reviewed": check}, {"tests.json": body})
                )
        self.r.verify(
            *ids, SnapshotVerifier(*ids, "receipt", {"reviewed": check}, {"tests.json": blob})
        )
        self.r.control(w.id, "close")
        self.assertEqual(self.r.inspect(w.id)["phase"], "CLOSED")

    def test_only_one_dispatch_grant_and_legacy_effects_require_reconciliation(self):
        w = workflow(
            [
                task(
                    "write",
                    operation="local_update",
                    attempts=2,
                    action={"tool": "save", "target": "fixture", "arguments_sha256": fingerprint({})},
                )
            ]
        )
        self.r.create(w)
        self.r.control(w.id, "authorize")
        digest = self.r.approval_digest(w, w.tasks[0])
        self.r.approve(w.id, "write", digest, "confirmed", self.now + 3600)
        claim = self.r.claim(w.id, "worker", {"local_write"})
        ids = (w.id, "write", claim["attempt"])
        kw = {
            "tool": "save",
            "target": "fixture",
            "arguments": {},
            "allowed_tools": {"save"},
            "permissions": {"local_write"},
        }

        def reserve(_):
            try:
                return dispatch_authorized(self.r, *ids, **kw)
            except ValueError:
                return None

        with self.assertRaises(ValueError):
            dispatch_authorized(self.r, *ids, **(kw | {"allowed_tools": set()}))
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            self.assertEqual(sum(bool(x) for x in pool.map(reserve, range(12))), 1)
        self.r = Repository(self.path, lambda: self.now)
        self.assertIsNone(reserve(0))
        self.assertEqual(self.r.inspect(w.id)["attempts"][0]["dispatch_reserved_at"], self.now)
        self.assertEqual(sum(e["kind"] == "dispatch_reserved" for e in self.r.events(w.id)), 1)
        # A v2 database has no record of grants returned to earlier workers.
        with self.r.tx() as db:
            db.execute("DROP TABLE dispatch")
            db.execute("DROP TABLE inbox")
            db.execute("DELETE FROM event WHERE kind='dispatch_reserved'")
            db.execute("PRAGMA user_version=2")
        self.r = Repository(self.path, lambda: self.now)
        self.assertEqual(self.r.inspect(w.id)["tasks"]["write"]["state"], "RECOVERY_REQUIRED")
        self.assertIsNone(reserve(0))
        self.assertIsNone(self.r.claim(w.id, "worker", {"local_write"}))
        self.r.reconcile(*ids, "confirmed_absent", "fenced-provider-record")
        self.now += 3
        self.assertIsNone(self.r.claim(w.id, "worker", {"local_write"}))
        self.r.approve(w.id, "write", digest, "confirmed-again", self.now + 3600)
        new = self.r.claim(w.id, "worker", {"local_write"})
        grant = dispatch_authorized(self.r, w.id, "write", new["attempt"], **kw)
        self.assertEqual(grant["idempotency_key"], claim["idempotency_key"])

    def test_scoped_read_modes_and_stream(self):
        w = propose("Draft a short plan", "demo")
        self.r.create(w)
        for name in ("status", "briefing", "audit", "recovery", "events", "report"):
            req = request(name, project_id=w.id)
            ctx = ExecutionContext(
                frozenset(req.allowed_tools),
                frozenset({"project_read"}),
                repository=self.r,
                project_ids=frozenset({w.id}),
            )
            self.assertEqual(run(req, ctx).status, "completed")
            self.assertEqual(
                run(req, dataclasses.replace(ctx, project_ids=frozenset())).status, "blocked"
            )
        req = request(use_model=True)
        ctx = ExecutionContext(
            frozenset(req.allowed_tools), frozenset({"model_use"}), stream_model=True
        )
        self.assertEqual(run(req, ctx, MockGateway()).status, "completed")

    def test_study_risks_recurrence_and_reminder_controls(self):
        w = workflow([task("a", deadline=START)])
        self.assertTrue(risk_register(w, START))
        end = "2026-12-03T09:00:00Z"
        series = recurring_projects(w, START, "UTC", "daily", end)
        self.assertEqual(len({p.id for p in series}), 3)
        self.assertEqual(series[-1].tasks[0].earliest, stamp(end).isoformat())
        intervals = [[START, "2026-12-01T10:00:00Z"]]
        blocks = study_blocks("Algebra", intervals)["blocks"]
        self.assertEqual(len(blocks), 2)
        self.assertEqual(blocks[1]["start"], "2026-12-01T09:30:00+00:00")
        adjacent = [[START, "2026-12-01T09:25:00Z"], ["2026-12-01T09:25:00Z", "2026-12-01T09:55:00Z"]]
        self.assertEqual(study_blocks("Algebra", adjacent)["blocks"][1]["start"], blocks[1]["start"])
        r = Reminder("r", "Stretch", START, "UTC")
        save_reminder(self.r, "demo", r, consent=True)
        reminder_control(self.r, "demo", "r", "snooze", end)
        self.assertEqual(reminders(self.r, "demo")[0]["due_utc"], stamp(end).isoformat())
        reminder_control(self.r, "demo", "r", "cancel")
        self.assertEqual(reminders(self.r, "demo")[0]["status"], "CANCELLED")

    def test_known_random_dags_and_independent_capacity_oracle(self):
        rng = Random(42)
        for i in range(25):
            tasks = []
            for n in range(9):
                deps = [f"n{p}" for p in range(n) if rng.random() < 0.18]
                tasks.append(
                    task(
                        f"n{n}",
                        rng.randint(1, 8),
                        deps,
                        resources={"cpu": rng.randint(1, 3)},
                        priority=rng.randint(1, 5),
                    )
                )
            w = workflow(tasks, capacities={"slots": 3, "cpu": 4})
            s = schedule(w, START)
            self.assertFalse(s["unscheduled"])
            load = {}
            for t in w.tasks:
                row = s["tasks"][t.id]
                a, b = map(stamp, [row["start"], row["finish"]])
                self.assertEqual((b - a).total_seconds() / 60, t.minutes)
                self.assertTrue(all(stamp(s["tasks"][p]["finish"]) <= a for p in t.needs))
                for j in range(t.minutes):
                    tick = a + timedelta(minutes=j)
                    cpu, slots = load.get(tick, (0, 0))
                    load[tick] = (cpu + t.resources["cpu"], slots + 1)
            self.assertTrue(all(cpu <= 4 and slots <= 3 for cpu, slots in load.values()))

    def test_loopback_transport(self):
        captured = []
        content = asyncio.run(
            MockGateway().complete(
                type("Req", (), {"messages": [{"content": '{"objective":"Build a software app"}'}]})()
            )
        ).content

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def reply(self, obj):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(obj).encode())

            def do_GET(self):
                self.reply({"data": [{"id": "fixture"}]})

            def do_POST(self):
                captured.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
                self.reply(
                    {
                        "choices": [{"message": {"content": content}}],
                        "usage": {"prompt_tokens": 11, "completion_tokens": 9},
                    }
                )

        server = HTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02})
        thread.start()
        try:
            g = OpenAICompatibleGateway(
                f"http://127.0.0.1:{server.server_port}/v1", "fixture", api_key="", timeout=2
            )
            self.assertTrue(asyncio.run(g.diagnostics())["model_available"])
            r = run(request(use_model=True), g=g)
            self.assertEqual((r.status, r.usage["input_tokens"]), ("completed", 11))
            self.assertEqual(captured[0]["response_format"]["type"], "json_schema")
        finally:
            server.shutdown()
            thread.join()
            server.server_close()

    def test_protect_foreign_db_and_credentials(self):
        other = self.path.with_name("other.db")
        with closing(sqlite3.connect(other)) as db:
            db.execute("CREATE TABLE mine (content)")
        with self.assertRaises(ValueError):
            Repository(other)
        with self.assertRaises(ValueError):
            workflow([task("a", objective="password=synthetic-example")])

    def test_case_outputs_registered(self):
        w = workflow([task("a")]).document()
        for mode, data in (
            ("risks", {"workflow": w, "start": START}),
            (
                "recurring-tasks",
                {"workflow": w, "first": START, "through": START, "rule": "daily", "timezone": "UTC"},
            ),
            ("study", {"topic": "Math", "windows": [[START, "2026-12-01T10:00:00Z"]]}),
        ):
            self.assertEqual(run(request(mode, **data)).status, "completed")
