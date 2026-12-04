import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory

from atlas import execute_task
from atlas.memory import ScopedMemory
from atlas.schemas import TaskError
from tests.test_agent import CTX, req


class MemoryTests(unittest.IsolatedAsyncioTestCase):
    async def test_isolation_approval_limits_and_template(self):
        with TemporaryDirectory() as tmp:
            db = Path(tmp) / "context.sqlite"
            a, b = ScopedMemory(db, "one", max_entries=1), ScopedMemory(db, "two")
            data = {
                "steps": [
                    {
                        "tool": "financial_calculator",
                        "inputs": {"operation": "growth_rate", "old": 10, "new": 12},
                    }
                ]
            }
            with self.assertRaises(TaskError):
                a.put("template", "template", data, "user")
            a.put("template", "template", data, "analyst approved", approved=True)
            with self.assertRaises(TaskError):
                a.put("other", "preference", {"summary_style": "brief"}, "user", approved=True)
            self.assertIsNone(b.get("template"))
            data["steps"][0]["inputs"]["new"] = 15
            a.put("template", "template", data, "corrected", approved=True)
            self.assertEqual(a.export()["records"][0]["provenance"], "corrected")
            payload = req(context={"template_id": "template"})
            self.assertEqual((await execute_task(payload, CTX)).status, "blocked")
            ctx = replace(
                CTX,
                memory=a,
                approved_memory_ids=frozenset({"template"}),
                permissions=CTX.permissions | {"memory_read"},
            )
            r = await execute_task(payload, ctx)
            self.assertEqual(r.calculations[0]["value"], "50")
            self.assertTrue(a.delete("template"))
            self.assertEqual(a.export()["records"], [])
            a.put("layout", "preference", {"summary_style": "detailed"}, "analyst", approved=True)
            pref_ctx = replace(ctx, approved_memory_ids=frozenset({"layout"}))
            r = await execute_task(
                req("Percentage change from 4 to 5", context={"preference_id": "layout"}), pref_ctx
            )
            self.assertIn("(new - old)", r.summary)

    def test_concurrent_quota_and_sensitive_fields(self):
        with TemporaryDirectory() as tmp:
            mem = ScopedMemory(Path(tmp) / "m.db", "s", max_entries=1)

            def insert(key):
                try:
                    mem.put(key, "preference", {"summary_style": "brief"}, "user", approved=True)
                    return True
                except TaskError:
                    return False

            with ThreadPoolExecutor(2) as pool:
                self.assertEqual(sum(pool.map(insert, ["a", "b"])), 1)
            with self.assertRaises(TaskError):
                mem.put(
                    "a",
                    "project_context",
                    {"label": "password abc", "currency": "INR", "period": "month"},
                    "user",
                    approved=True,
                )
