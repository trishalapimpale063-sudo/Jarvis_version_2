import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from nexus.memory import ScopedMemory
from nexus.schemas import TaskError

from ..helpers import example, host, request, run, texts


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.db = Path(self.dir.name) / "nexus.sqlite"
        self.mem = ScopedMemory(self.db, "project-1", max_entries=5)

    def tearDown(self):
        self.dir.cleanup()

    def test_approval_schema_and_sensitive_content(self):
        with self.assertRaises(TaskError):
            self.mem.put("g1", "goal", {"statement": "Ship v2", "approved_on": "2026-11-01"}, "user", approved=False)
        with self.assertRaises(TaskError):
            self.mem.put("g1", "goal", {"statement": "Ship v2", "approved_on": "2026-11-01", "mood": "anxious"}, "user", approved=True)
        with self.assertRaises(ValueError):
            self.mem.put("p1", "personality", {"trait": "impulsive"}, "inferred", approved=True)
        with self.assertRaises(TaskError):
            self.mem.put("l1", "lesson_learned", {"lesson": "my password is hunter2", "date": "2026-11-01"}, "user", approved=True)

    def test_versions_export_delete_and_limits(self):
        self.assertEqual(self.mem.put("g1", "goal", {"statement": "Ship v2", "approved_on": "2026-11-01"}, "User approved 2026-11-01", approved=True), 1)
        self.assertEqual(self.mem.put("g1", "goal", {"statement": "Ship v3", "approved_on": "2026-11-20"}, "User approved 2026-11-20", approved=True), 2)
        self.assertEqual(self.mem.get("g1")["payload"]["statement"], "Ship v3")
        self.assertEqual(len(self.mem.history("g1")), 2)
        exported = self.mem.export()
        self.assertEqual(exported["records"][0]["id"], "g1")
        for i in range(4):
            self.mem.put(f"m{i}", "milestone", {"name": f"M{i}", "status": "planned"}, "user", approved=True)
        with self.assertRaises(TaskError):
            self.mem.put("m9", "milestone", {"name": "M9", "status": "planned"}, "user", approved=True)
        self.assertTrue(self.mem.delete("g1"))
        self.assertIsNone(self.mem.get("g1"))

    def test_retention(self):
        self.mem.put("l1", "lesson_learned", {"lesson": "Measure before buying", "date": "2025-01-01"}, "user", approved=True)
        self.assertEqual(self.mem.prune_expired(datetime.now(UTC) + timedelta(days=400)), 1)
        self.assertEqual(self.mem.entries(), [])

    def test_agent_reads_only_granted_memory_and_flags_conflicts(self):
        matrix = example("decision_matrix.json")["decision"]
        self.mem.put("dm", "decision_matrix", {"title": "Model setup", "matrix": matrix}, "Saved after review on 2026-11-28", approved=True)
        self.mem.put("budget", "constraint", {"name": "cost", "op": "<=", "value": 50, "unit": "USD/month", "hard": True}, "User budget 2026-11-01", approved=True)
        ctx = host(memory=self.mem, permissions=frozenset({"memory_read"}), approved_memory_ids=frozenset({"dm", "budget"}))
        r = run(request("Re-run my model setup decision", {"memory_ids": ["dm"]}), ctx)
        self.assertIn("Recommended: Local model", r.summary)
        self.assertTrue(any(s["kind"] == "approved_memory" for s in r.sources))
        r2 = run(request("Which setup now?", {"memory_ids": ["budget"], **example("decision_matrix.json")}), ctx)
        self.assertIn("Stored constraint 'cost <= 50 USD/month'", texts(r2.to_dict()))
        denied = run(request("x", {"memory_ids": ["other"]}), ctx)
        self.assertEqual(denied.errors[0]["code"], "memory_denied")


if __name__ == "__main__":
    unittest.main()
