import json
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import AsyncMock

from atlas import execute_task
from atlas.tools.registry import REGISTRY
from tests.test_agent import CTX, req


class SecurityTests(unittest.IsolatedAsyncioTestCase):
    async def test_authority_never_from_wire(self):
        for payload in [
            req(context={"permissions": ["file_read"]}),
            req(context={"files": {"x": "private"}}),
            req(steps=[("csv_analyzer", {"file_id": "../sibling"})]),
        ]:
            r = await execute_task(payload, CTX)
            self.assertNotEqual(r.status, "completed")
            self.assertFalse(r.usage["tools"])

    async def test_credential_and_offline_restrictions(self):
        g = AsyncMock()
        for payload in [
            req("my banking password is sample", context={"use_model": True}),
            req(context={"use_model": True}, constraints=["offline"]),
        ]:
            r = await execute_task(payload, CTX, g)
            self.assertEqual(r.status, "blocked")
            self.assertFalse(r.usage["model_calls"])
            self.assertNotIn("is sample", json.dumps(r.to_dict()))
        g.complete.assert_not_awaited()

    async def test_full_plan_preflight(self):
        adapter = AsyncMock()
        r = await execute_task(
            req(steps=[("data_source_lookup", {"metric": "GDP"}), ("unknown", {})]),
            replace(CTX, lookup=adapter),
        )
        self.assertEqual(r.status, "blocked")
        adapter.assert_not_awaited()

    def test_discovery_matches_registry(self):
        root = Path(__file__).resolve().parents[1]
        public = json.loads((root / "agent.json").read_text(encoding="utf8"))
        self.assertEqual(public, json.loads((root / "atlas" / "agent.json").read_text(encoding="utf8")))
        self.assertEqual(set(public["available_tools"]), set(REGISTRY))
        for tool in REGISTRY.values():
            desc = tool.describe()
            self.assertIn("properties", desc["output_schema"])
            self.assertIn("required_permissions", desc)
            case = unittest.defaultTestLoader.loadTestsFromName(desc["test_coverage"])
            self.assertFalse(unittest.defaultTestLoader.errors)
            self.assertEqual(case.countTestCases(), 1)
