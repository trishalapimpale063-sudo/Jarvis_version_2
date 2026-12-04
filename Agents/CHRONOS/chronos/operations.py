"""Project-level methods which can be used independently of the model gateway."""

from datetime import timedelta

from .repository import spec
from .scheduling import next_occurrence, schedule
from .workflow import Workflow, fingerprint, integer, require, stamp


def recurring_projects(template, first, timezone, rule, through, limit=32):
    """Generate bounded, deterministically named proposals. No scheduler is installed."""
    integer(limit, 1, 128, "occurrence limit")
    start, end = stamp(first), stamp(through)
    require(start <= end, "Invalid recurrence horizon.")
    current = next_occurrence(first, timezone, rule, (start - timedelta(seconds=1)).isoformat())
    projects = []
    while current and stamp(current) <= end:
        require(len(projects) < limit, "Recurrence expansion exceeds the requested limit.")
        instant = stamp(current)
        offset = instant - start
        raw = template.document()
        raw.update(
            version=1,
            timezone=timezone,
            id=template.id[:60] + "-" + fingerprint([template.id, current])[:20],
        )
        for t in raw["tasks"]:
            t["earliest"] = (stamp(t["earliest"]) + offset if t["earliest"] else instant).isoformat()
            if t["deadline"]:
                t["deadline"] = (stamp(t["deadline"]) + offset).isoformat()
        raw["windows"] = [[(stamp(dt) + offset).isoformat() for dt in pair] for pair in raw["windows"]]
        projects.append(Workflow.parse(raw))
        current = next_occurrence(first, timezone, rule, current)
    return projects


def study_blocks(topic, windows, minutes=25, rest=5):
    from .workflow import string

    string(topic, "study topic", 240)
    integer(minutes, 5, 90, "study block")
    integer(rest, 1, 60, "break duration")
    require(type(windows) is list and 1 <= len(windows) <= 32, "Supply available study intervals.")
    blocks = []
    last = None
    rested_at = None
    for a, b in sorted((stamp(a), stamp(b)) for a, b in windows):
        require(a < b and (last is None or last <= a), "Invalid study availability.")
        last = b
        if rested_at is not None:
            a = max(a, rested_at)
        while a + timedelta(minutes=minutes) <= b:
            require(len(blocks) < 128, "Study plan exceeds 128 blocks.")
            end = a + timedelta(minutes=minutes)
            blocks.append({"topic": topic, "start": a.isoformat(), "finish": end.isoformat()})
            a = end + timedelta(minutes=rest)
            rested_at = a
    return {"blocks": blocks, "break_minutes": rest, "basis": "proposal"}


def risk_register(w, start):
    timeline = schedule(w, start)
    risks = []

    def risk(description, task, evidence, consequence, mitigation, owner, contingency):
        risks.append(
            {
                "description": description,
                "affected": task,
                "evidence": evidence,
                "consequence": consequence,
                "mitigation": mitigation,
                "owner": owner,
                "contingency": contingency,
                "status": "open",
            }
        )

    for note in w.risks:
        risk(
            note,
            w.id,
            "Declared in project revision " + str(w.version),
            "Project assumptions may change.",
            "Review with the scope owner.",
            "nexus",
            "Revise the plan with approval.",
        )
    for k, reason in timeline["unscheduled"].items():
        risk(
            "Task has no feasible slot.",
            k,
            reason,
            "The downstream deliverable may be delayed.",
            "Review availability, budget and prerequisites.",
            "chronos",
            "Propose a revised milestone.",
        )
    for k, row in timeline["tasks"].items():
        if row["misses_deadline"]:
            risk(
                "Estimated finish exceeds deadline.",
                k,
                row["finish"],
                "The deadline is at risk.",
                "Confirm the estimate and resource availability.",
                w.by_id[k].specialist,
                "Negotiate a revised scope or date.",
            )
    for t in w.tasks:
        if t.operation in {"external_action", "local_update"} and not t.action:
            risk(
                "Action has no target binding.",
                t.id,
                "Missing action fields.",
                "Approval is blocked.",
                "Bind the approved tool, target and arguments.",
                "sentinel",
                "Keep the work as a proposal.",
            )
    return risks


def dispatch_authorized(repo, p, k, attempt, *, tool, target, arguments, allowed_tools, permissions):
    """Atomically consume one dispatch grant. The host owns identity and provider execution."""
    with repo.tx() as db:
        w, r = repo._attempt(db, p, k, attempt, {"RUNNING"})
        t = w.by_id[k]
        require(spec(db, p)[1] == "ACTIVE", "Project is paused or cancelled.")
        require(
            t.grants <= set(permissions) and tool in allowed_tools, "Host denied tool or permissions."
        )
        require(
            t.operation in {"local_update", "external_action"}
            and t.action
            == {"tool": tool, "target": target, "arguments_sha256": fingerprint(arguments)},
            "Action binding mismatch.",
        )
        approval = db.execute("SELECT * FROM approval WHERE project=? AND task=?", (p, k)).fetchone()
        require(
            approval
            and approval["digest"] == repo.approval_digest(w, t)
            and approval["expires"] > repo.clock(),
            "Authorization expired.",
        )
        reserved = db.execute(
            "INSERT INTO dispatch(attempt,reserved_at) VALUES(?,?) ON CONFLICT(attempt) DO NOTHING",
            (attempt, repo.clock()),
        )
        require(reserved.rowcount == 1, "Dispatch already reserved. Reconcile the provider outcome.")
        repo.event(db, p, k, "dispatch_reserved", attempt=attempt, reference=approval["reference"])
        return {
            "attempt": attempt,
            "idempotency_key": r["token"],
            "authorization": approval["reference"],
        }
