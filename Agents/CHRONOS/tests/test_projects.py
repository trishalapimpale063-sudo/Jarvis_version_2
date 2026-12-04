import dataclasses
import sqlite3
import tempfile
import unittest
from pathlib import Path

from chronos.planning import RECIPES, delegation, propose
from chronos.productivity import (
    Reminder,
    briefing,
    calendar_proposal,
    claim_reminder,
    deliver_to_inbox,
    forget,
    inbox,
    recall,
    remember,
    reminder_control,
    reminders,
    save_reminder,
    settle_reminder,
)
from chronos.projects import dashboard, record_timing, revise
from chronos.repository import Repository
from chronos.workflow import Workflow, fingerprint, stamp
from tests.test_scheduling import START, task, workflow


class Projects(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.db = Path(tmp.name) / "db"
        self.now = stamp(START).timestamp()
        self.r = Repository(self.db, lambda: self.now)

    def test_templates_and_recursion(self):
        for name in RECIPES:
            w = propose("Prepare the requested scope", "demo", name)
            self.assertEqual(len(w.order()), len(w.tasks))
            self.assertTrue(all(x["acceptance"] for x in delegation(w)))
        with self.assertRaises(ValueError):
            delegation(w, ("chronos",))
        self.assertIn("forge", {t.specialist for t in propose("Build a website", "demo").tasks})

    def test_changes_reports_and_telemetry(self):
        w = workflow([task("a", weight=2)])
        self.r.create(w)
        self.r.control(w.id, "authorize")
        c = self.r.claim(w.id, "worker", {"delegate"})
        self.r.report(w.id, "a", c["attempt"], "artifact-1")
        self.r.verify(w.id, "a", c["attempt"], lambda *args: ({"reviewed": "test-1"}, "pass"))
        self.r.control(w.id, "pause")
        raw = w.document() | {"version": 2}
        raw["tasks"].append(task("b", needs=["a"], weight=1))
        new = Workflow.parse(raw)
        revise(self.r, new, "approved additional deliverable", fingerprint(new.document()))
        record_timing(self.r, w.id, "trace", "model", START, "2026-12-01T09:00:03Z", {"tokens": 17})
        d = dashboard(self.r, w.id)
        self.assertEqual(d["verified_percent"], 66.67)
        self.assertEqual(d["reported_usage"], {"tokens": 17})
        self.assertEqual(d["measured_stage_seconds"], {"model": 3})
        self.assertEqual(d["verified_tasks"], ["a"])

    def test_persistent_reminder_and_receipt(self):
        r = Reminder("study", "Study break", START, "UTC", "daily")
        with self.assertRaises(ValueError):
            save_reminder(self.r, "me", r, consent=False)
        save_reminder(self.r, "me", r, consent=True)
        repo = Repository(self.db, lambda: self.now)
        a = claim_reminder(repo, "me")
        self.assertIsNone(claim_reminder(self.r, "me"))
        settle_reminder(
            repo, "me", "study", a["attempt"]["id"], "verified_delivered", "fixture-inbox-record"
        )
        info = reminders(repo, "me")[0]
        self.assertEqual(info["due_utc"], "2026-12-02T09:00:00+00:00")
        self.assertEqual(info["last_attempt"]["evidence"], "fixture-inbox-record")

    def test_memory_and_calendar_scope(self):
        remember(self.r, "me", "work", "mornings", "user", 1, consent=True)
        self.assertFalse(recall(self.r, "other"))
        self.assertEqual(recall(self.r, "me")[0]["version"], 1)
        remember(self.r, "me", "work", "evenings", "user", 1, consent=True, expected_version=1)
        forget(self.r, "me", "work")
        self.assertFalse(recall(self.r, "me"))

        class Calendar:
            def list_events(self, *args):
                return [{"start": START, "finish": "2026-12-01T09:30:00Z"}]

        with self.assertRaises(ValueError):
            calendar_proposal(Calendar(), "x", START, "2026-12-01T10:00:00Z", approved_ids=set())
        self.assertEqual(
            len(
                calendar_proposal(Calendar(), "x", START, "2026-12-01T10:00:00Z", approved_ids={"x"})[
                    "conflicts"
                ]
            ),
            1,
        )

    def test_edit_preserves_delivery_cursor_pause_and_snooze(self):
        item = Reminder("r", "Review", START, "UTC", "daily")
        save_reminder(self.r, "me", item, consent=True)
        claimed = claim_reminder(self.r, "me")
        edited = dataclasses.replace(item, title="Review notes")
        with self.assertRaises(ValueError):
            save_reminder(self.r, "me", edited, consent=True, replace=True)
        settle_reminder(self.r, "me", "r", claimed["attempt"]["id"], "verified_delivered", "receipt")
        save_reminder(self.r, "me", edited, consent=True, replace=True)
        self.assertIsNone(claim_reminder(self.r, "me"))
        until = "2026-12-03T11:15:00Z"
        reminder_control(self.r, "me", "r", "snooze", until)
        reminder_control(self.r, "me", "r", "pause")
        save_reminder(self.r, "me", item, consent=True, replace=True)
        stored = reminders(Repository(self.db), "me")[0]
        self.assertEqual((stored["status"], stored["due_utc"]), ("PAUSED", stamp(until).isoformat()))
        self.assertEqual(stored["last_attempt"]["evidence"], "receipt")
        with self.assertRaises(ValueError):
            save_reminder(self.r, "other", item, consent=True, replace=True, create_if_missing=False)

    def test_briefings_use_finished_work_in_the_selected_period(self):
        w = workflow([task("first"), task("second", needs=["first"]), task("third", needs=["second"])])
        self.r.create(w)
        self.r.control(w.id, "authorize")
        claim = self.r.claim(w.id, "worker", {"delegate"})
        self.r.report(w.id, "first", claim["attempt"], "receipt")
        self.r.verify(w.id, "first", claim["attempt"], lambda *args: ({"reviewed": "check"}, "pass"))
        record_timing(self.r, w.id, "trace", "tool", START, START, {"calls": 1})
        self.now += 2 * 86400
        self.assertEqual(briefing(self.r, w.id)["ready_priorities"], ["second"])
        claim = self.r.claim(w.id, "worker", {"delegate"})
        self.r.fail(w.id, "second", claim["attempt"], "tool_failure", "error-record")
        daily, weekly = (briefing(self.r, w.id, period) for period in ("daily", "weekly"))
        self.assertFalse(daily["recently_verified"])
        self.assertFalse(daily["recent_reported_usage"])
        self.assertEqual(weekly["recently_verified"][0]["task"], "first")
        self.assertEqual(weekly["recent_reported_usage"], {"calls": 1})
        self.assertEqual(daily["recent_failed_attempts"][0]["failure"]["reference"], "error-record")
        self.assertEqual(daily["blocked_by"], {"third": ["second"]})

    def test_local_inbox_delivery_rolls_back_then_survives_restart(self):
        local = Reminder("review", "Review notes", START, "UTC", recurrence="daily")
        remote = dataclasses.replace(local, id="another", destination="host_notifier")
        for scope, item in (("club", remote), ("club", local), ("other", local)):
            save_reminder(self.r, scope, item, consent=True)
        with self.r.tx() as db:
            db.execute(
                "CREATE TRIGGER fail_delivery BEFORE UPDATE OF last ON reminder "
                "WHEN OLD.state='IN_FLIGHT' BEGIN SELECT RAISE(ABORT,'fixture interruption'); END"
            )
        with self.assertRaises(sqlite3.IntegrityError):
            deliver_to_inbox(self.r, "club")
        self.assertFalse(inbox(self.r, "club"))
        self.assertTrue(all(r["status"] == "SCHEDULED" for r in reminders(self.r, "club")))
        with self.r.tx() as db:
            db.execute("DROP TRIGGER fail_delivery")
        delivery = deliver_to_inbox(self.r, "club")
        reopened = Repository(self.db, lambda: self.now)
        self.assertIsNone(deliver_to_inbox(reopened, "club"))
        self.assertEqual([row["receipt"] for row in inbox(reopened, "club")], [delivery["receipt"]])
        self.assertEqual(reminders(reopened, "club")[0]["id"], "another")
        self.assertFalse(inbox(reopened, "other"))
        self.now += 86400
        next_day = deliver_to_inbox(reopened, "club")
        self.assertNotEqual(next_day["receipt"], delivery["receipt"])
