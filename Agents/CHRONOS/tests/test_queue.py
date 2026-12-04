import concurrent.futures
import tempfile
import unittest
from pathlib import Path

from chronos.repository import Repository
from tests.test_scheduling import task, workflow


class QueueTests(unittest.TestCase):
    def test_resource_floor_and_v1_migration(self):
        self.open([task("a"), task("b")], budgets={"calls": 1})
        with self.repo.tx() as db:
            db.execute("DROP TABLE dispatch")
            db.execute("DROP TABLE inbox")
            db.execute("DROP TABLE resource_floor")
            db.execute("PRAGMA user_version=1")
        self.repo = Repository(self.path, lambda: self.now)
        self.repo.policy({"slots": 1}, {"calls": 1})
        self.repo.resource_floor("specialist", "forge", {}, {"calls": 1})
        c = self.claim()
        self.assertEqual(c["reserved_budget"], {"calls": 1})
        self.done(c)
        self.assertIsNone(self.claim())
        self.assertEqual(self.repo.inspect("project")["remaining_project_budget"], {"calls": 0})

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = 1800000000
        self.path = Path(self.tmp.name) / "state.db"
        self.repo = Repository(self.path, lambda: self.now)

    def open(self, tasks, **kw):
        w = workflow(tasks, **kw)
        self.repo.create(w)
        self.assertIsNone(self.claim())
        self.repo.control("project", "authorize")
        return w

    def claim(self):
        return self.repo.claim("project", "worker", {"delegate", "external_action", "verify"})

    def done(self, claim):
        ids = ("project", claim["task"], claim["attempt"])
        self.repo.report(*ids, "fixture-receipt")
        self.repo.verify(*ids, lambda *args: ({"reviewed": "test-record"}, "pass"))

    def test_atomic_claim_and_duplicate_create(self):
        w = self.open([task("a")])
        self.repo.create(w)
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            claims = list(pool.map(lambda _: self.claim(), range(12)))
        self.assertEqual(sum(x is not None for x in claims), 1)

    def test_unknown_external_and_restart(self):
        w = self.open(
            [
                task(
                    "send",
                    operation="external_action",
                    action={"tool": "notify", "target": "fixture-inbox", "arguments_sha256": "a" * 64},
                    attempts=2,
                ),
                task("later", needs=["send"]),
            ]
        )
        self.assertIsNone(self.claim())
        digest = self.repo.approval_digest(w, w.by_id["send"])
        with self.assertRaises(ValueError):
            self.repo.approve("project", "send", "wrong", "host-confirm", self.now + 3600)
        self.repo.approve("project", "send", digest, "host-confirm", self.now + 3600)
        c = self.claim()
        self.now += 601
        self.repo = Repository(self.path, lambda: self.now)
        state = self.repo.recover("project")
        self.assertEqual(state["tasks"]["send"]["state"], "RECOVERY_REQUIRED")
        self.assertIsNone(self.claim())
        self.repo.reconcile("project", "send", c["attempt"], "observed", "provider-receipt")
        self.repo.verify(
            "project", "send", c["attempt"], lambda *args: ({"reviewed": "receipt-inspection"}, "pass")
        )
        self.assertEqual(self.claim()["task"], "later")
        self.assertEqual(len(self.repo.last_checkpoint("project")["snapshot"]["attempts"]), 1)

    def test_verified_only_and_failure_barrier(self):
        self.open([task("a"), task("b", needs=["a"]), task("c", optional=["a"])])
        c = self.claim()
        ids = ("project", "a", c["attempt"])
        with self.assertRaises(ValueError):
            self.repo.verify(*ids, lambda *args: ({}, "pass"))
        self.repo.report(*ids, "untrusted-success-claim")
        with self.assertRaises(ValueError):
            self.repo.verify(*ids, lambda *args: ({}, "pass"))
        self.repo.fail(*ids, "verification_failure", "missing artifact")
        rows = self.repo.inspect("project")["tasks"]
        self.assertEqual(rows["b"]["state"], "BLOCKED")
        self.assertEqual(self.claim()["task"], "c")

    def test_retry_backoff_and_cancellation(self):
        self.open([task("a", attempts=2), task("b", needs=["a"])])
        c = self.claim()
        self.repo.fail("project", "a", c["attempt"], "network", "disconnected")
        self.assertIsNone(self.claim())
        self.now += 3
        d = self.claim()
        self.assertEqual(d["idempotency_key"], c["idempotency_key"])
        with self.assertRaises(ValueError):
            self.repo.report("project", "a", c["attempt"], "old-worker")
        self.repo.control("project", "cancel")
        self.assertIsNone(self.claim())
        self.assertEqual(self.repo.inspect("project")["tasks"]["b"]["state"], "CANCELLED")
        with self.assertRaises(ValueError):
            self.repo.report("project", "a", d["attempt"], "late-result")

    def test_global_resource_budget(self):
        self.repo.policy({"slots": 2, "repo": 1}, {"calls": 1})
        self.open(
            [
                task("a", resources={"repo": 1}, costs={"calls": 1}),
                task("b", resources={"repo": 1}, costs={"calls": 1}),
            ],
            capacities={"slots": 2, "repo": 1},
            budgets={"calls": 2},
        )
        c = self.claim()
        self.assertIsNone(self.claim())
        self.done(c)
        self.assertIsNone(self.claim())

    def test_crash_restore_and_transaction_rollback(self):
        self.open([task("a"), task("b", needs=["a"])])
        self.done(self.claim())
        with self.assertRaises(RuntimeError), self.repo.tx() as db:
            db.execute("UPDATE task SET state='FAILED'")
            raise RuntimeError()
        backup = self.path.with_suffix(".backup")
        self.repo.backup(backup)
        r = Repository(backup, lambda: self.now)
        self.assertEqual(r.recover("project")["tasks"]["a"]["state"], "SUCCEEDED")
        self.assertEqual(r.claim("project", "other", {"delegate"})["task"], "b")

    def test_pause_permanent_denial(self):
        self.open([task("a", attempts=5)])
        self.repo.control("project", "pause")
        self.assertIsNone(self.claim())
        self.repo.control("project", "resume")
        c = self.claim()
        self.repo.fail("project", "a", c["attempt"], "permission_denied", "host-policy")
        self.now += 1000
        self.assertIsNone(self.claim())
