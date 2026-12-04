import asyncio
import dataclasses
import importlib.resources
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from forge import ExecutionContext, execute_task
from forge.contracts import REGISTRY
from forge.evaluation import evaluate_suite
from forge.gateway import MockGateway, ModelReply, RateLimited
from forge.index import inventory
from forge.memory import ScopedMemory
from forge.patching import proposal
from forge.workflow import revision
from forge.workspace import Workspace, digest

BASE = Path(__file__).resolve().parents[1]


class Project(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name)
        self.root = self.tmp / "sample"
        shutil.copytree(BASE / "examples" / "calculator", self.root)
        self.host = ExecutionContext(
            allowed_tools=frozenset(REGISTRY),
            permissions=frozenset(
                {"file_read", "file_write", "test_run", "model_use", "knowledge_read"}
            ),
            workspace=str(self.root),
            state_dir=str(self.tmp / "state"),
        )

    async def call(
        self, name, inputs=None, mode="analyze", context=None, host=None, gateway=None, **kwargs
    ):
        req = {
            "protocol_version": "1.0",
            "task_id": "t",
            "agent_id": "forge",
            "query": "Review source",
            "objective": "Investigate the failing regression test",
            "allowed_tools": list(REGISTRY),
            "context": {"steps": [{"tool": name, "inputs": inputs or {}}], **(context or {})},
            **kwargs,
        }
        return await execute_task(req, dataclasses.replace(host or self.host, mode=mode), gateway)

    async def test_acceptance_suite(self):
        r = await evaluate_suite(self.tmp)
        self.assertEqual([x for x in r["scenarios"] if x["status"] != "passed"], [])
        self.assertGreaterEqual(r["passed"], 28)

    async def test_workspace_constraints(self):
        for name in (
            "../outside.py",
            "D:/file.py",
            "c:temp",
            "./prices.py",
            "prices.py:stream",
            ".env",
            "secret.key",
            "CON.py",
            "x\\y.py",
            ".git/config",
            "s/../x.py",
        ):
            with self.subTest(name=name):
                r = await self.call("source_reader", {"path": name})
                self.assertEqual(r.status, "blocked")
        r = await self.call("source_reader", {"path": "prices.py"}, constraints=["no_files"])
        self.assertEqual(r.status, "blocked")

    async def test_workspace_secrets(self):
        (self.root / "settings.py").write_text("api_key = 'example-for-unit-test-only'\n")
        r = await self.call("source_reader", {"path": "settings.py"})
        self.assertEqual(r.status, "blocked")
        self.assertNotIn("example-for-unit-test", json.dumps(r.to_dict()))

    async def test_hardlink(self):
        outside = self.tmp / "outside.py"
        outside.write_text("x=42")
        os.link(outside, self.root / "linked.py")
        r = await self.call("source_reader", {"path": "linked.py"})
        self.assertEqual(r.status, "blocked")

    async def test_symlink_if_supported(self):
        try:
            (self.root / "linked.py").symlink_to(self.root / "prices.py")
        except OSError as e:
            self.skipTest(f"Symbolic links unavailable ({getattr(e, 'winerror', None)}).")
        self.assertEqual((await self.call("source_reader", {"path": "linked.py"})).status, "blocked")

    async def test_reject_untrusted_authority(self):
        q = {
            "protocol_version": "1.0",
            "task_id": "t",
            "agent_id": "forge",
            "query": "read",
            "objective": "read",
        }
        self.assertEqual((await execute_task(q, {"permissions": ["file_read"]}, None)).status, "blocked")
        r = await self.call("repository_scan", context={"workspace": str(self.tmp)})
        self.assertEqual(r.status, "blocked")
        r = await self.call("source_reader", {"path": "prices.py"}, allowed_tools=[])
        self.assertEqual(r.status, "blocked")
        r = await self.call("apply_patch", {"edit": {}})
        self.assertEqual(r.status, "blocked")

    async def test_late_unauthorized_step_preflight(self):
        r = await self.call(
            "architecture",
            context={
                "steps": [
                    {"tool": "architecture"},
                    {"tool": "rollback", "inputs": {"checkpoint": "abc"}},
                ]
            },
        )
        self.assertEqual(r.status, "blocked")
        self.assertEqual(r.usage["tools"], [])

    async def test_unknown_repo_code_is_not_executed(self):
        marker = self.tmp / "marker"
        (self.root / "test_bad.py").write_text(
            f"from pathlib import Path\nPath({str(marker)!r}).touch()\n"
        )
        r = await self.call("verify", mode="verify")
        self.assertIn("test_bad.py", r.findings[0]["data"]["skipped_files"])
        self.assertFalse(marker.exists())

    async def test_network_and_budgets(self):
        class Flaky:
            def __init__(self):
                self.calls = 0

            async def complete(self, req):
                self.calls += 1
                if self.calls == 1:
                    raise RateLimited(0)
                return ModelReply('{"advice":"Review the evidence.","edit":null}', 20, 6)

        f = Flaky()
        r = await self.call("architecture", context={"use_model": True}, gateway=f, max_model_calls=2)
        self.assertEqual((f.calls, r.usage["output_tokens"], r.status), (2, 6, "completed"))
        for flags in ({"max_model_calls": 0}, {"max_output_tokens": 0}, {"constraints": ["offline"]}):
            r = await self.call("architecture", context={"use_model": True}, gateway=f, **flags)
            self.assertEqual(r.usage["model_calls"], 0)
        r = await self.call(
            "architecture", context={"use_model": True}, gateway=Flaky(), max_model_calls=1
        )
        self.assertEqual(r.errors[0]["code"], "rate_limit")

    async def test_streaming(self):
        class Stream:
            async def stream(self, req):
                yield ModelReply('{"advice":"test')
                yield ModelReply(' it","edit":null}', 8, 9)

        h = dataclasses.replace(self.host, stream=True)
        r = await self.call("architecture", context={"use_model": True}, host=h, gateway=Stream())
        self.assertEqual(r.usage["output_tokens"], 9)

    async def test_model_cannot_invoke_tool(self):
        g = MockGateway(
            ModelReply("", tool_calls=[{"function": {"name": "apply_patch", "arguments": "{}"}}])
        )
        r = await self.call("architecture", context={"use_model": True}, gateway=g)
        self.assertEqual(r.errors[0]["code"], "model_output")
        self.assertFalse((self.tmp / "state").exists())

    async def test_timeout_and_cancellation(self):
        class Slow:
            async def complete(self, req):
                await asyncio.sleep(10)

        r = await self.call(
            "architecture", context={"use_model": True}, gateway=Slow(), deadline_seconds=0.04
        )
        self.assertEqual(r.errors[0]["code"], "timeout")
        event = asyncio.Event()
        h = dataclasses.replace(self.host, cancel=event)
        t = asyncio.create_task(
            self.call("architecture", context={"use_model": True}, gateway=Slow(), host=h)
        )
        await asyncio.sleep(0.025)
        event.set()
        self.assertEqual((await t).status, "cancelled")

    async def test_approval_and_rollback_conflict(self):
        r = await self.call("propose", mode="propose")
        p = r.findings[0]["data"]["patches"][0]
        denied = await self.call("apply_patch", {"edit": p["edit"]}, "implement")
        self.assertEqual(denied.status, "blocked")
        h = dataclasses.replace(self.host, approval=p["id"])
        ok = await self.call("apply_patch", {"edit": p["edit"]}, "implement", host=h)
        self.assertEqual(ok.status, "completed", ok.errors)
        cp = ok.findings[0]["data"]["checkpoint"]
        with (self.root / "prices.py").open("ab") as f:
            f.write(b"# external edit\n")
        r = await self.call(
            "rollback", {"checkpoint": cp}, "implement", host=dataclasses.replace(h, approval=cp)
        )
        self.assertEqual(r.status, "blocked")
        self.assertTrue((self.root / "prices.py").read_text().endswith("# external edit\n"))

    async def test_failed_publication_recovers(self):
        from forge.patching import apply

        ws = Workspace(self.root)
        edit = {"path": "prices.py", "old": "quantity + unit_price", "new": "quantity * unit_price"}
        p = proposal(ws, edit)
        initial = (self.root / "prices.py").read_bytes()
        real = os.link
        count = 0

        def fail_once(*args):
            nonlocal count
            count += 1
            if count == 2:
                raise OSError("injected publication failure")
            return real(*args)

        with patch("forge.patching.os.link", side_effect=fail_once), self.assertRaises(OSError):
            apply(ws, edit, p["id"], self.tmp / "state")
        self.assertEqual(Workspace(self.root).read("prices.py"), initial)

    async def test_native_python_fixture(self):
        # Independent witness using CPython and the actual fixture functions, in a disposable copy.
        harness = "import sys,unittest;sys.path.insert(0,'.');import test_prices as t;s=unittest.TestSuite(unittest.FunctionTestCase(getattr(t,k)) for k in dir(t) if k.startswith('test_'));raise SystemExit(not unittest.TextTestRunner().run(s).wasSuccessful())"

        def native():
            return subprocess.run(
                [sys.executable, "-I", "-S", "-B", "-c", harness],
                cwd=self.root,
                capture_output=True,
                timeout=5,
            )

        self.assertEqual(native().returncode, 1)
        r = await self.call("propose", mode="propose")
        p = r.findings[0]["data"]["patches"][0]
        r = await self.call(
            "apply_patch",
            {"edit": p["edit"]},
            "implement",
            host=dataclasses.replace(self.host, approval=p["id"]),
        )
        self.assertEqual(r.status, "completed")
        self.assertEqual(native().returncode, 0)

    async def test_reviewed_isolated_adapter(self):
        snap = await self.call("test_snapshot")
        token = snap.findings[0]["data"]["sha256"]

        async def adapter(files):
            self.assertEqual(set(files), {"prices.py", "test_prices.py"})
            return {"status": "passed", "runner": "test double"}

        h = dataclasses.replace(self.host, isolated_runner=adapter, reviewed_snapshot=token)
        r = await self.call("isolated_tests", mode="verify", host=h)
        self.assertEqual(r.status, "completed")
        (self.root / "prices.py").write_text("# new")
        r = await self.call("isolated_tests", mode="verify", host=h)
        self.assertEqual(r.status, "blocked")

    async def test_memory_scope_versions_and_staleness(self):
        mem = ScopedMemory(self.tmp / "notes.sqlite")
        scope = digest(str(self.root).encode())
        rev = revision(inventory(Workspace(self.root))[0])
        args = (scope, "style", "convention", "Keep the pure calculation function.", rev)
        with self.assertRaises(ValueError):
            mem.save(*args)
        mem.save(*args, approved=True)
        mem.save(*args, approved=True)
        self.assertEqual(json.loads(mem.export(scope, rev))[0]["version"], 2)
        self.assertEqual(mem.review("other", rev), [])
        (self.root / "prices.py").write_text("# changed")
        h = dataclasses.replace(
            self.host,
            permissions=self.host.permissions | {"memory_read"},
            memory=mem,
            approved_memory_ids=frozenset({"style"}),
        )
        r = await self.call("architecture", context={"memory_ids": ["style"]}, host=h)
        self.assertTrue(r.findings[-1]["stale"])
        self.assertTrue(mem.delete(scope, "style", approved=True))

    async def test_incremental_index_updates(self):
        ws = Workspace(self.root)
        a, _ = inventory(ws)
        b, hits = inventory(Workspace(self.root))
        self.assertEqual(hits, len(b))
        (self.root / "prices.py").write_text("def changed():\n    return 124\n")
        c, hits = inventory(Workspace(self.root))
        self.assertNotEqual(a["prices.py"]["sha256"], c["prices.py"]["sha256"])
        self.assertEqual(c["prices.py"]["symbols"][0]["name"], "changed")

    async def test_git_local_loose_objects(self):
        git = shutil.which("git")
        if not git:
            self.skipTest("Git unavailable.")
        env = {
            **os.environ,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_AUTHOR_NAME": "Fixture",
            "GIT_AUTHOR_EMAIL": "fixture@example.invalid",
            "GIT_COMMITTER_NAME": "Fixture",
            "GIT_COMMITTER_EMAIL": "fixture@example.invalid",
        }
        for args in (
            ["init", "--quiet"],
            ["add", "prices.py"],
            ["-c", "commit.gpgsign=false", "commit", "--quiet", "-m", "baseline"],
        ):
            subprocess.run(
                [git, *args], cwd=self.root, env=env, capture_output=True, check=True, timeout=5
            )
        with (self.root / "prices.py").open("a") as f:
            f.write("# edit\n")
        r = await self.call("git_diff", {"path": "prices.py"})
        self.assertEqual(r.findings[0]["data"]["status"], "modified")
        self.assertIn("+# edit", r.findings[0]["data"]["diff"])

    async def test_manifest_and_cli(self):
        manifest = json.loads(importlib.resources.files("forge").joinpath("agent.json").read_text())
        self.assertEqual(set(manifest["available_tools"]), set(REGISTRY))
        self.assertEqual(json.loads((BASE / "agent.json").read_text()), manifest)
        for option in ("--health", "--list-tools", "--diagnostics"):
            proc = subprocess.run(
                [sys.executable, "-B", "-m", "forge", option],
                cwd=BASE,
                capture_output=True,
                check=True,
                timeout=5,
            )
            self.assertTrue(json.loads(proc.stdout))
