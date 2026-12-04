import asyncio
import unittest
from datetime import date

from atlas import execute_task
from atlas.gateway import MockGateway, ModelReply
from atlas.schemas import ExecutionContext
from atlas.tools.registry import REGISTRY

TOOLS = list(REGISTRY)
CTX = ExecutionContext(
    frozenset(TOOLS), frozenset({"research_read", "model_use", "file_read"}), today=date(2026, 11, 29)
)


def req(query="Explain revenue and profit", steps=None, **fields):
    ctx = {} if steps is None else {"steps": [{"tool": tool, "inputs": args} for tool, args in steps]}
    return {
        "task_id": "t1",
        "agent_id": "atlas",
        "protocol_version": "1.0",
        "query": query,
        "objective": query,
        "allowed_tools": TOOLS,
        "context": ctx,
        **fields,
    }


class AgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_mode_and_model_failures(self):
        payload = req(context={"use_model": True})
        r = await execute_task(payload, CTX, MockGateway())
        self.assertEqual((r.status, r.usage["model_calls"]), ("completed", 1))
        for reply in ["garbage", '{"ids":["made-up"]}', '{"ids":[]}']:
            r = await execute_task(payload, CTX, MockGateway(ModelReply(reply, 7, 1)))
            self.assertEqual((r.status, r.errors[0]["code"]), ("partial", "model_output"))
            self.assertTrue(r.findings)

    async def test_permissions_denied_in_both_directions(self):
        for r in [
            await execute_task(req(steps=[("unknown", {})]), CTX),
            await execute_task(req("percentage change from 1 to 2", allowed_tools=[]), CTX),
            await execute_task(req("percentage change from 1 to 2"), ExecutionContext()),
            await execute_task(
                req(steps=[("csv_analyzer", {"file_id": "x"})], constraints=["no_files"]), CTX
            ),
        ]:
            self.assertEqual(r.status, "blocked")
            self.assertEqual(r.usage["tools"], [])

    async def test_report_and_discrepancy(self):
        r = await execute_task(
            req(
                steps=[
                    (
                        "statement_analyzer",
                        {
                            "operation": "balance_sheet",
                            "currency": "USD",
                            "assets": 90,
                            "liabilities": 50,
                            "equity": 50,
                        },
                    ),
                    ("report_generator", {}),
                ]
            ),
            CTX,
        )
        self.assertEqual(r.status, "partial")
        self.assertIn("balance_difference = -10", r.findings[-1]["text"])

    async def test_cancellation_and_timeout(self):
        class Slow:
            async def complete(self, request):
                await asyncio.sleep(20)

        cancel = asyncio.Event()
        asyncio.get_running_loop().call_later(0.02, cancel.set)
        for ctx, deadline, cause in [
            (ExecutionContext(permissions=CTX.permissions, cancel=cancel), 1, "cancelled"),
            (CTX, 0.02, "deadline"),
        ]:
            r = await execute_task(
                req(context={"use_model": True}, deadline_seconds=deadline), ctx, Slow()
            )
            self.assertEqual((r.status, r.errors[0]["code"]), ("cancelled", cause))

    async def test_missing_data_and_protocol(self):
        for payload, status in [
            (req("calculate my budget"), "needs_clarification"),
            (req(protocol_version="0"), "failed"),
            (req("What is today's inflation rate?"), "partial"),
        ]:
            self.assertEqual((await execute_task(payload, CTX)).status, status)

    async def test_named_amounts_and_education_scope(self):
        r = await execute_task(
            req("Calculate net margin with revenue of INR 500 and net income of INR 45"), CTX
        )
        self.assertEqual(r.calculations[0]["value"], "9")
        r = await execute_task(
            req("Break even with fixed costs INR 120, price USD 10 and variable cost INR 5"), CTX
        )
        self.assertEqual(r.errors[0]["code"], "currency_mismatch")
        r = await execute_task(req("What is the current ratio?"), CTX)
        self.assertEqual(r.status, "completed")
        self.assertIn("Divide current assets", r.summary)
        r = await execute_task(req("What is the revenue of ExampleCo?"), CTX)
        self.assertEqual(r.status, "partial")
