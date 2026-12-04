import tempfile
import unittest
from pathlib import Path

from forge import ExecutionContext, execute_task
from forge.gateway import ModelReply


class RoutingStorage(unittest.IsolatedAsyncioTestCase):
    async def test_semantic_route(self):
        class G:
            def __init__(self):
                self.reqs = []

            async def complete(self, r):
                self.reqs.append(r)
                if "tool" in r.schema["properties"]:
                    return ModelReply('{"tool":"storage"}', 15, 6)
                return ModelReply('{"advice":"Inspect the largest eligible files.","edit":null}', 25, 11)

        with tempfile.TemporaryDirectory() as root:
            h = ExecutionContext(
                workspace=root,
                permissions=frozenset({"file_read", "model_use"}),
                allowed_tools=frozenset({"repository_scan", "storage"}),
            )
            req = dict(
                protocol_version="1.0",
                task_id="paraphrase",
                agent_id="forge",
                query="Why does it no longer fit?",
                objective="Why does it no longer fit?",
                allowed_tools=list(h.allowed_tools),
                max_model_calls=2,
                max_output_tokens=150,
                context={"use_model": True},
            )
            g = G()
            r = await execute_task(req, h, g)
            self.assertEqual(
                (r.status, r.usage["tools"], r.usage["model_calls"]), ("completed", ["storage"], 2)
            )
            self.assertEqual(g.reqs[-1].max_tokens, 144)
            self.assertNotIn("apply_patch", g.reqs[0].schema["properties"]["tool"]["enum"])

    async def test_large_duplicates_stream_within_budget(self):
        with tempfile.TemporaryDirectory() as root:
            for name in ("one.dll", "two.dll"):
                (Path(root) / name).write_bytes(b"\0" * (2**20 + 1000))
            req = dict(
                protocol_version="1.0",
                task_id="dupes",
                agent_id="forge",
                query="disk space",
                objective="disk space",
                allowed_tools=["storage"],
            )
            for budget, expected in [(4 * 2**20, 1), (2**20, 0)]:
                h = ExecutionContext(
                    workspace=root,
                    permissions=frozenset({"file_read"}),
                    allowed_tools=frozenset({"storage"}),
                    hash_budget_bytes=budget,
                )
                r = await execute_task(req, h)
                data = r.findings[0]["data"]
                self.assertEqual(len(data["duplicates"]), expected)
                self.assertLessEqual(data["hash_bytes_budgeted"], budget)
