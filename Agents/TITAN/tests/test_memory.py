import tempfile
import unittest
from pathlib import Path

from titan.memory import ScopedMemory
from titan.schemas import TaskError

from .helpers import BRIEF


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "titan.sqlite"
        self.mem = ScopedMemory(self.db, "project-a", max_entries=3, max_bytes=20000, max_versions=2)

    def tearDown(self):
        self.tmp.cleanup()

    def test_approval_required(self):
        with self.assertRaises(TaskError) as cm:
            self.mem.put("idea", "business_idea", {"title": "x", "brief": {}}, "user")
        self.assertEqual(cm.exception.code, "memory_approval")

    def test_versioning_history_prune_and_export(self):
        for i in range(3):
            v = self.mem.put("a1", "business_assumption", {"statement": f"clinics pay v{i}", "status": "untested"}, f"user edit {i}", approved=True)
        self.assertEqual(v, 3)
        self.assertEqual(self.mem.get("a1")["payload"]["statement"], "clinics pay v2")
        self.assertEqual([h["version"] for h in self.mem.history("a1")], [2, 3])
        self.assertIsNone(self.mem.get("a1", version=1))
        self.assertEqual(self.mem.get("a1", version=2)["provenance"], "user edit 1")
        exported = self.mem.export()
        self.assertEqual((exported["scope"], len(exported["records"]), len(exported["records"][0]["history"])), ("project-a", 1, 2))
        with self.assertRaises(ValueError):
            self.mem.put("a1", "strategy_document", {"title": "t", "summary": "s", "approved_on": "2026-11-01"}, "user", approved=True)

    def test_limits_scope_isolation_and_delete(self):
        for i in range(3):
            self.mem.put(f"r{i}", "evaluated_opportunity", {"name": f"o{i}", "verdict": "unvalidated", "evaluated_on": "2026-11-29"}, "titan run", approved=True)
        with self.assertRaises(TaskError) as cm:
            self.mem.put("r9", "evaluated_opportunity", {"name": "o", "verdict": "x", "evaluated_on": "2026-11-29"}, "titan run", approved=True)
        self.assertEqual(cm.exception.code, "memory_limit")
        other = ScopedMemory(self.db, "project-b")
        self.assertIsNone(other.get("r0"))
        self.assertTrue(self.mem.delete("r0"))
        self.assertFalse(self.mem.delete("r0"))
        self.assertEqual(self.mem.usage()["entries"], 2)
        self.assertEqual([e["id"] for e in self.mem.entries("evaluated_opportunity")], ["r1", "r2"])

    def test_validation_and_sensitive_content(self):
        self.mem.put("idea", "business_idea", {"title": "Clinic sites", "brief": BRIEF}, "user approved brief", approved=True)
        for kind, payload in [
            ("business_assumption", {"statement": "my password is hunter2", "status": "untested"}),
            ("research_reference", {"name": "n", "publisher": "p", "url": "http://insecure.example", "date": "2026-01-01"}),
            ("research_reference", {"name": "n", "publisher": "p", "url": "https://ok.example", "date": "2026-13-45"}),
            ("unknown_kind", {}),
        ]:
            with self.subTest(kind=kind), self.assertRaises((TaskError, ValueError)):
                self.mem.put("x", kind, payload, "user", approved=True)
        with self.assertRaises(ValueError):
            self.mem.put("t", "template", {"steps": [{"tool": "shell", "inputs": {}}]}, "user", approved=True)
        with self.assertRaises(ValueError):
            ScopedMemory(self.db, "bad scope!")


if __name__ == "__main__":
    unittest.main()
