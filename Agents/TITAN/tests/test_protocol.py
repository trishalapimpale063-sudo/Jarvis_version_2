import importlib
import json
import unittest
from dataclasses import fields
from pathlib import Path

from titan.schemas import AgentResult, Status, TaskError, TaskRequest
from titan.tools.contracts import TOOL_TESTS
from titan.tools.registry import REGISTRY

ROOT = Path(__file__).resolve().parents[1]
RESULT_FIELDS = [
    "task_id", "protocol_version", "agent_id", "status", "summary", "findings", "calculations", "assumptions", "sources",
    "risks", "limitations", "verification", "suggested_next_steps", "requires_confirmation", "usage", "errors",
]


class ProtocolTests(unittest.TestCase):
    def test_request_parsing(self):
        raw = {"protocol_version": "1.0", "task_id": "abc-1", "agent_id": "titan", "query": "q", "objective": "o"}
        req = TaskRequest.parse(raw)
        self.assertEqual((req.deadline_seconds, req.max_model_calls, req.max_output_tokens, req.context), (60, 5, 4000, {}))
        self.assertEqual(TaskRequest.parse(req), req)
        for bad in [
            {**raw, "agent_id": "atlas"},
            {**raw, "task_id": "bad id!"},
            {**raw, "extra": 1},
            {**raw, "query": " "},
            {**raw, "deadline_seconds": 0},
            {**raw, "max_model_calls": 101},
            {**raw, "allowed_tools": ["bad tool"]},
            {**raw, "context": []},
            {**raw, "objective": "x" * 8001},
            "not a dict",
        ]:
            with self.subTest(bad=str(bad)[:60]), self.assertRaises(TaskError) as cm:
                TaskRequest.parse(bad)
            self.assertEqual(cm.exception.status, Status.FAILED)

    def test_result_shape_and_serialisation(self):
        result = AgentResult("t1")
        self.assertEqual([f.name for f in fields(AgentResult)], RESULT_FIELDS)
        data = json.loads(json.dumps(result.to_dict()))
        self.assertEqual((data["agent_id"], data["status"], data["protocol_version"]), ("titan", "failed", "1.0"))
        self.assertEqual(set(data["usage"]), {"model_calls", "input_tokens", "output_tokens", "usage_reported_calls", "tools"})
        self.assertEqual([s.value for s in Status], ["completed", "partial", "failed", "cancelled", "blocked", "needs_clarification"])


class ManifestTests(unittest.TestCase):
    def test_manifest_matches_registry_and_copies(self):
        root = json.loads((ROOT / "agent.json").read_text(encoding="utf8"))
        packaged = json.loads((ROOT / "titan" / "agent.json").read_text(encoding="utf8"))
        self.assertEqual(root, packaged)
        self.assertEqual(sorted(root["available_tools"]), sorted(REGISTRY))
        self.assertEqual((root["agent_id"], root["protocol_version"], root["entry_point"]), ("titan", "1.0", "titan:execute_task"))
        module, attr = root["entry_point"].split(":")
        self.assertTrue(callable(getattr(importlib.import_module(module), attr)))
        from titan.workflow import CATEGORIES

        self.assertEqual(root["supported_task_categories"], list(CATEGORIES))
        self.assertEqual(set(root["conditional_permissions"]), {t.permission for t in REGISTRY.values() if t.permission} | {"model_use", "memory_read"})

    def test_every_tool_is_described_and_tested(self):
        for name, spec in REGISTRY.items():
            with self.subTest(tool=name):
                info = spec.describe()
                self.assertEqual(info["name"], name)
                self.assertIn("next_steps", info["output_schema"]["properties"])
                module, cls, *method = TOOL_TESTS[name].split(".")[1:]
                target = getattr(importlib.import_module(f"tests.{module}"), cls)
                if method:
                    self.assertTrue(hasattr(target, method[0]), TOOL_TESTS[name])
        self.assertEqual(set(TOOL_TESTS), set(REGISTRY))


if __name__ == "__main__":
    unittest.main()
