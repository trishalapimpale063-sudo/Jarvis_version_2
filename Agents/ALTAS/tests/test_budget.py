import unittest
from dataclasses import replace
from unittest.mock import AsyncMock

from atlas import execute_task
from atlas.gateway import ModelReply, RateLimited
from tests.test_agent import CTX, req


class BudgetTests(unittest.IsolatedAsyncioTestCase):
    async def test_zero_budget_and_retry_exhaustion(self):
        for limits in [{"max_model_calls": 0}, {"max_output_tokens": 0}]:
            g = AsyncMock()
            r = await execute_task(req(context={"use_model": True}, **limits), CTX, g)
            self.assertEqual(r.usage["model_calls"], 0)
            g.complete.assert_not_awaited()
        g = AsyncMock()
        g.complete.side_effect = RateLimited(0)
        r = await execute_task(req(context={"use_model": True}, max_model_calls=1), CTX, g)
        self.assertEqual((r.status, r.usage["model_calls"]), ("partial", 1))

    async def test_output_overrun_and_private_context(self):
        g = AsyncMock()
        g.complete.return_value = ModelReply('{"ids":["revenue-profit"]}', 40, 11)
        host = replace(CTX, files={"private": b"unrelated file text"})
        r = await execute_task(req(context={"use_model": True}, max_output_tokens=10), host, g)
        self.assertEqual(r.errors[0]["code"], "model_output")
        self.assertEqual(r.usage["output_tokens"], 11)
        self.assertNotIn("unrelated file text", str(g.complete.call_args))
