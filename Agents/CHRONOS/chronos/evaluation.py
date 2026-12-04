"""Portable acceptance run. All operations and provider observations are fixtures."""

import tempfile
import time
from datetime import datetime
from pathlib import Path

from .collaboration import accept_result
from .operations import dispatch_authorized
from .planning import propose
from .productivity import Reminder, deliver_to_inbox, inbox, reminders, save_reminder
from .projects import dashboard
from .repository import Repository
from .scheduling import critical_path, next_occurrence, schedule
from .workflow import Workflow, fingerprint


def evaluate():
    started = time.perf_counter()
    rows = []

    def check(name, condition, observed):
        rows.append(
            {"scenario": name, "status": "MOCK_TESTED" if condition else "FAILED", "observed": observed}
        )

    origin = "2026-12-01T09:00:00+00:00"
    now = [datetime.fromisoformat(origin).timestamp()]
    w = propose("Build a study website", "eval", "software")
    check(
        "01_project", len(w.tasks) == 6 and all(t.criteria and t.output for t in w.tasks), len(w.tasks)
    )
    raw = w.document()
    raw["tasks"][0]["needs"] = [w.tasks[-1].id]
    try:
        Workflow.parse(raw)
    except ValueError:
        rejected = True
    else:
        rejected = False
    check("02_cycle", rejected, rejected)
    w.capacities = {"slots": 2}
    s = schedule(w, origin)
    cp = critical_path(w)
    check(
        "03_parallel",
        s["tasks"]["requirements"]["start"] == s["tasks"]["research"]["start"] == origin
        and cp["duration"] == 120,
        {"start": origin, "precedence_minutes": cp["duration"]},
    )
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "operations.sqlite"
        repo = Repository(path, lambda: now[0])
        raw = w.document()
        raw["tasks"][0].update(
            operation="external_action",
            action={"tool": "notify", "target": "fixture-inbox", "arguments_sha256": fingerprint({})},
            attempts=2,
        )
        w = Workflow.parse(raw)
        repo.create(w)
        repo.control(w.id, "authorize")
        state = repo.inspect(w.id)
        check(
            "04_approval",
            state["tasks"]["requirements"]["state"] == "WAITING_APPROVAL",
            state["tasks"]["requirements"]["state"],
        )
        repo.approve(
            w.id,
            "requirements",
            repo.approval_digest(w, w.by_id["requirements"]),
            "synthetic-user-confirmation",
            now[0] + 1200,
        )
        c = repo.claim(w.id, "host", {"external_action"})
        binding = {
            "tool": "notify",
            "target": "fixture-inbox",
            "arguments": {},
            "allowed_tools": {"notify"},
            "permissions": {"external_action"},
        }
        dispatch_authorized(repo, w.id, c["task"], c["attempt"], **binding)
        try:
            dispatch_authorized(repo, w.id, c["task"], c["attempt"], **binding)
        except ValueError:
            duplicate_grant_blocked = True
        else:
            duplicate_grant_blocked = False
        now[0] += 601
        repo = Repository(path, lambda: now[0])
        recovery = repo.recover(w.id)
        check(
            "05_interruption",
            recovery["tasks"]["requirements"]["state"] == "RECOVERY_REQUIRED",
            recovery["tasks"]["requirements"]["state"],
        )
        duplicate = repo.claim(w.id, "host", {"external_action"})
        check(
            "06_duplicate",
            duplicate is None and duplicate_grant_blocked,
            {
                "attempts": len(repo.inspect(w.id)["attempts"]),
                "repeat_grant_blocked": duplicate_grant_blocked,
            },
        )
        repo.reconcile(w.id, "requirements", c["attempt"], "abandon", "synthetic-provider-lookup")
        state = repo.inspect(w.id)
        check(
            "07_failed_dependency",
            state["tasks"]["design"]["state"] == "BLOCKED",
            state["tasks"]["design"]["state"],
        )
        save_reminder(repo, "eval", Reminder("r", "Study block", origin, "UTC"), consent=True)
        reopened = Repository(path, lambda: now[0])
        persisted = reminders(reopened, "eval")
        deliver_to_inbox(reopened, "eval")
        duplicate_delivery = deliver_to_inbox(reopened, "eval")
        delivered = inbox(repo, "eval")
        check(
            "08_reminder",
            len(persisted) == 1
            and persisted[0]["status"] == "SCHEDULED"
            and len(delivered) == 1
            and duplicate_delivery is None,
            {"due": persisted[0]["due_utc"], "local_inbox_receipts": len(delivered)},
        )
        local = next_occurrence(
            "2026-12-01T14:30:00+05:30", "Asia/Kolkata", "once", "2026-11-30T00:00:00Z"
        )
        check("09_timezone", local == origin, local)
        c = repo.claim(w.id, "host", {"delegate"})
        ids = (w.id, c["task"], c["attempt"])
        repo.report(*ids, "synthetic-success-claim")
        try:
            repo.verify(*ids, lambda *args: ({}, "pass"))
        except ValueError:
            pass
        state = repo.inspect(w.id)["tasks"][c["task"]]["state"]
        check("10_false_completion", state == "VERIFYING", state)
        check(
            "11_offline",
            bool(schedule(w, origin)["tasks"]) and repo.inspect(w.id)["phase"] == "ACTIVE",
            "local scheduling and persisted state",
        )
        clean = propose("Build a software application", "team", "software")
        repo.create(clean)
        repo.control(clean.id, "authorize")
        check(
            "12_resource_limits",
            repo.claim(clean.id, "host", {"delegate"}) is None,
            "one workspace slot reserved across two projects",
        )
        repo.control(w.id, "cancel")
        check(
            "13_cancel",
            repo.claim(w.id, "host", {"delegate", "verify"}) is None,
            repo.inspect(w.id)["phase"],
        )
        repo.reconcile(*ids, "abandon", "fixture-worker-fenced")
        while claim := repo.claim(clean.id, "host", {"delegate", "verify"}):
            ids = (clean.id, claim["task"], claim["attempt"])
            accept_result(
                repo,
                *ids,
                {
                    "task_id": ids[2],
                    "status": "completed",
                    "agent_id": claim["specialist"],
                    "protocol_version": "1.0",
                },
                expected_task_id=ids[2],
                artifact_ref="fixture-output-" + claim["task"],
            )
            repo.verify(
                *ids,
                lambda p, k, a, r, criteria: (
                    {criterion: "fixture-observation-" + k for criterion in criteria},
                    "pass",
                ),
            )
        d = dashboard(repo, clean.id)
        check(
            "14_coordination",
            len(d["verified_tasks"]) == len(clean.tasks)
            and set(d["participating_specialists"]) >= {"oracle", "titan", "forge", "sentinel"},
            d["participating_specialists"],
        )
    return {
        "status": "FAILED" if any(r["status"] == "FAILED" for r in rows) else "MOCK_TESTED",
        "scenarios": rows,
        "external_actions": 0,
        "model_calls": 0,
        "provider_tokens": 0,
        "wall_seconds": round(time.perf_counter() - started, 5),
        "protocol_reference_check": "Run tests.test_protocol on a host with installed specialists for scenario 15.",
    }
