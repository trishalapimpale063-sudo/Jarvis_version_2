"""Revision impact assessment, application, and evidence-based dashboard projections."""

import json
from collections import Counter
from datetime import UTC, datetime

from .database import dump
from .repository import END, snapshot, spec, states
from .scheduling import downstream, schedule
from .workflow import Workflow, fingerprint, require, stamp, string


def impact(old, new, start):
    require(new.id == old.id and new.version == old.version + 1, "Revision conflict.")
    a, b = old.by_id, new.by_id
    changed = {k for k in set(a) | set(b) if a.get(k) != b.get(k)}
    affected = set(changed)
    for w in (old, new):
        _, desc = downstream(w)
        for k in changed & set(desc):
            affected.update(desc[k])
    before, after = schedule(old, start), schedule(new, start)
    return {
        "changed": sorted(changed),
        "affected": sorted(affected),
        "former_finish": before["finish"],
        "proposed_finish": after["finish"],
        "capacity_change": [old.capacities, new.capacities],
        "budget_change": [old.budgets, new.budgets],
        "unscheduled": after["unscheduled"],
        "criteria_to_review": {k: b[k].criteria for k in affected if k in b},
        "digest": fingerprint(new.document()),
    }


def revise(repo, updated, reason, approved_digest):
    w = Workflow.parse(updated.document())
    string(reason, "scope change justification")
    require(approved_digest == fingerprint(w.document()), "Approve the exact proposed revision.")
    with repo.tx() as db:
        old, phase = spec(db, w.id)
        require(phase in {"PROPOSED", "PAUSED"}, "Pause before revising an authorized project.")
        delta = impact(old, w, datetime.fromtimestamp(repo.clock(), UTC).isoformat())
        rows = states(db, w.id)
        require(
            all(
                not rows[k]["tries"] and rows[k]["state"] not in END
                for k in set(delta["affected"]) & rows.keys()
            ),
            "Revision affects attempted or terminal work. Use a separate follow-up task or project.",
        )
        require(
            not any(r["state"] in {"RUNNING", "VERIFYING", "RECOVERY_REQUIRED"} for r in rows.values()),
            "Settle outstanding attempts first.",
        )
        for k in set(rows) - set(w.by_id):
            db.execute("DELETE FROM task WHERE project=? AND id=?", (w.id, k))
        for k in set(w.by_id) - set(rows):
            db.execute("INSERT INTO task(project,id,state) VALUES(?,?,'WAITING_DEPENDENCY')", (w.id, k))
        db.execute(
            "INSERT INTO revision VALUES(?,?,?,?,?)",
            (w.id, w.version, dump(w.document()), reason, repo.clock()),
        )
        db.execute("UPDATE project SET revision=?,phase='PROPOSED' WHERE id=?", (w.version, w.id))
        db.execute("DELETE FROM approval WHERE project=?", (w.id,))
        repo.event(db, w.id, None, "scope_revised", reason=reason, **delta)
        return delta


def record_timing(repo, p, event_id, stage, start, finish, usage=None):
    from .workflow import identifier, units

    identifier(event_id)
    require(
        stage
        in {
            "routing",
            "speech_recognition",
            "model",
            "tool",
            "specialist",
            "verification",
            "speech_synthesis",
        },
        "Unknown timing stage.",
    )
    a, b = stamp(start).timestamp(), stamp(finish).timestamp()
    require(a <= b, "Negative duration.")
    usage = units(usage or {}, "actual resource usage")
    with repo.tx() as db:
        spec(db, p)
        row = (p, event_id, stage, a, b, dump(usage))
        prev = db.execute("SELECT * FROM timing WHERE project=? AND id=?", (p, event_id)).fetchone()
        if prev:
            require(tuple(prev) == row, "Conflicting telemetry event.")
        else:
            db.execute("INSERT INTO timing VALUES(?,?,?,?,?,?)", row)


def dashboard(repo, p):
    with repo.tx(False) as db:
        w, phase = spec(db, p)
        return project_report(db, w, phase)


