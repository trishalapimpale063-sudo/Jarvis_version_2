"""Explicitly scoped local reminders, briefings, calendar proposals and optional memory."""

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import uuid4

from .database import dump
from .projects import project_report
from .repository import spec
from .scheduling import (
    accumulate,
    available_intervals,
    conflicts,
    downstream,
    next_occurrence,
    priority,
    zone,
)
from .workflow import fingerprint, identifier, integer, require, stamp, string


@dataclass(frozen=True)
class Reminder:
    id: str
    title: str
    scheduled: str
    timezone: str
    recurrence: str = "once"
    description: str = ""
    destination: str = "local_inbox"
    source: str = "user"
    kind: str = "follow_up"

    def validate(self):
        identifier(self.id)
        string(self.title, "reminder title", 240)
        require(
            type(self.description) is str and len(self.description) <= 2000,
            "Invalid reminder description.",
        )
        if self.description:
            string(self.description, "reminder description")
        string(self.source, "creation source", 240)
        identifier(self.destination)
        require(
            self.kind
            in {"follow_up", "milestone", "deadline", "study", "daily_briefing", "weekly_briefing"},
            "Invalid reminder category.",
        )
        require(self.recurrence in {"once", "daily", "weekly"}, "Invalid recurrence.")
        zone(self.timezone)
        return stamp(self.scheduled).timestamp()


def save_reminder(repo, scope, item, *, consent, replace=False, create_if_missing=True):
    identifier(scope)
    require(consent is True, "Explicit reminder intent required.")
    due = item.validate()
    payload = dump(asdict(item))
    with repo.tx() as db:
        old = db.execute("SELECT * FROM reminder WHERE scope=? AND id=?", (scope, item.id)).fetchone()
        if old and old["payload"] == payload:
            return item.id
        if old:
            require(replace and old["state"] in {"SCHEDULED", "PAUSED"}, "Reminder cannot be edited.")
            previous = json.loads(old["payload"])
            if all(
                previous[key] == getattr(item, key) for key in ("scheduled", "timezone", "recurrence")
            ):
                due = old["due"]
            elif old["last"]:
                last = json.loads(old["last"])
                if last.get("disposition") == "verified_delivered":
                    after = datetime.fromtimestamp(last.get("settled_at", last["at"]), UTC).isoformat()
                    nxt = next_occurrence(item.scheduled, item.timezone, item.recurrence, after)
                    require(nxt is not None, "The revised schedule precedes a verified delivery.")
                    due = stamp(nxt).timestamp()
            db.execute(
                "UPDATE reminder SET payload=?,due=? WHERE scope=? AND id=?",
                (payload, due, scope, item.id),
            )
        else:
            require(create_if_missing, "No existing reminder to edit.")
            db.execute(
                "INSERT INTO reminder VALUES(?,?,?,?,'SCHEDULED',NULL)", (scope, item.id, payload, due)
            )
        return item.id


def reminders(repo, scope):
    with repo.tx(False) as db:
        return _reminders(db, scope)


def _reminders(db, scope):
    return [
        json.loads(r["payload"])
        | {
            "due_utc": datetime.fromtimestamp(r["due"], UTC).isoformat(),
            "status": r["state"],
            "last_attempt": json.loads(r["last"]) if r["last"] else None,
        }
        for r in db.execute("SELECT * FROM reminder WHERE scope=? ORDER BY due,id", (scope,))
    ]


def reminder_control(repo, scope, k, action, until=None):
    with repo.tx() as db:
        row = db.execute("SELECT * FROM reminder WHERE scope=? AND id=?", (scope, k)).fetchone()
        require(row and row["state"] in {"SCHEDULED", "PAUSED"}, "No editable reminder.")
        if action == "snooze":
            due = stamp(until).timestamp()
            require(due > max(repo.clock(), row["due"]), "Snooze must move the due time later.")
            db.execute(
                "UPDATE reminder SET due=?,state='SCHEDULED' WHERE scope=? AND id=?", (due, scope, k)
            )
        else:
            require(action in ("pause", "resume", "cancel"), "Unknown reminder action.")
            dest = {"pause": "PAUSED", "resume": "SCHEDULED", "cancel": "CANCELLED"}[action]
            db.execute("UPDATE reminder SET state=? WHERE scope=? AND id=?", (dest, scope, k))


def claim_reminder(repo, scope):
    """Claim one overdue occurrence. An unacknowledged claim survives restart."""
    with repo.tx() as db:
        return _claim_due(db, scope, repo.clock())


