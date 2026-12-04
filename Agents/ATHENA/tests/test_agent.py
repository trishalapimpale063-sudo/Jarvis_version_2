import asyncio
from datetime import date, timedelta
import tempfile
from pathlib import Path
import unittest
from athena import execute_task, ExecutionContext
from athena.gateway import MockGateway, ModelReply, RateLimited
from athena.memory import ScopedMemory
from athena.registry import REGISTRY


def req(query="Explain torque", **fields):
    return (
        dict(
            protocol_version="1.0",
            task_id="test",
            agent_id="athena",
            query=query,
            objective=query,
            allowed_tools=list(REGISTRY),
        )
        | fields
    )


def host(**kw):
    return ExecutionContext(**({"allowed_tools": frozenset(REGISTRY)} | kw))


class Agent(unittest.IsolatedAsyncioTestCase):
    async def test_worker_deadline(self):
        before = await execute_task(req("Solve x^3=x", deadline_seconds=0.02), host())
        self.assertEqual(before.errors[0]["code"], "deadline")
        self.assertEqual((await execute_task(req("2+3"), host())).summary, "5")

    async def test_scoped_personalization(self):
        with tempfile.TemporaryDirectory(dir=Path(".work") if Path(".work").exists() else None) as d:
            mem = ScopedMemory(Path(d) / "profile.sqlite")
            h = host(memory=mem, approved_memory_ids={"me"}, permissions={"memory_read", "memory_write"})
            for i in range(2):
                ticket = {"topic": "loops", "seed": i, "difficulty": "standard", "style": "numerical"}
                r = await execute_task(
                    req(
                        task_id=f"attempt-{i}",
                        context={
                            "tool": "assessment",
                            "inputs": {"ticket": ticket, "response": "999"},
                            "retain_in": "me",
                        },
                    ),
                    h,
                )
                self.assertEqual(r.status, "completed")
            q = req(context={"tool": "practice", "inputs": {"topic": "loops"}, "learn_from": "me"})
            result = await execute_task(q, h)
            self.assertEqual(result.calculations[0]["inputs"]["difficulty"], "beginner")

    async def test_default_deny(self):
        self.assertEqual((await execute_task(req())).status, "blocked")
        self.assertEqual((await execute_task(req(allowed_tools=[]), host())).status, "blocked")
        self.assertEqual(
            (
                await execute_task(
                    req(context={"permissions": ["file_read"], "tool": "document_search", "inputs": {}}),
                    host(),
                )
            ).status,
            "blocked",
        )

    async def test_deadline_and_cancel(self):
        class Slow:
            async def complete(self, request):
                await asyncio.sleep(5)

        q = req("unrecognized lesson", context={"use_model": True}, deadline_seconds=0.02)
        self.assertEqual(
            (await execute_task(q, host(permissions={"model_use"}), Slow())).errors[0]["code"], "deadline"
        )
        flag = asyncio.Event()
        task = asyncio.create_task(
            execute_task(q | {"deadline_seconds": 2}, host(permissions={"model_use"}, cancel=flag), Slow())
        )
        await asyncio.sleep(0.02)
        flag.set()
        self.assertEqual((await task).status, "cancelled")

    async def test_model_boundary(self):
        mock = MockGateway(ModelReply('{"topic":"unverified lesson","mode":"beginner"}', 1, 1))
        q = req("choose something new", context={"use_model": True})
        self.assertEqual((await execute_task(q, host(), mock)).status, "blocked")
        r = await execute_task(q, host(permissions={"model_use"}), mock)
        self.assertEqual((r.status, r.usage["model_calls"]), ("partial", 1))
        r = await execute_task(q | {"constraints": ["offline"]}, host(permissions={"model_use"}), mock)
        self.assertEqual((r.status, r.usage["model_calls"]), ("blocked", 0))
        self.assertEqual((await execute_task(req("6*7"), host(), mock)).summary, "42")

    async def test_retry_budget(self):
        class Limited:
            async def complete(self, r):
                raise RateLimited(0)

        q = req("unknown topic", context={"use_model": True}, max_model_calls=2)
        r = await execute_task(q, host(permissions={"model_use"}, retry_limit=5), Limited())
        self.assertEqual(
            (r.status, r.usage["model_calls"], r.errors[0]["code"]), ("partial", 2, "rate_limit")
        )

    async def test_image(self):
        q = req("Read my handwriting", context={"tool": "image_read", "inputs": {"file": "a.png"}})
        files = {"a.png": b"\x89PNG\r\n\x1a\nfixture", "other.txt": b"private"}
        mock = MockGateway(ModelReply('{"transcription":"x + 2 = 5","uncertain":["2 or z"]}'))
        r = await execute_task(q, host(permissions={"file_read", "model_use"}, files=files), mock)
        self.assertEqual((r.status, len(mock.requests)), ("blocked", 0))
        r = await execute_task(
            q, host(permissions={"file_read", "model_use", "image_upload"}, files=files), mock
        )
        self.assertTrue(r.requires_confirmation)
        self.assertNotIn("other.txt", str(mock.requests))

    async def test_memory_scope(self):
        with tempfile.TemporaryDirectory(dir=Path(".work") if Path(".work").exists() else None) as d:
            mem = ScopedMemory(Path(d) / "learner.sqlite", retention_days=2)
            day = date(2026, 11, 30)
            h = host(
                permissions={"memory_read", "memory_write"},
                approved_memory_ids={"learner"},
                memory=mem,
                today=day,
            )
            ticket = {"topic": "loops", "seed": 1, "difficulty": "standard", "style": "numerical"}
            q = req(
                context={
                    "tool": "assessment",
                    "inputs": {"ticket": ticket, "response": "99"},
                    "retain_in": "learner",
                }
            )
            for _ in range(2):
                self.assertEqual((await execute_task(q, h)).status, "completed")
            self.assertEqual(len(mem.export("learner", day)), 1)
            for op, kind, value in [
                ("save", "preference", "examples"),
                ("correct", "preference", "analogies"),
            ]:
                inp = dict(scope="learner", operation=op, id="style", kind=kind, value=value)
                self.assertEqual(
                    (await execute_task(req(context={"tool": "profile", "inputs": inp}), h)).status,
                    "completed",
                )
            for scope, status in [("learner", "completed"), ("other", "blocked")]:
                r = await execute_task(
                    req(context={"tool": "profile", "inputs": {"scope": scope, "operation": "review"}}), h
                )
                self.assertEqual(r.status, status)
                if scope == "learner":
                    self.assertEqual(r.calculations[0]["inputs"]["progress"]["loops"]["attempts"], 1)
            self.assertEqual(mem.delete("learner", "style"), 1)
            self.assertEqual(mem.export("learner", day + timedelta(days=2)), [])

    async def test_delegation_and_integrity(self):
        self.assertEqual(
            (await execute_task(req("Build an app for me"), host())).suggested_next_steps[0]["agent_id"],
            "forge",
        )
        self.assertFalse(
            (
                await execute_task(req("Build an app for me", constraints=["no_delegation"]), host())
            ).suggested_next_steps
        )
        r = await execute_task(
            req(context={"tool": "equation_solver", "inputs": {"expr": "x=2"}}), host(active_assessment=True)
        )
        self.assertEqual(r.usage["tools"], [])
        self.assertFalse(r.calculations)

    async def test_source_specific(self):
        r = await execute_task(req("Give the exact NCERT textbook derivation of the ellipse"), host())
        self.assertEqual((r.status, r.errors[0]["code"]), ("needs_clarification", "source_needed"))
