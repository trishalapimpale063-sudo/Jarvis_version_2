"""Trusted host API for a standalone reference queue. No operation dispatches a worker."""

from __future__ import annotations

import json
import math
from datetime import UTC, datetime
from uuid import uuid4

from .database import Database, dump
from .scheduling import accumulate, downstream, fits, priority
from .workflow import (
    EFFECTFUL,
    Workflow,
    fingerprint,
    identifier,
    integer,
    require,
    stamp,
    string,
    units,
)

END = {"SUCCEEDED", "FAILED", "CANCELLED", "SKIPPED", "BLOCKED"}
WAIT = {"WAITING_DEPENDENCY", "WAITING_APPROVAL", "READY"}
ACTIVE = ("RUNNING", "VERIFYING", "RECOVERY_REQUIRED")
TRANSITIONS = {
    **{s: WAIT | {"RUNNING", "BLOCKED", "SKIPPED", "CANCELLED", "FAILED"} for s in WAIT},
    "RUNNING": {"VERIFYING", "FAILED", "READY", "RECOVERY_REQUIRED", "CANCELLED"},
    "VERIFYING": {"SUCCEEDED", "FAILED", "RECOVERY_REQUIRED", "CANCELLED"},
    "RECOVERY_REQUIRED": {"VERIFYING", "READY", "FAILED", "CANCELLED"},
}
TRANSIENT = {"rate_limit", "network", "model_unavailable", "tool_timeout"}
FAILURES = TRANSIENT | {
    "permission_denied",
    "invalid_input",
    "tool_failure",
    "verification_failure",
    "deadline",
    "uncertain_outcome",
    "resources",
}


def spec(db, p):
    row = db.execute(
        "SELECT r.spec,p.phase FROM project p JOIN revision r ON p.id=r.project AND p.revision=r.version WHERE p.id=?",
        (p,),
    ).fetchone()
    require(row is not None, "Unknown project.")
    return Workflow.parse(json.loads(row["spec"])), row["phase"]


def states(db, p):
    return {r["id"]: dict(r) for r in db.execute("SELECT * FROM task WHERE project=?", (p,))}


def totals(db, query, args=()):
    out = {}
    for row in db.execute(query, args):
        accumulate(out, json.loads(row[0]))
    return out


def snapshot(db, p):
    w, phase = spec(db, p)
    rows = states(db, p)
    spent = totals(db, "SELECT costs FROM attempt WHERE project=?", (p,))
    return {
        "project": p,
        "revision": w.version,
        "phase": phase,
        "tasks": rows,
        "pending_dependencies": {
            t.id: [k for k in t.predecessors if rows[k]["state"] not in END]
            for t in w.tasks
            if rows[t.id]["state"] not in END
        },
        "remaining_project_budget": {k: v - spent.get(k, 0) for k, v in w.budgets.items()},
        "approvals": [dict(r) for r in db.execute("SELECT * FROM approval WHERE project=?", (p,))],
        "spent_or_reserved": spent,
        "attempts": [
            dict(r)
            for r in db.execute(
                "SELECT a.id,a.task,a.revision,a.started,a.expires,a.ended,a.state,a.token,a.receipt,a.evidence,"
                "d.reserved_at AS dispatch_reserved_at FROM attempt a LEFT JOIN dispatch d ON d.attempt=a.id "
                "WHERE a.project=? ORDER BY a.started,a.id",
                (p,),
            )
        ],
    }