def _claim_due(db, scope, now, *, local_only=False):
    query = "SELECT * FROM reminder WHERE scope=? AND state='SCHEDULED' AND due<=?"
    if local_only:
        query += " AND json_extract(payload,'$.destination')='local_inbox'"
    r = db.execute(query + " ORDER BY due,id LIMIT 1", (scope, now)).fetchone()
    if not r:
        return None
    item = json.loads(r["payload"])
    attempt = {"id": uuid4().hex, "occurrence": fingerprint([scope, r["id"], r["due"]]), "at": now}
    db.execute(
        "UPDATE reminder SET state='IN_FLIGHT',last=? WHERE scope=? AND id=?",
        (dump(attempt), scope, r["id"]),
    )
    return {"reminder": item, "attempt": attempt}


def settle_reminder(repo, scope, k, attempt, disposition, reference):
    """Trusted notification mechanism supplies a receipt or confirmed non-delivery."""
    string(reference, "notification evidence", 240)
    with repo.tx() as db:
        _settle(db, scope, k, attempt, disposition, reference, repo.clock())


def _settle(db, scope, k, attempt, disposition, reference, now):
    row = db.execute("SELECT * FROM reminder WHERE scope=? AND id=?", (scope, k)).fetchone()
    require(row and row["state"] == "IN_FLIGHT", "No pending delivery.")
    last = json.loads(row["last"])
    require(last["id"] == attempt, "Stale notification attempt.")
    require(
        disposition in {"verified_delivered", "confirmed_absent", "abandon"}, "Reconciliation required."
    )
    item = json.loads(row["payload"])
    due = row["due"]
    if disposition == "verified_delivered":
        after = datetime.fromtimestamp(max(now, due), UTC).isoformat()
        nxt = next_occurrence(item["scheduled"], item["timezone"], item["recurrence"], after)
        state = "SCHEDULED" if nxt else "DELIVERED"
        if nxt:
            due = stamp(nxt).timestamp()
    else:
        state = "PAUSED" if disposition == "confirmed_absent" else "CANCELLED"
    last.update(disposition=disposition, evidence=reference, settled_at=now)
    db.execute(
        "UPDATE reminder SET state=?,due=?,last=? WHERE scope=? AND id=?",
        (state, due, dump(last), scope, k),
    )


def deliver_to_inbox(repo, scope):
    """Deliver one due local reminder and advance its schedule in the same transaction."""
    identifier(scope)
    with repo.tx() as db:
        now = repo.clock()
        claim = _claim_due(db, scope, now, local_only=True)
        if not claim:
            return None
        item, attempt = claim["reminder"], claim["attempt"]
        occurrence = attempt["occurrence"]
        db.execute(
            "INSERT INTO inbox(scope,occurrence,reminder,title,description,delivered_at) VALUES(?,?,?,?,?,?) "
            "ON CONFLICT(occurrence) DO NOTHING",
            (scope, occurrence, item["id"], item["title"], item["description"], now),
        )
        receipt = "inbox:" + occurrence
        _settle(db, scope, item["id"], attempt["id"], "verified_delivered", receipt, now)
        db.execute(
            "DELETE FROM inbox WHERE scope=? AND seq < (SELECT seq FROM inbox WHERE scope=? "
            "ORDER BY seq DESC LIMIT 1 OFFSET 249)",
            (scope, scope),
        )
        return {"reminder_id": item["id"], "destination": "local_inbox", "receipt": receipt}


def inbox(repo, scope):
    with repo.tx(False) as db:
        return [
            {
                "receipt": "inbox:" + row["occurrence"],
                "reminder_id": row["reminder"],
                "title": row["title"],
                "description": row["description"],
                "delivered_at": datetime.fromtimestamp(row["delivered_at"], UTC).isoformat(),
            }
            for row in db.execute("SELECT * FROM inbox WHERE scope=? ORDER BY seq DESC", (scope,))
        ]


