import unittest
from dataclasses import replace
from unittest.mock import AsyncMock

from atlas import execute_task
from atlas.gateway import MockGateway, ModelReply
from atlas.schemas import AgentResult, TaskError
from atlas.verification import merge
from tests.test_agent import CTX, req


def obs(**fields):
    return {
        "metric": "Example CPI YoY",
        "value": "3.2",
        "unit": "percent",
        "observed_on": "2026-11-01",
        "published_on": "2026-11-12",
        "publisher": "Example Statistics",
        "title": "Synthetic release",
        "url": "https://stats.example/release",
        **fields,
    }


class VerificationTests(unittest.IsolatedAsyncioTestCase):
    async def test_source_checks(self):
        ctx = replace(CTX, approved_publishers={"Example Statistics": "stats.example"})
        for data, status in [
            ([obs()], "completed"),
            ([obs(), obs(value="4")], "partial"),
            ([obs(url="https://unapproved.example/data")], "partial"),
            ([obs(published_on="2027-02-10")], "partial"),
            ([obs(observed_on="2025-01-12")], "partial"),
        ]:
            r = await execute_task(
                req(steps=[("citation_validator", {"metric": "Example CPI YoY", "observations": data})]),
                ctx,
            )
            self.assertEqual(r.status, status)
            if status != "completed":
                self.assertFalse(r.findings)
        r = await execute_task(
            req(steps=[("data_source_lookup", {"metric": "Example CPI YoY"})]),
            replace(ctx, lookup=AsyncMock(return_value=[obs()])),
        )
        self.assertIn("3.2 percent", r.summary)

    async def test_model_faults_and_tool_calls(self):
        ctx = CTX
        for g, code in [(AsyncMock(), "model_output"), (None, "no_gateway")]:
            r = await execute_task(req(context={"use_model": True}), ctx, g)
            self.assertEqual(r.errors[0]["code"], code)
        g = MockGateway(
            ModelReply(
                "",
                tool_calls=[
                    {"function": {"name": "select_evidence", "arguments": {"ids": ["revenue-profit"]}}}
                ],
            )
        )
        r = await execute_task(req(context={"use_model": True}), ctx, g)
        self.assertEqual(r.status, "completed")
        g = MockGateway(ModelReply("", tool_calls=[{"function": {"name": "other", "arguments": {}}}]))
        r = await execute_task(req(context={"use_model": True}), ctx, g)
        self.assertEqual(r.status, "partial")
        self.assertFalse(r.usage["tools"])

    async def test_dated_comparison(self):
        rows = [obs(), obs(value="2.8", observed_on="2025-11-01", published_on="2025-11-14")]
        ctx = replace(
            CTX,
            approved_publishers={"Example Statistics": "stats.example"},
            lookup=AsyncMock(return_value=rows),
        )
        r = await execute_task(
            req(
                steps=[("data_source_lookup", {"metric": "Example CPI YoY", "compare_to": "2025-11-01"})]
            ),
            ctx,
        )
        self.assertEqual(r.status, "completed")
        self.assertEqual(
            (r.calculations[0]["value"], r.calculations[0]["unit"]), ("0.4", "percentage points")
        )
        r = await execute_task(
            req(
                steps=[("data_source_lookup", {"metric": "Example CPI YoY", "compare_to": "2024-11-01"})]
            ),
            ctx,
        )
        self.assertEqual(r.status, "partial")
        self.assertFalse(r.calculations)

    def test_dangling_evidence_rejected(self):
        with self.assertRaises(TaskError):
            merge(AgentResult("id"), {"findings": [{"text": "Unsupported", "source_ids": ["absent"]}]})