def project_report(db, w, phase):
    p = w.id
    state = snapshot(db, p)
    timings = [dict(r) for r in db.execute("SELECT * FROM timing WHERE project=?", (p,))]
    events = [dict(r) for r in db.execute("SELECT * FROM event WHERE project=? ORDER BY seq", (p,))]
    rows = state["tasks"]
    passed = {k for k, r in rows.items() if r["state"] == "SUCCEEDED"}
    weighted = all(t.weight is not None for t in w.tasks)
    counts = Counter(r["state"] for r in rows.values())
    attempts = state["attempts"]
    ended = [a for a in attempts if a["ended"] is not None]
    stage_time = Counter()
    usage = Counter()
    for r in timings:
        stage_time[r["stage"]] += r["finish"] - r["start"]
        usage.update(json.loads(r["units"]))
    recommendations = []
    if stage_time:
        recommendations.append(
            "Review measured time in "
            + max(stage_time, key=stage_time.get)
            + " before changing the workflow."
        )
    if counts["RECOVERY_REQUIRED"]:
        recommendations.append("Reconcile outstanding attempts against provider records.")
    if counts["BLOCKED"]:
        recommendations.append("Resolve the failed prerequisite before scheduling dependent work.")
    retries = {k: r["tries"] - 1 for k, r in rows.items() if r["tries"] > 1}
    if retries:
        recommendations.append("Inspect failure evidence for tasks with multiple attempts.")
    waits = {}
    for event in events:
        detail = json.loads(event["detail"])
        k = event["task"]
        if detail.get("state") == "READY":
            waits[k] = [event["at"], None]
        elif detail.get("state") == "RUNNING" and k in waits:
            waits[k][1] = event["at"]
    return {
        "project": p,
        "revision": w.version,
        "objective": w.objective,
        "scope": w.scope,
        "phase": phase,
        "counts": dict(counts),
        "verified_tasks": sorted(passed),
        "verified_percent": (
            round(
                100 * sum(t.weight for t in w.tasks if t.id in passed) / sum(t.weight for t in w.tasks),
                2,
            )
            if weighted
            else None
        ),
        "assignments": {t.id: t.specialist for t in w.tasks},
        "dependencies": {t.id: t.predecessors for t in w.tasks},
        "milestones": {m: all(k in passed for k in ids) for m, ids in w.milestones.items()},
        "tasks": {k: r["state"] for k, r in rows.items()},
        "outstanding": [k for k in rows if k not in passed],
        "participating_specialists": sorted(
            {json.loads(e["detail"])["agent_id"] for e in events if e["kind"] == "peer_result"}
        ),
        "verified_deliverables": [
            {
                "task": a["task"],
                "receipt": a["receipt"],
                "evidence": json.loads(a["evidence"]),
                "verified_at": datetime.fromtimestamp(a["ended"], UTC).isoformat(),
            }
            for a in ended
            if a["state"] == "SUCCEEDED"
        ],
        "failed_attempts": [
            {
                "task": a["task"],
                "attempt": a["id"],
                "finished": datetime.fromtimestamp(a["ended"], UTC).isoformat(),
                "failure": json.loads(a["evidence"]),
            }
            for a in ended
            if a["state"] == "FAILED"
        ],
        "blocked_by": {
            t.id: [k for k in t.needs if rows[k]["state"] in END - {"SUCCEEDED"}]
            for t in w.tasks
            if rows[t.id]["state"] == "BLOCKED"
        },
        "attempt_window_seconds": {a["id"]: max(0, a["ended"] - a["started"]) for a in ended},
        "latest_queue_wait_seconds": {k: max(0, b - a) for k, (a, b) in waits.items() if b is not None},
        "measured_stage_seconds": dict(stage_time),
        "reported_usage": dict(usage),
        "reserved_budget": state["spent_or_reserved"],
        "retry_counts": retries,
        "risks": w.risks,
        "recommendations": recommendations,
        "limitations": [
            "Attempt windows include result verification. Stage timing requires trusted host telemetry."
        ],
    }


def markdown(report):
    lines = [f"# {report.get('objective', report.get('project', 'Operations report'))}", ""]
    for k, v in report.items():
        if k == "objective":
            continue
        label = k.replace("_", " ").capitalize()
        lines.extend([f"## {label}", ""])
        if isinstance(v, dict):
            lines.extend(
                f"- {key} — {json.dumps(value, ensure_ascii=False)}" for key, value in v.items()
            )
        elif isinstance(v, list):
            lines.extend(
                f"- {item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)}"
                for item in v
            )
        else:
            lines.append("Unavailable" if v is None else str(v))
        lines.append("")
    return "\n".join(lines)