class Repository(Database):
    def resource_floor(self, kind, name, demand, costs):
        """Set trusted minimum reservations for an operation, specialist or native tool."""
        require(kind in {"operation", "specialist", "tool"}, "Invalid resource profile kind.")
        identifier(name)
        units(demand, "minimum resources")
        units(costs, "minimum costs")
        with self.tx() as db:
            db.execute(
                "INSERT OR REPLACE INTO resource_floor VALUES(?,?,?,?)",
                (kind, name, dump(demand), dump(costs)),
            )
            self.event(
                db,
                None,
                None,
                "resource_floor_changed",
                profile=kind,
                name=name,
                demand=demand,
                costs=costs,
            )

    def policy(self, capacities, budgets):
        """Trusted operator sets workspace-wide concurrent capacity and lifetime attempt budgets."""
        units(capacities, "capacity")
        integer(capacities.get("slots"), 1, 128, "slots")
        units(budgets, "budgets")
        with self.tx() as db:
            db.execute(
                "UPDATE policy SET caps=?,budgets=? WHERE id=1", (dump(capacities), dump(budgets))
            )
            self.event(db, None, None, "policy_changed", caps=capacities, budgets=budgets)

    def create(self, workflow):
        w = Workflow.parse(workflow.document())
        require(w.version == 1, "New projects start at revision 1.")
        doc = dump(w.document())
        with self.tx() as db:
            existing = db.execute(
                "SELECT spec FROM revision WHERE project=? AND version=1", (w.id,)
            ).fetchone()
            if existing:
                require(existing[0] == doc, "Conflicting project ID.")
                return w.id
            db.execute("INSERT INTO project VALUES(?,1,'PROPOSED')", (w.id,))
            db.execute("INSERT INTO revision VALUES(?,1,?,'initial',?)", (w.id, doc, self.clock()))
            for t in w.tasks:
                db.execute(
                    "INSERT INTO task(project,id,state) VALUES(?,?,'WAITING_DEPENDENCY')", (w.id, t.id)
                )
                self.event(db, w.id, t.id, "task_created", specialist=t.specialist)
            return w.id

    def control(self, p, action):
        with self.tx() as db:
            w, phase = spec(db, p)
            permitted = {
                "authorize": ("PROPOSED", "ACTIVE"),
                "pause": ("ACTIVE", "PAUSED"),
                "resume": ("PAUSED", "ACTIVE"),
            }
            if action == "cancel":
                require(phase != "CLOSED", "Closed project.")
                db.execute("UPDATE project SET phase='CANCELLED' WHERE id=?", (p,))
                for k, r in states(db, p).items():
                    if r["state"] in ("RUNNING", "VERIFYING"):
                        self._uncertain(db, p, k, r["active"], "cancelled in flight")
                    elif r["state"] in WAIT:
                        self._move(db, p, k, "CANCELLED")
            elif action == "close":
                rows = states(db, p)
                require(
                    phase == "ACTIVE"
                    and all(r["state"] in {"SUCCEEDED", "SKIPPED"} for r in rows.values()),
                    "Unfinished project.",
                )
                require(
                    all(
                        rows[k]["state"] == "SUCCEEDED"
                        for group in w.milestones.values()
                        for k in group
                    ),
                    "Outstanding milestone evidence.",
                )
                verified = set()
                for r in db.execute(
                    "SELECT evidence FROM attempt WHERE project=? AND state='SUCCEEDED'", (p,)
                ):
                    verified.update(json.loads(r[0]))
                require(
                    set(w.completion_criteria) <= verified, "Outstanding project acceptance criteria."
                )
                db.execute("UPDATE project SET phase='CLOSED' WHERE id=?", (p,))
            else:
                require(
                    action in permitted and permitted[action][0] == phase, "Invalid project transition."
                )
                db.execute("UPDATE project SET phase=? WHERE id=?", (permitted[action][1], p))
            self.event(db, p, None, "project_" + action, revision=w.version)
            if action in ("authorize", "resume"):
                self._refresh(db, w)

    def _move(self, db, p, k, dest, **detail):
        old = db.execute("SELECT state FROM task WHERE project=? AND id=?", (p, k)).fetchone()[0]
        if old != dest:
            require(dest in TRANSITIONS.get(old, set()), f"Invalid transition {old} to {dest}.")
            db.execute("UPDATE task SET state=? WHERE project=? AND id=?", (dest, p, k))
            self.event(db, p, k, "state_changed", previous=old, state=dest, **detail)

    @staticmethod
    def approval_digest(w, t):
        return fingerprint([w.id, w.version, t.id, w.document()])

    def approve(self, p, k, digest, reference, expires):
        string(reference, "authorization reference", 240)
        require(
            type(expires) in (int, float) and math.isfinite(expires), "Supply a finite approval expiry."
        )
        with self.tx() as db:
            w, phase = spec(db, p)
            require(phase == "ACTIVE" and k in w.by_id, "Project must be authorized.")
            require(
                w.by_id[k].operation not in EFFECTFUL or w.by_id[k].action,
                "Bind the exact tool, target and arguments before approval.",
            )
            require(
                self.clock() < expires and digest == self.approval_digest(w, w.by_id[k]),
                "Stale or mismatched approval.",
            )
            require(states(db, p)[k]["state"] in WAIT, "Task already started.")
            db.execute(
                "INSERT OR REPLACE INTO approval VALUES(?,?,?,?,?)", (p, k, digest, expires, reference)
            )
            self.event(db, p, k, "approved", reference=reference)
            self._refresh(db, w)

    def _refresh(self, db, w):
        rows = states(db, w.id)
        by_id = w.by_id
        now = self.clock()
        approvals = {
            r["task"]
            for r in db.execute("SELECT task FROM approval WHERE project=? AND expires>?", (w.id, now))
        }
        for k in w.order():
            t, r = by_id[k], rows[k]
            if r["state"] not in WAIT:
                continue
            if t.deadline and stamp(t.deadline).timestamp() <= now:
                dest = "FAILED"
            elif any(rows[p]["state"] in END - {"SUCCEEDED"} for p in t.needs):
                dest = "BLOCKED"
            elif any(rows[p]["state"] not in END for p in t.predecessors):
                dest = "WAITING_DEPENDENCY"
            elif t.when and (
                rows[t.when["task"]]["state"] != "SUCCEEDED"
                or rows[t.when["task"]]["outcome"] != t.when["equals"]
            ):
                dest = "SKIPPED"
            elif (t.operation in EFFECTFUL or t.operation == "approval") and k not in approvals:
                dest = "WAITING_APPROVAL"
            else:
                dest = "READY"
            self._move(db, w.id, k, dest)
            r["state"] = dest

    def claim(self, p, worker, permissions):
        identifier(worker)
        with self.tx() as db:
            w, phase = spec(db, p)
            if phase != "ACTIVE":
                return None
            self._expire(db, w)
            self._refresh(db, w)
            caps, budgets = map(json.loads, db.execute("SELECT caps,budgets FROM policy").fetchone())
            active = " WHERE state IN ('RUNNING','VERIFYING','RECOVERY_REQUIRED')"
            used = totals(db, "SELECT demand FROM attempt" + active)
            local = totals(db, "SELECT demand FROM attempt" + active + " AND project=?", (p,))
            spent = totals(db, "SELECT costs FROM attempt")
            project_spent = totals(db, "SELECT costs FROM attempt WHERE project=?", (p,))
            now = self.clock()
            instant = datetime.fromtimestamp(now, UTC)
            windows = [(stamp(a), stamp(b)) for a, b in w.windows]
            rows = states(db, p)
            _, desc = downstream(w)
            profiles = {
                (r["kind"], r["name"]): (json.loads(r["demand"]), json.loads(r["costs"]))
                for r in db.execute("SELECT * FROM resource_floor")
            }
            for t in sorted(w.tasks, key=lambda t: priority(t, w, instant, len(desc[t.id]))):
                r = rows[t.id]
                if r["state"] != "READY" or r["due"] > now or not t.grants <= set(permissions):
                    continue
                if t.earliest and stamp(t.earliest) > instant:
                    continue
                if windows and not any(
                    a <= instant and now + t.minutes * 60 <= b.timestamp() for a, b in windows
                ):
                    continue
                demand, costs = t.demand, t.costs.copy()
                for selector in (
                    ("operation", t.operation),
                    ("specialist", t.specialist),
                    ("tool", t.action.get("tool")),
                ):
                    if selector in profiles:
                        for reserved, floor in zip((demand, costs), profiles[selector], strict=True):
                            for unit, amount in floor.items():
                                reserved[unit] = max(amount, reserved.get(unit, 0))
                if not (
                    fits(demand, used, caps)
                    and fits(demand, local, w.capacities)
                    and fits(costs, spent, budgets)
                    and fits(costs, project_spent, w.budgets)
                ):
                    continue
                attempt = uuid4().hex
                key = fingerprint(
                    [p, t.id]
                )  # stable across attempts, checked against immutable attempted spec
                end = min(
                    now + t.timeout_seconds,
                    stamp(t.deadline).timestamp() if t.deadline else float("inf"),
                )
                if windows:
                    end = min(end, next(b.timestamp() for a, b in windows if a <= instant < b))
                db.execute(
                    "INSERT INTO attempt VALUES(?,?,?,?,?,?,?,NULL,'RUNNING',?,?,?,NULL,NULL)",
                    (attempt, p, t.id, w.version, worker, now, end, key, dump(demand), dump(costs)),
                )
                self._move(db, p, t.id, "RUNNING", attempt=attempt)
                db.execute(
                    "UPDATE task SET active=?,tries=tries+1 WHERE project=? AND id=?",
                    (attempt, p, t.id),
                )
                return {
                    "project": p,
                    "task": t.id,
                    "attempt": attempt,
                    "idempotency_key": key,
                    "expires": end,
                    "operation": t.operation,
                    "action": t.action,
                    "specialist": t.specialist,
                    "inputs": t.inputs,
                    "expected_output": t.output,
                    "objective": t.objective or t.title,
                    "criteria": t.criteria,
                    "permissions": sorted(t.grants),
                    "resources": demand,
                    "reserved_budget": costs,
                }
        return None

    def _uncertain(self, db, p, k, attempt, why):
        db.execute("UPDATE attempt SET state='RECOVERY_REQUIRED' WHERE id=?", (attempt,))
        self._move(db, p, k, "RECOVERY_REQUIRED", reason=why)

    def _expire(self, db, w):
        for r in db.execute(
            "SELECT * FROM attempt WHERE project=? AND state IN ('RUNNING','VERIFYING') AND expires<=?",
            (w.id, self.clock()),
        ).fetchall():
            self._uncertain(db, w.id, r["task"], r["id"], "lease expired")

    def _attempt(self, db, p, k, attempt, allowed):
        w, phase = spec(db, p)
        require(k in w.by_id, "Unknown task.")
        r = db.execute(
            "SELECT * FROM attempt WHERE project=? AND task=? AND id=?", (p, k, attempt)
        ).fetchone()
        require(
            r is not None and r["state"] in allowed and states(db, p)[k]["active"] == attempt,
            "Stale attempt or invalid state.",
        )
        if r["state"] in {"RUNNING", "VERIFYING"}:
            require(
                r["expires"] > self.clock() and phase in ("ACTIVE", "PAUSED"),
                "Lease expired or project cancelled. Reconcile.",
            )
        return w, r

    def report(self, p, k, attempt, receipt, *, reporter=None):
        string(receipt, "result reference", 240)
        with self.tx() as db:
            w, r = self._attempt(db, p, k, attempt, {"RUNNING", "VERIFYING"})
            require(reporter in (None, w.by_id[k].specialist), "Unexpected specialist result.")
            require(r["receipt"] in (None, receipt), "Conflicting receipt.")
            db.execute("UPDATE attempt SET state='VERIFYING',receipt=? WHERE id=?", (receipt, attempt))
            self._move(db, p, k, "VERIFYING", reference=receipt)
            if reporter and r["state"] == "RUNNING":
                self.event(db, p, k, "peer_result", agent_id=reporter, attempt=attempt, receipt=receipt)

    def verify(self, p, k, attempt, verifier):
        """Host callback checks the referenced artifact outside the write transaction.
        Return one independent evidence reference per criterion and an optional branch outcome.
        Recheck the lease and receipt before committing."""
        with self.tx(False) as db:
            w, r = self._attempt(db, p, k, attempt, {"VERIFYING"})
            receipt = r["receipt"]
            criteria = w.by_id[k].criteria
        evidence, outcome = verifier(p, k, attempt, receipt, tuple(criteria))
        require(
            type(evidence) is dict and set(evidence) == set(criteria), "Missing acceptance evidence."
        )
        for ref in evidence.values():
            string(ref, "verified evidence reference", 240)
        string(outcome, "verified outcome", 128)
        with self.tx() as db:
            w, r = self._attempt(db, p, k, attempt, {"VERIFYING"})
            require(receipt == r["receipt"], "Receipt changed.")
            db.execute(
                "UPDATE attempt SET state='SUCCEEDED',ended=?,evidence=? WHERE id=?",
                (self.clock(), dump(evidence), attempt),
            )
            db.execute("UPDATE task SET outcome=? WHERE project=? AND id=?", (outcome, p, k))
            self._move(db, p, k, "SUCCEEDED", evidence=evidence, attempt=attempt)
            if spec(db, p)[1] == "ACTIVE":
                self._refresh(db, w)
            self._checkpoint(db, p)

    def _finish_failure(self, db, w, k, r, code, reference, retry):
        now = self.clock()
        db.execute(
            "UPDATE attempt SET state='FAILED',ended=?,evidence=? WHERE id=?",
            (now, dump({"reason": code, "reference": reference}), r["id"]),
        )
        tries = states(db, w.id)[k]["tries"]
        retry = retry and tries < w.by_id[k].attempts and spec(db, w.id)[1] in ("ACTIVE", "PAUSED")
        self._move(db, w.id, k, "READY" if retry else "FAILED", reason=code, reference=reference)
        db.execute("DELETE FROM approval WHERE project=? AND task=?", (w.id, k))
        db.execute(
            "UPDATE task SET due=? WHERE project=? AND id=?", (now + min(300, 2**tries), w.id, k)
        )

    def fail(self, p, k, attempt, code, reference):
        require(code in FAILURES, "Unknown failure class.")
        string(reference, "failure evidence", 240)
        with self.tx() as db:
            w, r = self._attempt(db, p, k, attempt, {"RUNNING", "VERIFYING"})
            if code == "uncertain_outcome" or w.by_id[k].operation in EFFECTFUL:
                self._uncertain(db, p, k, attempt, code)
                db.execute(
                    "UPDATE attempt SET evidence=? WHERE id=?",
                    (dump({"reason": code, "reference": reference}), attempt),
                )
                self.event(db, p, k, "failure_evidence", code=code, reference=reference)
            else:
                self._finish_failure(
                    db, w, k, r, code, reference, code in TRANSIENT and r["state"] == "RUNNING"
                )
            self._refresh(db, w)

    def recover(self, p):
        with self.tx() as db:
            w, phase = spec(db, p)
            self._expire(db, w)
            if phase == "ACTIVE":
                self._refresh(db, w)
            return snapshot(db, p)

    def reconcile(self, p, k, attempt, decision, reference):
        """Trusted operator records provider lookup or worker fencing evidence first."""
        string(reference, "reconciliation evidence", 240)
        with self.tx() as db:
            w, r = self._attempt(db, p, k, attempt, {"RECOVERY_REQUIRED"})
            phase = spec(db, p)[1]
            self.event(
                db, p, k, "reconciliation", decision=decision, reference=reference, attempt=attempt
            )
            if decision == "observed" and phase in {"ACTIVE", "PAUSED"}:
                db.execute(
                    "UPDATE attempt SET state='VERIFYING',receipt=?,expires=? WHERE id=?",
                    (reference, self.clock() + w.by_id[k].timeout_seconds, attempt),
                )
                self._move(db, p, k, "VERIFYING")
            elif decision in {"confirmed_absent", "abandon", "observed"}:
                original = json.loads(r["evidence"])["reason"] if r["evidence"] else "uncertain_outcome"
                allow_retry = decision == "confirmed_absent" and original in TRANSIENT | {
                    "uncertain_outcome"
                }
                self._finish_failure(db, w, k, r, "reconciled_" + decision, reference, allow_retry)
            else:
                raise ValueError("Unsupported reconciliation decision.")
            if phase == "ACTIVE":
                self._refresh(db, w)

    def _checkpoint(self, db, p):
        data = snapshot(db, p)
        cur = db.execute(
            "INSERT INTO checkpoint(project,at,snapshot) VALUES(?,?,?)", (p, self.clock(), dump(data))
        )
        db.execute(
            "DELETE FROM checkpoint WHERE project=? AND id NOT IN (SELECT id FROM checkpoint WHERE project=? ORDER BY id DESC LIMIT 20)",
            (p, p),
        )
        return cur.lastrowid

    def checkpoint(self, p):
        with self.tx() as db:
            return self._checkpoint(db, p)

    def last_checkpoint(self, p):
        with self.tx(False) as db:
            row = db.execute(
                "SELECT id,at,snapshot FROM checkpoint WHERE project=? ORDER BY id DESC LIMIT 1", (p,)
            ).fetchone()
            return {"id": row[0], "at": row[1], "snapshot": json.loads(row[2])} if row else None

    def inspect(self, p):
        with self.tx(False) as db:
            return snapshot(db, p)