def briefing(repo, p, period="daily"):
    require(period in ("daily", "weekly"), "Choose daily or weekly.")
    now = datetime.fromtimestamp(repo.clock(), UTC)
    span = timedelta(days=1 if period == "daily" else 7)
    since, end = now - span, now + span
    with repo.tx(False) as db:
        w, phase = spec(db, p)
        report = project_report(db, w, phase)
        scoped_reminders = _reminders(db, p)
        usage = {}
        for row in db.execute(
            "SELECT units FROM timing WHERE project=? AND finish>? AND finish<=?",
            (p, since.timestamp(), now.timestamp()),
        ):
            accumulate(usage, json.loads(row["units"]))
    _, descendants = downstream(w)
    ready = [t for t in w.tasks if phase == "ACTIVE" and report["tasks"][t.id] == "READY"]
    ready.sort(key=lambda t: priority(t, w, now, len(descendants[t.id])))
    return {
        "project": p,
        "period": period,
        "as_of": now.isoformat(),
        "since": since.isoformat(),
        "through": end.isoformat(),
        "phase": report["phase"],
        "counts": report["counts"],
        "reminders": [
            r for r in scoped_reminders if r["status"] == "SCHEDULED" and stamp(r["due_utc"]) < end
        ],
        "deadlines": [
            {"task": t.id, "due": t.deadline, "overdue": stamp(t.deadline) < now}
            for t in w.tasks
            if t.deadline
            and stamp(t.deadline) < end
            and report["tasks"][t.id] not in {"SUCCEEDED", "SKIPPED", "CANCELLED"}
        ],
        "pending_confirmations": [k for k, s in report["tasks"].items() if s == "WAITING_APPROVAL"],
        "milestones": report["milestones"],
        "recently_verified": [
            r for r in report["verified_deliverables"] if since < stamp(r["verified_at"]) <= now
        ],
        "recent_failed_attempts": [
            r for r in report["failed_attempts"] if since < stamp(r["finished"]) <= now
        ],
        "recent_reported_usage": usage,
        "blocked_by": report["blocked_by"],
        "ready_priorities": [t.id for t in ready],
        "waiting_estimated_minutes": sum(
            t.minutes
            for t in w.tasks
            if report["tasks"][t.id] in {"READY", "WAITING_APPROVAL", "WAITING_DEPENDENCY"}
        ),
        "recommendations": report["recommendations"],
    }


class CalendarReader(Protocol):
    def list_events(self, calendar_id: str, start: str, finish: str) -> list[dict]: ...


class LocalCalendar:
    """Read-only adapter over host-approved calendar snapshots."""

    def __init__(self, calendars):
        import copy

        self._calendars = copy.deepcopy(calendars)

    def list_events(self, calendar_id, start, finish):
        require(calendar_id in self._calendars, "Unknown local calendar.")
        return [dict(row) for row in conflicts(start, finish, self._calendars[calendar_id])]


def calendar_availability(provider: CalendarReader, calendar_id, start, finish, *, approved_ids):
    require(calendar_id in approved_ids, "Calendar scope denied.")
    left, right = stamp(start), stamp(finish)
    require(left < right, "Invalid availability interval.")
    events = provider.list_events(calendar_id, start, finish)
    free = available_intervals([(left, right)], events)
    return {
        "calendar_id": calendar_id,
        "start": left.isoformat(),
        "finish": right.isoformat(),
        "available_windows": [[a.isoformat(), b.isoformat()] for a, b in free],
    }


def calendar_proposal(provider: CalendarReader, calendar_id, start, finish, *, approved_ids):
    require(calendar_id in approved_ids, "Calendar scope denied.")
    require(stamp(start) < stamp(finish), "Invalid interval.")
    events = provider.list_events(calendar_id, start, finish)
    require(isinstance(events, list) and len(events) <= 1000, "Invalid event response.")
    return {
        "kind": "event_proposal",
        "start": start,
        "finish": finish,
        "conflicts": conflicts(start, finish, events),
    }


def remember(repo, scope, k, value, source, ttl_days, *, consent, expected_version=0):
    require(consent is True, "Explicit retention consent required.")
    identifier(scope)
    identifier(k)
    string(value, "memory value")
    string(source, "memory provenance", 240)
    integer(ttl_days, 1, 365, "retention days")
    with repo.tx() as db:
        db.execute("DELETE FROM memory WHERE scope=? AND id=? AND expires<=?", (scope, k, repo.clock()))
        prior = db.execute("SELECT version FROM memory WHERE scope=? AND id=?", (scope, k)).fetchone()
        version = prior[0] if prior else 0
        require(version == expected_version, "Memory revision conflict.")
        db.execute(
            "INSERT OR REPLACE INTO memory VALUES(?,?,?,?,?,?)",
            (scope, k, version + 1, value, source, repo.clock() + ttl_days * 86400),
        )
        return version + 1


def recall(repo, scope):
    with repo.tx(False) as db:
        return [
            dict(r)
            for r in db.execute(
                "SELECT * FROM memory WHERE scope=? AND expires>? ORDER BY id", (scope, repo.clock())
            )
        ]


def forget(repo, scope, k):
    with repo.tx() as db:
        db.execute("DELETE FROM memory WHERE scope=? AND id=?", (scope, k))
