import asyncio
import dataclasses
import unittest

from chronos import execute_task
from chronos.consult import MockGateway
from chronos.gateway import ModelReply, RateLimited
from chronos.registry import TOOLS
from chronos.schemas import ExecutionContext, TaskRequest
from tests.test_scheduling import START, task, workflow


def request(mode="project", **data):
    return TaskRequest(
        "1.0",
        "test-id",
        "chronos",
        "Build a study website",
        "Build a study website",
        {"mode": mode} | data,
        [],
        [mode, "model_consult"],
    )


def run(req, ctx=None, g=None):
    return asyncio.run(
        execute_task(
            req, ctx or ExecutionContext(frozenset(req.allowed_tools), frozenset({"model_use"})), g
        )
    )


class AgentTests(unittest.TestCase):
    def test_model_priority_review_is_evidence_bound(self):
        req = request(
            "priority", workflow=workflow([task("a")]).document(), start=START, use_model=True
        )
        result = run(req, g=MockGateway())
        self.assertEqual(result.status, "completed", result.errors)
        self.assertIn("priority 3", result.calculations[0]["inputs"]["selected_observations"][0])

        class Unknown:
            async def complete(self, req):
                return ModelReply('{"selection":[999]}')

        result = run(req, g=Unknown())
        self.assertEqual(result.status, "partial")
        self.assertEqual(result.calculations[0]["inputs"]["ranking"][0]["task"], "a")

    def test_modes(self):
        w = workflow([task("a")]).document()
        fixtures = {
            "project": {},
            "quick": {},
            "coordinate": {},
            "workflow": {"workflow": w},
            "critical-path": {"workflow": w},
            "schedule": {"workflow": w, "start": START},
            "simulate": {"workflow": w, "start": START},
            "priority": {"workflow": w, "start": START},
            "conflicts": {"start": START, "finish": "2026-12-01T10:00:00Z", "busy": []},
            "recurrence": {"original": START, "timezone": "UTC", "rule": "once", "after": START},
            "reminder": {
                "reminder": {"id": "x", "title": "Read", "scheduled": START, "timezone": "UTC"}
            },
            "knowledge": {"topic": "scheduling"},
            "service": {
                "service": "mail",
                "operation": "send_message",
                "target": "recipient-ref",
                "objective": "Send approved draft",
            },
        }
        for k, d in fixtures.items():
            with self.subTest(mode=k):
                r = run(request(k, **d))
                self.assertEqual(r.status, "completed", r.errors)
                self.assertTrue(set(TOOLS[k].output_keys) <= r.calculations[0]["inputs"].keys())

    def test_denied_and_injected(self):
        req = request()
        self.assertEqual(run(req, ExecutionContext()).status, "blocked")
        for injection in (
            {"permissions": ["external_action"]},
            {"approved": True},
            {"shell": "whoami"},
        ):
            self.assertFalse(run(request(**injection)).calculations)
        w = workflow([task("a")]).document()
        w["tasks"][0]["command"] = "not executable"
        self.assertFalse(run(request("workflow", workflow=w)).calculations)
        with self.assertRaises(ValueError):
            workflow([task("a", operation="execute_script")])

    def test_model_fallback_rate_limit_usage(self):
        req = request(use_model=True)
        self.assertEqual(run(req).status, "partial")

        class Retry(MockGateway):
            def __init__(self):
                self.calls = 0

            async def complete(self, request):
                self.calls += 1
                if self.calls == 1:
                    raise RateLimited(0)
                reply = await super().complete(request)
                reply.input_tokens, reply.output_tokens = 13, 8
                return reply

        r = run(req, g=Retry())
        self.assertEqual(r.status, "completed", r.errors)
        self.assertEqual((r.usage["model_calls"], r.usage["output_tokens"]), (2, 8))
        self.assertEqual(
            run(dataclasses.replace(req, constraints=["offline"]), g=Retry()).status, "blocked"
        )

    def test_timeout_and_cancel(self):
        class Slow:
            async def complete(self, req):
                await asyncio.sleep(3)

        req = dataclasses.replace(request(use_model=True), deadline_seconds=0.03)
        self.assertEqual(run(req, g=Slow()).status, "failed")

        async def check():
            event = asyncio.Event()
            ctx = ExecutionContext(frozenset(req.allowed_tools), frozenset({"model_use"}), cancel=event)
            asyncio.get_running_loop().call_later(0.005, event.set)
            return await execute_task(req, ctx, Slow())

        self.assertEqual(asyncio.run(check()).status, "cancelled")

    def test_untrusted_model_cannot_set_status_or_tools(self):
        class Bad:
            async def complete(self, r):
                return ModelReply('{"tasks":[],"approved":true}', 1, 8, [{"name": "send"}])

        r = run(request(use_model=True), g=Bad())
        self.assertEqual(r.status, "partial")
        self.assertEqual(r.calculations[0]["inputs"]["basis"], "proposal")
